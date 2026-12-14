"""AI failures, their user-facing messages, ``AiStatus`` values and HTTP problems (SPEC §11.1)."""

from __future__ import annotations

from typing import ClassVar

from codeatlas.server.models.common import AiStatus, AiUsageStatus


class AiError(Exception):
    """Base class. ``str(exc)`` is user-readable and never contains secrets."""

    ai_status: ClassVar[AiStatus] = "error"
    usage_status: ClassVar[AiUsageStatus] = "error"
    http_status: ClassVar[int] = 502
    slug: ClassVar[str] = "ai-error"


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


class ProviderAuthError(AiError):
    """The provider rejected the key (never retried)."""

    slug = "ai-auth-failed"


class ProviderModelError(AiError):
    """The provider cannot use the selected model (never retried)."""

    slug = "ai-model-unavailable"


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
