"""Markdown/JSON export (SPEC §14, §15 Export).

A Markdown export is returned as ``text/markdown``. A JSON export is an
``ExportEnvelope`` whose ``payload`` is the same model the matching GET endpoint
returns, so exported data never drifts from the API. ``normalized`` is the form used
by ``evals/`` and the §9.4 incremental-equals-full invariant.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from codeatlas.server.models.ai import SavedAnswer
from codeatlas.server.models.common import ApiModel, Confidence, EdgeType, SymbolKind
from codeatlas.server.models.graph import GraphResponse
from codeatlas.server.models.learning import InterviewResponse, LearningResponse
from codeatlas.server.models.overview import ArchitectureResponse, OverviewResponse

type ExportKind = Literal[
    "overview",
    "architecture",
    "dependencies",
    "learning",
    "interview",
    "saved_answers",
    "normalized",
]
type ExportFormat = Literal["md", "json"]
EXPORT_SCHEMA_VERSION = 1


class NormalizedSymbol(ApiModel):
    path: str
    qualified_name: str
    kind: SymbolKind
    start_line: int
    start_col: int
    end_line: int
    end_col: int


class NormalizedEdge(ApiModel):
    type: EdgeType
    src: str = Field(description="Qualified name of the source symbol, or the file path")
    dst: str = Field(description="Qualified name / path / external name, or dst_name")
    confidence: Confidence


class NormalizedIndex(ApiModel):
    """Sorted per SPEC §9.4: symbols by (path, qualified_name, kind, span); edges by
    (type, src, dst, confidence)."""

    symbols: list[NormalizedSymbol]
    edges: list[NormalizedEdge]


class _EnvelopeBase(ApiModel):
    schema_version: int = EXPORT_SCHEMA_VERSION
    repo_id: str
    repo_name: str
    commit: str | None
    generated_at: datetime
    codeatlas_version: str


class OverviewExport(_EnvelopeBase):
    kind: Literal["overview"]
    payload: OverviewResponse


class ArchitectureExport(_EnvelopeBase):
    kind: Literal["architecture"]
    payload: ArchitectureResponse


class DependenciesExport(_EnvelopeBase):
    kind: Literal["dependencies"]
    payload: GraphResponse = Field(description="Full file-level graph (no node cap)")


class LearningExport(_EnvelopeBase):
    kind: Literal["learning"]
    payload: LearningResponse


class InterviewExport(_EnvelopeBase):
    kind: Literal["interview"]
    payload: InterviewResponse


class SavedAnswersExport(_EnvelopeBase):
    kind: Literal["saved_answers"]
    payload: list[SavedAnswer]


class NormalizedExport(_EnvelopeBase):
    kind: Literal["normalized"]
    payload: NormalizedIndex


ExportEnvelope = Annotated[
    OverviewExport
    | ArchitectureExport
    | DependenciesExport
    | LearningExport
    | InterviewExport
    | SavedAnswersExport
    | NormalizedExport,
    Field(discriminator="kind"),
]
