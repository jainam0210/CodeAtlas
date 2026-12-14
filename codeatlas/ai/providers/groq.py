"""Groq through its OpenAI-compatible API with the ``openai`` SDK (SPEC §11.1, D4).

Groq's JSON mode guarantees a JSON object, not the schema, so the schema is stated in the
prompt and the client validates the result with Pydantic (one repair retry on failure).
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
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
from codeatlas.ai.providers.base import GenerateResult, Message, Usage, inline_refs

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


def _retry_after(exc: Any) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or {}
    value = headers.get("retry-after") if hasattr(headers, "get") else None
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def translate(exc: BaseException) -> AiError:
    import openai

    if isinstance(exc, openai.RateLimitError):
        text = str(exc).lower()
        quota = "per day" in text or "quota" in text or "(tpd)" in text or "(rpd)" in text
        return RateLimitedError(
            QUOTA_MESSAGE if quota else "Groq is rate limiting requests; try again shortly.",
            retry_after=_retry_after(exc),
            quota_exhausted=quota,
        )
    if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
        return ProviderAuthError("Groq rejected the API key (check GROQ_API_KEY).")
    if isinstance(exc, openai.APITimeoutError):
        return ProviderTimeoutError("Groq did not answer in time.")
    if isinstance(exc, openai.APIStatusError):
        code = exc.status_code
        body = exc.body
        if isinstance(body, dict):
            error = body.get("error", body)
            if isinstance(error, dict) and error.get("code") in (
                "model_not_found",
                "model_decommissioned",
            ):
                return ProviderModelError(
                    "The selected Groq model is unavailable. Choose a supported model in Settings."
                )
        if code >= 500:
            return UpstreamError(f"Groq returned a server error ({code}).")
        return UpstreamError(f"Groq rejected the request ({code}).")
    if isinstance(exc, openai.APIConnectionError):
        return UpstreamError("Could not reach Groq.")
    return UpstreamError(f"Groq request failed ({type(exc).__name__}).")


def _schema_note(json_schema: dict[str, Any]) -> str:
    return (
        "Reply with a single JSON object that validates against this JSON schema, with "
        "answer_markdown first when present:\n" + json.dumps(inline_refs(json_schema))
    )


class GroqProvider:
    name = "groq"
    supports_embeddings = False
    supports_structured_output = False

    def __init__(self, api_key: str, client: Any | None = None) -> None:
        self._key = api_key
        self._client = client

    def _sdk(self, timeout: float) -> Any:
        if self._client is not None:
            return self._client
        import openai

        return openai.OpenAI(
            api_key=self._key, base_url=GROQ_BASE_URL, max_retries=0, timeout=timeout
        )

    @staticmethod
    def _messages(
        messages: Sequence[Message], json_schema: dict[str, Any] | None
    ) -> list[dict[str, str]]:
        out = [{"role": m.role, "content": m.content} for m in messages]
        if json_schema is not None:
            out.insert(0, {"role": "system", "content": _schema_note(json_schema)})
        return out

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
    ) -> GenerateResult:
        kwargs: dict[str, Any] = {"model": model, "messages": self._messages(messages, json_schema)}
        if json_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._sdk(timeout).chat.completions.create(temperature=0.2, **kwargs)
        except AiError:
            raise
        except Exception as exc:
            raise translate(exc) from None
        usage = Usage()
        if resp.usage is not None:
            usage.input_tokens = int(resp.usage.prompt_tokens or 0)
            usage.output_tokens = int(resp.usage.completion_tokens or 0)
        text = resp.choices[0].message.content if resp.choices else ""
        return GenerateResult(text or "", usage, model)

    def stream(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
        usage: Usage,
    ) -> Iterator[str]:
        kwargs: dict[str, Any] = {"model": model, "messages": self._messages(messages, json_schema)}
        if json_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            client = self._sdk(timeout)
            events = client.chat.completions.create(
                temperature=0.2, stream=True, stream_options={"include_usage": True}, **kwargs
            )
            for event in events:
                if getattr(event, "usage", None) is not None:
                    usage.input_tokens = int(event.usage.prompt_tokens or 0)
                    usage.output_tokens = int(event.usage.completion_tokens or 0)
                for choice in event.choices or []:
                    text = choice.delta.content if choice.delta else None
                    if text:
                        yield text
        except AiError:
            raise
        except Exception as exc:
            raise translate(exc) from None

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]:
        raise UpstreamError("Groq does not offer embeddings; use local or Gemini embeddings.")
