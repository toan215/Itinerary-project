"""Gemini client for LLM operations using Google GenAI."""

import asyncio
import json
import logging
import re
import time
from contextvars import ContextVar

import httpx
from google import genai
from google.genai.errors import APIError, ServerError

from app.core.config import settings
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


async def generate_content(model: str, contents, config: dict | None = None, reserve: float = 0.0):
    """Ask `model`, then each fallback model, until one answers or the time is up."""
    end = _end_of_budget() - reserve
    fallbacks = [name.strip() for name in settings.gemini_fallback_models.split(",") if name.strip()]
    last_error: Exception | None = None
    for name in dict.fromkeys([model, *fallbacks]):
        left = end - time.monotonic()
        if left <= 0.05:  # no answer fits, and the clock is only good to ~16 ms
            break
        try:
            return await asyncio.wait_for(
                client.aio.models.generate_content(model=name, contents=contents, config=config),
                timeout=min(settings.llm_timeout_seconds, left),
            )
        except APIError as exc:
            if exc.code not in _TRY_NEXT and exc.code < 500:
                raise
            last_error = exc
        except (TimeoutError, httpx.TransportError) as exc:
            last_error = exc
        logger.warning("Gemini model %s did not answer: %r", name, last_error)
    if isinstance(last_error, APIError):
        raise last_error
    # Silence is an outage too: callers and main.py only know APIError
    message = f"No Gemini model answered: {last_error!r}"
    raise ServerError(503, {"error": {"code": 503, "message": message, "status": "UNAVAILABLE"}}) from last_error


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

        end = _end_of_budget()
        reserve = settings.openrouter_reserve_seconds if settings.openrouter_api_key else 0.0
        try:
            response = await generate_content(self.model, prompt, config, reserve)
        except (APIError, TimeoutError, httpx.TransportError) as exc:
            if not settings.openrouter_api_key or (isinstance(exc, APIError) and exc.code in (400, 401, 403)):
                raise
            try:
                # httpx only limits the gap between two reads; this limits the whole answer
                return await asyncio.wait_for(
                    openrouter_client.generate(prompt, temperature, system_instruction),
                    timeout=max(end - time.monotonic(), 0),
                )
            except (TimeoutError, httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as fallback_error:
                logger.warning("OpenRouter did not answer either: %r", fallback_error)
                raise exc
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

