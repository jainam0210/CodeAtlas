"""In-memory repository graph built from ``index.db`` (SPEC §7.1).

One :class:`RepoGraph` per repository and index revision is cached in-process; a refresh
bumps ``meta.index_revision`` and the next request rebuilds it. Metrics that are costly
(betweenness) are computed lazily and cached on the instance.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar, cast

import networkx as nx

from codeatlas.resolve.common import RANK
from codeatlas.server.models.common import Confidence, EdgeType, NodeKind
from codeatlas.store.index_store import get_meta, get_meta_json, open_index

FILE_EDGE_TYPES = frozenset({"imports", "depends_on", "tests"})
SYMBOL_EDGE_TYPES = frozenset({"calls", "inherits", "implements", "defines", "references"})
BETWEENNESS_EXACT_MAX = 2000
BETWEENNESS_K = 200
T = TypeVar("T")


@dataclass(slots=True)
class Node:
    id: str
    kind: NodeKind
    label: str
    path: str | None = None
    language: str | None = None
    symbol_kind: str | None = None
    qualified_name: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    file_node: str | None = None  # containing file node for symbols
    parent: str | None = None  # parent symbol node
    is_test: bool = False
    exported: bool = False
    loc: int = 0


@dataclass(slots=True)
class Edge:
    type: EdgeType
    source: str
    target: str
    confidence: Confidence
    line: int | None
    origin: str  # origin file node


@dataclass(slots=True)
class EndpointRow:
    id: int
    framework: str
    method: str
    path: str
    handler: str | None
    file_node: str
    file_path: str
    line: int


@dataclass
class RepoGraph:
    revision: str
    commit: str | None
    nodes: dict[str, Node]
    edges: list[Edge]
    unresolved: dict[str, list[tuple[str, str]]]  # src node -> [(type, dst_name)]
    endpoints: list[EndpointRow]
    entry_points: list[dict[str, Any]]
    _cache: dict[str, Any] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    # -- adjacency -------------------------------------------------------------------------
    def out_edges(self) -> dict[str, list[Edge]]:
        return self._memo("out", lambda: _group(self.edges, "source"))

    def in_edges(self) -> dict[str, list[Edge]]:
        return self._memo("in", lambda: _group(self.edges, "target"))

    def children(self) -> dict[str, list[str]]:
        def build() -> dict[str, list[str]]:
            out: dict[str, list[str]] = defaultdict(list)
            for n in self.nodes.values():
                if n.kind == "symbol":
                    out[n.parent or n.file_node or ""].append(n.id)
            return out

        return self._memo("children", build)

    def descendants(self, node_id: str) -> list[str]:
        kids = self.children()
        out: list[str] = []
        stack = list(kids.get(node_id, []))
        while stack:
            n = stack.pop()
            out.append(n)
            stack.extend(kids.get(n, []))
        return out

    # -- derived graphs ----------------------------------------------------------------------
    def digraph(self, types: frozenset[str], min_conf: str = "unresolved") -> nx.DiGraph[str]:
        """Aggregated directed graph over the given edge types (best confidence kept)."""
        key = f"dg:{','.join(sorted(types))}:{min_conf}"

        def build() -> nx.DiGraph[str]:
            g: nx.DiGraph[str] = nx.DiGraph()
            floor = RANK[min_conf]
            for e in self.edges:
                if e.type not in types or RANK[e.confidence] < floor or e.source == e.target:
                    continue
                data = g.get_edge_data(e.source, e.target)
                if data is None:
                    counts = {"confirmed": 0, "inferred": 0, "unresolved": 0}
                    counts[e.confidence] = 1
                    g.add_edge(
                        e.source, e.target, confidence=e.confidence, count=1, counts=counts, edge=e
                    )
                else:
                    data["count"] += 1
                    data["counts"][e.confidence] += 1
                    if RANK[e.confidence] > RANK[data["confidence"]]:
                        data["confidence"], data["edge"] = e.confidence, e
            return g

        return self._memo(key, build)

    def file_graph(self) -> nx.DiGraph[str]:
        """File-to-file dependency graph (imports between repository files)."""

        def build() -> nx.DiGraph[str]:
            g: nx.DiGraph[str] = nx.DiGraph()
            g.add_nodes_from(n.id for n in self.nodes.values() if n.kind == "file")
            for u, v, d in self.digraph(frozenset({"imports"})).edges(data=True):
                if u in g and v in g:
                    g.add_edge(u, v, **d)
            return g

        return self._memo("file_graph", build)

    def symbol_graph(self) -> nx.DiGraph[str]:
        def build() -> nx.DiGraph[str]:
            g: nx.DiGraph[str] = nx.DiGraph()
            g.add_nodes_from(n.id for n in self.nodes.values() if n.kind == "symbol")
            for u, v, d in self.digraph(
                frozenset({"calls", "inherits", "implements", "references"})
            ).edges(data=True):
                if u in g and v in g:
                    g.add_edge(u, v, **d)
            return g

        return self._memo("symbol_graph", build)

    # -- metrics ----------------------------------------------------------------------------
    def pagerank(self, which: str) -> dict[str, float]:
        def build() -> dict[str, float]:
            g = self.file_graph() if which == "file" else self.symbol_graph()
            if g.number_of_nodes() == 0:
                return {}
            if g.number_of_edges() == 0:
                return dict.fromkeys(g.nodes, 1.0 / g.number_of_nodes())
            return {
                str(k): float(v)
                for k, v in nx.pagerank(g, alpha=0.85, max_iter=200, tol=1e-8).items()
            }

        return self._memo(f"pagerank:{which}", build)

    def betweenness(self, which: str) -> tuple[dict[str, float], bool]:
        def build() -> tuple[dict[str, float], bool]:
            g = self.file_graph() if which == "file" else self.symbol_graph()
            n = g.number_of_nodes()
            if n == 0:
                return {}, False
            if n <= BETWEENNESS_EXACT_MAX:
                return {str(k): float(v) for k, v in nx.betweenness_centrality(g).items()}, False
            values = nx.betweenness_centrality(g, k=BETWEENNESS_K, seed=0)
            return {str(k): float(v) for k, v in values.items()}, True

        return self._memo(f"betweenness:{which}", build)

    def sccs(self, which: str) -> list[list[str]]:
        """Strongly connected components with more than one member (cycles), largest first."""

        def build() -> list[list[str]]:
            g = self.file_graph() if which == "file" else self.symbol_graph()
            comps = [
                sorted(c, key=self._sort_key)
                for c in nx.strongly_connected_components(g)
                if len(c) > 1
            ]
            comps.sort(key=lambda c: (-len(c), self._sort_key(c[0])))
            return comps

        return self._memo(f"scc:{which}", build)

    def scc_of(self, which: str) -> dict[str, int]:
        return self._memo(
            f"sccmap:{which}",
            lambda: {n: i for i, comp in enumerate(self.sccs(which)) for n in comp},
        )

    def condensation_depth(self) -> int:
        def build() -> int:
            g = self.file_graph()
            if g.number_of_nodes() == 0:
                return 0
            dag = nx.condensation(g)
            return int(nx.dag_longest_path_length(dag)) if dag.number_of_nodes() else 0

        return self._memo("cdepth", build)

    def entry_files(self) -> set[str]:
        def build() -> set[str]:
            by_path = {n.path: n.id for n in self.nodes.values() if n.kind == "file"}
            out = {by_path[e["path"]] for e in self.entry_points if e.get("path") in by_path}
            out |= {ep.file_node for ep in self.endpoints}
            return out

        return self._memo("entry_files", build)

    def unresolved_count(self, node_id: str) -> int:
        return len(self.unresolved.get(node_id, ()))

    def _sort_key(self, node_id: str) -> tuple[str, str]:
        n = self.nodes.get(node_id)
        return ((n.path or "") if n else "", (n.qualified_name or n.label) if n else node_id)

    def memo(self, key: str, build: Callable[[], T]) -> T:
        """Cache a value derived from this graph revision (e.g. the learning path)."""
        return self._memo(key, build)

    def _memo(self, key: str, build: Callable[[], T]) -> T:
        with self._lock:
            if key in self._cache:
                return cast(T, self._cache[key])
        value = build()
        with self._lock:
            self._cache.setdefault(key, value)
            return cast(T, self._cache[key])


def _group(edges: list[Edge], attr: str) -> dict[str, list[Edge]]:
    out: dict[str, list[Edge]] = defaultdict(list)
    for e in edges:
        out[getattr(e, attr)].append(e)
    return out


def load_graph(conn: sqlite3.Connection) -> RepoGraph:
    nodes: dict[str, Node] = {}
    file_paths: dict[int, str] = {}
    for r in conn.execute("SELECT id, path, language, is_test, loc FROM files"):
        nid = f"file:{r[0]}"
        file_paths[r[0]] = r[1]
        nodes[nid] = Node(
            nid, "file", r[1].rsplit("/", 1)[-1], r[1], r[2], is_test=bool(r[3]), loc=r[4]
        )
    for r in conn.execute(
        "SELECT id, file_id, name, qualified_name, kind, parent_id, start_line, end_line, "
        "exported FROM symbols"
    ):
        nid = f"symbol:{r[0]}"
        fnode = f"file:{r[1]}"
        f = nodes.get(fnode)
        nodes[nid] = Node(
            nid,
            "symbol",
            r[2],
            file_paths.get(r[1]),
            f.language if f else None,
            r[4],
            r[3],
            r[6],
            r[7],
            fnode,
            f"symbol:{r[5]}" if r[5] is not None else None,
            f.is_test if f else False,
            bool(r[8]),
        )
    for r in conn.execute("SELECT id, name, ecosystem FROM externals"):
        nid = f"external:{r[0]}"
        nodes[nid] = Node(nid, "external", r[1], None, r[2])
    edges: list[Edge] = []
    unresolved: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for r in conn.execute(
        "SELECT type, src_kind, src_id, dst_kind, dst_id, dst_name, confidence, "
        "origin_file_id, line FROM edges"
    ):
        src = f"{r[1]}:{r[2]}"
        if r[3] is None or r[4] is None:
            unresolved[src].append((r[0], r[5] or ""))
            continue
        dst = f"{r[3]}:{r[4]}"
        if src in nodes and dst in nodes:
            edges.append(Edge(r[0], src, dst, r[6], r[8], f"file:{r[7]}"))
    endpoints = [
        EndpointRow(
            r[0],
            r[1],
            r[2],
            r[3],
            f"symbol:{r[4]}" if r[4] is not None else None,
            f"file:{r[5]}",
            file_paths.get(r[5], ""),
            r[6],
        )
        for r in conn.execute(
            "SELECT id, framework, method, path, handler_symbol_id, file_id, line "
            "FROM endpoints ORDER BY id"
        )
    ]
    return RepoGraph(
        revision=get_meta(conn, "index_revision") or "0",
        commit=get_meta(conn, "indexed_commit") or None,
        nodes=nodes,
        edges=edges,
        unresolved=dict(unresolved),
        endpoints=endpoints,
        entry_points=get_meta_json(conn, "entry_points", []),
    )


class GraphCache:
    """Process-wide cache: one graph per index database, rebuilt when the revision moves."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._graphs: dict[Path, RepoGraph] = {}

    def get(self, db_path: Path) -> RepoGraph:
        conn = open_index(db_path, read_only=True)
        try:
            revision = get_meta(conn, "index_revision") or "0"
            with self._lock:
                cached = self._graphs.get(db_path)
                if cached is not None and cached.revision == revision:
                    return cached
            graph = load_graph(conn)
        finally:
            conn.close()
        with self._lock:
            self._graphs[db_path] = graph
        return graph

    def invalidate(self, db_path: Path) -> None:
        with self._lock:
            self._graphs.pop(db_path, None)


GRAPHS = GraphCache()
