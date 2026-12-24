"""Gemini client for LLM operations using Google GenAI."""

import asyncio
import json
import logging
import re
import time
from contextvars import ContextVar
from types import SimpleNamespace

import httpx
from google import genai
from google.genai.errors import APIError, ServerError

from app.core.config import settings
from app.shared.ai_quota import AIQuotaExhausted, ai_blocked
from app.shared.integrations import openrouter_client

logger = logging.getLogger(__name__)

# The model is gone, over quota or broken: another one may answer. A bad key or request will not.
_TRY_NEXT = {404, 408, 429}

# Initialize Google GenAI client
client = genai.Client(api_key=settings.google_api_key)


_deadline: ContextVar[float | None] = ContextVar("llm_deadline", default=None)


def start_llm_budget() -> None:
    """Every model call made while handling this request shares one time limit."""
    _deadline.set(time.monotonic() + settings.llm_total_timeout_seconds)


def _end_of_budget() -> float:
    deadline = _deadline.get()
    return time.monotonic() + settings.llm_total_timeout_seconds if deadline is None else deadline


def _names(value: str) -> list[str]:
    return [name.strip() for name in value.split(",") if name.strip()]


def _gemini_attempts(model: str, contents, config: dict | None) -> list[tuple]:
    def call(name):
        return lambda: client.aio.models.generate_content(model=name, contents=contents, config=config)

    models = dict.fromkeys([model, *_names(settings.gemini_fallback_models)])
    return [("Gemini", name, call(name)) for name in models]


def _openrouter_attempts(prompt: str, temperature: float, system_instruction: str | None) -> list[tuple]:
    def call(name):
        async def answer():
            text = await openrouter_client.generate(name, prompt, temperature, system_instruction)
            return SimpleNamespace(text=text)

        return answer

    return [("OpenRouter", name, call(name)) for name in _names(settings.openrouter_models)]


def _may_try_next(provider: str, exc: Exception) -> bool:
    if isinstance(exc, APIError):
        return exc.code in _TRY_NEXT or exc.code >= 500
    if isinstance(exc, (TimeoutError, httpx.HTTPError)):
        return True
    return provider == "OpenRouter" and isinstance(exc, (KeyError, IndexError, TypeError, ValueError))


async def _first_answer(attempts: list[tuple]):
    """Start the next model when one fails or is slow; the first answer wins.

    A slow model keeps running, so its answer still counts if it comes first.
    """
    if ai_blocked():
        raise AIQuotaExhausted()
    end = _end_of_budget()
    waiting = list(attempts)
    running: dict[asyncio.Task, tuple[str, str]] = {}
    next_start = time.monotonic()
    gemini_error: APIError | None = None
    last_error: Exception | None = None
    try:
        # The clock is only good to ~16 ms, and no answer fits in that anyway
        while (now := time.monotonic()) < end - 0.05:
            if waiting and (now >= next_start or not running):
                provider, name, call = waiting.pop(0)
                running[asyncio.create_task(call())] = (provider, name)
                next_start = now + settings.llm_hedge_seconds
            if not running:
                break
            until = min(next_start, end) if waiting else end
            done, _ = await asyncio.wait(running, timeout=max(until - now, 0), return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                provider, name = running.pop(task)
                try:
                    result = task.result()
                except Exception as exc:
                    if not _may_try_next(provider, exc):
                        raise
                    logger.warning("%s model %s did not answer: %r", provider, name, exc)
                    last_error = exc
                    if provider == "Gemini" and isinstance(exc, APIError):
                        gemini_error = exc
                    next_start = time.monotonic()
                else:
                    logger.info("%s model %s answered first", provider, name)
                    return result
        for provider, name in running.values():
            logger.warning("%s model %s did not answer in time", provider, name)
    finally:
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
    if gemini_error:
        raise gemini_error
    # Silence is an outage too: callers and main.py only know APIError
    message = f"No model answered: {last_error!r}"
    raise ServerError(503, {"error": {"code": 503, "message": message, "status": "UNAVAILABLE"}}) from last_error


async def generate_content(model: str, contents, config: dict | None = None):
    """Ask `model` and, when it fails or is slow, the fallback models too."""
    return await _first_answer(_gemini_attempts(model, contents, config))


class GeminiClient:
    """Client for Gemini LLM operations."""

    def __init__(self, model: str | None = None):
        """Initialize with optional model override."""
        self.model = model or settings.default_gemini_model

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        system_instruction: str | None = None,
    ) -> str:
        """
        Generate chat completion using Gemini.

        Args:
            messages: List of message dicts with 'role' and 'parts'
            temperature: Sampling temperature (0.0 - 1.0)
            system_instruction: Optional system prompt

        Returns:
            Generated text response
        """
        config = {"temperature": temperature}
        if system_instruction:
            config["system_instruction"] = system_instruction

        response = await generate_content(self.model, messages, config)
        return response.text

    async def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        system_instruction: str | None = None,
    ) -> str:
        """
        Simple text generation.

        Args:
            prompt: Text prompt
            temperature: Sampling temperature
            system_instruction: Optional system prompt

        Returns:
            Generated text
        """
        config = {"temperature": temperature}
        if system_instruction:
            config["system_instruction"] = system_instruction

        attempts = _gemini_attempts(self.model, prompt, config)
        if settings.openrouter_api_key:
            # OpenRouter joins third, so a Gemini outage does not have to run out first
            others = _openrouter_attempts(prompt, temperature, system_instruction)
            gemini, attempts = attempts, attempts[:2]
            for index, other in enumerate(others):
                attempts.append(other)
                attempts += gemini[index + 2 : index + 3]
            attempts += gemini[len(others) + 2 :]
        response = await _first_answer(attempts)
        return response.text

    async def parse_tool_calls(self, user_message: str, available_tools: list[dict]) -> dict:
        """
        Parse user message to determine which MCP tools to call.

        Args:
            user_message: User's natural language query
            available_tools: List of available tool definitions

        Returns:
            Dict with tool_name and arguments
        """
        tools_desc = "\n".join([
            f"- {t['name']}: {t['description']}" for t in available_tools
        ])

        prompt = f'''Bạn là AI assistant phân tích intent. Xác định công cụ cần gọi.

Các công cụ có sẵn:
{tools_desc}

Query của người dùng: "{user_message}"

Trả về JSON (chỉ JSON, không giải thích):
{{
    "tool_name": "tên_tool_cần_gọi",
    "arguments": {{...}},
    "reasoning": "lý do chọn tool này"
}}

Nếu không cần gọi tool, trả về:
{{"tool_name": null, "arguments": {{}}, "reasoning": "..."}}'''

        response = await self.generate(prompt, temperature=0.3)

        try:
            json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return json.loads(response)
        except json.JSONDecodeError:
            return {"tool_name": None, "arguments": {}, "reasoning": "Failed to parse"}


def get_gemini_client(model: str | None = None) -> GeminiClient:
    """Factory function to create Gemini client with specified model."""
    return GeminiClient(model=model)


# Global Gemini client instance (with default model)
gemini_client = GeminiClient()

