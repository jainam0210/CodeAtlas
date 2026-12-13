"""Shared API types: enums, base model, citations, grounded answers, evidence, paging.

The ``Literal`` enums below mirror the SQL ``CHECK`` constraints in
``codeatlas/store/migrations``; ``tests/test_models.py`` asserts they stay identical.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from codeatlas.config import REPO_ID_PATTERN

# ---------------------------------------------------------------------------------------
# Enumerations (mirrors of SQL CHECK constraints, SPEC §4)
# ---------------------------------------------------------------------------------------
type SourceKind = Literal["url", "local"]
type RepoStatus = Literal["new", "indexing", "ready", "error"]
type RunKind = Literal["full", "incremental"]
type JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
type JobPhase = Literal["clone", "discover", "parse", "resolve", "analyze", "chunk", "embed", "git"]
type Tier = Literal["deep", "standard", "basic"]
type ParseStatus = Literal["ok", "partial", "error", "skipped"]
type SymbolKind = Literal[
    "module",
    "class",
    "interface",
    "struct",
    "enum",
    "trait",
    "function",
    "method",
    "variable",
    "constant",
    "type",
    "endpoint",
]
type EdgeType = Literal[
    "imports",
    "calls",
    "inherits",
    "implements",
    "defines",
    "references",
    "depends_on",
    "tests",
    "routes_to",
]
type NodeKind = Literal["file", "symbol", "external"]
type Confidence = Literal["confirmed", "inferred", "unresolved"]
type ChangeType = Literal["A", "M", "D", "R", "C", "T"]
type ProgressKind = Literal["stage", "quiz", "exercise", "interview"]
type ProgressStatus = Literal[
    "not_started", "in_progress", "completed", "correct", "incorrect", "rated"
]
type AiUsageStatus = Literal["ok", "error", "rate_limited", "timeout", "invalid_output"]

# API-only enumerations
type ProviderName = Literal["gemini", "groq", "mock"]
type EmbeddingProviderName = Literal["local", "gemini"]
type SearchMode = Literal["keyword", "symbol", "semantic", "hybrid", "hybrid_graph"]
type Level = Literal["beginner", "technical"]
type Direction = Literal["in", "out", "both"]
type ClaimKind = Literal["repository", "general"]
type ClaimValidation = Literal[
    "supported", "weakly_supported", "unsupported", "unverified", "general"
]
type AiStatus = Literal[
    "not_requested",  # caller did not ask for AI content
    "ready",  # AI content present (fresh or cached)
    "no_consent",  # repos.ai_consent is false
    "no_provider",  # no provider has a key configured
    "insufficient_evidence",  # the model reported the source does not establish it
    "quota_exhausted",  # provider free-tier quota hit
    "error",  # provider/validation failure; see ai_error
]
type FeatureSupport = Literal["full", "partial", "none"]

RepoId = Annotated[str, StringConstraints(pattern=REPO_ID_PATTERN)]
#: Graph node id: ``file:<id>``, ``symbol:<id>``, ``external:<id>``, ``package:<dir>``,
#: ``subsystem:<name>`` or ``layer:<name>``.
NodeId = Annotated[
    str,
    StringConstraints(
        pattern=r"^(file|symbol|external|package|subsystem|layer):.+$", max_length=1024
    ),
]
RepoPath = Annotated[str, StringConstraints(min_length=1, max_length=4096)]
"""Repo-relative POSIX path. Server-side validation rejects absolute paths, ``..`` and NUL."""


class ApiModel(BaseModel):
    """Base for all API models: unknown fields are rejected, defaults are required in output."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


# ---------------------------------------------------------------------------------------
# Errors (RFC 7807)
# ---------------------------------------------------------------------------------------
class Problem(ApiModel):
    """RFC 7807 problem details. ``detail`` is always user-readable."""

    model_config = ConfigDict(extra="allow", json_schema_serialization_defaults_required=True)

    type: str = Field(default="about:blank", description="URI identifying the problem type")
    title: str
    status: int
    detail: str
    instance: str | None = None


# ---------------------------------------------------------------------------------------
# Source locations, citations and grounded answers (SPEC §11.4, §11.5)
# ---------------------------------------------------------------------------------------
class Evidence(ApiModel):
    """Where a deterministic detection came from."""

    path: str
    line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)
    excerpt: str | None = Field(default=None, description="Short source text, rendered as text")


class SymbolRef(ApiModel):
    id: int
    name: str
    qualified_name: str
    kind: SymbolKind
    path: str
    start_line: int
    end_line: int


# Citation, Claim, ValidationStats and GroundedAnswer appear in requests (saving an answer)
# and responses, so they declare no defaults: that keeps a single OpenAPI schema per model
# instead of separate -Input/-Output variants.
class Citation(ApiModel):
    """A validated pointer from an AI claim to indexed source."""

    id: str = Field(description="Context excerpt id, e.g. C3")
    path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    symbol: str | None = Field(description="Qualified name of the enclosing symbol")
    commit: str | None = Field(description="Indexed commit, None for non-git repos")


class Claim(ApiModel):
    text: str
    kind: ClaimKind
    citations: list[Citation]
    validation: ClaimValidation
    validation_notes: list[str] = Field(
        description="Why a claim was flagged, e.g. removed unknown ids"
    )


class ValidationStats(ApiModel):
    """Citation-validator counts for one answer (stored for SPEC §18.5)."""

    claims: int
    supported: int
    weakly_supported: int
    unsupported: int
    unverified: int
    general: int
    removed_citation_ids: list[str]


class GroundedAnswer(ApiModel):
    """Validated AI answer. Shared by ask, explain, overview/architecture interpretation,
    learning walkthroughs, AI quiz explanations and interview answers."""

    answer_markdown: str = Field(description="Untrusted model output; render sanitized")
    claims: list[Claim]
    insufficient_evidence: bool
    missing: str | None = Field(description="What the source does not establish")
    followups: list[str]
    searched: list[str] = Field(
        description="Human-readable description of what was retrieved (queries, files)"
    )
    citations: list[Citation] = Field(description="All valid citations, deduplicated")
    provider: str
    model: str
    cached: bool
    validation: ValidationStats


class LineRange(ApiModel):
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


class PageInfo(ApiModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)


class ConfidenceCounts(ApiModel):
    confirmed: int = Field(ge=0)
    inferred: int = Field(ge=0)
    unresolved: int = Field(ge=0)
