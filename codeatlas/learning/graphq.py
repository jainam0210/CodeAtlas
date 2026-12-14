"""Small graph lookups shared by quizzes, exercises and the interview bank."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from codeatlas.graph.model import Edge, RepoGraph
from codeatlas.server.models.common import Citation

CALLABLE_KINDS = frozenset({"function", "method"})


def stable_order(salt: str, items: Iterable[str]) -> list[str]:
    """A deterministic shuffle: the same salt and items always give the same order."""
    return sorted(
        items, key=lambda x: hashlib.blake2b(f"{salt}|{x}".encode(), digest_size=8).digest()
    )


def importers(graph: RepoGraph, file_node: str) -> dict[str, Edge]:
    """Files with an ``imports`` edge to ``file_node`` -> one example edge."""
    out: dict[str, Edge] = {}
    for e in graph.in_edges().get(file_node, []):
        if e.type == "imports" and e.source != file_node and e.source.startswith("file:"):
            out.setdefault(e.source, e)
    return out


def callees(graph: RepoGraph, symbol_node: str) -> dict[str, Edge]:
    out: dict[str, Edge] = {}
    for e in graph.out_edges().get(symbol_node, []):
        if e.type == "calls" and e.target != symbol_node and e.target.startswith("symbol:"):
            out.setdefault(e.target, e)
    return out


def node_label(graph: RepoGraph, node_id: str) -> str:
    n = graph.nodes.get(node_id)
    if n is None:
        return node_id
    return n.qualified_name or n.path or n.label


def edge_citation(graph: RepoGraph, e: Edge, n: int, symbol: str | None = None) -> Citation | None:
    origin = graph.nodes.get(e.origin)
    if origin is None or not origin.path or not e.line:
        return None
    return Citation(
        id=f"G{n}",
        path=origin.path,
        start_line=e.line,
        end_line=e.line,
        symbol=symbol,
        commit=graph.commit,
    )


def node_citation(graph: RepoGraph, node_id: str, n: int) -> Citation | None:
    node = graph.nodes.get(node_id)
    if node is None:
        return None
    path = node.path
    if path is None and node.file_node:
        f = graph.nodes.get(node.file_node)
        path = f.path if f else None
    if not path:
        return None
    start = node.start_line or 1
    return Citation(
        id=f"G{n}",
        path=path,
        start_line=start,
        end_line=max(start, node.end_line or start),
        symbol=node.qualified_name,
        commit=graph.commit,
    )


def resolve_answer(graph: RepoGraph, token: str) -> str | None:
    """Accept a node id, a file path, a qualified name or ``METHOD /path`` for endpoints."""
    token = token.strip()
    if token in graph.nodes:
        return token
    if token.startswith("endpoint:"):
        return token
    lookup = graph.memo("answer-lookup", lambda: _lookup(graph))
    return lookup.get(token) or lookup.get(token.lower())


def _lookup(graph: RepoGraph) -> dict[str, str]:
    out: dict[str, str] = {}
    for n in graph.nodes.values():
        if n.kind == "file" and n.path:
            out.setdefault(n.path, n.id)
        elif n.kind == "symbol" and n.qualified_name:
            out.setdefault(n.qualified_name, n.id)
    for ep in graph.endpoints:
        out.setdefault(f"{ep.method} {ep.path}".lower(), f"endpoint:{ep.id}")
    return out
