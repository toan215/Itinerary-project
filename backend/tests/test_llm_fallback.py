"""A model that is down or silent is skipped; OpenRouter answers when Gemini cannot."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from google.genai.errors import ClientError, ServerError

from app.core.config import settings
from app.shared.integrations import gemini_client, openrouter_client


def _error(kind, code):
    return kind(code, {"error": {"code": code, "message": "x", "status": "x"}})


@pytest.fixture(autouse=True)
def chain(monkeypatch):
    monkeypatch.setattr(settings, "gemini_fallback_models", "second")
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "openrouter_models", "a/one:free, b/two:free")


def _gemini(monkeypatch, **outcomes):
    """`outcomes` says per model: a reply, an exception, or "hang"."""
    called = []

    async def generate_content(model, contents, config=None):
        called.append(model)
        outcome = outcomes[model]
        if outcome == "hang":
            await asyncio.sleep(5)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)

    models = SimpleNamespace(generate_content=generate_content)
    monkeypatch.setattr(gemini_client, "client", SimpleNamespace(aio=SimpleNamespace(models=models)))
    return called


def _openrouter(monkeypatch, status=200, body=None):
    sent = []

    def answer(request):
        sent.append(request)
        return httpx.Response(status, json=body or {"choices": [{"message": {"content": "từ OR"}}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(
        openrouter_client.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(answer), **kw),
    )
    return sent


def _ask(**kwargs):
    return asyncio.run(gemini_client.GeminiClient("first").generate("chào", **kwargs))


@pytest.mark.parametrize(
    "failure", [_error(ServerError, 503), _error(ClientError, 429), _error(ClientError, 404), "hang"]
)
def test_the_next_gemini_model_takes_over(monkeypatch, failure):
    called = _gemini(monkeypatch, first=failure, second="ok")
    assert _ask() == "ok"
    assert called == ["first", "second"]


def test_a_bad_key_is_reported_at_once(monkeypatch):
    called = _gemini(monkeypatch, first=_error(ClientError, 400), second="ok")
    sent = _openrouter(monkeypatch)
    with pytest.raises(ClientError):
        _ask()
    assert called == ["first"] and not sent


def test_openrouter_answers_when_every_gemini_model_fails(monkeypatch):
    _gemini(monkeypatch, first=_error(ServerError, 503), second="hang")
    sent = _openrouter(monkeypatch)
    assert _ask(system_instruction="ngắn gọn", temperature=0.2) == "từ OR"
    body = json.loads(sent[0].content)
    assert body["models"] == ["a/one:free", "b/two:free"]
    assert body["temperature"] == 0.2
    assert body["messages"] == [
        {"role": "system", "content": "ngắn gọn"},
        {"role": "user", "content": "chào"},
    ]
    assert sent[0].headers["authorization"] == "Bearer test-key"


@pytest.mark.parametrize("status,body", [(429, {"error": {"message": "slow down"}}), (200, {"error": {}})])
def test_when_openrouter_fails_too_the_gemini_error_is_raised(monkeypatch, status, body):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    _openrouter(monkeypatch, status, body)
    with pytest.raises(ServerError):
        _ask()


def test_without_an_openrouter_key_the_gemini_error_is_raised(monkeypatch):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    with pytest.raises(ServerError):
        _ask()


def test_silence_from_every_model_is_reported_as_the_provider_being_down(monkeypatch):
    """main.py turns APIError into a 502; a bare TimeoutError became a 500."""
    _gemini(monkeypatch, first="hang", second="hang")
    with pytest.raises(ServerError) as error:
        _ask()
    assert error.value.code == 503
