"""Provider limits, errors, models and consent (ISSUES B4-B8, B11), without any network."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args

import pytest
from conftest import TEST_TOKEN
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import copy_fixture
from pydantic import BaseModel, ValidationError

from codeatlas.ai import client as client_mod
from codeatlas.ai import models as models_mod
from codeatlas.ai import qa as qa_mod
from codeatlas.ai.budget import MAX_SHRINKS, Fitted, Prompt, context_budget, estimate_tokens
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
from codeatlas.ai.providers.mock import MockPayload, MockProvider
from codeatlas.ai.schemas import (
    AnswerOut,
    ClaimOut,
    GradeOut,
    InterpretationOut,
    InterviewOut,
    QuizOut,
)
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


BIG_QUESTION = "How does the discount price calculation work?"


def write_big_repo(root: Path) -> Path:
    """Sixteen functions that all match ``BIG_QUESTION``, so the code excerpts are most of the
    request and a smaller budget really has to drop some. Their paths are long, as in a Java
    source tree: each excerpt costs more in the prompt than retrieval allows for its header."""
    package = root.joinpath(*(f"discount_price_calculation_package_{c}" for c in "abcdef"))
    package.mkdir(parents=True)
    for n in range(16):
        steps = "".join(
            f"    price = price - discount * {i}  # discount price calculation step {i}\n"
            for i in range(1, 13)
        )
        (package / f"discount_{n}.py").write_text(
            f"def discount_price_calculation_{n}(price: float, discount: float) -> float:\n"
            f'    """Discount price calculation, variant {n}."""\n{steps}    return price\n'
        )
    return root


@pytest.fixture(scope="module")
def big_repo(env: tuple[TestClient, FastAPI, str], tmp_path_factory: pytest.TempPathFactory) -> str:
    client, app, _ = env
    root = write_big_repo(tmp_path_factory.mktemp("big") / "discounts")
    resp = client.post("/api/repos", json={"path": str(root)})
    assert resp.status_code == 202, resp.text
    assert app.state.services.jobs.join(timeout=120)
    repo: str = resp.json()["repo"]["id"]
    return repo


@pytest.fixture
def big(
    ready: tuple[TestClient, str, MockProvider], big_repo: str
) -> tuple[TestClient, str, MockProvider]:
    client, _, mock = ready
    client.post(f"/api/repos/{big_repo}/consent", json={"granted": True, "provider": "mock"})
    return client, big_repo, mock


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


def fitted(budget: int, sizes: Sequence[int]) -> Fitted:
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
    )


def test_least_relevant_excerpts_are_dropped_until_the_request_fits() -> None:
    both = fitted(10_000, [1000] * 2)
    assert both.sent == 2
    assert fitted(both.tokens, [1000] * 3).sent == 2
    assert both.tokens > estimate_tokens("x" * 2000)
    with pytest.raises(ContextTooLargeError, match=r"needs about .* tokens.*limit.*100"):
        fitted(100, [1000, 10])


def test_shrinking_uses_the_limit_the_provider_reported() -> None:
    f = fitted(6000, [1000] * 12)
    assert f.sent == 12
    exc = ContextTooLargeError("too large", limit=2000, requested=4000)
    f.shrink(exc)
    first = f.sent
    assert 1 < first < 12
    assert f.tokens < 3000
    f.shrink(exc)
    assert f.sent < first
    with pytest.raises(ContextTooLargeError):  # gives up after MAX_SHRINKS
        f.shrink(exc)
    # A target no request can reach still gets one attempt with the best excerpt alone.
    g = fitted(4000, [1000] * 3)
    g.shrink(ContextTooLargeError("too large", limit=1, requested=4000))
    assert (g.sent, len(g.messages[0].content)) == (1, 1000)


def excerpt_ids(payload: MockPayload) -> list[str]:
    return re.findall(r'<repository_excerpt id="(C\d+)"', payload.text())


def context_ids(event: dict[str, Any]) -> list[str]:
    return [i["citation"]["id"] for i in event["items"]]


def test_ask_trims_context_to_the_provider_budget(
    big: tuple[TestClient, str, MockProvider], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retrieval keeps to the budget with a fixed reserve for the rest of the prompt. A long
    question needs more than that reserve, so the assembled request must be trimmed too."""
    client, repo, mock = big
    retrieved: list[int] = []
    real = qa_mod.ask_context

    def ask_context(*args: Any, **kw: Any) -> BuiltContext:
        ctx = real(*args, **kw)
        retrieved.append(len(ctx.excerpts))
        return ctx

    monkeypatch.setattr(qa_mod, "ask_context", ask_context)
    budget = 4000
    resp = client.put("/api/settings", json={"ai": {"context_token_budgets": {"mock": budget}}})
    assert resp.json()["ai"]["context_token_budgets"]["mock"] == budget
    assert resp.json()["ai"]["context_token_budgets"]["groq"] == 5000  # merged, not replaced
    question = BIG_QUESTION + " Explain every step in detail." * 130  # about 1,000 tokens
    context, *_, final = ask(client, repo, question, use_cache=False)
    (sent,) = mock.payloads
    # What was sent is the most relevant part of what was retrieved, and not all of it.
    ids = excerpt_ids(sent)
    assert 1 <= len(ids) < retrieved[0]
    assert ids == [f"C{n}" for n in range(1, len(ids) + 1)]
    assert context_ids(context) == ids  # the user is shown exactly that
    cost = sum(estimate_tokens(m.content) for m in sent.messages)
    assert cost <= budget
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
    big: tuple[TestClient, str, MockProvider],
) -> None:
    client, repo, mock = big
    mock.script(too_large(), too_large(), too_large())
    *events, last = ask(client, repo, BIG_QUESTION, use_cache=False)
    assert last["type"] == "error"
    # The first attempt and both retries were made, each with fewer excerpts.
    counts = [len(excerpt_ids(p)) for p in mock.payloads]
    assert len(counts) == 1 + MAX_SHRINKS == 3
    assert counts[0] > counts[1] > counts[2] >= 1
    assert [context_ids(e) for e in events] == [excerpt_ids(p) for p in mock.payloads]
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
def _fields(model: type[BaseModel]) -> dict[str, Any]:
    """The property names a model's schema must have, nested as in the schema. Read from the
    model itself, not from any JSON schema."""

    def nested(annotation: Any) -> list[type[BaseModel]]:
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            return [annotation]
        return [m for arg in get_args(annotation) for m in nested(arg)]

    return {
        name: next((_fields(m) for m in nested(info.annotation)), None)
        for name, info in model.model_fields.items()
    }


def _properties(schema: Any) -> dict[str, Any] | None:
    """The property names a sent schema declares, nested the same way."""
    if isinstance(schema, dict):
        if "properties" in schema:
            missing = set(schema.get("required", [])) - set(schema["properties"])
            assert not missing, f"undeclared required properties {missing}"
            return {name: _properties(prop) for name, prop in schema["properties"].items()}
        schema = list(schema.values())
    if isinstance(schema, list):
        return next((found for part in schema if (found := _properties(part))), None)
    return None


class FakeModels:
    """Records the exact arguments of the two generate methods of the Gemini SDK."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(("generate", kwargs))
        return SimpleNamespace(text="{}", usage_metadata=None)

    def generate_content_stream(self, **kwargs: Any) -> Iterator[Any]:
        self.calls.append(("stream", kwargs))
        yield SimpleNamespace(text="{}", usage_metadata=None, choices=[])  # for either adapter


TURNS = [
    Message("system", "rules"),
    Message("user", "question"),
    Message("assistant", "draft"),
    Message("user", "repair it"),
]


def call_gemini(provider: GeminiProvider, method: str, model: type[BaseModel]) -> None:
    args: dict[str, Any] = {
        "model": "gemini-test",
        "json_schema": model.model_json_schema(),
        "timeout": 5,
    }
    if method == "generate":
        provider.generate(TURNS, **args)
    else:
        assert list(provider.stream(TURNS, usage=Usage(), **args)) == ["{}"]


@pytest.mark.parametrize("method", ["generate", "stream"])
@pytest.mark.parametrize("model", [AnswerOut, InterpretationOut, QuizOut, InterviewOut, GradeOut])
def test_sent_schemas_declare_every_required_property(model: type[BaseModel], method: str) -> None:
    """A field called ``title`` was removed as if it were the schema keyword, but stayed in
    ``required``: Gemini answered 400 INVALID_ARGUMENT to every such request. Checked on
    what the adapter hands to the SDK, for every schema it sends."""
    sdk = FakeModels()
    call_gemini(GeminiProvider("k", client=SimpleNamespace(models=sdk)), method, model)
    ((called, kwargs),) = sdk.calls
    assert called == method
    sent = kwargs["config"].response_json_schema
    assert _properties(sent) == _fields(model)
    text = json.dumps(sent)
    assert "$ref" not in text
    assert "x-codeatlas" not in text


STRINGS = {"type": "array", "items": {"type": "string"}}
ITEM = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "text": {"type": "string"},
        "confidence": {"type": "string", "enum": ["likely", "possible"]},
        "citations": STRINGS,
    },
    "required": ["title", "text", "confidence"],
}
INTERPRETATION_SCHEMA = {
    "type": "object",
    "properties": {
        "answer_markdown": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "kind": {"type": "string", "enum": ["repository", "general"]},
                    "citations": STRINGS,
                },
                "required": ["text", "kind"],
            },
        },
        "insufficient_evidence": {"type": "boolean", "default": False},
        "missing": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None},
        "followups": STRINGS | {"maxItems": 10},
        "purpose": {"anyOf": [ITEM, {"type": "null"}], "default": None},
        "architectural_style": {"anyOf": [ITEM, {"type": "null"}], "default": None},
        "patterns": {"type": "array", "items": ITEM, "maxItems": 10},
        "not_enough_evidence": STRINGS,
    },
    "required": ["answer_markdown"],
}


@pytest.mark.parametrize("model", [AnswerOut, InterpretationOut, QuizOut, InterviewOut, GradeOut])
def test_citation_limits_are_checked_here_and_not_sent(model: type[BaseModel]) -> None:
    """With ``maxItems`` and ``maxLength`` on the nested citation lists, Gemini answered 400
    "too many states for serving" to every overview. Found by the live test of Step 8M."""

    def citation_lists(node: Any) -> Iterator[Any]:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "citations":
                    yield value
                else:
                    yield from citation_lists(value)
        elif isinstance(node, list):
            for value in node:
                yield from citation_lists(value)

    sdk = FakeModels()
    call_gemini(GeminiProvider("k", client=SimpleNamespace(models=sdk)), "generate", model)
    sent = list(citation_lists(sdk.calls[0][1]["config"].response_json_schema))
    assert sent
    for schema in sent:
        assert {k: v for k, v in schema.items() if k != "default"} == STRINGS
    for citations in (["C1"] * 33, ["C" * 65]):
        with pytest.raises(ValidationError):
            ClaimOut(text="t", kind="repository", citations=citations)


@pytest.mark.parametrize("method", ["generate", "stream"])
def test_the_exact_gemini_request(method: str) -> None:
    """The arguments given to the SDK, and the HTTP request the real SDK makes of them."""
    sdk = FakeModels()
    call_gemini(GeminiProvider("k", client=SimpleNamespace(models=sdk)), method, InterpretationOut)
    ((_, kwargs),) = sdk.calls
    contents = [
        {"role": "user", "parts": [{"text": "question"}]},
        {"role": "model", "parts": [{"text": "draft"}]},
        {"role": "user", "parts": [{"text": "repair it"}]},
    ]
    assert set(kwargs) == {"model", "contents", "config"}
    assert (kwargs["model"], kwargs["contents"]) == ("gemini-test", contents)
    assert kwargs["config"].model_dump(exclude_none=True) == {
        "system_instruction": "rules",
        "temperature": 0.2,
        "response_mime_type": "application/json",
        "response_json_schema": INTERPRETATION_SCHEMA,
    }

    import httpx
    from google import genai
    from google.genai import types

    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        reply = json.dumps({"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
        if method == "stream":
            return httpx.Response(
                200, text=f"data: {reply}\n\n", headers={"content-type": "text/event-stream"}
            )
        return httpx.Response(200, text=reply, headers={"content-type": "application/json"})

    with httpx.Client(transport=httpx.MockTransport(answer)) as http:
        client = genai.Client(
            api_key="k", vertexai=False, http_options=types.HttpOptions(httpx_client=http)
        )
        call_gemini(GeminiProvider("k", client=client), method, InterpretationOut)
    (request,) = requests
    verb = "generateContent" if method == "generate" else "streamGenerateContent"
    assert request.url.path.endswith(f"/models/gemini-test:{verb}")
    assert json.loads(request.content) == {
        "systemInstruction": {"parts": [{"text": "rules"}], "role": "user"},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseJsonSchema": INTERPRETATION_SCHEMA,
        },
    }


def test_fields_named_like_schema_keywords_survive() -> None:
    names = ("title", "description", "default", "type", "required", "properties", "$defs", "x-tag")
    schema = {
        "title": "Tricky",
        "x-tag": "metadata",
        "type": "object",
        "properties": {n: {"title": n.title(), "type": "string"} for n in names},
        "required": list(names),
    }
    assert inline_refs(schema) == {
        "type": "object",
        "properties": {n: {"type": "string"} for n in names},
        "required": list(names),
    }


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
    key = "plain-looking-key-value"
    mock.script(provider_error("gemini", 402, f"No credits\nfor project {key}", key=key))
    problem = ask(client, repo, use_cache=False)[-1]["problem"]
    assert slept == []
    assert len(mock.payloads) == 1
    assert problem["type"].endswith("/ai-billing-required")
    assert "free-tier project" in problem["detail"]
    # The provider's own words: exactly, in their own member, and quoted in the detail.
    assert (problem["provider"], problem["provider_status"]) == ("gemini", 402)
    assert problem["provider_message"] == "No credits for project [REDACTED]"
    assert problem["detail"].endswith('Gemini said: "No credits for project [REDACTED]"')


RAW_FAILURES = [
    ("gemini", 400, "Invalid value at 'x'", "ai-request-rejected", "rejected the request (400)"),
    ("gemini", 401, "Invalid credentials", "ai-auth-failed", "Check GEMINI_API_KEY"),
    ("gemini", 402, "Payment required", "ai-billing-required", "Use a key from a free-tier"),
    ("gemini", 403, "Permission denied", "ai-permission-denied", "denied access (403)"),
    ("gemini", 404, "no such model", "ai-model-unavailable", "Choose a supported model"),
    ("gemini", 429, "Rate limit reached", "ai-rate-limited", "try again"),
    ("gemini", 503, "overloaded", "ai-upstream-error", "Try again in a moment"),
    ("groq", 400, "Invalid value", "ai-request-rejected", "rejected the request (400)"),
    ("groq", 401, "Invalid API Key", "ai-auth-failed", "Check GROQ_API_KEY"),
    ("groq", 402, "Payment required", "ai-billing-required", "Use a key from a free-tier"),
    ("groq", 403, "Permission denied", "ai-permission-denied", "denied access (403)"),
    ("groq", 413, GROQ_413, "ai-request-too-large", "Ask a narrower question"),
    ("groq", 429, "Rate limit reached", "ai-rate-limited", "try again"),
    ("groq", 503, "overloaded", "ai-upstream-error", "Try again in a moment"),
]


@pytest.mark.parametrize(("provider", "status", "message", "slug", "says"), RAW_FAILURES)
def test_raw_sdk_failures_reach_the_user_through_the_adapter(
    ready: tuple[TestClient, str, MockProvider],
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    status: int,
    message: str,
    slug: str,
    says: str,
) -> None:
    """From the exception the SDK raises to the problem the page shows, nothing pretranslated."""
    client, repo, _ = ready
    key = "plain-looking-key-value"
    calls: list[str] = []
    raw = f"{message}\nkey {key}"

    def refuse(**_: Any) -> Any:
        calls.append(provider)
        if provider == "groq":
            raise groq_error(status, {"message": raw})
        from google.genai import errors

        raise errors.APIError(status, {"error": {"code": status, "message": raw, "status": "X"}})

    adapter = (
        GroqProvider(
            key,
            client=SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=refuse))
            ),
        )
        if provider == "groq"
        else GeminiProvider(
            key, client=SimpleNamespace(models=SimpleNamespace(generate_content_stream=refuse))
        )
    )
    monkeypatch.setattr(client_mod, "provider_instance", lambda name: adapter)
    monkeypatch.setattr(client_mod, "sleep", lambda _: None)
    client.put("/api/settings", json={"ai": {"provider": provider}})
    client.post(f"/api/repos/{repo}/consent", json={"granted": True, "provider": provider})
    context, *_, last = ask(client, repo, use_cache=False)
    problem = last["problem"]
    assert problem["type"].endswith(f"/{slug}")
    assert says in problem["detail"]
    assert (problem["provider"], problem["provider_status"]) == (provider, status)
    assert problem["provider_message"] == f"{message} key [REDACTED]"
    assert key not in json.dumps([context, last])
    # Only failures that can pass are retried: a rate limit or an outage, or a smaller request.
    retries = client.get("/api/settings").json()["ai"]["max_retries"]
    if status in (429, 503):
        assert len(calls) == 1 + retries > 1
    elif status == 413:
        assert len(calls) > 1
    else:
        assert len(calls) == 1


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
    # Live for this key: one curated model and one that is not. Not live: qwen3.8-27b, which
    # is curated but not selected, and gpt-oss-20b, which is curated and the fast model.
    lister = FakeLister(["whisper-large-v3", "openai/gpt-oss-120b"])
    monkeypatch.setattr(models_mod, "provider_instance", lambda name: lister)

    # Without a key nothing is asked and the built-in list is offered.
    groq = provider_infos(client)["groq"]
    assert lister.calls == 0
    assert groq["models_source"] == "static"
    free = list(app.state.services.config.ai_free_tier_models["groq"])
    assert [m["id"] for m in groq["available_models"]] == free
    assert "qwen/qwen3.8-27b" in free
    assert {m["available"] for m in groq["available_models"]} == {None}

    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-value-000")
    groq = provider_infos(client)["groq"]
    assert (groq["models_source"], groq["models_error"]) == ("live", None)
    options = {m["id"]: m for m in groq["available_models"]}
    # The unselected model the key cannot use is left out; the selected one stays, marked.
    assert list(options) == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    assert options["openai/gpt-oss-120b"] == {
        "id": "openai/gpt-oss-120b",
        "free_tier": True,
        "available": True,
        "context_token_budget": 5000,
    }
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


def test_both_adapters_list_the_models_of_their_sdk() -> None:
    def gemini_model(name: str | None, *actions: str) -> Any:
        return SimpleNamespace(name=name, supported_actions=list(actions) or None)

    sdk = SimpleNamespace(
        list=lambda: iter(
            [
                gemini_model("models/gemini-a", "generateContent", "countTokens"),
                gemini_model("models/embed-b", "embedContent"),
                gemini_model("models/nothing-c"),
                gemini_model(None, "generateContent"),
            ]
        )
    )
    gemini = GeminiProvider("k", client=SimpleNamespace(models=sdk))
    assert gemini.list_models(5) == ["gemini-a"]
    page = [
        SimpleNamespace(id="on", active=True),
        SimpleNamespace(id="off", active=False),
        SimpleNamespace(id="unsaid"),
    ]
    groq = GroqProvider("k", client=SimpleNamespace(models=SimpleNamespace(list=lambda: page)))
    assert groq.list_models(5) == ["on", "unsaid"]


def test_a_failed_model_lookup_is_retried_sooner(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [0.0]
    monkeypatch.setattr(models_mod, "clock", lambda: now[0])
    lister = FakeLister(provider_error("groq", 503, "down"))
    monkeypatch.setattr(models_mod, "provider_instance", lambda name: lister)
    directory = models_mod.ModelDirectory()
    assert directory.live(["groq"])["groq"].ids is None
    now[0] = models_mod.ERROR_TTL_S - 1
    directory.live(["groq"])
    assert lister.calls == 1
    now[0] = models_mod.ERROR_TTL_S + 1
    lister.ids = ["m"]
    assert directory.live(["groq"])["groq"].ids == frozenset({"m"})
    now[0] += models_mod.TTL_S - 1  # a good list is kept for longer
    directory.live(["groq"])
    assert lister.calls == 2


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
        "embedding_model_grant": None,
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


def test_consent_covers_one_repository_and_one_provider(
    env: tuple[TestClient, FastAPI, str], big_repo: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, first = env
    sdks = {"gemini": FakeModels(), "groq": FakeModels()}

    def instance(name: str) -> Any:
        if name == "gemini":
            return GeminiProvider("k", client=SimpleNamespace(models=sdks[name]))

        def create(**kwargs: Any) -> Any:
            if kwargs.get("stream"):
                return sdks[name].generate_content_stream(**kwargs)
            sdks[name].generate_content(**kwargs)
            return SimpleNamespace(usage=None, choices=[])

        completions = SimpleNamespace(create=create)
        return GroqProvider(
            "k", client=SimpleNamespace(chat=SimpleNamespace(completions=completions))
        )

    monkeypatch.setattr(client_mod, "provider_instance", instance)

    def use(name: str) -> None:
        client.put("/api/settings", json={"ai": {"provider": name}})

    def consent(repo: str, granted: bool, provider: str | None = None) -> None:
        body = {"granted": granted} | ({"provider": provider} if provider else {})
        assert client.post(f"/api/repos/{repo}/consent", json=body).status_code == 200

    def allowed(repo: str, provider: str) -> bool:
        """Whether a question is sent; a refused one must not reach any provider."""
        use(provider)
        before = {name: len(sdk.calls) for name, sdk in sdks.items()}
        resp = client.post(f"/api/repos/{repo}/ask", json={"question": "x?", "use_cache": False})
        sent = {name for name, sdk in sdks.items() if len(sdk.calls) > before[name]}
        assert sent == ({provider} if resp.status_code == 200 else set())
        assert resp.status_code in (200, 403)
        return resp.status_code == 200

    def matrix() -> set[tuple[str, str]]:
        return {(r, p) for r in (first, big_repo) for p in sdks if allowed(r, p)}

    for repo in (first, big_repo):
        consent(repo, False)
    assert matrix() == set()
    consent(first, True, "gemini")
    assert matrix() == {(first, "gemini")}
    consent(big_repo, True, "groq")
    consent(first, True, "groq")
    assert matrix() == {(first, "gemini"), (first, "groq"), (big_repo, "groq")}
    consent(first, False, "groq")
    assert matrix() == {(first, "gemini"), (big_repo, "groq")}
    for repo in (first, big_repo):
        consent(repo, False)
    assert matrix() == set()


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


def test_gemini_embedding_request_and_usage_metadata() -> None:
    from google.genai import types

    class EmbeddingRecorder:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def embed_content(self, **kwargs: Any) -> types.EmbedContentResponse:
            self.calls.append(kwargs)
            return types.EmbedContentResponse(
                embeddings=[types.ContentEmbedding(values=[1.0])] * len(kwargs["contents"]),
                usage_metadata=types.UsageMetadata(prompt_token_count=12),
            )

    recorder = EmbeddingRecorder()
    provider = GeminiProvider("test-key", client=SimpleNamespace(models=recorder))
    for model in ("gemini-embedding-001", "gemini-embedding-2"):
        for is_query in (False, True):
            vectors, count = provider.embed_with_usage(
                ["sample"], model=model, timeout=1, query=is_query
            )
            request = recorder.calls[-1]
            assert (vectors, count) == ([[1.0]], 12)
            if model.endswith("001"):
                assert request["config"].task_type == (
                    "RETRIEVAL_QUERY" if is_query else "RETRIEVAL_DOCUMENT"
                )
            else:
                assert request["config"].task_type is None
                expected_prefix = "task: code retrieval" if is_query else "title: none"
                assert request["contents"][0].parts[0].text.startswith(expected_prefix)
