"""The one gate every AI request passes through (SPEC §11.1, §11.2).

* Provider and model come from settings (model ids are never hard-coded, D4); no provider
  or no key -> :class:`NoProviderError`.
* Consent: the repository must have consent for this provider before anything leaves the
  machine -> :class:`~codeatlas.ai.errors.NoConsentError` (``ai/consent.py``).
* Retries with exponential backoff and jitter on 429 and 5xx, honouring ``Retry-After``,
  at most ``settings.ai.max_retries``; a used-up free-tier quota is not retried.
* Every request is fitted to the active model's token budget by sending fewer excerpts; one
  the provider still finds too large is retried smaller, then reported (``ai/budget.py``).
* JSON output is validated with Pydantic; invalid output gets one repair retry, then
  :class:`InvalidOutputError`.
* Responses are cached (``ai/cache.py``) and every request, cached or not, is recorded in
  ``ai_usage``.
"""

from __future__ import annotations

import json
import logging
import random
import sqlite3
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from codeatlas.ai import cache
from codeatlas.ai.budget import Fitted, Prompt, context_budget, request_tokens
from codeatlas.ai.consent import require_consent
from codeatlas.ai.errors import (
    AiError,
    ContextTooLargeError,
    InvalidOutputError,
    NoConsentError,
    NoProviderError,
    RateLimitedError,
    UpstreamError,
)
from codeatlas.ai.keys import ENV_VARS, find_key, mock_enabled
from codeatlas.ai.prompts import repair_messages
from codeatlas.ai.providers.base import Message, Provider, Usage
from codeatlas.config import AppConfig
from codeatlas.server.models.common import ProviderName, ValidationStats
from codeatlas.store import app_store
from codeatlas.store.app_store import RepoRow

log = logging.getLogger(__name__)

BACKOFF_BASE_S = 1.0
BACKOFF_MAX_S = 30.0
#: Longest Retry-After honoured; a longer wait is reported to the user instead.
RETRY_AFTER_MAX_S = 60.0

#: Indirection so tests can observe and skip backoff sleeps.
sleep: Callable[[float], None] = time.sleep


def provider_instance(name: str) -> Provider:
    if name == "mock":
        if not mock_enabled():
            raise NoProviderError(
                "The mock provider is only available in tests (CODEATLAS_MOCK_PROVIDER=1)."
            )
        from codeatlas.ai.providers.mock import MOCK

        return MOCK
    key, _ = find_key(name)
    if key is None:
        raise NoProviderError(
            f"No API key is configured for {name}. Set {ENV_VARS.get(name, 'the key')} or store "
            f"it in the OS keyring (service 'codeatlas', user '{name}')."
        )
    if name == "gemini":
        from codeatlas.ai.providers.gemini import GeminiProvider

        return GeminiProvider(key)
    if name == "groq":
        from codeatlas.ai.providers.groq import GroqProvider

        return GroqProvider(key)
    raise NoProviderError(f"Unknown AI provider {name!r}.")


@dataclass(frozen=True, slots=True)
class ResolvedProvider:
    name: ProviderName
    model: str
    provider: Provider
    timeout_s: float
    max_retries: int
    token_budget: int


def resolve_provider(settings: dict[str, Any]) -> ResolvedProvider:
    ai = settings["ai"]
    name = ai.get("provider")
    if not name:
        raise NoProviderError("No AI provider is selected. Choose one in Settings.")
    models = ai["models"][name]
    return ResolvedProvider(
        name=cast(ProviderName, name),
        model=models["answer"],
        provider=provider_instance(name),
        timeout_s=float(ai["timeout_s"]),
        max_retries=int(ai["max_retries"]),
        token_budget=context_budget(settings),
    )


def backoff_delay(attempt: int, retry_after: float | None) -> float:
    if retry_after is not None:
        return float(min(retry_after, RETRY_AFTER_MAX_S))
    base = min(BACKOFF_MAX_S, BACKOFF_BASE_S * (2**attempt))
    return float(base + random.uniform(0, base / 2))  # noqa: S311 - jitter, not security


@dataclass
class Generated[T: BaseModel]:
    value: T
    usage: Usage
    latency_ms: int
    cached: bool
    raw: dict[str, Any] = field(default_factory=dict)
    #: How many of the context's excerpts (a prefix) the model saw; None = all of them.
    excerpts: int | None = None


class AiClient:
    """Calls for one repository and purpose (``ask``, ``explain``, ``overview``, ...)."""

    def __init__(
        self,
        config: AppConfig,
        repo: RepoRow,
        resolved: ResolvedProvider,
        index_conn: sqlite3.Connection,
        purpose: str,
    ) -> None:
        self.config = config
        self.repo = repo
        self.resolved = resolved
        self.conn = index_conn
        self.purpose = purpose

    # -- construction -------------------------------------------------------------------
    @classmethod
    def for_repo(
        cls,
        config: AppConfig,
        settings: dict[str, Any],
        repo: RepoRow,
        index_conn: sqlite3.Connection,
        purpose: str,
    ) -> AiClient:
        resolved = resolve_provider(settings)
        require_consent(repo, resolved.name)
        return cls(config, repo, resolved, index_conn, purpose)

    @property
    def provider(self) -> str:
        return self.resolved.name

    @property
    def model(self) -> str:
        return self.resolved.model

    def cache_key(self, template_version: str, question: str, chunk_hashes: Sequence[str]) -> str:
        return cache.cache_key(self.provider, self.model, template_version, question, chunk_hashes)

    # -- usage --------------------------------------------------------------------------
    def record(
        self,
        status: str,
        usage: Usage,
        latency_ms: int | None,
        *,
        cached: bool = False,
        validation: ValidationStats | None = None,
    ) -> None:
        conn = app_store.open_app(self.config.app_db)
        try:
            app_store.record_ai_usage(
                conn,
                repo_id=self.repo.id,
                provider=self.provider,
                model=self.model,
                purpose=self.purpose,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_ms=latency_ms,
                cached=cached,
                status=status,
                validation=validation.model_dump() if validation else None,
            )
        finally:
            conn.close()

    # -- calls --------------------------------------------------------------------------
    def _require_live_consent(self) -> None:
        conn = app_store.open_app(self.config.app_db)
        try:
            repo = app_store.get_repo(conn, self.repo.id)
            settings = app_store.get_settings(conn, self.config)
        finally:
            conn.close()
        if repo is None or repo.created_at != self.repo.created_at:
            raise NoConsentError("This repository's AI consent is no longer available.")
        if settings["ai"]["provider"] != self.provider:
            raise NoConsentError("The AI provider was changed in Settings. Start a new request.")
        require_consent(repo, self.provider)

    def _retrying[R](self, call: Callable[[], R]) -> R:
        attempt = 0
        while True:
            try:
                self._require_live_consent()
                return call()
            except RateLimitedError as exc:
                if exc.quota_exhausted or attempt >= self.resolved.max_retries:
                    raise
                if exc.retry_after is not None and exc.retry_after > RETRY_AFTER_MAX_S:
                    raise
                delay = backoff_delay(attempt, exc.retry_after)
            except UpstreamError:
                if attempt >= self.resolved.max_retries:
                    raise
                delay = backoff_delay(attempt, None)
            attempt += 1
            log.info("AI request retry %d after %.1fs", attempt, delay)
            sleep(delay)

    def _timed_generate(
        self, messages: Sequence[Message], schema: dict[str, Any] | None
    ) -> tuple[str, Usage, int]:
        started = time.perf_counter()
        try:
            result = self._retrying(
                lambda: self.resolved.provider.generate(
                    messages,
                    model=self.model,
                    json_schema=schema,
                    timeout=self.resolved.timeout_s,
                )
            )
        except AiError as exc:
            self.record(exc.usage_status, Usage(), _ms(started))
            raise
        return result.text, result.usage, _ms(started)

    def fit(self, prompt: Prompt, schema: type[BaseModel]) -> Fitted:
        """``prompt`` within this model's token budget, or :class:`ContextTooLargeError`."""
        return Fitted(
            prompt,
            self.resolved.token_budget,
            self.provider,
            schema.model_json_schema(),
        )

    def generate_for[T: BaseModel](
        self,
        prompt: Prompt,
        schema: type[T],
        *,
        cache_key: str | None = None,
        use_cache: bool = True,
    ) -> Generated[T]:
        """:meth:`generate_json` for a prompt made of excerpts, reduced until it fits.

        Afterwards ``prompt.ctx`` holds exactly the excerpts the model saw, so citations can
        only be validated against those.
        """
        generated = self._cached(cache_key, schema) if use_cache else None
        if generated is None:
            fitted = self.fit(prompt, schema)
            while True:
                try:
                    generated = self.generate_json(
                        fitted.messages,
                        schema,
                        cache_key=cache_key,
                        use_cache=False,
                        excerpts=fitted.sent,
                        fitted=fitted,
                    )
                    break
                except ContextTooLargeError as exc:
                    fitted.shrink(exc)
        prompt.ctx.keep_first(generated.excerpts)
        return generated

    def _cached[T: BaseModel](self, cache_key: str | None, schema: type[T]) -> Generated[T] | None:
        hit = cache.get(self.conn, cache_key) if cache_key is not None else None
        if hit is None:
            return None
        try:
            value = schema.model_validate(hit["output"])
        except (ValidationError, KeyError):
            if cache_key is not None:
                cache.evict(self.conn, cache_key)
            return None
        return Generated(value, Usage(), 0, True, hit["output"], cache.excerpt_count(hit))

    def generate_json[T: BaseModel](
        self,
        messages: Sequence[Message],
        schema: type[T],
        *,
        cache_key: str | None = None,
        use_cache: bool = True,
        excerpts: int | None = None,
        fitted: Fitted | None = None,
    ) -> Generated[T]:
        """Structured output with one repair retry. Usage is recorded here, except for the
        final successful call, which the caller records with its validation stats via
        :meth:`record_success` (cache hits are recorded immediately)."""
        if use_cache:
            hit = self._cached(cache_key, schema)
            if hit is not None:
                return hit
        json_schema = schema.model_json_schema()
        text, usage, latency = self._timed_generate(messages, json_schema)
        value, error = _parse(text, schema)
        if value is None:
            self.record("invalid_output", usage, latency)
            return self.repair(
                messages, text, error, schema, cache_key=cache_key, excerpts=excerpts, fitted=fitted
            )
        return self._store(value, usage, latency, cache_key, excerpts)

    def _store[T: BaseModel](
        self, value: T, usage: Usage, latency: int, cache_key: str | None, excerpts: int | None
    ) -> Generated[T]:
        raw = value.model_dump(mode="json")
        if cache_key is not None:
            cache.put(self.conn, cache_key, cache.entry(raw, excerpts))
        return Generated(value, usage, latency, False, raw, excerpts)

    def repair[T: BaseModel](
        self,
        messages: Sequence[Message],
        bad_text: str,
        error: str,
        schema: type[T],
        *,
        cache_key: str | None = None,
        excerpts: int | None = None,
        fitted: Fitted | None = None,
    ) -> Generated[T]:
        """The single repair retry after invalid output (SPEC §11.1)."""
        json_schema = schema.model_json_schema()
        budget = self.resolved.token_budget
        retry = repair_messages(messages, bad_text, error)
        if request_tokens(retry, self.provider, json_schema) > budget:
            # The schema diagnostic suffices for repair without copying the entire response.
            retry = repair_messages(messages, "", error)
            if fitted is not None and request_tokens(retry, self.provider, json_schema) > budget:
                fitted_prompt = fitted.prompt
                fitted = Fitted(
                    Prompt(
                        fitted.prompt.ctx,
                        lambda items: repair_messages(fitted_prompt.build(items), "", error),
                    ),
                    budget,
                    self.provider,
                    json_schema,
                    max_excerpts=fitted.sent,
                )
                retry, excerpts = fitted.messages, fitted.sent
            elif request_tokens(retry, self.provider, json_schema) > budget:
                raise ContextTooLargeError(
                    "The JSON repair would exceed the estimated input budget."
                )
        text, usage, latency = self._timed_generate(retry, json_schema)
        value, _ = _parse(text, schema)
        if value is None:
            self.record("invalid_output", usage, latency)
            raise InvalidOutputError(
                "The AI provider returned output that is not valid for the expected format, "
                "even after a repair attempt. Try again."
            )
        return self._store(value, usage, latency, cache_key, excerpts)

    def record_success(
        self, generated: Generated[Any], validation: ValidationStats | None = None
    ) -> None:
        self.record(
            "ok",
            generated.usage,
            generated.latency_ms,
            cached=generated.cached,
            validation=validation,
        )

    def stream_text(
        self, messages: Sequence[Message], schema: type[BaseModel], usage: Usage
    ) -> Iterator[str]:
        """Stream raw model text. Retries only before the first chunk arrives."""
        json_schema = schema.model_json_schema()
        attempt = 0
        while True:
            yielded = False
            try:
                self._require_live_consent()
                for chunk in self.resolved.provider.stream(
                    messages,
                    model=self.model,
                    json_schema=json_schema,
                    timeout=self.resolved.timeout_s,
                    usage=usage,
                ):
                    yielded = True
                    yield chunk
                return
            except RateLimitedError as exc:
                if (
                    yielded
                    or exc.quota_exhausted
                    or attempt >= self.resolved.max_retries
                    or (exc.retry_after or 0) > RETRY_AFTER_MAX_S
                ):
                    raise
                delay = backoff_delay(attempt, exc.retry_after)
            except UpstreamError:
                if yielded or attempt >= self.resolved.max_retries:
                    raise
                delay = backoff_delay(attempt, None)
            attempt += 1
            log.info("AI request retry %d after %.1fs", attempt, delay)
            sleep(delay)


def _ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _parse[T: BaseModel](text: str, schema: type[T]) -> tuple[T | None, str]:
    candidate = text.strip()
    if candidate.startswith("```"):
        # Some models wrap JSON in a fence despite JSON mode.
        candidate = candidate.strip("`")
        candidate = candidate[candidate.find("{") :] if "{" in candidate else candidate
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc.msg} at position {exc.pos}"
    except (ValueError, RecursionError):
        return None, "JSON exceeds supported numeric or nesting limits"
    try:
        return schema.model_validate(data), ""
    except ValidationError as exc:
        errors = exc.errors()
        if not errors:
            return None, "schema mismatch"
        loc = ".".join(str(p) for p in errors[0]["loc"])
        return None, f"schema mismatch at {loc or 'root'}: {errors[0]['msg']}"


def parse_output[T: BaseModel](text: str, schema: type[T]) -> tuple[T | None, str]:
    return _parse(text, schema)
