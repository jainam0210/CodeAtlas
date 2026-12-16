"""Graph views, scoped subgraphs and metrics (SPEC §7.1-§7.3)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import cast

from codeatlas.graph.model import FILE_EDGE_TYPES, SYMBOL_EDGE_TYPES, Edge, RepoGraph
from codeatlas.resolve.common import RANK
from codeatlas.server.models.common import Confidence, ConfidenceCounts, EdgeType
from codeatlas.server.models.graph import (
    Cycle,
    GraphEdge,
    GraphNode,
    GraphNodeKind,
    GraphResponse,
    GraphView,
    MetricsResponse,
    NodeMetrics,
    RankedNode,
)

CONF_ORDER: tuple[Confidence, ...] = ("confirmed", "inferred", "unresolved")


@dataclass(slots=True)
class Aggregate:
    source: str
    target: str
    type: EdgeType
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(CONF_ORDER, 0))
    line: int | None = None

    def add(self, confidence: str, line: int | None) -> None:
        self.counts[confidence] += 1
        self.line = line if sum(self.counts.values()) == 1 else None

    @property
    def best(self) -> Confidence:
        return next(c for c in CONF_ORDER if self.counts[c])

    def model(self) -> GraphEdge:
        return GraphEdge(
            id=f"{self.type}:{self.source}->{self.target}",
            source=self.source,
            target=self.target,
            type=self.type,
            confidence=self.best,
            count=sum(self.counts.values()),
            confidence_counts=ConfidenceCounts(**self.counts),
            line=self.line,
        )


def package_of(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else "."


def node_model(
    graph: RepoGraph, node_id: str, *, parent: str | None = None, label: str | None = None
) -> GraphNode:
    n = graph.nodes.get(node_id)
    pr = graph.pagerank("file").get(node_id) or graph.pagerank("symbol").get(node_id)
    if n is None:  # synthetic node (package/subsystem/layer)
        return GraphNode(
            id=node_id,
            kind=cast(GraphNodeKind, node_id.split(":", 1)[0]),
            label=label or node_id.split(":", 1)[1],
            parent=parent,
            metrics=NodeMetrics(),
        )
    which = "file" if n.kind == "file" else "symbol"
    scc = graph.scc_of(which).get(node_id)
    outs = graph.out_edges().get(node_id, [])
    ins = graph.in_edges().get(node_id, [])
    return GraphNode(
        id=node_id,
        kind=n.kind,
        label=label or (n.qualified_name if n.kind == "symbol" and n.qualified_name else n.label),
        parent=parent,
        path=n.path,
        language=n.language,
        symbol_kind=n.symbol_kind,
        start_line=n.start_line,
        is_test=n.is_test,
        is_entry_point=node_id in graph.entry_files(),
        metrics=NodeMetrics(
            pagerank=pr,
            in_degree=len(ins),
            out_degree=len(outs),
            scc_id=scc,
        ),
        unresolved_out=graph.unresolved_count(node_id),
    )


def _view_edges(
    graph: RepoGraph, view: str, edge_types: Iterable[str] | None, min_conf: str
) -> list[Edge]:
    allowed = (
        set(edge_types)
        if edge_types
        else set(FILE_EDGE_TYPES if view == "file" else SYMBOL_EDGE_TYPES)
    )
    floor = RANK[min_conf]
    out = []
    for e in graph.edges:
        if e.type not in allowed or RANK[e.confidence] < floor:
            continue
        if view == "file" and "symbol" in (graph.nodes[e.source].kind, graph.nodes[e.target].kind):
            continue
        out.append(e)
    return out


def bfs_order(
    adj_out: dict[str, set[str]],
    adj_in: dict[str, set[str]],
    focus: str,
    depth: int,
    direction: str,
) -> list[str]:
    order = [focus]
    seen = {focus}
    frontier = [focus]
    for _ in range(depth):
        nxt: list[str] = []
        for n in frontier:
            neigh: set[str] = set()
            if direction in ("out", "both"):
                neigh |= adj_out.get(n, set())
            if direction in ("in", "both"):
                neigh |= adj_in.get(n, set())
            for m in sorted(neigh):
                if m not in seen:
                    seen.add(m)
                    order.append(m)
                    nxt.append(m)
        frontier = nxt
    return order


def scoped_graph(
    graph: RepoGraph,
    *,
    view: GraphView,
    focus: str | None,
    depth: int,
    direction: str,
    node_types: list[str] | None,
    edge_types: list[str] | None,
    min_confidence: str,
    max_nodes: int,
) -> GraphResponse:
    if view == "package":
        return _package_view(graph, focus, depth, direction, edge_types, min_confidence, max_nodes)
    edges = _view_edges(graph, view, edge_types, min_confidence)
    kinds = (
        set(node_types)
        if node_types
        else ({"file", "external"} if view == "file" else {"symbol", "file"})
    )
    edges = [
        e
        for e in edges
        if graph.nodes[e.source].kind in kinds and graph.nodes[e.target].kind in kinds
    ]
    adj_out: dict[str, set[str]] = defaultdict(set)
    adj_in: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        adj_out[e.source].add(e.target)
        adj_in[e.target].add(e.source)
    if focus is not None:
        ordered = bfs_order(adj_out, adj_in, focus, depth, direction)
    else:
        candidates = [n.id for n in graph.nodes.values() if n.kind in kinds]
        which = "file" if view == "file" else "symbol"
        pr = graph.pagerank(which)
        ordered = sorted(candidates, key=lambda nid: (-pr.get(nid, 0.0), graph._sort_key(nid)))
    total = len(ordered)
    keep = ordered[:max_nodes]
    keep_set = set(keep)
    aggs: dict[tuple[str, str, str], Aggregate] = {}
    for e in edges:
        if e.source in keep_set and e.target in keep_set:
            key = (e.source, e.target, e.type)
            agg = aggs.get(key) or aggs.setdefault(key, Aggregate(e.source, e.target, e.type))
            agg.add(e.confidence, e.line)
    reached = set(ordered)
    all_edges = (
        sum(1 for e in edges if e.source in reached and e.target in reached)
        if focus
        else len(edges)
    )
    return GraphResponse(
        view=view,
        focus=focus,
        depth=depth,
        nodes=[node_model(graph, nid) for nid in keep],
        edges=[
            a.model() for a in sorted(aggs.values(), key=lambda a: (a.source, a.target, a.type))
        ],
        truncated=total > len(keep),
        total_nodes=total,
        total_edges=all_edges,
        commit=graph.commit,
    )


def _package_view(
    graph: RepoGraph,
    focus: str | None,
    depth: int,
    direction: str,
    edge_types: list[str] | None,
    min_conf: str,
    max_nodes: int,
) -> GraphResponse:
    """Directories as compound nodes; edges aggregated between packages."""
    files = [n for n in graph.nodes.values() if n.kind == "file" and n.path]
    pkg_of = {f.id: f"package:{package_of(f.path or '')}" for f in files}
    edges = _view_edges(graph, "file", edge_types or ["imports"], min_conf)
    aggs: dict[tuple[str, str, str], Aggregate] = {}
    for e in edges:
        a, b = pkg_of.get(e.source), pkg_of.get(e.target)
        if a is None or b is None or a == b:
            continue
        key = (a, b, e.type)
        agg = aggs.get(key) or aggs.setdefault(key, Aggregate(a, b, e.type))
        agg.add(e.confidence, None)
    packages = sorted(set(pkg_of.values()))
    # Compound parents: every ancestor directory becomes a package node too.
    parents: dict[str, str | None] = {}
    for p in packages:
        chain = [p.split(":", 1)[1]]
        while chain[-1] != ".":
            chain.append(package_of(chain[-1]) if "/" in chain[-1] else ".")
        for child, parent in zip(chain, [*chain[1:], None], strict=True):
            parents.setdefault(f"package:{child}", f"package:{parent}" if parent else None)
    all_packages = sorted(parents)
    adj_out: dict[str, set[str]] = defaultdict(set)
    adj_in: dict[str, set[str]] = defaultdict(set)
    for a, b, _ in aggs:
        adj_out[a].add(b)
        adj_in[b].add(a)
    if focus is not None:
        ordered = bfs_order(adj_out, adj_in, focus, depth, direction)
        for nid in list(ordered):  # include ancestors so compound nesting stays intact
            anc = parents.get(nid)
            while anc is not None and anc not in ordered:
                ordered.append(anc)
                anc = parents.get(anc)
    else:
        size: dict[str, int] = defaultdict(int)
        for pkg in pkg_of.values():
            size[pkg] += 1
        ordered = sorted(all_packages, key=lambda p: (p.count("/"), -size.get(p, 0), p))
    total = len(ordered)
    keep = ordered[:max_nodes]
    keep_set = set(keep)
    nodes = [
        node_model(
            graph,
            p,
            parent=parents.get(p) if parents.get(p) in keep_set else None,
            label=p.split(":", 1)[1],
        )
        for p in keep
    ]
    out_edges = [
        a.model() for k, a in sorted(aggs.items()) if a.source in keep_set and a.target in keep_set
    ]
    return GraphResponse(
        view="package",
        focus=focus,
        depth=depth,
        nodes=nodes,
        edges=out_edges,
        truncated=total > len(keep),
        total_nodes=total,
        total_edges=len(aggs),
        commit=graph.commit,
    )


def _ranked(graph: RepoGraph, values: dict[str, float], limit: int) -> list[RankedNode]:
    items = sorted(values.items(), key=lambda kv: (-kv[1], graph._sort_key(kv[0])))[:limit]
    out = []
    for nid, v in items:
        n = graph.nodes.get(nid)
        out.append(
            RankedNode(
                id=nid,
                label=(n.qualified_name or n.label) if n else nid,
                path=n.path if n else None,
                value=float(v),
            )
        )
    return out


def _cycles(graph: RepoGraph, which: str) -> list[Cycle]:
    out = []
    for i, comp in enumerate(graph.sccs(which)):
        out.append(
            Cycle(
                id=i,
                size=len(comp),
                members=comp,
                labels=[
                    (graph.nodes[n].path if which == "file" else graph.nodes[n].qualified_name) or n
                    for n in comp
                ],
            )
        )
    return out


def metrics(graph: RepoGraph, limit: int) -> MetricsResponse:
    fb, f_sampled = graph.betweenness("file")
    sb, s_sampled = graph.betweenness("symbol")
    indeg: dict[str, float] = defaultdict(float)
    outdeg: dict[str, float] = defaultdict(float)
    counts = dict.fromkeys(CONF_ORDER, 0)
    for e in graph.edges:
        counts[e.confidence] += 1
        if e.type != "defines":
            indeg[e.target] += 1
            outdeg[e.source] += 1
    counts["unresolved"] += sum(len(items) for items in graph.unresolved.values())
    return MetricsResponse(
        file_pagerank=_ranked(graph, graph.pagerank("file"), limit),
        symbol_pagerank=_ranked(graph, graph.pagerank("symbol"), limit),
        file_betweenness=_ranked(graph, fb, limit),
        symbol_betweenness=_ranked(graph, sb, limit),
        betweenness_sampled=f_sampled or s_sampled,
        in_degree=_ranked(
            graph, {k: v for k, v in indeg.items() if graph.nodes[k].kind != "external"}, limit
        ),
        out_degree=_ranked(graph, dict(outdeg), limit),
        file_cycles=_cycles(graph, "file"),
        symbol_cycles=_cycles(graph, "symbol"),
        condensation_depth=graph.condensation_depth(),
        node_count=len(graph.nodes),
        edge_count=len(graph.edges) + sum(len(v) for v in graph.unresolved.values()),
        edge_confidence_counts=ConfidenceCounts(**counts),
    )
