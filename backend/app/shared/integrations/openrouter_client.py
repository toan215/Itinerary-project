"""OpenRouter, the last resort when no Gemini model answers."""

import logging
import unicodedata

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_MODELS = 3  # OpenRouter rejects a longer "models" list
# Scripts that free models drop into the middle of a Vietnamese sentence
FOREIGN_SCRIPTS = ("HANGUL", "CJK", "HIRAGANA", "KATAKANA", "THAI", "CYRILLIC", "ARABIC", "DEVANAGARI", "HEBREW")


def _script(char: str) -> str | None:
    name = unicodedata.name(char, "")
    return next((script for script in FOREIGN_SCRIPTS if name.startswith(script)), None)


def _stray_letters(answer: str, asked: str) -> str:
    """Foreign letters that neither the question nor the place data contain."""
    foreign = [char for char in answer if _script(char)]
    # An answer mostly in the script of the question is a reply in the asker's language
    if len(foreign) * 2 > sum(char.isalpha() for char in answer):
        asked_scripts = {_script(char) for char in asked}
        foreign = [char for char in foreign if _script(char) not in asked_scripts]
    return "".join(char for char in foreign if char not in asked)


async def generate(prompt: str, temperature: float, system_instruction: str | None) -> str:
    """One request: OpenRouter itself moves down the "models" list when one is unavailable."""
    messages = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": prompt})
    models = [name.strip() for name in settings.openrouter_models.split(",") if name.strip()]

    # Free models are slower than Gemini: the caller's total limit is what stops them
    async with httpx.AsyncClient(timeout=settings.llm_total_timeout_seconds) as http_client:
        response = await http_client.post(
            URL,
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json={"models": models[:MAX_MODELS], "messages": messages, "temperature": temperature},
        )
    model = None
    try:
        data = response.json()
        model = data.get("model")
        content = data["choices"][0]["message"]["content"]
    except (ValueError, LookupError, TypeError, AttributeError):
        content = None
    if response.is_error or not content:
        # The status alone does not say why, so the body goes to the log with it
        raise ValueError(f"OpenRouter answered {response.status_code}: {response.text[:1500]}")
    stray = _stray_letters(content, f"{system_instruction or ''}{prompt}")
    if stray:
        raise ValueError(f"OpenRouter model {model} mixed foreign letters into the answer: {stray[:40]}")
    logger.info("OpenRouter model %s answered", model)
    return content
