"""Groq through its OpenAI-compatible API with the ``openai`` SDK (SPEC §11.1, D4).

Groq's JSON mode guarantees a JSON object, not the schema, so the schema is stated in the
prompt and the client validates the result with Pydantic (one repair retry on failure).
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from typing import Any

from codeatlas.ai.errors import (
    AiError,
    ProviderTimeoutError,
    UpstreamError,
    clean_provider_message,
    provider_error,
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


def _error_body(exc: Any) -> dict[str, Any]:
    body = getattr(exc, "body", None)
    error = body.get("error", body) if isinstance(body, dict) else None
    return error if isinstance(error, dict) else {}


def failed_generation(exc: BaseException) -> str | None:
    """JSON mode answers 400 ``json_validate_failed`` when the model's output is not JSON.
    That is bad model output, not a bad request: return the text so it can be repaired."""
    error = _error_body(exc)
    if error.get("code") != "json_validate_failed":
        return None
    return str(error.get("failed_generation") or "(no output)")


def translate(exc: BaseException, key: str = "") -> AiError:
    import openai

    if isinstance(exc, openai.APITimeoutError):
        return ProviderTimeoutError("Groq did not answer in time.")
    if isinstance(exc, openai.APIStatusError):
        error = _error_body(exc)
        message = str(error.get("message") or exc.message or "")
        text = message.lower()
        return provider_error(
            "groq",
            exc.status_code,
            message,
            key=key,
            retry_after=_retry_after(exc),
            quota_exhausted=any(s in text for s in ("per day", "quota", "(tpd)", "(rpd)")),
            model_unavailable=error.get("code") in ("model_not_found", "model_decommissioned"),
        )
    if isinstance(exc, openai.APIConnectionError):
        return UpstreamError("Could not reach Groq.")
    if isinstance(exc, openai.APIError):  # an error event in the middle of a stream
        said = clean_provider_message(str(_error_body(exc).get("message") or exc.message), key)
        return UpstreamError(f'Groq stopped answering. Groq said: "{said}"')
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
    def wire_messages(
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
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": self.wire_messages(messages, json_schema),
        }
        if json_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self._sdk(timeout).chat.completions.create(temperature=0.2, **kwargs)
        except AiError:
            raise
        except Exception as exc:
            bad_json = failed_generation(exc)
            if bad_json is not None:
                return GenerateResult(bad_json, Usage(), model)
            raise translate(exc, self._key) from None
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
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": self.wire_messages(messages, json_schema),
        }
        if json_schema is not None:
            kwargs["response_format"] = {"type": "json_object"}
        yielded = False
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
                        yielded = True
                        yield text
        except AiError:
            raise
        except Exception as exc:
            bad_json = failed_generation(exc)
            if bad_json is None:
                raise translate(exc, self._key) from None
            if not yielded:
                yield bad_json  # the caller finds it invalid and asks for a repair

    def list_models(self, timeout: float) -> list[str]:
        """Ids of the active models this key can call."""
        try:
            page = self._sdk(timeout).models.list()
            return [str(m.id) for m in page if getattr(m, "active", True) is not False]
        except Exception as exc:
            raise translate(exc, self._key) from None

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]:
        raise UpstreamError("Groq does not offer embeddings; use local or Gemini embeddings.")
