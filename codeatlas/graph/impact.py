"""Potential impact analysis (SPEC §7.6) and call paths (SPEC §7.7).

Impact is a reverse breadth-first search over dependency edges. It is static analysis:
it can miss dynamic dependencies and over-approximate; the UI calls it "Potential impact".
"""

from __future__ import annotations

import itertools
import sqlite3
from collections import defaultdict
from dataclasses import dataclass

import networkx as nx

from codeatlas.gitinfo.history import cochange_for
from codeatlas.graph.model import Edge, RepoGraph
from codeatlas.graph.views import node_model
from codeatlas.resolve.common import RANK
from codeatlas.server.models.common import Confidence, ConfidenceCounts, EdgeType
from codeatlas.server.models.graph import (
    CallGraphResponse,
    CallPath,
    CallPathsResponse,
    GraphEdge,
    PathEdge,
    UnresolvedAtNode,
)
from codeatlas.server.models.impact import (
    AffectedEndpoint,
    CochangeSignal,
    ImpactedNode,
    ImpactResponse,
    ImpactTarget,
    ModuleGroup,
    RelatedTest,
)

DEFAULT_IMPACT_TYPES: tuple[EdgeType, ...] = (
    "imports",
    "calls",
    "inherits",
    "implements",
    "references",
)
CONFIDENCE_WEIGHT = {"confirmed": 1.0, "inferred": 0.6, "unresolved": 0.2}
EDGE_TYPE_WEIGHT = {
    "calls": 1.0,
    "inherits": 0.9,
    "implements": 0.9,
    "imports": 0.8,
    "references": 0.7,
    "routes_to": 1.0,
    "tests": 0.5,
    "depends_on": 0.5,
    "defines": 0.5,
}
VERB = {
    "imports": "imports",
    "calls": "calls",
    "inherits": "inherits from",
    "implements": "implements",
    "references": "references",
    "tests": "tests",
    "depends_on": "depends on",
    "routes_to": "routes to",
    "defines": "defines",
}
LIMITS_NOTE = (
    "Potential impact from static analysis: dependencies created at runtime (reflection, "
    "dynamic imports, dependency injection, string-based dispatch) can be missing, and "
    "name-based inferred edges can over-approximate. Co-change is shown separately and "
    "never changes the dependency set."
)
CALL_NOTE = "Static call graph — not a runtime trace."


def weakest(a: Confidence, b: Confidence) -> Confidence:
    return a if RANK[a] <= RANK[b] else b


def label(graph: RepoGraph, node_id: str) -> str:
    n = graph.nodes.get(node_id)
    if n is None:
        return node_id
    if n.kind == "symbol":
        return n.qualified_name or n.label
    return n.path or n.label


def path_edge(graph: RepoGraph, e: Edge) -> PathEdge:
    origin = graph.nodes.get(e.origin)
    return PathEdge(
        source=e.source,
        target=e.target,
        source_label=label(graph, e.source),
        target_label=label(graph, e.target),
        type=e.type,
        confidence=e.confidence,
        path=origin.path if origin else None,
        line=e.line,
    )


@dataclass(slots=True)
class _Hit:
    """``via.target`` is a hit one level closer, or (at depth 1) the target itself, one of
    its members or the file that contains it. Every path therefore has ``depth`` edges."""

    depth: int
    conf: Confidence
    via: Edge  # edge from this node towards the target
    file_level: bool  # the path ends at the file containing the target symbol


def group_name(path: str | None, depth: int) -> str:
    if not path:
        return "(external)"
    parts = path.split("/")[:-1]
    return "/".join(parts[:depth]) or "."


def impact(
    graph: RepoGraph,
    conn: sqlite3.Connection,
    *,
    target: str,
    depth: int,
    edge_types: list[EdgeType] | None,
    min_confidence: Confidence,
    max_nodes: int,
    group_depth: int,
) -> ImpactResponse:
    tnode = graph.nodes[target]
    types: set[EdgeType] = set(edge_types or DEFAULT_IMPACT_TYPES)
    floor = RANK[min_confidence]
    incoming = graph.in_edges()

    seeds = {target, *graph.descendants(target)}
    if tnode.kind == "file":
        seeds |= {
            n.id for n in graph.nodes.values() if n.kind == "symbol" and n.file_node == target
        }
    hits: dict[str, _Hit] = {}
    frontier = sorted(seeds)
    # SPEC §7.6: for symbols also include the containing file's importers (file level).
    extra_first: list[Edge] = []
    if tnode.kind == "symbol" and tnode.file_node and "imports" in types:
        extra_first = [e for e in incoming.get(tnode.file_node, []) if e.type == "imports"]
    truncated = False
    for level in range(1, depth + 1):
        candidates: dict[str, _Hit] = {}
        pool = [e for n in frontier for e in incoming.get(n, [])]
        if level == 1:
            pool += extra_first
        for e in pool:
            if e.type not in types or RANK[e.confidence] < floor:
                continue
            src = e.source
            if src in seeds or src in hits:
                continue
            prior = hits[e.target] if level > 1 else None
            file_level = e.target == tnode.file_node if prior is None else prior.file_level
            if file_level and src == tnode.file_node:
                continue  # an import cycle back to the file the path already ends at
            conf = weakest(prior.conf if prior else "confirmed", e.confidence)
            prev = candidates.get(src)
            if (
                prev is None
                or RANK[conf] > RANK[prev.conf]
                or (
                    RANK[conf] == RANK[prev.conf]
                    and (e.target, e.type) < (prev.via.target, prev.via.type)
                )
            ):
                candidates[src] = _Hit(level, conf, e, file_level)
        if not candidates:
            break
        for nid in sorted(candidates, key=graph._sort_key):
            if len(hits) >= max_nodes:
                truncated = True
                break
            hits[nid] = candidates[nid]
        frontier = [n for n in candidates if n in hits]
        if truncated:
            break

    def chain(nid: str) -> list[Edge]:
        out = []
        cur = nid
        for _ in range(hits[nid].depth):
            e = hits[cur].via
            out.append(e)
            cur = e.target
        return out

    impacted: list[ImpactedNode] = []
    for nid, hit in hits.items():
        n = graph.nodes[nid]
        if n.kind == "external":
            continue
        edges = chain(nid)
        reason = " which ".join(f"{VERB[e.type]} {label(graph, e.target)}" for e in edges)
        score = (
            CONFIDENCE_WEIGHT[hit.conf]
            * 0.7 ** (hit.depth - 1)
            * EDGE_TYPE_WEIGHT.get(edges[0].type, 0.5)
        )
        impacted.append(
            ImpactedNode(
                id=nid,
                label=label(graph, nid),
                kind=n.kind,
                path=n.path,
                depth=hit.depth,
                path_edges=[path_edge(graph, e) for e in edges],
                path_confidence=hit.conf,
                reason=reason,
                score=round(score, 6),
                is_test=n.is_test,
            )
        )
    impacted.sort(key=lambda x: (-x.score, x.depth, x.path or "", x.label))

    groups: dict[str, list[ImpactedNode]] = defaultdict(list)
    for item in impacted:
        groups[group_name(item.path, group_depth)].append(item)
    related_modules = sorted(
        (
            ModuleGroup(
                name=name, node_ids=[i.id for i in items], max_score=max(i.score for i in items)
            )
            for name, items in groups.items()
        ),
        key=lambda g: (-g.max_score, g.name),
    )

    impacted_depth = {i.id: i.depth for i in impacted}
    for s in seeds:
        impacted_depth.setdefault(s, 0)
    endpoints = []
    for ep in graph.endpoints:
        if ep.handler is not None and ep.handler in impacted_depth:
            endpoints.append(
                AffectedEndpoint(
                    endpoint_id=ep.id,
                    method=ep.method,
                    path=ep.path,
                    framework=ep.framework,
                    handler=ep.handler,
                    handler_label=label(graph, ep.handler),
                    file=ep.file_path,
                    line=ep.line,
                    depth=impacted_depth[ep.handler],
                )
            )

    impacted_files = {target if tnode.kind == "file" else tnode.file_node}
    for i in impacted:
        n = graph.nodes[i.id]
        impacted_files.add(i.id if n.kind == "file" else n.file_node)
    tests: dict[str, tuple[set[str], Confidence]] = {}
    for f in impacted_files:
        if f is None:
            continue
        for e in incoming.get(f, []):
            if e.type != "tests":
                continue
            tpath = graph.nodes[e.source].path or ""
            unset: Confidence = "unresolved"
            covers, conf = tests.get(tpath, (set(), unset))
            covers.add(graph.nodes[f].path or "")
            tests[tpath] = (covers, conf if RANK[conf] >= RANK[e.confidence] else e.confidence)
    for i in impacted:
        if i.is_test and i.path and i.path not in tests:
            tests[i.path] = (
                {i.path_edges[-1].target_label} if i.path_edges else set(),
                i.path_confidence,
            )
    related_tests = [
        RelatedTest(path=p, covers=sorted(c), confidence=conf)
        for p, (c, conf) in sorted(tests.items())
    ]

    target_path = tnode.path
    impacted_paths = {graph.nodes[f].path for f in impacted_files if f}
    cochange = (
        [
            CochangeSignal(
                path=c.path,
                support=c.support,
                confidence=round(c.confidence, 4),
                in_dependency_set=c.path in impacted_paths,
            )
            for c in cochange_for(conn, target_path)
        ]
        if target_path
        else []
    )

    cycle_warning = None
    which = "file" if tnode.kind == "file" else "symbol"
    scc = graph.scc_of(which).get(target)
    if scc is None and tnode.kind == "symbol" and tnode.file_node:
        scc, which = graph.scc_of("file").get(tnode.file_node), "file"
    if scc is not None:
        size = len(graph.sccs(which)[scc])
        cycle_warning = (
            f"The target is part of a dependency cycle of {size} "
            f"{'files' if which == 'file' else 'symbols'}; changes can propagate around it."
        )

    return ImpactResponse(
        target=ImpactTarget(
            id=target, label=label(graph, target), kind=tnode.kind, path=tnode.path
        ),
        depth=depth,
        edge_types=sorted(types),
        min_confidence=min_confidence,
        direct=[i for i in impacted if i.depth == 1],
        transitive=[i for i in impacted if i.depth > 1],
        related_modules=related_modules,
        affected_endpoints=endpoints,
        related_tests=related_tests,
        cochange=cochange,
        cycle_warning=cycle_warning,
        truncated=truncated,
        limits_note=LIMITS_NOTE,
        commit=graph.commit,
    )


# -- call paths ------------------------------------------------------------------------------
def _call_graph(graph: RepoGraph, min_confidence: str) -> nx.DiGraph[str]:
    return graph.digraph(frozenset({"calls"}), min_confidence)


def _unresolved(graph: RepoGraph, nodes: list[str]) -> list[UnresolvedAtNode]:
    out = []
    for nid in nodes:
        items = [name for t, name in graph.unresolved.get(nid, []) if t == "calls"]
        if items:
            out.append(
                UnresolvedAtNode(
                    node=nid,
                    label=label(graph, nid),
                    count=len(items),
                    examples=sorted(set(items))[:5],
                )
            )
    return out


def callpaths(
    graph: RepoGraph, *, source: str, target: str, k: int, max_depth: int, min_confidence: str
) -> CallPathsResponse:
    g = _call_graph(graph, min_confidence)
    paths: list[CallPath] = []
    on_paths: list[str] = []
    if source in g and target in g and nx.has_path(g, source, target):
        for nodes in itertools.islice(nx.shortest_simple_paths(g, source, target), k * 4):
            if len(nodes) - 1 > max_depth:
                break
            edges = [g.edges[u, v]["edge"] for u, v in itertools.pairwise(nodes)]
            conf: Confidence = "confirmed"
            for e in edges:
                conf = weakest(conf, e.confidence)
            paths.append(
                CallPath(
                    edges=[path_edge(graph, e) for e in edges], confidence=conf, length=len(edges)
                )
            )
            on_paths.extend(n for n in nodes if n not in on_paths)
            if len(paths) >= k:
                break
    return CallPathsResponse(
        source=source,
        target=target,
        paths=paths,
        unresolved=_unresolved(graph, on_paths or [source]),
        note=CALL_NOTE,
    )


def callgraph(
    graph: RepoGraph, *, entry: str, depth: int, min_confidence: str, max_nodes: int
) -> CallGraphResponse:
    """Breadth-first call tree: one edge per node, the call that first reached it. Calls
    back to a node already in the tree (recursion, shared callees) are not tree edges."""
    g = _call_graph(graph, min_confidence)
    order = [entry]
    seen = {entry}
    frontier = [entry]
    tree: list[tuple[str, str]] = []
    truncated = False
    for _ in range(depth):
        nxt = []
        for n in frontier:
            if n not in g:
                continue
            for m in sorted(g.successors(n), key=graph._sort_key):
                if m in seen:
                    continue
                if len(order) >= max_nodes:
                    truncated = True
                    break
                seen.add(m)
                order.append(m)
                nxt.append(m)
                tree.append((n, m))
        frontier = nxt
    edges = []
    for u, v in tree:
        d = g.edges[u, v]
        e: Edge = d["edge"]
        edges.append(
            GraphEdge(
                id=f"calls:{u}->{v}",
                source=u,
                target=v,
                type="calls",
                confidence=d["confidence"],
                count=d["count"],
                confidence_counts=ConfidenceCounts(**d["counts"]),
                line=e.line if d["count"] == 1 else None,
            )
        )
    edges.sort(key=lambda x: (x.source, x.target))
    return CallGraphResponse(
        entry=entry,
        depth=depth,
        nodes=[node_model(graph, n) for n in order],
        edges=edges,
        truncated=truncated,
        unresolved=_unresolved(graph, order),
        note=CALL_NOTE,
    )
