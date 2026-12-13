"""Graphs, call paths, metrics and impact (SPEC §7)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query

from codeatlas.server.models.common import Confidence, Direction, EdgeType
from codeatlas.server.models.graph import (
    CallGraphResponse,
    CallPathsResponse,
    GraphNodeKind,
    GraphResponse,
    GraphView,
    MetricsResponse,
)
from codeatlas.server.models.impact import ImpactResponse
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import NODE_ID_PATTERN, REPO_PROBLEMS, RepoIdPath, api_router

PHASE = "Phase 1"

router = api_router("graph")


@router.get(
    "/repos/{repo_id}/graph",
    responses=REPO_PROBLEMS,
    summary="Scoped subgraph; without focus, top nodes by PageRank",
)
def get_graph(
    repo_id: RepoIdPath,
    view: GraphView = "file",
    focus: Annotated[
        str | None,
        Query(pattern=NODE_ID_PATTERN, max_length=1024, description="Center node, e.g. file:12"),
    ] = None,
    depth: Annotated[int, Query(ge=1, le=4)] = 1,
    direction: Direction = "both",
    node_types: Annotated[list[GraphNodeKind] | None, Query(description="Repeatable")] = None,
    edge_types: Annotated[list[EdgeType] | None, Query(description="Repeatable")] = None,
    min_confidence: Confidence = "inferred",
    max_nodes: Annotated[int, Query(ge=1, le=2000)] = 300,
) -> GraphResponse:
    raise not_implemented("get_graph", PHASE)


@router.get(
    "/repos/{repo_id}/callpaths",
    responses=REPO_PROBLEMS,
    summary="Up to k shortest simple call paths (static call graph, not a runtime trace)",
)
def get_callpaths(
    repo_id: RepoIdPath,
    from_: Annotated[
        str,
        Query(alias="from", pattern=NODE_ID_PATTERN, max_length=1024, description="symbol:<id>"),
    ],
    to: Annotated[str, Query(pattern=NODE_ID_PATTERN, max_length=1024, description="symbol:<id>")],
    k: Annotated[int, Query(ge=1, le=20)] = 5,
    max_depth: Annotated[int, Query(ge=1, le=20)] = 10,
    min_confidence: Confidence = "inferred",
) -> CallPathsResponse:
    raise not_implemented("get_callpaths", PHASE)


@router.get(
    "/repos/{repo_id}/callgraph",
    responses=REPO_PROBLEMS,
    summary="BFS call tree from an entry point or endpoint handler",
)
def get_callgraph(
    repo_id: RepoIdPath,
    entry: Annotated[
        str, Query(pattern=NODE_ID_PATTERN, max_length=1024, description="symbol:<id>")
    ],
    depth: Annotated[int, Query(ge=1, le=10)] = 3,
    min_confidence: Confidence = "inferred",
    max_nodes: Annotated[int, Query(ge=1, le=2000)] = 300,
) -> CallGraphResponse:
    raise not_implemented("get_callgraph", PHASE)


@router.get(
    "/repos/{repo_id}/metrics",
    responses=REPO_PROBLEMS,
    summary="PageRank, betweenness, degrees, cycles, condensation depth",
)
def get_metrics(
    repo_id: RepoIdPath,
    limit: Annotated[int, Query(ge=1, le=200, description="Top-N per ranking")] = 25,
) -> MetricsResponse:
    raise not_implemented("get_metrics", PHASE)


@router.get(
    "/repos/{repo_id}/impact",
    responses=REPO_PROBLEMS,
    tags=["impact"],
    summary="Potential impact of changing a file or symbol (reverse dependencies)",
)
def get_impact(
    repo_id: RepoIdPath,
    target: Annotated[
        str,
        Query(pattern=NODE_ID_PATTERN, max_length=1024, description="file:<id> or symbol:<id>"),
    ],
    depth: Annotated[int, Query(ge=1, le=10)] = 5,
    edge_types: Annotated[
        list[EdgeType] | None,
        Query(description="Repeatable; default imports, calls, inherits, implements, references"),
    ] = None,
    min_confidence: Confidence = "inferred",
    max_nodes: Annotated[int, Query(ge=1, le=5000)] = 500,
) -> ImpactResponse:
    raise not_implemented("get_impact", PHASE)
