"""Git insights: change frequency, never productivity (SPEC §8, §15 git)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field

from codeatlas.server.models.common import ApiModel, ChangeType, PageInfo


class Hotspot(ApiModel):
    path: str
    commits_12m: int = Field(description="Commits touching the file in the last 12 months")
    commits_total: int
    loc: int
    symbols: int
    churn_norm: float
    size_norm: float
    score: float = Field(description="churn_norm * size_norm")
    last_modified: datetime | None


class HotspotList(ApiModel):
    items: list[Hotspot]
    window_months: int
    commits_analyzed: int
    history_truncated: bool = Field(description="True when max_commits limited the history")


class CommitInfo(ApiModel):
    sha: str
    committed_at: datetime
    subject: str = Field(description="Untrusted text; render as text")
    files_changed: int
    added: int | None = Field(default=None, description="Lines added (for a path: in that file)")
    deleted: int | None = None
    change_type: ChangeType | None = None
    old_path: str | None = None


class FileGitStats(ApiModel):
    path: str
    commits: int
    lines_added: int
    lines_deleted: int
    first_seen: datetime | None
    last_modified: datetime | None
    distinct_authors: int = Field(description="Count only; no names, no scoring")
    line_counts_complete: bool = Field(
        default=True,
        description="False when some commits were read without line counts, so lines_added "
        "and lines_deleted are lower bounds (0 may mean unknown)",
    )


class CommitPage(PageInfo):
    path: str | None = Field(description="None = repository-wide history")
    stats: FileGitStats | None
    items: list[CommitInfo]


class CochangePair(ApiModel):
    path: str
    other: str
    support: int = Field(description="Commits touching both (≤ 30 files per commit)")
    confidence: float = Field(description="P(other changes | path changes)")
    reverse_confidence: float


class CochangeList(ApiModel):
    path: str | None
    items: list[CochangePair]
    min_support: int


class ActivityWeek(ApiModel):
    week_start: date
    commits: int
    files_changed: int


class ActivityResponse(ApiModel):
    weeks: list[ActivityWeek]
    first_commit: datetime | None
    last_commit: datetime | None
    total_commits: int
