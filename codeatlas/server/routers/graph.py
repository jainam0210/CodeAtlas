"""Graphs, call paths, metrics and impact (SPEC §7)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Query, Request

from codeatlas.graph import impact as impact_mod
from codeatlas.graph.architecture import UnknownFocusError, architecture, architecture_graph
from codeatlas.graph.views import metrics, scoped_graph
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
from codeatlas.server.problems import ProblemError
from codeatlas.server.routers.params import NODE_ID_PATTERN, REPO_PROBLEMS, RepoIdPath, api_router
from codeatlas.server.services import app_db, graph_for, index_db, require_node, services
from codeatlas.store import app_store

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
        Query(
            pattern=NODE_ID_PATTERN,
            max_length=1024,
            description="Center node, e.g. file:12; in the architecture view "
            "subsystem:<name> or layer:<name>",
        ),
    ] = None,
    depth: Annotated[int, Query(ge=1, le=4)] = 1,
    direction: Direction = "both",
    node_types: Annotated[list[GraphNodeKind] | None, Query(description="Repeatable")] = None,
    edge_types: Annotated[list[EdgeType] | None, Query(description="Repeatable")] = None,
    min_confidence: Confidence = "inferred",
    max_nodes: Annotated[int, Query(ge=1, le=2000)] = 300,
    group_depth: Annotated[
        int | None,
        Query(
            ge=1,
            le=5,
            description="Architecture view only: directory depth for subsystem grouping. "
            "Omitted = settings.architecture.group_depth",
        ),
    ] = None,
    *,
    request: Request,
) -> GraphResponse:
    with index_db(request, repo_id) as (repo, _, db_path):
        graph = graph_for(db_path)
    if view == "architecture":
        if group_depth is None:
            with app_db(request) as conn:
                group_depth = app_store.get_settings(conn, services(request).config)[
                    "architecture"
                ]["group_depth"]
        if focus is not None and not focus.startswith(("subsystem:", "layer:")):
            raise ProblemError(
                422,
                "The architecture view focuses on a subsystem:<name> or layer:<name> node.",
                slug="invalid-focus",
            )
        arch = architecture(graph, repo_id=repo.id, group_depth=group_depth)
        try:
            return architecture_graph(
                graph,
                arch,
                min_confidence=min_confidence,
                max_nodes=max_nodes,
                focus=focus,
                depth=depth,
                direction=direction,
            )
        except UnknownFocusError as exc:
            raise ProblemError(
                404,
                f"Node {focus!r} is not a subsystem or layer at grouping depth {group_depth}.",
                slug="node-not-found",
            ) from exc
    if focus is not None and not focus.startswith("package:"):
        require_node(graph, focus, ("file", "symbol", "external"))
    return scoped_graph(
        graph,
        view=view,
        focus=focus,
        depth=depth,
        direction=direction,
        node_types=list(node_types) if node_types else None,
        edge_types=list(edge_types) if edge_types else None,
        min_confidence=min_confidence,
        max_nodes=max_nodes,
    )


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
    *,
    request: Request,
) -> CallPathsResponse:
    with index_db(request, repo_id) as (_, _, db_path):
        graph = graph_for(db_path)
    require_node(graph, from_, ("symbol",))
    require_node(graph, to, ("symbol",))
    return impact_mod.callpaths(
        graph, source=from_, target=to, k=k, max_depth=max_depth, min_confidence=min_confidence
    )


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
    *,
    request: Request,
) -> CallGraphResponse:
    with index_db(request, repo_id) as (_, _, db_path):
        graph = graph_for(db_path)
    require_node(graph, entry, ("symbol",))
    return impact_mod.callgraph(
        graph, entry=entry, depth=depth, min_confidence=min_confidence, max_nodes=max_nodes
    )


@router.get(
    "/repos/{repo_id}/metrics",
    responses=REPO_PROBLEMS,
    summary="PageRank, betweenness, degrees, cycles, condensation depth",
)
def get_metrics(
    repo_id: RepoIdPath,
    limit: Annotated[int, Query(ge=1, le=200, description="Top-N per ranking")] = 25,
    *,
    request: Request,
) -> MetricsResponse:
    with index_db(request, repo_id) as (_, _, db_path):
        graph = graph_for(db_path)
    return metrics(graph, limit)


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
    *,
    request: Request,
) -> ImpactResponse:
    with app_db(request) as conn:
        group_depth = app_store.get_settings(conn, services(request).config)["architecture"][
            "group_depth"
        ]
    with index_db(request, repo_id) as (_, conn, db_path):
        graph = graph_for(db_path)
        require_node(graph, target, ("file", "symbol"))
        return impact_mod.impact(
            graph,
            conn,
            target=target,
            depth=depth,
            edge_types=list(edge_types) if edge_types else None,
            min_confidence=min_confidence,
            max_nodes=max_nodes,
            group_depth=group_depth,
        )
