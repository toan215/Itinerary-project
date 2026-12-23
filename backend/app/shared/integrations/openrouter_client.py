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

    # Free models are slower than Gemini, so they get twice as long
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds * 2) as http_client:
        response = await http_client.post(
            URL,
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json={"models": models[:MAX_MODELS], "messages": messages, "temperature": temperature},
        )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    if not content:
        raise ValueError("OpenRouter returned an empty answer")
    return content
