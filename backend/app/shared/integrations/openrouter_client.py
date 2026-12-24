"""OpenRouter, the last resort when no Gemini model answers."""

import httpx

from app.core.config import settings

URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_MODELS = 3  # OpenRouter rejects a longer "models" list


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
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, LookupError, TypeError):
        content = None
    if response.is_error or not content:
        # The status alone does not say why, so the body goes to the log with it
        raise ValueError(f"OpenRouter answered {response.status_code}: {response.text[:1500]}")
    return content
