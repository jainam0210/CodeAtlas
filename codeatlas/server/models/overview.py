"""Repository overview and architecture (SPEC §7.4, §7.5, §12, §15 Overview/arch)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from codeatlas.server.models.common import (
    AiStatus,
    ApiModel,
    Citation,
    Evidence,
    GroundedAnswer,
    NodeId,
    Tier,
)

type EntryPointKind = Literal[
    "python_main",
    "project_script",
    "package_bin",
    "package_main",
    "package_start",
    "go_main",
    "jvm_main",
    "rust_main",
    "rust_bin",
    "dockerfile",
    "other",
]
type LayerName = Literal[
    "interface", "domain", "persistence", "integration", "shared", "tests", "other"
]
type ConfidenceWord = Literal["likely", "possible"]


class LanguageBreakdown(ApiModel):
    language: str
    tier: Tier
    files: int
    loc: int
    bytes: int
    share: float = Field(description="Fraction of indexed LOC")


class Framework(ApiModel):
    name: str
    category: str = Field(description="web, orm, testing, cli, ui, http-client, ...")
    version_spec: str | None
    evidence: list[Evidence]


class StructureEntry(ApiModel):
    path: str
    kind: Literal["dir", "file"]
    files: int
    children: list[StructureEntry]


class ModuleRank(ApiModel):
    id: NodeId
    name: str
    files: int
    pagerank: float
    layer: LayerName | None


class ImportantFile(ApiModel):
    path: str
    reasons: list[str] = Field(description="e.g. high PageRank, entry point, defines endpoints")
    pagerank: float | None


class EntryPoint(ApiModel):
    kind: EntryPointKind
    label: str
    command: str | None = Field(description="Declared command text; never executed")
    evidence: Evidence
    target: Evidence | None = None


class EndpointInfo(ApiModel):
    id: int
    framework: str
    method: str
    path: str
    handler: NodeId | None
    handler_label: str | None
    evidence: Evidence


class ExternalDependency(ApiModel):
    name: str
    ecosystem: str
    category: str | None = Field(description="db-driver, http-client, cloud-sdk, queue, ...")
    version_spec: str | None
    importers: int = Field(description="Files with imports edges to this external")
    declaration_scopes: list[str] | None = None
    evidence: list[Evidence]


class BuildInstruction(ApiModel):
    source: Literal["readme", "manifest_script", "makefile_target"]
    title: str
    text: str = Field(description="Shown as text, never executed")
    evidence: Evidence


class CycleSummary(ApiModel):
    size: int
    members: list[str]


class StartingPoint(ApiModel):
    path: str
    reason: str


class ExtractedOverview(ApiModel):
    """Deterministic facts, labelled 'Extracted from the repository'."""

    description: str | None = Field(description="README first paragraph, plain text")
    description_evidence: Evidence | None
    languages: list[LanguageBreakdown]
    frameworks: list[Framework]
    structure: list[StructureEntry] = Field(description="Top two levels")
    major_modules: list[ModuleRank]
    important_files: list[ImportantFile]
    entry_points: list[EntryPoint]
    endpoints: list[EndpointInfo]
    config_files: list[str]
    external_dependencies: list[ExternalDependency]
    test_directories: list[str]
    build_instructions: list[BuildInstruction]
    cycles: list[CycleSummary]
    starting_points: list[StartingPoint]
    changed_evidence_files: list[str] | None = None


class InterpretationItem(ApiModel):
    title: str
    text: str
    confidence: ConfidenceWord
    citations: list[Citation]
    supported: bool | None = None


class AIInterpretation(ApiModel):
    """Optional AI section, labelled 'AI interpretation'. Cached per index revision."""

    purpose: InterpretationItem | None
    architectural_style: InterpretationItem | None
    patterns: list[InterpretationItem]
    not_enough_evidence: list[str] = Field(description="Aspects the source did not establish")
    answer: GroundedAnswer


class OverviewResponse(ApiModel):
    repo_id: str
    commit: str | None
    extracted: ExtractedOverview
    ai_status: AiStatus
    ai_error: str | None = None
    ai: AIInterpretation | None


class Subsystem(ApiModel):
    id: NodeId
    name: str
    path: str
    files: int
    loc: int
    layer: LayerName
    layer_evidence: str = Field(description="Why this layer hint was chosen")
    pagerank: float
    depth: int = Field(description="Condensation-DAG depth")
    depends_on: list[NodeId]


class Layer(ApiModel):
    name: LayerName
    order: int
    subsystems: list[NodeId]


class LayerViolation(ApiModel):
    """An observation, not an error: a lower layer importing a higher one."""

    source: NodeId
    target: NodeId
    source_layer: LayerName
    target_layer: LayerName
    edge_count: int
    examples: list[Evidence]


class IntegrationGroup(ApiModel):
    category: str = Field(description="db-driver, http-client, cloud-sdk, queue, ...")
    externals: list[str]
    used_by: list[NodeId]


class ArchitectureResponse(ApiModel):
    repo_id: str
    commit: str | None
    group_depth: int
    subsystems: list[Subsystem]
    layers: list[Layer]
    violations: list[LayerViolation]
    integrations: list[IntegrationGroup]
    cycles: list[CycleSummary]
    ai_status: AiStatus
    ai_error: str | None = None
    ai: AIInterpretation | None = Field(description="Shown as 'inferred interpretation'")
