"""A model that is down or silent is skipped; OpenRouter answers when Gemini cannot."""

import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from google.genai.errors import ClientError, ServerError

from app.agent.mmca_agent import MMCAAgent, ToolCall
from app.agent.react_agent import ReActAgent
from app.agent.state import AgentState, ReActStep
from app.core.config import settings
from app.shared.integrations import gemini_client, openrouter_client


def _error(kind, code):
    return kind(code, {"error": {"code": code, "message": "x", "status": "x"}})


@pytest.fixture(autouse=True)
def chain(monkeypatch):
    monkeypatch.setattr(settings, "gemini_fallback_models", "second")
    monkeypatch.setattr(settings, "llm_hedge_seconds", 0.05)
    monkeypatch.setattr(settings, "llm_total_timeout_seconds", 1.0)
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "openrouter_models", "a/one:free, b/two:free")


def _gemini(monkeypatch, log=None, **outcomes):
    """`outcomes` says per model: a reply, an exception, "hang", or (seconds, reply)."""
    called = [] if log is None else log

    async def generate_content(model, contents, config=None):
        called.append(model)
        outcome = outcomes[model]
        if outcome == "hang":
            await asyncio.sleep(5)
        if isinstance(outcome, tuple):
            await asyncio.sleep(outcome[0])
            outcome = outcome[1]
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)

    models = SimpleNamespace(generate_content=generate_content)
    monkeypatch.setattr(gemini_client, "client", SimpleNamespace(aio=SimpleNamespace(models=models)))
    return called


def _openrouter(monkeypatch, status=200, body=None, delay=0.0, replies=None, log=None):
    """`replies` gives the content each model answers with."""
    sent = []

    async def answer(request):
        sent.append(request)
        model = json.loads(request.content)["model"]
        if log is not None:
            log.append(model)
        await asyncio.sleep(delay)
        content = (replies or {}).get(model, "từ OR")
        return httpx.Response(status, json=body or {"model": model, "choices": [{"message": {"content": content}}]})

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


@pytest.mark.parametrize("failure", [_error(ServerError, 503), _error(ClientError, 429), _error(ClientError, 404)])
def test_a_failed_model_is_replaced_at_once(monkeypatch, failure):
    monkeypatch.setattr(settings, "llm_hedge_seconds", 10.0)
    called = _gemini(monkeypatch, first=failure, second="ok")
    started = time.monotonic()
    assert _ask() == "ok"
    assert called == ["first", "second"]
    assert time.monotonic() - started < 0.5


def test_a_slow_model_gets_company_and_the_first_answer_wins(monkeypatch):
    called = _gemini(monkeypatch, first="hang", second="ok")
    started = time.monotonic()
    assert _ask() == "ok"
    assert called == ["first", "second"]
    assert time.monotonic() - started < 0.5


def test_a_slow_model_is_not_dropped_when_the_next_one_starts(monkeypatch):
    called = _gemini(monkeypatch, first=(0.15, "chậm"), second="hang")
    assert _ask() == "chậm"
    assert called == ["first", "second"]


def test_openrouter_joins_before_the_last_gemini_model(monkeypatch):
    monkeypatch.setattr(settings, "gemini_fallback_models", "second,third")
    log = []
    _gemini(monkeypatch, log=log, first="hang", second="hang", third="hang")
    _openrouter(monkeypatch, delay=5, log=log)
    with pytest.raises(ServerError):
        _ask()
    assert log == ["first", "second", "a/one:free", "third", "b/two:free"]


def test_openrouter_is_asked_one_model_at_a_time_with_the_same_prompt(monkeypatch):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    sent = _openrouter(monkeypatch)
    assert _ask(system_instruction="ngắn gọn", temperature=0.2) == "từ OR"
    body = json.loads(sent[0].content)
    assert body["model"] == "a/one:free"
    assert body["temperature"] == 0.2
    assert body["messages"] == [
        {"role": "system", "content": "ngắn gọn"},
        {"role": "user", "content": "chào"},
    ]
    assert sent[0].headers["authorization"] == "Bearer test-key"


def test_a_rejected_answer_moves_on_to_the_next_model(monkeypatch):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    _openrouter(monkeypatch, replies={"a/one:free": "view강남", "b/two:free": "Chào bạn"})
    assert _ask() == "Chào bạn"


def test_a_bad_key_is_reported_at_once(monkeypatch):
    called = _gemini(monkeypatch, first=_error(ClientError, 400), second="ok")
    sent = _openrouter(monkeypatch)
    with pytest.raises(ClientError):
        _ask()
    assert called == ["first"] and not sent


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
    monkeypatch.setattr(settings, "llm_total_timeout_seconds", 0.3)
    _gemini(monkeypatch, first="hang", second="hang")
    with pytest.raises(ServerError) as error:
        _ask()
    assert error.value.code == 503


def test_the_total_time_limit_stops_new_models_from_starting(monkeypatch):
    monkeypatch.setattr(settings, "gemini_fallback_models", "second,third")
    monkeypatch.setattr(settings, "llm_hedge_seconds", 0.2)
    monkeypatch.setattr(settings, "llm_total_timeout_seconds", 0.3)
    called = _gemini(monkeypatch, first="hang", second="hang", third="ok")
    with pytest.raises(ServerError):
        _ask()
    assert called == ["first", "second"]


def test_a_trickling_openrouter_is_cut_off(monkeypatch):
    """httpx only limits the silence between two reads, not the whole answer."""
    monkeypatch.setattr(settings, "llm_total_timeout_seconds", 0.3)
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    _openrouter(monkeypatch, delay=5)
    started = time.monotonic()
    with pytest.raises(ServerError):
        _ask()
    assert time.monotonic() - started < 2


def test_one_request_shares_one_time_limit(monkeypatch):
    """ReAct calls the model several times for one question."""
    monkeypatch.setattr(settings, "llm_hedge_seconds", 0.2)
    monkeypatch.setattr(settings, "llm_total_timeout_seconds", 0.3)
    called = _gemini(monkeypatch, first="hang", second="hang")

    async def two_calls():
        gemini_client.start_llm_budget()
        for _ in range(2):
            with pytest.raises(ServerError):
                await gemini_client.GeminiClient("first").generate("chào")

    asyncio.run(two_calls())
    assert called == ["first", "second"]


class _Down:
    async def generate(self, **kwargs):
        raise _error(ServerError, 503)


CAFES = [
    {"place_id": "a", "name": "My Green Coffee", "category": "Coffee shop", "distance_km": 0.156},
    {"place_id": "b", "name": "Cà Phê Sông Hàn", "category": "Coffee shop", "distance_km": 1.24},
]


def _mmca(result):
    agent = MMCAAgent()
    agent.llm_client = _Down()
    call = ToolCall(tool_name="find_nearby_places", arguments={}, result=result)
    return asyncio.run(agent._synthesize_response("cà phê", [call]))


def test_places_are_listed_when_no_model_can_write_the_answer():
    text = _mmca(CAFES)
    assert "**My Green Coffee** (Coffee shop), cách 160 m" in text
    assert "**Cà Phê Sông Hàn** (Coffee shop), cách 1.2 km" in text


def test_with_nothing_found_the_outage_is_still_an_error():
    with pytest.raises(ServerError):
        _mmca([{"error": "x"}])


def test_react_lists_places_when_no_model_can_write_the_answer():
    agent = ReActAgent()
    agent.llm_client = _Down()
    state = AgentState(query="cà phê")
    state.add_step(ReActStep(step_number=1, thought="t", action="find_nearby_places", action_input={}, observation=CAFES))
    text, ids = asyncio.run(agent._synthesize(state))
    assert "My Green Coffee" in text
    assert ids == ["a", "b"]


@pytest.mark.parametrize("status", [404, 200])
def test_the_reason_openrouter_gave_is_logged(monkeypatch, caplog, status):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    _openrouter(monkeypatch, status, {"error": {"message": "No endpoints found"}})
    with pytest.raises(ServerError):
        _ask()
    assert "No endpoints found" in caplog.text
    assert "test-key" not in caplog.text


def test_every_model_gets_a_turn_within_the_limit():
    fields = type(settings).model_fields
    models = 1 + len(fields["gemini_fallback_models"].default.split(","))
    models += len(fields["openrouter_models"].default.split(","))
    assert fields["llm_hedge_seconds"].default == 4
    assert models * fields["llm_hedge_seconds"].default < fields["llm_total_timeout_seconds"].default


def _reply(monkeypatch, content, prompt="chào"):
    _gemini(monkeypatch, first=_error(ServerError, 503), second=_error(ServerError, 503))
    _openrouter(monkeypatch, body={"model": "a/one:free", "choices": [{"message": {"content": content}}]})
    return asyncio.run(gemini_client.GeminiClient("first").generate(prompt))


@pytest.mark.parametrize("content", ["Cầu Rồng hoặc근처.", "Bạn muốn view강남?", "Quán 很好 nhé"])
def test_an_answer_with_stray_foreign_letters_is_dropped(monkeypatch, caplog, content):
    with pytest.raises(ServerError):
        _reply(monkeypatch, content)
    assert "a/one:free" in caplog.text


@pytest.mark.parametrize(
    "content,prompt",
    [
        ("Ghé quán 서울 Cafe ☕ 1️⃣ nhé, cách 150 m.", '[{"name": "서울 Cafe"}]'),
        ("대성당 근처 카페를 추천합니다.", "카페 추천해 주세요"),
    ],
)
def test_foreign_letters_that_belong_to_the_question_or_data_are_kept(monkeypatch, content, prompt):
    assert _reply(monkeypatch, content, prompt) == content


def test_the_model_that_answered_is_logged(monkeypatch, caplog):
    caplog.set_level("INFO")
    assert _reply(monkeypatch, "Chào bạn") == "Chào bạn"
    assert "a/one:free" in caplog.text
