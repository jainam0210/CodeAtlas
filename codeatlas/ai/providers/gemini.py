"""Google Gemini through ``google-genai`` (SPEC §11.1, D4): structured output via a
response JSON schema, streaming, embeddings."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from codeatlas.ai.errors import (
    QUOTA_MESSAGE,
    AiError,
    ProviderAuthError,
    ProviderModelError,
    ProviderTimeoutError,
    RateLimitedError,
    UpstreamError,
)
from codeatlas.ai.providers.base import GenerateResult, Message, Usage, inline_refs, split_system

_DELAY = re.compile(r"(\d+(?:\.\d+)?)s")


def _retry_after(details: Any) -> float | None:
    """``RetryInfo.retryDelay`` (e.g. ``"31s"``) from a Gemini error body."""
    try:
        for item in details["error"]["details"]:
            delay = item.get("retryDelay")
            if isinstance(delay, str) and (m := _DELAY.fullmatch(delay)):
                return float(m.group(1))
    except (KeyError, TypeError, AttributeError):
        return None
    return None


def translate(exc: BaseException) -> AiError:
    """Map SDK and transport exceptions onto :mod:`codeatlas.ai.errors`."""
    from google.genai import errors

    if isinstance(exc, errors.APIError):
        code = int(exc.code or 0)
        text = f"{exc.status or ''} {exc.message or ''}".lower()
        if code == 429:
            retry = _retry_after(exc.details)
            # Per-minute limits come with a short retryDelay; a daily free-tier quota has
            # none (or a long one), so retrying now cannot help.
            quota = "per day" in text or "perday" in text.replace(" ", "")
            quota = quota or (
                ("quota" in text or "exhausted" in text) and (retry is None or retry > 120)
            )
            return RateLimitedError(
                QUOTA_MESSAGE if quota else "Gemini is rate limiting requests; try again shortly.",
                retry_after=retry,
                quota_exhausted=quota,
            )
        if code in (401, 403):
            return ProviderAuthError("Gemini rejected the API key (check GEMINI_API_KEY).")
        if code == 404:
            return ProviderModelError(
                "The selected Gemini model is unavailable. Choose a supported model in Settings."
            )
        if code == 504 or "deadline" in text:
            return ProviderTimeoutError("Gemini did not answer in time.")
        if code >= 500:
            return UpstreamError(f"Gemini returned a server error ({code}).")
        return UpstreamError(f"Gemini rejected the request ({code}).")
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return ProviderTimeoutError("Gemini did not answer in time.")
    return UpstreamError(f"Could not reach Gemini ({type(exc).__name__}).")


class GeminiProvider:
    name = "gemini"
    supports_embeddings = True
    supports_structured_output = True

    def __init__(self, api_key: str, client: Any | None = None) -> None:
        self._key = api_key
        self._client = client

    @contextmanager
    def _sdk(self, timeout: float) -> Iterator[Any]:
        if self._client is not None:
            yield self._client
            return
        from google import genai
        from google.genai import types

        with genai.Client(
            api_key=self._key, http_options=types.HttpOptions(timeout=int(timeout * 1000))
        ) as client:
            yield client

    def _config(self, system: str, json_schema: dict[str, Any] | None) -> Any:
        from google.genai import types

        kwargs: dict[str, Any] = {"system_instruction": system or None, "temperature": 0.2}
        if json_schema is not None:
            kwargs["response_mime_type"] = "application/json"
            kwargs["response_json_schema"] = inline_refs(json_schema)
        return types.GenerateContentConfig(**kwargs)

    @staticmethod
    def _contents(messages: Sequence[Message]) -> list[dict[str, Any]]:
        return [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in messages
        ]

    @staticmethod
    def _usage(meta: Any, usage: Usage) -> None:
        if meta is None:
            return
        usage.input_tokens = int(getattr(meta, "prompt_token_count", 0) or 0)
        usage.output_tokens = int(getattr(meta, "candidates_token_count", 0) or 0)

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
    ) -> GenerateResult:
        system, rest = split_system(messages)
        try:
            with self._sdk(timeout) as client:
                resp = client.models.generate_content(
                    model=model,
                    contents=self._contents(rest),
                    config=self._config(system, json_schema),
                )
        except AiError:
            raise
        except Exception as exc:
            raise translate(exc) from None
        usage = Usage()
        self._usage(getattr(resp, "usage_metadata", None), usage)
        return GenerateResult(getattr(resp, "text", None) or "", usage, model)

    def stream(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
        usage: Usage,
    ) -> Iterator[str]:
        system, rest = split_system(messages)
        try:
            with self._sdk(timeout) as client:
                for chunk in client.models.generate_content_stream(
                    model=model,
                    contents=self._contents(rest),
                    config=self._config(system, json_schema),
                ):
                    self._usage(getattr(chunk, "usage_metadata", None), usage)
                    text = getattr(chunk, "text", None)
                    if text:
                        yield text
        except AiError:
            raise
        except Exception as exc:
            raise translate(exc) from None

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]:
        from google.genai import types

        try:
            with self._sdk(timeout) as client:
                resp = client.models.embed_content(
                    model=model,
                    contents=list(texts),
                    config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
                )
        except Exception as exc:
            raise translate(exc) from None
        return [list(e.values or []) for e in resp.embeddings or []]
