"""SPEC §11.1-§11.2 with the Mock provider and fake SDK clients (no network): retries on
429/5xx with Retry-After, quota exhaustion, timeouts, invalid JSON with one repair retry,
caching, usage tracking, consent and key handling."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from codeatlas.ai import client as client_mod
from codeatlas.ai import keys
from codeatlas.ai.client import AiClient, resolve_provider
from codeatlas.ai.errors import (
    InvalidOutputError,
    NoConsentError,
    NoProviderError,
    ProviderAuthError,
    ProviderModelError,
    ProviderTimeoutError,
    RateLimitedError,
    UpstreamError,
)
from codeatlas.ai.providers.base import Message, Usage
from codeatlas.ai.providers.mock import MockProvider, MockStep
from codeatlas.ai.schemas import AnswerOut
from codeatlas.config import AppConfig
from codeatlas.store import app_store
from codeatlas.store.index_store import open_index

GOOD = json.dumps({"answer_markdown": "Fine.", "claims": [], "insufficient_evidence": True})
MESSAGES = [Message("system", "s"), Message("user", "u")]


@pytest.fixture
def setup(
    tmp_path: Path, mock_provider: MockProvider, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[AiClient, list[float], AppConfig]]:
    config = AppConfig(home=tmp_path)
    app = app_store.open_app(config.app_db)
    app_store.create_repo(
        app,
        repo_id="demo-00000000",
        name="demo",
        source_kind="local",
        source=str(tmp_path),
        local_path=str(tmp_path),
        branch=None,
    )
    repo = app_store.set_consent(app, "demo-00000000", granted=True, provider="mock", model=None)
    settings = app_store.put_settings(app, config, {"ai": {"provider": "mock", "max_retries": 3}})
    app.close()
    sleeps: list[float] = []
    monkeypatch.setattr(client_mod, "sleep", sleeps.append)
    conn = open_index(tmp_path / "index.db")
    yield AiClient.for_repo(config, settings, repo, conn, "ask"), sleeps, config
    conn.close()


def usage_rows(config: AppConfig) -> list[sqlite3.Row]:
    conn = app_store.open_app(config.app_db)
    try:
        return app_store.ai_usage_rows(conn, repo_id=None, since=None)
    finally:
        conn.close()


def test_429_retries_honour_retry_after(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, sleeps, config = setup
    mock_provider.script(
        RateLimitedError("slow down", retry_after=7.0),
        RateLimitedError("slow down"),
        GOOD,
    )
    out = client.generate_json(MESSAGES, AnswerOut)
    client.record_success(out)
    assert out.value.answer_markdown == "Fine."
    assert sleeps[0] == 7.0  # Retry-After honoured exactly
    assert 2.0 <= sleeps[1] <= 3.0  # exponential backoff (2s) plus up to 50% jitter
    assert len(mock_provider.payloads) == 3
    assert [r["status"] for r in usage_rows(config)] == ["ok"]


def test_429_gives_up_after_max_retries(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, sleeps, config = setup
    mock_provider.script(*[RateLimitedError("busy") for _ in range(4)])
    with pytest.raises(RateLimitedError):
        client.generate_json(MESSAGES, AnswerOut)
    assert len(sleeps) == 3
    assert [r["status"] for r in usage_rows(config)] == ["rate_limited"]


def test_quota_exhausted_is_not_retried(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, sleeps, _ = setup
    mock_provider.script(RateLimitedError("quota", quota_exhausted=True))
    with pytest.raises(RateLimitedError) as info:
        client.generate_json(MESSAGES, AnswerOut)
    assert info.value.status_for_ui == "quota_exhausted"
    assert sleeps == []
    assert len(mock_provider.payloads) == 1


def test_long_retry_after_is_reported_not_slept(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, sleeps, _ = setup
    mock_provider.script(RateLimitedError("wait", retry_after=3600.0))
    with pytest.raises(RateLimitedError):
        client.generate_json(MESSAGES, AnswerOut)
    assert sleeps == []


def test_5xx_is_retried_and_timeout_is_not(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, sleeps, config = setup
    mock_provider.script(UpstreamError("502"), GOOD)
    assert client.generate_json(MESSAGES, AnswerOut).value.answer_markdown == "Fine."
    assert len(sleeps) == 1
    mock_provider.script(ProviderTimeoutError("Mock did not answer in time."))
    with pytest.raises(ProviderTimeoutError) as info:
        client.generate_json(MESSAGES, AnswerOut)
    assert info.value.http_status == 504
    assert len(sleeps) == 1
    assert "timeout" in [r["status"] for r in usage_rows(config)]


def test_invalid_json_gets_one_repair_retry(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, _, config = setup
    mock_provider.script("not json {", GOOD)
    out = client.generate_json(MESSAGES, AnswerOut)
    client.record_success(out)
    assert out.value.answer_markdown == "Fine."
    repair = mock_provider.payloads[1].messages
    assert repair[-2].role == "assistant"
    assert repair[-2].content == "not json {"
    assert "not valid JSON" in repair[-1].content
    assert [r["status"] for r in usage_rows(config)] == ["invalid_output", "ok"]


def test_invalid_twice_is_a_structured_error(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, _, config = setup
    mock_provider.script('{"claims": "wrong"}', "still not json")
    with pytest.raises(InvalidOutputError) as info:
        client.generate_json(MESSAGES, AnswerOut)
    assert info.value.http_status == 502
    assert info.value.slug == "ai-invalid-output"
    assert [r["status"] for r in usage_rows(config)] == ["invalid_output", "invalid_output"]


def test_fenced_json_is_accepted(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, _, _ = setup
    mock_provider.script(f"```json\n{GOOD}\n```")
    assert client.generate_json(MESSAGES, AnswerOut).value.insufficient_evidence is True


def test_cache_hit_is_instant_and_recorded_as_cached(
    setup: tuple[AiClient, list[float], AppConfig], mock_provider: MockProvider
) -> None:
    client, _, config = setup
    key = client.cache_key("ask-v1", "question", ["h1", "h2"])
    assert key != client.cache_key("ask-v1", "question", ["h2", "h1"])  # order matters
    assert key != client.cache_key("ask-v2", "question", ["h1", "h2"])
    mock_provider.script(GOOD)
    first = client.generate_json(MESSAGES, AnswerOut, cache_key=key)
    client.record_success(first)
    second = client.generate_json(MESSAGES, AnswerOut, cache_key=key)
    client.record_success(second)
    assert not first.cached
    assert second.cached
    assert len(mock_provider.payloads) == 1
    rows = usage_rows(config)
    assert [bool(r["cached"]) for r in rows] == [False, True]
    bypass = client.generate_json(MESSAGES, AnswerOut, cache_key=key, use_cache=False)
    assert not bypass.cached
    assert len(mock_provider.payloads) == 2


def test_streaming_retries_only_before_first_chunk(
    setup: tuple[AiClient, list[float], AppConfig],
    mock_provider: MockProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="codeatlas.ai")
    client, sleeps, _ = setup
    mock_provider.script(RateLimitedError("busy", retry_after=1.0), GOOD)
    usage = Usage()
    assert "".join(client.stream_text(MESSAGES, AnswerOut, usage)) == GOOD
    assert sleeps == [1.0]
    assert "AI request retry 1 after 1.0s" in caplog.text
    assert usage.input_tokens == 100


def test_consent_and_provider_gates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = AppConfig(home=tmp_path)
    app = app_store.open_app(config.app_db)
    repo = app_store.create_repo(
        app,
        repo_id="demo-00000000",
        name="demo",
        source_kind="local",
        source=str(tmp_path),
        local_path=str(tmp_path),
        branch=None,
    )
    base = app_store.get_settings(app, config)
    conn = open_index(tmp_path / "index.db")
    with pytest.raises(NoProviderError, match="No AI provider is selected"):
        AiClient.for_repo(config, base, repo, conn, "ask")
    groq = app_store.merge_settings(base, {"ai": {"provider": "groq"}})
    with pytest.raises(NoProviderError, match="GROQ_API_KEY"):
        AiClient.for_repo(config, groq, repo, conn, "ask")
    mock = app_store.merge_settings(base, {"ai": {"provider": "mock"}})
    with pytest.raises(NoConsentError):
        AiClient.for_repo(config, mock, repo, conn, "ask")
    other = app_store.set_consent(app, repo.id, granted=True, provider="gemini", model="g")
    with pytest.raises(NoConsentError, match="Consent was given for Gemini"):
        AiClient.for_repo(config, mock, other, conn, "ask")
    monkeypatch.setenv(keys.MOCK_ENV, "0")
    with pytest.raises(NoProviderError, match="only available in tests"):
        resolve_provider(mock)
    conn.close()
    app.close()


def test_keys_from_env_and_keyring_are_never_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert keys.find_key("gemini") == (None, None)
    monkeypatch.setenv("GEMINI_API_KEY", "env-secret-123")
    assert keys.find_key("gemini") == ("env-secret-123", "env")
    assert keys.key_status("gemini") == (True, "env")
    monkeypatch.delenv("GEMINI_API_KEY")
    stored = {("codeatlas", "groq"): "ring-secret-456"}
    import keyring

    monkeypatch.setattr(keyring, "get_password", lambda s, u: stored.get((s, u)))
    assert keys.find_key("groq") == ("ring-secret-456", "keyring")

    def broken(service: str, user: str) -> str:
        raise RuntimeError("no backend")

    monkeypatch.setattr(keyring, "get_password", broken)
    assert keys.find_key("groq") == (None, None)
    assert "env-secret-123" not in caplog.text
    assert "ring-secret-456" not in caplog.text


# -- provider adapters against fake SDK clients --------------------------------------------------
class FakeGenaiModels:
    def __init__(self, behaviour: Any) -> None:
        self.behaviour = behaviour
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.behaviour, BaseException):
            raise self.behaviour
        return SimpleNamespace(
            text=self.behaviour,
            usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=5),
        )

    def generate_content_stream(self, **kwargs: Any) -> Iterator[Any]:
        self.calls.append(kwargs)
        for part in ('{"answer_', 'markdown": "hi"}'):
            yield SimpleNamespace(text=part, usage_metadata=None)
        yield SimpleNamespace(
            text=None,
            usage_metadata=SimpleNamespace(prompt_token_count=3, candidates_token_count=2),
        )


def test_gemini_adapter_structured_output_and_errors() -> None:
    from google.genai import errors

    from codeatlas.ai.providers.gemini import GeminiProvider

    models = FakeGenaiModels(GOOD)
    provider = GeminiProvider("k", client=SimpleNamespace(models=models))
    schema = AnswerOut.model_json_schema()
    result = provider.generate(MESSAGES, model="gemini-x", json_schema=schema, timeout=5)
    assert result.text == GOOD
    assert (result.usage.input_tokens, result.usage.output_tokens) == (11, 5)
    config = models.calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert "x-codeatlas-schema" not in json.dumps(config.response_json_schema)
    assert config.system_instruction == "s"
    usage = Usage()
    text = "".join(provider.stream(MESSAGES, model="m", json_schema=None, timeout=5, usage=usage))
    assert text == '{"answer_markdown": "hi"}'
    assert usage.output_tokens == 2

    def api_error(code: int, message: str, details: list[Any] | None = None) -> Any:
        body = {
            "error": {"code": code, "message": message, "status": "X", "details": details or []}
        }
        return errors.APIError(code, body)

    cases = [
        (
            api_error(
                429, "Resource has been exhausted (e.g. check quota).", [{"retryDelay": "17s"}]
            ),
            RateLimitedError,
        ),
        (api_error(429, "Quota exceeded for metric: requests per day"), RateLimitedError),
        (api_error(403, "API key not valid"), ProviderAuthError),
        (api_error(404, "model is not available"), ProviderModelError),
        (api_error(503, "overloaded"), UpstreamError),
        (TimeoutError("read timeout"), ProviderTimeoutError),
    ]
    for exc, expected in cases:
        failing = GeminiProvider("k", client=SimpleNamespace(models=FakeGenaiModels(exc)))
        with pytest.raises(expected) as info:
            failing.generate(MESSAGES, model="m", json_schema=None, timeout=5)
        if isinstance(info.value, RateLimitedError) and "per day" in str(exc):
            assert info.value.quota_exhausted
        elif isinstance(info.value, RateLimitedError):
            assert info.value.retry_after == 17.0
            assert not info.value.quota_exhausted


def test_gemini_keeps_its_sdk_client_open_for_the_whole_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from google import genai

    from codeatlas.ai.providers.gemini import GeminiProvider

    closed: list[bool] = []

    class FakeClient:
        def __init__(self, **_: Any) -> None:
            state = [False]
            self.state = state

            def response(**_: Any) -> Iterator[Any]:
                for text in ("first", "second"):
                    if state[0]:
                        raise RuntimeError("Cannot send a request, as the client has been closed.")
                    yield SimpleNamespace(text=text)

            self.models = SimpleNamespace(generate_content_stream=response)

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *_: Any) -> None:
            self.close()

        def __del__(self) -> None:
            self.close()

        def close(self) -> None:
            if not self.state[0]:
                self.state[0] = True
                closed.append(True)

    monkeypatch.setattr(genai, "Client", FakeClient)
    provider = GeminiProvider("key")
    stream = provider.stream(MESSAGES, model="m", json_schema=None, timeout=5, usage=Usage())
    assert next(stream) == "first"
    assert closed == []
    assert list(stream) == ["second"]
    assert closed == [True]

    stream = provider.stream(MESSAGES, model="m", json_schema=None, timeout=5, usage=Usage())
    assert next(stream) == "first"
    stream.close()
    assert closed == [True, True]


def test_groq_adapter_json_mode_and_errors() -> None:
    import httpx
    import openai

    from codeatlas.ai.providers.groq import GroqProvider

    calls: list[dict[str, Any]] = []

    def create(**kwargs: Any) -> Any:
        calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(
                [
                    SimpleNamespace(
                        usage=None,
                        choices=[SimpleNamespace(delta=SimpleNamespace(content='{"a":'))],
                    ),
                    SimpleNamespace(
                        usage=SimpleNamespace(prompt_tokens=4, completion_tokens=6),
                        choices=[SimpleNamespace(delta=SimpleNamespace(content="1}"))],
                    ),
                ]
            )
        return SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=9, completion_tokens=3),
            choices=[SimpleNamespace(message=SimpleNamespace(content=GOOD))],
        )

    fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    provider = GroqProvider("k", client=fake)
    result = provider.generate(
        MESSAGES, model="llama", json_schema=AnswerOut.model_json_schema(), timeout=5
    )
    assert result.text == GOOD
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert "answer_markdown" in calls[0]["messages"][0]["content"]  # schema stated in prompt
    usage = Usage()
    assert (
        "".join(provider.stream(MESSAGES, model="m", json_schema=None, timeout=5, usage=usage))
        == '{"a":1}'
    )
    assert usage.output_tokens == 6

    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")

    def response(code: int, headers: dict[str, str] | None = None) -> httpx.Response:
        return httpx.Response(code, request=request, headers=headers or {})

    cases = [
        (
            openai.RateLimitError(
                "Rate limit reached", response=response(429, {"retry-after": "4"}), body=None
            ),
            RateLimitedError,
        ),
        (
            openai.AuthenticationError("bad key", response=response(401), body=None),
            ProviderAuthError,
        ),
        (
            openai.NotFoundError(
                "Unavailable model", response=response(404), body={"code": "model_not_found"}
            ),
            ProviderModelError,
        ),
        (openai.InternalServerError("boom", response=response(500), body=None), UpstreamError),
        (openai.APITimeoutError(request=request), ProviderTimeoutError),
    ]
    for exc, expected in cases:

        def raising(exc: BaseException = exc, **kwargs: Any) -> Any:
            raise exc

        failing = GroqProvider(
            "k",
            client=SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=raising))
            ),
        )
        with pytest.raises(expected) as info:
            failing.generate(MESSAGES, model="m", json_schema=None, timeout=5)
        if isinstance(info.value, RateLimitedError):
            assert info.value.retry_after == 4.0


def test_mock_step_delay_and_usage(mock_provider: MockProvider) -> None:
    mock_provider.script(MockStep(text=GOOD, usage=Usage(1, 2)))
    result = mock_provider.generate(MESSAGES, model="m", json_schema=None, timeout=1)
    assert result.usage.output_tokens == 2
    assert mock_provider.payloads[0].messages == MESSAGES


def test_retry_checks_live_consent(
    setup: tuple[AiClient, list[float], AppConfig],
    mock_provider: MockProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, config = setup
    mock_provider.script(RateLimitedError("retry", retry_after=0), GOOD)

    def revoke(_: float) -> None:
        with app_store.open_app(config.app_db) as conn:
            app_store.set_consent(conn, client.repo.id, granted=False, provider="mock", model=None)

    monkeypatch.setattr(client_mod, "sleep", revoke)
    with pytest.raises(NoConsentError):
        client.generate_json(MESSAGES, AnswerOut)
    assert len(mock_provider.payloads) == 1


def test_repair_fits_the_serialized_input_budget(
    setup: tuple[AiClient, list[float], AppConfig],
    mock_provider: MockProvider,
) -> None:
    from dataclasses import replace

    from codeatlas.ai.budget import request_tokens

    client, _, _ = setup
    schema = AnswerOut.model_json_schema()
    budget = request_tokens(MESSAGES, "mock", schema) + 140
    client.resolved = replace(client.resolved, token_budget=budget)
    mock_provider.script("draft" * 800, GOOD)
    assert client.generate_json(MESSAGES, AnswerOut).value.answer_markdown == "Fine."
    assert len(mock_provider.payloads) == 2
    repair = mock_provider.payloads[-1].messages
    assert request_tokens(repair, "mock", schema) <= budget
    assert "not valid JSON" in repair[-1].content
