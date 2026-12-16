"""Provider limits, errors, models and consent (ISSUES B4-B8, B11), without any network."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import copy_fixture

from codeatlas.ai import client as client_mod
from codeatlas.ai import models as models_mod
from codeatlas.ai.budget import Fitted, Prompt, context_budget, estimate_tokens
from codeatlas.ai.context import BuiltContext
from codeatlas.ai.errors import (
    AiError,
    ContextTooLargeError,
    ProviderAuthError,
    ProviderBillingError,
    ProviderModelError,
    ProviderPermissionError,
    ProviderRequestError,
    RateLimitedError,
    UpstreamError,
    provider_error,
)
from codeatlas.ai.prompts import Excerpt
from codeatlas.ai.providers.base import Message, Usage, inline_refs
from codeatlas.ai.providers.gemini import GeminiProvider
from codeatlas.ai.providers.groq import GroqProvider
from codeatlas.ai.providers.mock import MockProvider
from codeatlas.ai.schemas import AnswerOut, GradeOut, InterpretationOut, QuizOut
from codeatlas.config import AppConfig
from codeatlas.server.app import create_app
from codeatlas.server.security import SESSION_COOKIE
from codeatlas.store import app_store, migrator

GROQ_413 = (
    "Request too large for model `openai/gpt-oss-120b` in organization `org_x` service tier "
    "`on_demand` on tokens per minute (TPM): Limit 8000, Requested 13011, please reduce your "
    "message size and try again."
)
QUESTION = "How does `apply_discount` compute the price?"


@pytest.fixture(scope="module")
def env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, FastAPI, str]]:
    base = tmp_path_factory.mktemp("providers")
    root = copy_fixture("pyshop", base / "src")
    app = create_app(AppConfig(home=base / "home"), session_token=TEST_TOKEN)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        client.cookies.set(SESSION_COOKIE, TEST_TOKEN)
        resp = client.post("/api/repos", json={"path": str(root)})
        assert resp.status_code == 202, resp.text
        assert app.state.services.jobs.join(timeout=120)
        yield client, app, resp.json()["repo"]["id"]


@pytest.fixture
def ready(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> Iterator[tuple[TestClient, str, MockProvider]]:
    client, _, repo = env
    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": "mock"})
    yield client, repo, mock_provider
    client.post(f"/api/repos/{repo}/consent", json={"granted": False})
    client.put("/api/settings", json={"ai": {"context_token_budgets": {"mock": 0}}})


def ask(client: TestClient, repo: str, question: str = QUESTION, **kw: Any) -> list[dict[str, Any]]:
    resp = client.post(f"/api/repos/{repo}/ask", json={"question": question, **kw})
    assert resp.status_code == 200, resp.text
    return [
        json.loads(line.removeprefix("data: "))
        for line in resp.text.splitlines()
        if line.startswith("data: ")
    ]


# -- B4: budgets ---------------------------------------------------------------------------------
def test_budget_is_looked_up_per_model_then_provider_then_general() -> None:
    config = AppConfig(home=Path("/nonexistent"))
    settings = app_store.default_settings(config)
    ai = settings["ai"]
    assert context_budget(settings) == ai["context_token_budget"]  # no provider selected
    ai["provider"] = "gemini"
    assert context_budget(settings) == ai["context_token_budget"]
    ai["provider"] = "groq"
    assert context_budget(settings) == 5000  # below Groq's 8,000 tokens per minute
    ai["context_token_budgets"]["groq/openai/gpt-oss-120b"] = 3000
    assert context_budget(settings) == 3000
    ai["models"]["groq"]["answer"] = "openai/gpt-oss-20b"
    assert context_budget(settings) == 5000
    ai["context_token_budgets"]["groq"] = 0  # "no limit of its own"
    assert context_budget(settings) == ai["context_token_budget"]


def fitted(budget: int, sizes: Sequence[int], *, schema_in_prompt: bool = False) -> Fitted:
    excerpts = [
        Excerpt(
            id=f"C{i}",
            path=f"f{i}.py",
            start_line=1,
            end_line=2,
            symbol=None,
            commit=None,
            text="x" * n,
        )
        for i, n in enumerate(sizes, 1)
    ]
    ctx = BuiltContext(excerpts=excerpts)

    def build(chosen: Sequence[Excerpt]) -> list[Message]:
        return [Message("user", "".join(e.text for e in chosen))]

    return Fitted(
        Prompt(ctx, build),
        budget,
        "groq",
        AnswerOut.model_json_schema(),
        schema_in_prompt=schema_in_prompt,
    )


def test_least_relevant_excerpts_are_dropped_until_the_request_fits() -> None:
    assert fitted(1000, [1000, 1000, 1000]).sent == 3
    assert fitted(600, [1000, 1000, 1000]).sent == 2
    schema_cost = estimate_tokens(json.dumps(inline_refs(AnswerOut.model_json_schema())))
    # A schema stated in the prompt counts too.
    assert fitted(600 + schema_cost, [1000] * 3, schema_in_prompt=True).sent == 2
    with pytest.raises(ContextTooLargeError, match=r"needs about 251 tokens.*limit.*100"):
        fitted(100, [1000, 10])


def test_shrinking_uses_the_limit_the_provider_reported() -> None:
    f = fitted(4000, [1000] * 12)
    assert f.sent == 12
    exc = ContextTooLargeError("too large", limit=2000, requested=4000)
    f.shrink(exc)
    assert f.sent == 5  # 3001 estimated * 2000/4000 * 0.85 = 1275 tokens
    f.shrink(exc)
    assert f.sent < 5
    with pytest.raises(ContextTooLargeError):  # gives up after MAX_SHRINKS
        f.shrink(exc)
    # A target no request can reach still gets one attempt with the best excerpt alone.
    g = fitted(4000, [1000] * 3)
    g.shrink(ContextTooLargeError("too large", limit=1, requested=4000))
    assert (g.sent, len(g.messages[0].content)) == (1, 1000)


def test_ask_trims_context_to_the_provider_budget(
    ready: tuple[TestClient, str, MockProvider],
) -> None:
    client, repo, mock = ready
    full = ask(client, repo, use_cache=False)[0]["items"]
    resp = client.put("/api/settings", json={"ai": {"context_token_budgets": {"mock": 1600}}})
    assert resp.json()["ai"]["context_token_budgets"]["mock"] == 1600
    assert resp.json()["ai"]["context_token_budgets"]["groq"] == 5000  # merged, not replaced
    context, *_, final = ask(client, repo, use_cache=False)
    assert 0 < len(context["items"]) < len(full)
    sent = mock.payloads[-1]
    assert sum(estimate_tokens(m.content) for m in sent.messages) <= 1600
    # What the user sees as context is exactly what was sent.
    for item in context["items"]:
        assert f'id="{item["citation"]["id"]}"' in sent.text()
    assert f'id="C{len(context["items"]) + 1}"' not in sent.text()
    assert final["type"] == "final"


def test_a_question_that_can_never_fit_is_a_clear_413(
    ready: tuple[TestClient, str, MockProvider],
) -> None:
    client, repo, mock = ready
    client.put("/api/settings", json={"ai": {"context_token_budgets": {"mock": 1000}}})
    resp = client.post(f"/api/repos/{repo}/ask", json={"question": "why? " * 780})
    assert resp.status_code == 413
    assert resp.json()["type"].endswith("/ai-request-too-large")
    assert "limit for the selected Mock model is 1000" in resp.json()["detail"]
    assert mock.payloads == []


def too_large() -> AiError:
    return provider_error("groq", 413, GROQ_413)


def test_ask_retries_with_fewer_excerpts_after_a_413(
    ready: tuple[TestClient, str, MockProvider],
) -> None:
    client, repo, mock = ready
    mock.script(too_large())
    evs = ask(client, repo, QUESTION + " (413)")
    contexts = [e for e in evs if e["type"] == "context"]
    assert len(contexts) == 2
    assert len(contexts[1]["items"]) < len(contexts[0]["items"])
    assert evs[-1]["type"] == "final"
    cited = {c["id"] for c in evs[-1]["answer"]["citations"]}
    assert cited <= {i["citation"]["id"] for i in contexts[1]["items"]}
    # A cached answer lists the reduced context too, not everything that was retrieved.
    again = ask(client, repo, QUESTION + " (413)")
    assert again[-1]["answer"]["cached"] is True
    assert again[0]["items"] == contexts[1]["items"]


def test_ask_reports_a_413_that_shrinking_cannot_fix(
    ready: tuple[TestClient, str, MockProvider],
) -> None:
    client, repo, mock = ready
    mock.script(too_large(), too_large(), too_large())
    last = ask(client, repo, use_cache=False)[-1]
    assert last["type"] == "error"
    problem = last["problem"]
    assert problem["status"] == 413
    assert problem["type"].endswith("/ai-request-too-large")
    assert "even with fewer code excerpts" in problem["detail"]
    assert (problem["provider"], problem["provider_status"]) == ("groq", 413)
    assert "Limit 8000, Requested 13011" in problem["provider_message"]


def test_explain_also_shrinks_after_a_413(ready: tuple[TestClient, str, MockProvider]) -> None:
    client, repo, mock = ready
    mock.script(too_large())
    page = client.get(f"/api/repos/{repo}/symbols", params={"q": "create_order"}).json()
    symbol = next(s["id"] for s in page["items"] if s["name"] == "create_order")
    body = {"symbol_id": symbol, "use_cache": False}
    result = client.post(f"/api/repos/{repo}/explain", json=body).json()
    assert len(mock.payloads) == 2
    assert len(mock.payloads[1].text()) < len(mock.payloads[0].text())
    assert result["ai_status"] == "ready"


# -- B5: the schema Gemini refused ---------------------------------------------------------------
def _check_required(schema: Any, where: str = "$") -> None:
    if isinstance(schema, dict):
        props = schema.get("properties")
        if isinstance(props, dict):
            missing = set(schema.get("required", [])) - set(props)
            assert not missing, f"{where} requires undeclared properties {missing}"
        for key, value in schema.items():
            _check_required(value, f"{where}.{key}")
    elif isinstance(schema, list):
        for i, value in enumerate(schema):
            _check_required(value, f"{where}[{i}]")


@pytest.mark.parametrize("model", [AnswerOut, InterpretationOut, QuizOut, GradeOut])
def test_sent_schemas_declare_every_required_property(model: Any) -> None:
    """A field called ``title`` was removed as if it were the schema keyword, but stayed in
    ``required``: Gemini answered 400 INVALID_ARGUMENT to every such request."""
    sent = inline_refs(model.model_json_schema())
    _check_required(sent)
    assert "$ref" not in json.dumps(sent)


def test_a_field_named_title_survives_while_schema_titles_are_dropped() -> None:
    sent = inline_refs(InterpretationOut.model_json_schema())
    assert "title" not in sent
    assert '"title": {"' in json.dumps(sent)


# -- B6: provider errors -------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("status", "message", "expected", "says"),
    [
        (400, "Invalid value at 'x'", ProviderRequestError, "rejected the request (400)"),
        (400, "API key not valid. Please pass a valid API key.", ProviderAuthError, "API key"),
        (400, "Please reduce the length of the messages", ContextTooLargeError, "too large"),
        (401, "Invalid API Key", ProviderAuthError, "rejected the API key (401)"),
        (402, "Payment required", ProviderBillingError, "free-tier"),
        (429, "Your prepayment credits are depleted.", ProviderBillingError, "billing credits"),
        (403, "Permission denied", ProviderPermissionError, "denied access (403)"),
        (404, "no such model", ProviderModelError, "model is unavailable (404)"),
        (413, GROQ_413, ContextTooLargeError, "too large"),
        (429, "Rate limit reached", RateLimitedError, "rate limiting requests (429)"),
        (503, "overloaded", UpstreamError, "temporarily unavailable (503)"),
    ],
)
def test_each_provider_status_has_its_own_actionable_message(
    status: int, message: str, expected: type[AiError], says: str
) -> None:
    exc = provider_error("groq", status, message)
    assert type(exc) is expected
    assert says in str(exc)
    assert message[:40] in str(exc)  # the provider's own words are shown
    assert exc.problem_members() == {
        "provider": "groq",
        "provider_status": status,
        "provider_message": exc.provider_message,
    }


def test_413_limits_are_read_from_the_message() -> None:
    exc = provider_error("groq", 413, GROQ_413)
    assert isinstance(exc, ContextTooLargeError)
    assert (exc.limit, exc.requested) == (8000, 13011)


def test_provider_messages_never_show_the_key_or_run_long() -> None:
    key = "plain-looking-key-value"
    exc = provider_error("gemini", 400, f"bad key {key}\n\nline two " + "y " * 400, key=key)
    assert key not in str(exc)
    assert "[REDACTED]" in str(exc)
    assert "\n" not in str(exc)
    assert len(exc.provider_message or "") <= 300


def groq_failing(exc: BaseException) -> GroqProvider:
    def create(**_: Any) -> Any:
        raise exc

    completions = SimpleNamespace(create=create)
    return GroqProvider("k", client=SimpleNamespace(chat=SimpleNamespace(completions=completions)))


def groq_error(status: int, body: dict[str, Any]) -> Any:
    import httpx
    import openai

    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, request=request, json={"error": body})
    return openai.APIStatusError(f"Error code: {status}", response=response, body=body)


def test_adapters_pass_the_providers_own_message_on() -> None:
    from google.genai import errors

    messages = [Message("user", "u")]
    with pytest.raises(ContextTooLargeError) as large:
        groq_failing(groq_error(413, {"message": GROQ_413})).generate(
            messages, model="m", json_schema=None, timeout=5
        )
    assert large.value.limit == 8000

    body = {"error": {"code": 400, "message": "schema requires 'title'", "status": "INVALID"}}

    def refuse(**_: Any) -> Any:
        raise errors.APIError(400, body)

    sdk = SimpleNamespace(models=SimpleNamespace(generate_content=refuse))
    with pytest.raises(ProviderRequestError, match="schema requires 'title'"):
        GeminiProvider("k", client=sdk).generate(messages, model="m", json_schema=None, timeout=5)


def test_groq_json_validation_failure_is_handed_to_the_repair_step() -> None:
    exc = groq_error(
        400,
        {
            "message": "Failed to generate JSON.",
            "code": "json_validate_failed",
            "failed_generation": '{"answer_markdown": oops',
        },
    )
    provider = groq_failing(exc)
    schema = AnswerOut.model_json_schema()
    args: dict[str, Any] = {"model": "m", "json_schema": schema, "timeout": 5}
    assert provider.generate([Message("user", "u")], **args).text == '{"answer_markdown": oops'
    streamed = list(provider.stream([Message("user", "u")], usage=Usage(), **args))
    assert streamed == ['{"answer_markdown": oops']


def test_rejected_requests_are_not_retried_and_reach_the_user(
    ready: tuple[TestClient, str, MockProvider], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, repo, mock = ready
    slept: list[float] = []
    monkeypatch.setattr(client_mod, "sleep", slept.append)
    mock.script(provider_error("gemini", 402, "No credits"))
    problem = ask(client, repo, use_cache=False)[-1]["problem"]
    assert slept == []
    assert len(mock.payloads) == 1
    assert problem["type"].endswith("/ai-billing-required")
    assert "free-tier project" in problem["detail"]
    assert problem["provider_status"] == 402


# -- B7: model choices ---------------------------------------------------------------------------
class FakeLister:
    def __init__(self, ids: list[str] | AiError) -> None:
        self.ids = ids
        self.calls = 0

    def list_models(self, timeout: float) -> list[str]:
        self.calls += 1
        if isinstance(self.ids, AiError):
            raise self.ids
        return self.ids


def provider_infos(client: TestClient) -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in client.get("/api/providers").json()["providers"]}


def test_models_are_the_free_tier_list_checked_against_the_provider(
    env: tuple[TestClient, FastAPI, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, app, _ = env
    models_mod.MODELS.clear()
    now = [0.0]
    monkeypatch.setattr(models_mod, "clock", lambda: now[0])
    lister = FakeLister(["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "whisper-large-v3"])
    monkeypatch.setattr(models_mod, "provider_instance", lambda name: lister)

    # Without a key nothing is asked and the built-in list is offered.
    groq = provider_infos(client)["groq"]
    assert lister.calls == 0
    assert groq["models_source"] == "static"
    free = list(app.state.services.config.ai_free_tier_models["groq"])
    assert [m["id"] for m in groq["available_models"]] == free
    assert {m["available"] for m in groq["available_models"]} == {None}

    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-value-000")
    groq = provider_infos(client)["groq"]
    assert (groq["models_source"], groq["models_error"]) == ("live", None)
    options = {m["id"]: m for m in groq["available_models"]}
    assert "whisper-large-v3" not in options  # listed by Groq, but not curated
    assert options["openai/gpt-oss-120b"] == {
        "id": "openai/gpt-oss-120b",
        "free_tier": True,
        "available": True,
        "context_token_budget": 5000,
    }
    # gpt-oss-20b is the configured fast model: it stays listed, marked as unavailable.
    assert options["openai/gpt-oss-20b"]["available"] is False
    provider_infos(client)
    assert lister.calls == 1  # cached
    now[0] += models_mod.TTL_S + 1
    provider_infos(client)
    assert lister.calls == 2


def test_model_list_falls_back_when_the_provider_does_not_answer(
    env: tuple[TestClient, FastAPI, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, app, _ = env
    models_mod.MODELS.clear()
    lister = FakeLister(provider_error("groq", 401, "Invalid API Key"))
    monkeypatch.setattr(models_mod, "provider_instance", lambda name: lister)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-value-000")
    groq = provider_infos(client)["groq"]
    assert groq["models_source"] == "static"
    assert "rejected the API key" in groq["models_error"]
    free = list(app.state.services.config.ai_free_tier_models["groq"])
    assert [m["id"] for m in groq["available_models"]] == free
    models_mod.MODELS.clear()


# -- B8 / B11: consent ---------------------------------------------------------------------------
def test_consent_is_kept_per_provider_across_a_switch(
    env: tuple[TestClient, FastAPI, str], mock_provider: MockProvider
) -> None:
    client, _, repo = env

    def consent(**body: Any) -> dict[str, Any]:
        resp = client.post(f"/api/repos/{repo}/consent", json=body)
        assert resp.status_code == 200, resp.text
        result: dict[str, Any] = resp.json()
        return result

    def status() -> dict[str, Any]:
        detail = client.get(f"/api/repos/{repo}").json()
        assert detail["ai_consent"] is detail["ai_consent_status"]["granted"]
        result: dict[str, Any] = detail["ai_consent_status"]
        return result

    consent(granted=False)
    client.put("/api/settings", json={"ai": {"provider": "gemini"}})
    assert status()["needs_reconsent"] is False
    assert "may be used by Google to improve its products" in status()["detail"]
    consent(granted=True, provider="gemini")
    assert status() | {"grants": None} == {
        "active_provider": "gemini",
        "granted": True,
        "needs_reconsent": False,
        "detail": None,
        "grants": None,
    }

    client.put("/api/settings", json={"ai": {"provider": "mock"}})
    switched = status()
    assert (switched["granted"], switched["needs_reconsent"]) == (False, True)
    assert switched["detail"].startswith("Consent was given for Gemini, but the active provider")
    assert client.post(f"/api/repos/{repo}/ask", json={"question": "x?"}).status_code == 403
    assert mock_provider.payloads == []

    granted = consent(granted=True, provider="mock")
    assert {g["provider"] for g in granted["ai_consent_status"]["grants"]} == {"gemini", "mock"}
    client.put("/api/settings", json={"ai": {"provider": "gemini"}})
    assert status()["granted"] is True  # switching back does not ask again

    revoked = consent(granted=False, provider="gemini")
    assert revoked["ai_consent"] is False
    assert [g["provider"] for g in revoked["ai_consent_status"]["grants"]] == ["mock"]
    consent(granted=False)
    assert status()["grants"] == []


def test_data_notices_are_exposed_for_the_consent_dialog(
    env: tuple[TestClient, FastAPI, str],
) -> None:
    infos = provider_infos(env[0])
    gemini = infos["gemini"]["data_notice"]
    assert "free-tier" in gemini
    assert "may be used by Google to improve its products" in gemini
    assert "Google" not in infos["groq"]["data_notice"]
    assert all(i["data_notice"] for i in infos.values())


def test_existing_consent_is_migrated_to_its_provider(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    conn = sqlite3.connect(path)
    for m in migrator.load_migrations("app"):
        if m.version <= 2:
            conn.executescript(m.sql)
    conn.execute("PRAGMA user_version = 2")
    for repo, granted, provider in (("a", 1, "groq"), ("b", 0, None)):
        conn.execute(
            "INSERT INTO repos (id, name, source_kind, source, local_path, status, ai_consent, "
            "ai_consent_provider, ai_consent_at, created_at, updated_at) VALUES "
            "(?, ?, 'local', ?, '/x', 'ready', ?, ?, '2026-12-01T00:00:00Z', "
            "'2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')",
            (repo, repo, f"/{repo}", granted, provider),
        )
    conn.commit()
    conn.close()
    app = app_store.open_app(path)
    try:
        found = {r.id: r for r in app_store.list_repos(app)}
        assert list(found["a"].consents) == ["groq"]
        assert found["a"].consents["groq"].granted_at == "2026-12-01T00:00:00Z"
        assert found["b"].consents == {}
    finally:
        app.close()
