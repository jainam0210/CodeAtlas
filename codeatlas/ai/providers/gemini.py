"""Google Gemini through ``google-genai`` (SPEC §11.1, D4): structured output via a
response JSON schema, streaming, embeddings."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from codeatlas.ai.errors import (
    AiError,
    ProviderTimeoutError,
    UpstreamError,
    provider_error,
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


def translate(exc: BaseException, key: str = "") -> AiError:
    """Map SDK and transport exceptions onto :mod:`codeatlas.ai.errors`."""
    from google.genai import errors

    if isinstance(exc, errors.APIError):
        code = int(exc.code or 0)
        message = exc.message or ""
        text = f"{exc.status or ''} {message}".lower()
        retry = _retry_after(exc.details)
        # Per-minute limits come with a short retryDelay; a daily free-tier quota has none
        # (or a long one), so retrying now cannot help.
        quota = "per day" in text or "perday" in text.replace(" ", "")
        quota = quota or (
            ("quota" in text or "exhausted" in text) and (retry is None or retry > 120)
        )
        return provider_error(
            "gemini",
            504 if "deadline" in text else code,
            message,
            key=key,
            retry_after=retry,
            quota_exhausted=code == 429 and quota,
        )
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
            api_key=self._key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000), retry_options=types.HttpRetryOptions(attempts=1)
            ),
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
            raise translate(exc, self._key) from None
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
            raise translate(exc, self._key) from None

    def list_models(self, timeout: float) -> list[str]:
        """Ids of the models this key can call for text generation."""
        try:
            with self._sdk(timeout) as client:
                return [
                    str(m.name).removeprefix("models/")
                    for m in client.models.list()
                    if m.name and "generateContent" in (m.supported_actions or [])
                ]
        except Exception as exc:
            raise translate(exc, self._key) from None

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]:
        vectors, _ = self.embed_with_usage(texts, model=model, timeout=timeout, query=False)
        return vectors

    def embed_with_usage(
        self,
        texts: Sequence[str],
        *,
        model: str,
        timeout: float,
        query: bool,
    ) -> tuple[list[list[float]], int | None]:
        from google.genai import types

        contents: list[str | types.Content]
        if model.removeprefix("models/").startswith("gemini-embedding-2"):
            prefix = "task: code retrieval | query: " if query else "title: none | text: "
            # Content objects preserve one vector per document on Gemini Embedding 2.
            contents = [types.Content(parts=[types.Part(text=prefix + text)]) for text in texts]
            config = types.EmbedContentConfig()
        else:
            contents = list(texts)
            config = types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
            )
        try:
            with self._sdk(timeout) as client:
                resp = client.models.embed_content(model=model, contents=contents, config=config)
        except Exception as exc:
            raise translate(exc, self._key) from None
        rows = resp.embeddings or []
        metadata = getattr(resp, "usage_metadata", None)
        count = getattr(metadata, "prompt_token_count", None)
        if count is None:
            count = getattr(metadata, "total_token_count", None)
        if count is None:
            counts = [
                getattr(getattr(row, "statistics", None), "token_count", None) for row in rows
            ]
            if counts and all(value is not None for value in counts):
                count = sum(int(value) for value in counts if value is not None)
        return [list(e.values or []) for e in rows], count
