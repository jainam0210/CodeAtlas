"""Settings, providers, language matrix and AI usage (SPEC §11.1, §15 Settings/meta)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from codeatlas.server.models.common import (
    ApiModel,
    EmbeddingProviderName,
    FeatureSupport,
    ProviderName,
    SearchMode,
    Tier,
)


class ProviderModels(ApiModel):
    """Model ids per purpose. Ids live in settings, never in logic (SPEC D4)."""

    answer: str = Field(description="Q&A, explanations, interpretation")
    fast: str = Field(description="Cheap model for classification/repair")


class ProviderModelMap(ApiModel):
    gemini: ProviderModels
    groq: ProviderModels
    mock: ProviderModels


class ProviderModelMapUpdate(ApiModel):
    gemini: ProviderModels | None = None
    groq: ProviderModels | None = None
    mock: ProviderModels | None = None


TokenBudgets = dict[
    Annotated[str, StringConstraints(pattern=r"^(gemini|groq|mock)(/.+)?$", max_length=210)],
    Annotated[int, Field(ge=0, le=200_000)],
]


class AiSettings(ApiModel):
    provider: ProviderName | None = Field(description="Active provider; None disables AI")
    models: ProviderModelMap
    timeout_s: float = Field(gt=0, le=600)
    max_retries: int = Field(ge=0, le=10)
    context_token_budget: int = Field(gt=0, le=200_000)
    context_token_budgets: TokenBudgets = Field(
        default_factory=dict,
        description="Input-token budgets per 'provider' or 'provider/model id'; the most "
        "specific one wins over context_token_budget",
    )


class EmbeddingSettings(ApiModel):
    provider: EmbeddingProviderName
    model: str
    fallback_model: str = Field(description="Used if the default cannot be downloaded/loaded")


class LimitSettings(ApiModel):
    max_file_size_bytes: int = Field(gt=0)
    max_files: int = Field(gt=0)
    max_total_text_bytes: int = Field(gt=0)
    clone_max_pack_bytes: int = Field(gt=0)


class ImportSettings(ApiModel):
    host_allowlist: list[str] = Field(min_length=1)


class GitSettings(ApiModel):
    max_commits: int = Field(gt=0)


class SearchSettings(ApiModel):
    default_mode: SearchMode
    exclude_secrets_from_search: bool


class ArchitectureSettings(ApiModel):
    group_depth: int = Field(ge=1, le=5, description="Directory depth for subsystem grouping")


class Settings(ApiModel):
    ai: AiSettings
    embeddings: EmbeddingSettings
    limits: LimitSettings
    imports: ImportSettings
    git: GitSettings
    search: SearchSettings
    architecture: ArchitectureSettings


class AiSettingsUpdate(ApiModel):
    provider: ProviderName | None = None
    disable_provider: bool | None = Field(
        default=None, description="Clear the active provider, taking precedence over provider"
    )
    models: ProviderModelMapUpdate | None = None
    timeout_s: float | None = Field(default=None, gt=0, le=600)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    context_token_budget: int | None = Field(default=None, gt=0, le=200_000)
    context_token_budgets: TokenBudgets | None = Field(
        default=None,
        description="Merged into the stored budgets; 0 removes an entry's own limit, so the "
        "next less specific budget applies",
    )


class EmbeddingSettingsUpdate(ApiModel):
    provider: EmbeddingProviderName | None = None
    model: str | None = None
    fallback_model: str | None = None


class LimitSettingsUpdate(ApiModel):
    max_file_size_bytes: int | None = Field(default=None, gt=0)
    max_files: int | None = Field(default=None, gt=0)
    max_total_text_bytes: int | None = Field(default=None, gt=0)
    clone_max_pack_bytes: int | None = Field(default=None, gt=0)


class ImportSettingsUpdate(ApiModel):
    host_allowlist: list[str] | None = Field(default=None, min_length=1)


class GitSettingsUpdate(ApiModel):
    max_commits: int | None = Field(default=None, gt=0)


class SearchSettingsUpdate(ApiModel):
    default_mode: SearchMode | None = None
    exclude_secrets_from_search: bool | None = None


class ArchitectureSettingsUpdate(ApiModel):
    group_depth: int | None = Field(default=None, ge=1, le=5)


class SettingsUpdate(ApiModel):
    """Partial update; omitted sections/fields keep their value. Never accepts secrets."""

    ai: AiSettingsUpdate | None = None
    embeddings: EmbeddingSettingsUpdate | None = None
    limits: LimitSettingsUpdate | None = None
    imports: ImportSettingsUpdate | None = None
    git: GitSettingsUpdate | None = None
    search: SearchSettingsUpdate | None = None
    architecture: ArchitectureSettingsUpdate | None = None


class ModelOption(ApiModel):
    id: str
    free_tier: bool = Field(description="On the curated list of models usable with a free key")
    available: bool | None = Field(
        description="Listed by the provider for this key; None when it could not be asked"
    )
    context_token_budget: int = Field(description="Input tokens CodeAtlas sends at most")


class ProviderInfo(ApiModel):
    name: ProviderName
    configured: bool = Field(description="A key is present (env or keyring); the key never is")
    key_source: str | None = Field(description="'env' or 'keyring'; None if not configured")
    models: list[str]
    default_model: str
    supports_embeddings: bool
    supports_structured_output: bool
    available_models: list[ModelOption] = Field(
        default_factory=list,
        description="Choices for the model dropdown: free-tier models first, then any other "
        "model currently selected",
    )
    models_source: Literal["live", "static"] = Field(
        default="static",
        description="'live': checked against the provider's models API; 'static': the "
        "built-in list, because there is no key or the API did not answer",
    )
    models_error: str | None = Field(default=None, description="Why the live list is missing")
    data_notice: str = Field(
        default="", description="What happens to sent excerpts; show it before asking consent"
    )


class EmbeddingProviderInfo(ApiModel):
    name: EmbeddingProviderName
    available: bool
    models: list[str]
    external: bool = Field(description="Sends text off-machine; requires consent")


class ProvidersResponse(ApiModel):
    providers: list[ProviderInfo]
    embeddings: list[EmbeddingProviderInfo]
    active_provider: ProviderName | None


class LanguageFeatures(ApiModel):
    symbols: FeatureSupport
    imports: FeatureSupport
    calls: FeatureSupport
    inheritance: FeatureSupport
    endpoints: FeatureSupport
    tests_mapping: FeatureSupport
    chunking: FeatureSupport
    keyword_search: FeatureSupport
    semantic_search: FeatureSupport


class LanguageSupport(ApiModel):
    language: str
    tier: Tier
    extensions: list[str]
    filenames: list[str]
    features: LanguageFeatures
    notes: list[str]


class LanguagesResponse(ApiModel):
    """Generated from the resolver registry so it cannot drift from code."""

    languages: list[LanguageSupport]


class UsageTotals(ApiModel):
    requests: int
    cached_requests: int
    failed_requests: int
    input_tokens: int
    unknown_embedding_input_requests: int = 0
    output_tokens: int
    avg_latency_ms: float | None


class UsageByRepo(UsageTotals):
    repo_id: str | None
    repo_name: str | None


class UsageByProvider(UsageTotals):
    provider: str
    model: str


class UsageByDay(UsageTotals):
    day: date
    provider: str


class UsageResponse(ApiModel):
    since: date | None
    totals: UsageTotals
    by_repo: list[UsageByRepo]
    by_provider: list[UsageByProvider]
    by_day: list[UsageByDay]
