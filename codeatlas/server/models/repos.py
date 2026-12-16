"""Repository registry and indexing jobs (SPEC §5.1, §9.3, §15 Repos & jobs)."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from codeatlas.server.models.ai import ConsentStatus
from codeatlas.server.models.common import (
    ApiModel,
    JobPhase,
    JobStatus,
    Problem,
    RepoId,
    RepoStatus,
    RunKind,
    SourceKind,
    Tier,
)


class CreateRepoRequest(ApiModel):
    """Import a repository from an https URL or a local directory. Exactly one of
    ``url`` / ``path`` is required."""

    url: str | None = Field(
        default=None,
        max_length=2048,
        description="https URL on an allowlisted host; /tree/<branch> selects the branch",
    )
    path: str | None = Field(default=None, max_length=4096, description="Local directory")
    branch: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _exactly_one_source(self) -> Self:
        if (self.url is None) == (self.path is None):
            raise ValueError("provide exactly one of 'url' or 'path'")
        if self.path is not None and self.branch is not None:
            raise ValueError("'branch' applies to URL imports only; local paths are read as-is")
        return self


class LanguageStat(ApiModel):
    language: str
    tier: Tier
    files: int
    loc: int
    bytes: int


class RepoStats(ApiModel):
    files: int
    files_skipped: int
    loc: int
    bytes: int
    symbols: int
    edges: int
    edges_unresolved: int
    endpoints: int
    chunks: int
    embedded_chunks: int
    commits: int
    languages: list[LanguageStat]


class RepoCapabilities(ApiModel):
    git: bool = Field(description="Git history features are available")
    git_reason: str | None = Field(
        default=None, description="Why git features are hidden, e.g. not a git repository"
    )
    semantic_search: bool = Field(description="Embeddings exist for the active model")
    semantic_reason: str | None = None
    git_last_commit: str | None = None


class RepoSummary(ApiModel):
    id: RepoId
    name: str
    source_kind: SourceKind
    source: str = Field(description="Normalized URL (no credentials) or resolved local path")
    branch: str | None
    default_branch: str | None
    head_commit: str | None
    status: RepoStatus
    error: str | None
    created_at: datetime
    updated_at: datetime


class IndexRunSummary(ApiModel):
    id: int
    kind: RunKind
    status: JobStatus
    started_at: datetime
    finished_at: datetime | None
    commit: str | None
    files_added: int
    files_modified: int
    files_deleted: int
    files_renamed: int
    duration_ms: int | None
    peak_rss_mb: float | None
    peak_process_tree_rss_mb: float | None = None
    error: str | None


class RepoDetail(RepoSummary):
    local_path: str
    ai_consent: bool = Field(
        description="AI requests pass the consent gate now: consent was given for the active "
        "provider (any provider while none is selected)"
    )
    ai_consent_status: ConsentStatus
    stats: RepoStats | None = Field(description="None until the first index run succeeds")
    capabilities: RepoCapabilities
    last_run: IndexRunSummary | None
    active_job_id: int | None = Field(description="Running/queued job for this repo, if any")


class JobProgress(ApiModel):
    phase: JobPhase | None
    done: int = Field(ge=0)
    total: int | None = Field(ge=0, description="None while the total is unknown")


class FileError(ApiModel):
    path: str
    phase: JobPhase
    message: str


class Job(ApiModel):
    """An indexing job. ``id`` is the ``index_runs`` row id."""

    id: int
    repo_id: RepoId
    kind: RunKind
    status: JobStatus
    phase: JobPhase | None
    phases: list[JobPhase] = Field(description="Phases this job will run, in order")
    progress: JobProgress
    errors: list[FileError]
    started_at: datetime
    finished_at: datetime | None
    commit: str | None
    files_added: int
    files_modified: int
    files_deleted: int
    files_renamed: int
    duration_ms: int | None
    peak_rss_mb: float | None
    peak_process_tree_rss_mb: float | None = None
    error: str | None


class CreateRepoResponse(ApiModel):
    repo: RepoSummary
    job: Job


class RefreshResponse(ApiModel):
    job: Job


class CodespaceRoute(ApiModel):
    """A supported alternative when a Codespace URL is submitted (SPEC D6)."""

    title: str
    description: str
    example: str | None = None


class ImportProblem(Problem):
    """Problem returned when an import is rejected (422). Codespace URLs carry ``routes``
    describing the supported alternatives; a duplicate import (409) carries ``repo_id``."""

    routes: list[CodespaceRoute] | None = None
    repo_id: str | None = Field(default=None, description="Existing repository (409)")
