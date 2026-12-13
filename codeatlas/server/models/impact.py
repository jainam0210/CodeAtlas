"""Potential impact analysis (SPEC §7.6, §15 Impact)."""

from __future__ import annotations

from pydantic import Field

from codeatlas.server.models.common import ApiModel, Confidence, EdgeType, NodeId
from codeatlas.server.models.graph import PathEdge


class ImpactTarget(ApiModel):
    id: NodeId
    label: str
    kind: str
    path: str | None


class ImpactedNode(ApiModel):
    id: NodeId
    label: str
    kind: str = Field(description="file or symbol")
    path: str | None
    depth: int = Field(ge=1)
    path_edges: list[PathEdge] = Field(description="Shortest dependency path back to the target")
    path_confidence: Confidence = Field(description="Weakest edge on the path")
    reason: str = Field(description='e.g. "imports X which calls Y"')
    score: float = Field(description="confidence_weight * 0.7^(depth-1) * edge_type_weight")
    is_test: bool


class ModuleGroup(ApiModel):
    """Impacted nodes grouped by module/subsystem."""

    name: str
    node_ids: list[NodeId]
    max_score: float


class AffectedEndpoint(ApiModel):
    endpoint_id: int
    method: str
    path: str
    framework: str
    handler: NodeId | None
    handler_label: str | None
    file: str
    line: int
    depth: int


class RelatedTest(ApiModel):
    path: str
    covers: list[str] = Field(description="Impacted files this test has tests-edges into")
    confidence: Confidence


class CochangeSignal(ApiModel):
    """Shown separately; never alters the dependency set (SPEC §7.6)."""

    path: str
    support: int
    confidence: float = Field(description="P(path changes | target changes)")
    in_dependency_set: bool


class ImpactResponse(ApiModel):
    target: ImpactTarget
    depth: int
    edge_types: list[EdgeType]
    min_confidence: Confidence
    direct: list[ImpactedNode]
    transitive: list[ImpactedNode]
    related_modules: list[ModuleGroup]
    affected_endpoints: list[AffectedEndpoint]
    related_tests: list[RelatedTest]
    cochange: list[CochangeSignal]
    cycle_warning: str | None = Field(description="Set when the target is in a dependency cycle")
    truncated: bool
    limits_note: str = Field(description="Static-analysis limits shown under 'Potential impact'")
    commit: str | None
