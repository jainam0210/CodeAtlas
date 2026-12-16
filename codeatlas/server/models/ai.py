"""AI Q&A, consent, explanations and saved answers (SPEC §11, §15 AI)."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from codeatlas.server.models.common import (
    AiStatus,
    ApiModel,
    GroundedAnswer,
    Level,
    NodeId,
    ProviderName,
    SearchMode,
)


class AskRequest(ApiModel):
    question: str = Field(min_length=1, max_length=4000)
    focus: NodeId | None = Field(default=None, description="Optional file/symbol to center on")
    mode: SearchMode | None = Field(
        default=None, description="Retrieval mode override (evaluation); default from settings"
    )
    level: Level = "technical"
    use_cache: bool = True


class ConsentGrant(ApiModel):
    provider: ProviderName
    model: str | None = Field(description="Model shown when consent was given")
    granted_at: datetime


class ConsentStatus(ApiModel):
    """Consent of one repository, judged against the provider that is active now."""

    active_provider: ProviderName | None
    granted: bool = Field(
        description="True when AI requests may be sent: a provider is active and this "
        "repository has consent for it"
    )
    needs_reconsent: bool = Field(
        description="Consent exists, but only for other providers (the provider was switched)"
    )
    detail: str | None = Field(description="Why requests are blocked, with the data notice")
    grants: list[ConsentGrant] = Field(description="Every provider with consent")
    embedding_model_grant: str | None = None


class ConsentRequest(ApiModel):
    granted: bool
    provider: ProviderName | None = Field(
        default=None,
        description="Provider shown in the consent dialog (required when granting). When "
        "revoking, limits the revocation to this provider; omit it to revoke all.",
    )
    model: str | None = Field(default=None, max_length=200)

    embeddings: bool | None = Field(
        default=None, description="Consent for Gemini bulk embedding and search queries"
    )

    @model_validator(mode="after")
    def _provider_when_granting(self) -> Self:
        if self.embeddings:
            if self.provider != "gemini" or (self.granted and not self.model):
                raise ValueError(
                    "Gemini and its embedding model are required for an embedding grant"
                )
            return self
        if self.granted and self.provider is None:
            raise ValueError("'provider' is required when granting consent")
        return self


class ConsentResponse(ApiModel):
    repo_id: str
    ai_consent: bool = Field(
        description="Consent for the requested provider (without one: for the active provider)"
    )
    provider: ProviderName | None
    model: str | None
    updated_at: datetime
    ai_consent_status: ConsentStatus


class ExplainRequest(ApiModel):
    """Explain a file, a symbol, or a learning stage (lazy stage walkthrough).
    Exactly one of ``path`` / ``symbol_id`` / ``stage_id`` is required."""

    path: str | None = Field(default=None, max_length=4096)
    symbol_id: int | None = None
    stage_id: str | None = Field(default=None, max_length=100)
    level: Level = "technical"
    use_cache: bool = True

    @model_validator(mode="after")
    def _exactly_one_target(self) -> Self:
        given = [x for x in (self.path, self.symbol_id, self.stage_id) if x is not None]
        if len(given) != 1:
            raise ValueError("provide exactly one of 'path', 'symbol_id' or 'stage_id'")
        return self


class ExplainResponse(ApiModel):
    target: str = Field(description="Display label of what was explained")
    level: Level
    ai_status: AiStatus
    ai_error: str | None = None
    answer: GroundedAnswer | None


class SaveAnswerRequest(ApiModel):
    question: str = Field(min_length=1, max_length=4000)
    answer: GroundedAnswer
    save_proof: str | None = Field(default=None, max_length=64)


class SavedAnswer(ApiModel):
    id: int
    question: str
    answer: GroundedAnswer
    created_at: datetime


class SavedAnswerList(ApiModel):
    items: list[SavedAnswer]
