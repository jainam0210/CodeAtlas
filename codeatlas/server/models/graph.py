"""Graphs, call paths, call graphs and metrics (SPEC §7.1-§7.3, §7.7, §15 Graph)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from codeatlas.server.models.common import (
    ApiModel,
    Confidence,
    ConfidenceCounts,
    EdgeType,
    NodeId,
)

type GraphView = Literal["file", "symbol", "package", "architecture"]
type GraphNodeKind = Literal["file", "symbol", "external", "package", "subsystem", "layer"]


class NodeMetrics(ApiModel):
    pagerank: float | None = None
    betweenness: float | None = None
    in_degree: int | None = None
    out_degree: int | None = None
    scc_id: int | None = Field(default=None, description="Set when the node is in a cycle")


class GraphNode(ApiModel):
    id: NodeId
    kind: GraphNodeKind
    label: str
    parent: NodeId | None = Field(default=None, description="Compound parent (package view)")
    path: str | None = None
    language: str | None = None
    symbol_kind: str | None = None
    start_line: int | None = None
    is_test: bool = False
    is_entry_point: bool = False
    metrics: NodeMetrics
    unresolved_out: int = Field(default=0, description="Unresolved outgoing edges")


class GraphEdge(ApiModel):
    id: str
    source: NodeId
    target: NodeId
    type: EdgeType
    confidence: Confidence = Field(description="Best confidence among aggregated edges")
    count: int = Field(ge=1, description="Aggregated underlying edges")
    confidence_counts: ConfidenceCounts
    line: int | None = Field(default=None, description="Source line when not aggregated")


class GraphResponse(ApiModel):
    view: GraphView
    focus: NodeId | None
    depth: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool
    total_nodes: int = Field(description="Nodes matching the query before max_nodes")
    total_edges: int
    commit: str | None


class PathEdge(ApiModel):
    source: NodeId
    target: NodeId
    source_label: str
    target_label: str
    type: EdgeType
    confidence: Confidence
    path: str | None = Field(description="File containing the call site")
    line: int | None


class CallPath(ApiModel):
    edges: list[PathEdge]
    confidence: Confidence = Field(description="Weakest edge on the path")
    length: int


class UnresolvedAtNode(ApiModel):
    node: NodeId
    label: str
    count: int
    examples: list[str] = Field(description="Callee expressions that could not be resolved")


class CallPathsResponse(ApiModel):
    source: NodeId
    target: NodeId
    paths: list[CallPath]
    unresolved: list[UnresolvedAtNode]
    note: str = Field(description="Static call graph — not a runtime trace")


class CallGraphResponse(ApiModel):
    entry: NodeId
    depth: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool
    unresolved: list[UnresolvedAtNode]
    note: str


class RankedNode(ApiModel):
    id: NodeId
    label: str
    path: str | None
    value: float


class Cycle(ApiModel):
    id: int
    size: int
    members: list[NodeId]
    labels: list[str]


class MetricsResponse(ApiModel):
    file_pagerank: list[RankedNode]
    symbol_pagerank: list[RankedNode]
    file_betweenness: list[RankedNode]
    symbol_betweenness: list[RankedNode]
    betweenness_sampled: bool = Field(description="True when k=200 sampling was used")
    in_degree: list[RankedNode]
    out_degree: list[RankedNode]
    file_cycles: list[Cycle]
    symbol_cycles: list[Cycle]
    condensation_depth: int
    node_count: int
    edge_count: int
    edge_confidence_counts: ConfidenceCounts
