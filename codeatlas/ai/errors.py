"""AI failures, their user-facing messages, ``AiStatus`` values and HTTP problems (SPEC §11.1)."""

from __future__ import annotations

import re
from typing import Any, ClassVar

from codeatlas.ai.keys import ENV_VARS
from codeatlas.ai.redaction import redact
from codeatlas.server.models.common import AiStatus, AiUsageStatus

LABELS = {"gemini": "Gemini", "groq": "Groq", "mock": "Mock"}
PROVIDER_MESSAGE_MAX = 300


class AiError(Exception):
    """Base class. ``str(exc)`` is user-readable and never contains secrets.

    ``provider_status`` and ``provider_message`` carry what the provider itself answered
    (shortened and secret-redacted), when it answered at all.
    """

    ai_status: ClassVar[AiStatus] = "error"
    usage_status: ClassVar[AiUsageStatus] = "error"
    http_status: ClassVar[int] = 502
    slug: ClassVar[str] = "ai-error"

    provider: str | None = None
    provider_status: int | None = None
    provider_message: str | None = None

    def problem_members(self) -> dict[str, Any]:
        """RFC 7807 extension members describing the provider's answer."""
        members = {
            "provider": self.provider,
            "provider_status": self.provider_status,
            "provider_message": self.provider_message,
        }
        return {k: v for k, v in members.items() if v is not None}


class NoProviderError(AiError):
    ai_status = "no_provider"
    http_status = 503
    slug = "ai-provider-not-configured"


class NoConsentError(AiError):
    ai_status = "no_consent"
    http_status = 403
    slug = "ai-consent-required"


class RateLimitedError(AiError):
    """HTTP 429 from the provider. ``quota_exhausted`` = the free-tier quota is used up,
    so retrying soon will not help."""

    usage_status = "rate_limited"
    http_status = 429
    slug = "ai-rate-limited"

    def __init__(
        self, message: str, *, retry_after: float | None = None, quota_exhausted: bool = False
    ) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.quota_exhausted = quota_exhausted

    @property
    def status_for_ui(self) -> AiStatus:
        return "quota_exhausted" if self.quota_exhausted else "error"


class ProviderTimeoutError(AiError):
    usage_status = "timeout"
    http_status = 504
    slug = "ai-timeout"


class UpstreamError(AiError):
    """5xx or a connection failure at the provider (retried)."""

    slug = "ai-upstream-error"


class ProviderRequestError(AiError):
    """The provider rejected the request itself, e.g. a 400 (never retried)."""

    slug = "ai-request-rejected"


class ProviderAuthError(AiError):
    """The provider rejected the key (never retried)."""

    slug = "ai-auth-failed"


class ProviderPermissionError(ProviderAuthError):
    """The key is valid but may not use this model or API (never retried)."""

    slug = "ai-permission-denied"


class ProviderBillingError(AiError):
    """The key belongs to a paid project without credits (never retried)."""

    slug = "ai-billing-required"


class ProviderModelError(AiError):
    """The provider cannot use the selected model (never retried)."""

    slug = "ai-model-unavailable"


class ContextTooLargeError(AiError):
    """The request exceeds the provider's size limit. The client sends fewer excerpts
    before this reaches the user. ``limit`` / ``requested`` are the provider's own numbers."""

    http_status = 413
    slug = "ai-request-too-large"

    def __init__(
        self, message: str, *, limit: int | None = None, requested: int | None = None
    ) -> None:
        super().__init__(message)
        self.limit = limit
        self.requested = requested


class InvalidOutputError(AiError):
    """The model's output was not valid JSON for the schema, even after one repair retry."""

    usage_status = "invalid_output"
    slug = "ai-invalid-output"


def ui_status(exc: AiError) -> AiStatus:
    if isinstance(exc, RateLimitedError):
        return exc.status_for_ui
    return exc.ai_status


QUOTA_MESSAGE = (
    "The AI provider's free-tier quota is exhausted. Wait for it to reset, or choose "
    "another provider in Settings."
)

_LIMITS = re.compile(r"limit:?\s+([\d,]+)\b.*?requested:?\s+([\d,]+)\b", re.I | re.S)
_TOO_LARGE = re.compile(
    r"request too large|context[_ ]length|maximum context|input token count.{0,40}exceed"
    r"|reduce the length|too many tokens",
    re.I,
)
_BAD_KEY = re.compile(
    r"api[_ ]key[_ ]invalid|api key not valid|invalid api key|api key expired", re.I
)
_BILLING = re.compile(
    r"prepa(?:id|yment)|credits?\b.{0,40}(?:depleted|exhausted|insufficient)"
    r"|insufficient (?:credits?|funds|balance)|payment required",
    re.I,
)


def clean_provider_message(raw: str | None, key: str = "") -> str | None:
    """A provider's error text made safe to show: one line, no secrets, bounded length."""
    text = raw or ""
    if key:
        text = text.replace(key, "[REDACTED]")
    text = " ".join(redact(text)[0].split())
    if len(text) > PROVIDER_MESSAGE_MAX:
        text = text[: PROVIDER_MESSAGE_MAX - 1].rstrip() + "…"
    return text or None


def provider_error(
    provider: str,
    status: int,
    raw_message: str | None,
    *,
    key: str = "",
    retry_after: float | None = None,
    quota_exhausted: bool = False,
    model_unavailable: bool = False,
) -> AiError:
    """Turn a provider's HTTP error into a clear message that says what to do next."""
    name = LABELS.get(provider, provider)
    said = clean_provider_message(raw_message, key)
    quote = f' {name} said: "{said}"' if said else ""
    text = raw_message or ""
    env = ENV_VARS.get(provider, "the API key")
    exc: AiError
    if status == 402 or (status in (400, 403, 429) and _BILLING.search(text)):
        exc = ProviderBillingError(
            f"{name} needs billing credits ({status}): this key belongs to a project on paid "
            "billing without credits. Use a key from a free-tier project, add credits, or "
            f"choose another provider in Settings.{quote}"
        )
    elif status == 413 or (status == 400 and _TOO_LARGE.search(text)):
        found = _LIMITS.search(text)
        limit, requested = (
            (int(g.replace(",", "")) for g in found.groups()) if found else (None, None)
        )
        exc = ContextTooLargeError(
            f"The request is too large for the selected {name} model, even with fewer code "
            "excerpts. Ask a narrower question, or choose a model or provider with a higher "
            f"limit in Settings.{quote}",
            limit=limit,
            requested=requested,
        )
    elif status == 429 and quota_exhausted:
        exc = RateLimitedError(QUOTA_MESSAGE + quote, retry_after=retry_after, quota_exhausted=True)
    elif status == 429:
        wait = f" in about {int(retry_after) + 1} s" if retry_after is not None else " shortly"
        exc = RateLimitedError(
            f"{name} is rate limiting requests (429); try again{wait}.{quote}",
            retry_after=retry_after,
        )
    elif status == 401 or (status in (400, 403) and _BAD_KEY.search(text)):
        exc = ProviderAuthError(
            f"{name} rejected the API key ({status}). Check {env}, then restart CodeAtlas.{quote}"
        )
    elif status == 404 or model_unavailable:
        exc = ProviderModelError(
            f"The selected {name} model is unavailable ({status}). Choose a supported model in "
            f"Settings.{quote}"
        )
    elif status == 403:
        exc = ProviderPermissionError(
            f"{name} denied access (403): this key may not use the selected model or API, or "
            "the service is not offered in your region. Choose another model, check the key's "
            f"project, or switch provider in Settings.{quote}"
        )
    elif status in (408, 504):
        exc = ProviderTimeoutError(f"{name} did not answer in time.")
    elif status >= 500:
        exc = UpstreamError(
            f"{name} is temporarily unavailable ({status}). Try again in a moment.{quote}"
        )
    else:
        exc = ProviderRequestError(
            f"{name} rejected the request ({status}). If it happens again, choose another model "
            f"in Settings.{quote}"
        )
    exc.provider, exc.provider_status, exc.provider_message = provider, status, said
    return exc
