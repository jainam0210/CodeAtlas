"""Building the excerpts an AI request may see (SPEC §11.2, §11.4).

* Retrieval is hybrid+graph (top 12 chunks), plus chunks of explicitly named symbols and
  files, plus the focus node, within a token budget (default 12k input tokens).
* Secret-like files are never included; every excerpt passes through secret redaction.
* Excerpts are labelled ``C1..Cn`` and carry ``path:start-end@commit`` and their symbol.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from codeatlas.ai.budget import estimate_tokens
from codeatlas.ai.citations import ContextChunk
from codeatlas.ai.prompts import Excerpt
from codeatlas.ai.redaction import redact
from codeatlas.graph.model import GRAPHS, Edge, RepoGraph
from codeatlas.search.semantic import semantic_status
from codeatlas.search.service import (
    ChunkRow,
    SearchEnv,
    SearchRequest,
    chunk_rows,
    file_chunk,
    ranked_candidates,
    symbol_chunks,
)
from codeatlas.server.models.common import Citation, SearchMode
from codeatlas.server.models.events import ContextItem

type QuestionKind = Literal["symbol", "file", "architecture", "general"]

ASK_TOP_K = 12
#: Tokens kept free for the system prompt, the task text and the answer instructions.
PROMPT_RESERVE_TOKENS = 1500
EXCERPT_OVERHEAD_TOKENS = 30
_BACKTICK = re.compile(r"`([^`\n]{1,200})`")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.:]{2,}")
_PATHLIKE = re.compile(r"[\w./-]+\.[A-Za-z0-9]{1,6}\b|[\w-]+(?:/[\w.-]+)+")
_ARCH_WORDS = re.compile(
    r"\b(architecture|architectural|structure|structured|layers?|modules?|subsystems?|"
    r"components?|overview|organi[sz]ed|design|dependencies|high[- ]level)\b",
    re.I,
)


@dataclass
class BuiltContext:
    chunks: list[ContextChunk] = field(default_factory=list)
    excerpts: list[Excerpt] = field(default_factory=list)
    items: list[ContextItem] = field(default_factory=list)
    hashes: list[str] = field(default_factory=list)
    searched: list[str] = field(default_factory=list)
    graph_summary: str | None = None
    question_kind: QuestionKind = "general"
    redactions: int = 0

    @property
    def by_id(self) -> dict[str, ContextChunk]:
        return {c.id: c for c in self.chunks}

    def keep_first(self, count: int | None) -> None:
        """Drop every excerpt after the first ``count`` (the least relevant come last)."""
        if count is not None and count < len(self.chunks):
            for items in (self.chunks, self.excerpts, self.items, self.hashes):
                del items[count:]


class ContextBuilder:
    def __init__(self, conn: sqlite3.Connection, commit: str | None, budget_tokens: int) -> None:
        self.conn = conn
        self.commit = commit
        self.remaining = max(500, budget_tokens - PROMPT_RESERVE_TOKENS)
        self.ctx = BuiltContext()
        self._seen: set[int] = set()

    def add_rows(self, rows: Iterable[ChunkRow], reason: str) -> int:
        added = 0
        for row in rows:
            if self.add(row, reason):
                added += 1
        return added

    def add(self, row: ChunkRow, reason: str) -> bool:
        if row.id in self._seen or row.is_secret_like:
            return False
        if row.provider_text is None:
            notice = "Refresh this repository to prepare indexed excerpts for AI."
            if notice not in self.ctx.searched:
                self.ctx.searched.append(notice)
            return False
        text, masked = redact(row.provider_text or row.text)
        raw_lines = text.split("\n")
        numbered = "\n".join(
            f"{row.start_line + i:>5} | {line}" for i, line in enumerate(raw_lines)
        )
        cost = estimate_tokens(numbered) + EXCERPT_OVERHEAD_TOKENS
        if cost > self.remaining:
            return False
        self._seen.add(row.id)
        self.remaining -= cost
        self.ctx.redactions += masked
        cid = f"C{len(self.ctx.chunks) + 1}"
        symbol = self._symbol_name(row.symbol_id)
        end_line = row.start_line + len(raw_lines) - 1
        chunk = ContextChunk(
            id=cid,
            path=row.path,
            start_line=row.start_line,
            end_line=end_line,
            symbol=symbol,
            commit=self.commit,
            lines={row.start_line + i: line for i, line in enumerate(raw_lines)},
        )
        self.ctx.chunks.append(chunk)
        self.ctx.excerpts.append(
            Excerpt(cid, row.path, row.start_line, end_line, symbol, self.commit, numbered)
        )
        self.ctx.hashes.append(row.content_hash)
        self.ctx.items.append(
            ContextItem(
                citation=Citation(
                    id=cid,
                    path=row.path,
                    start_line=row.start_line,
                    end_line=end_line,
                    symbol=symbol,
                    commit=self.commit,
                ),
                reason=reason,
                tokens=cost,
            )
        )
        return True

    def _symbol_name(self, symbol_id: int | None) -> str | None:
        if symbol_id is None:
            return None
        row = self.conn.execute(
            "SELECT qualified_name FROM symbols WHERE id = ?", (symbol_id,)
        ).fetchone()
        return str(row[0]) if row else None


# -- question analysis ----------------------------------------------------------------------
def named_symbols(conn: sqlite3.Connection, question: str, limit: int = 4) -> list[int]:
    tokens = [m.group(1).strip() for m in _BACKTICK.finditer(question)]
    tokens += [
        m.group(0).rstrip(".:")
        for m in _IDENT.finditer(question)
        if "_" in m.group(0) or "." in m.group(0) or re.search(r"[a-z][A-Z]", m.group(0))
    ]
    out: list[int] = []
    for token in dict.fromkeys(tokens):
        token = token.removesuffix("()")
        rows = conn.execute(
            "SELECT s.id FROM symbols s JOIN files f ON f.id = s.file_id "
            "WHERE (s.name = ? OR s.qualified_name = ?) AND f.is_secret_like = 0 "
            "ORDER BY s.exported DESC, s.kind IN ('class', 'function', 'method') DESC, s.id "
            "LIMIT 2",
            (token, token),
        ).fetchall()
        for (sid,) in rows:
            if sid not in out:
                out.append(sid)
        if len(out) >= limit:
            break
    return out[:limit]


def named_files(conn: sqlite3.Connection, question: str, limit: int = 3) -> list[int]:
    out: list[int] = []
    for m in _PATHLIKE.finditer(question):
        token = m.group(0).strip("./")
        if len(token) < 3:
            continue
        row = conn.execute(
            "SELECT id FROM files WHERE is_secret_like = 0 AND (path = ? OR path LIKE ?) "
            "ORDER BY LENGTH(path) LIMIT 1",
            (token, f"%/{token}"),
        ).fetchone()
        if row and row[0] not in out:
            out.append(row[0])
        if len(out) >= limit:
            break
    return out


def classify_question(question: str, symbols: Sequence[int], files: Sequence[int]) -> QuestionKind:
    """Rule-based (SPEC §11.4 step 1)."""
    if symbols:
        return "symbol"
    if files:
        return "file"
    if _ARCH_WORDS.search(question):
        return "architecture"
    return "general"


def secret_paths(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT path FROM files WHERE is_secret_like = 1")}


def graph_summary(
    graph: RepoGraph, node_id: str, limit: int = 8, *, excluded: set[str] | None = None
) -> str | None:
    """A compact, factual neighbourhood description of one file or symbol."""
    excluded = excluded or set()
    node = graph.nodes.get(node_id)
    if node is None or node.path in excluded:
        return None
    label = node.qualified_name or node.path or node.label

    def names(edges: Iterable[Edge], attr: str) -> list[str]:
        out: list[str] = []
        for e in edges:
            other = graph.nodes.get(getattr(e, attr))
            origin = graph.nodes.get(e.origin)
            if other is None or other.path in excluded or (origin and origin.path in excluded):
                continue
            name = other.qualified_name or other.path or other.label
            tag = f"{name} ({e.confidence})"
            if tag not in out:
                out.append(tag)
            if len(out) >= limit:
                break
        return out

    outs = graph.out_edges().get(node_id, [])
    ins = graph.in_edges().get(node_id, [])
    parts = [f"Focus: {label} ({node.kind})."]
    for etype, verb in (("imports", "imports"), ("calls", "calls"), ("inherits", "inherits")):
        found = names((e for e in outs if e.type == etype), "target")
        if found:
            parts.append(f"It {verb}: {', '.join(found)}.")
    for etype, verb in (("imports", "imported by"), ("calls", "called by")):
        found = names((e for e in ins if e.type == etype), "source")
        if found:
            parts.append(f"It is {verb}: {', '.join(found)}.")
    unresolved = graph.unresolved_count(node_id)
    if unresolved:
        parts.append(f"{unresolved} outgoing references could not be resolved statically.")
    return " ".join(parts)


def public_graph(conn: sqlite3.Connection, graph: RepoGraph) -> RepoGraph:
    """Remove secret-like source and relationships that originate there."""
    excluded = secret_paths(conn)
    if not excluded:
        return graph
    nodes = {key: node for key, node in graph.nodes.items() if node.path not in excluded}
    edges = [
        edge
        for edge in graph.edges
        if edge.source in nodes and edge.target in nodes and edge.origin in nodes
    ]
    referenced = {key for edge in edges for key in (edge.source, edge.target)}
    return replace(
        graph,
        nodes={
            key: node for key, node in nodes.items() if node.kind != "external" or key in referenced
        },
        edges=edges,
        endpoints=[ep for ep in graph.endpoints if ep.file_node in nodes],
        entry_points=[entry for entry in graph.entry_points if entry.get("path") not in excluded],
        unresolved={key: value for key, value in graph.unresolved.items() if key in nodes},
        _cache={},
        _building={},
    )


def architecture_summary(env: SearchEnv, group_depth: int, limit: int = 12) -> str:
    from codeatlas.graph.architecture import architecture

    graph = public_graph(env.conn, GRAPHS.get(env.db_path))
    arch = architecture(graph, repo_id=env.repo.id, group_depth=group_depth)
    lines = []
    for s in sorted(arch.subsystems, key=lambda s: -s.pagerank)[:limit]:
        deps = ", ".join(d.split(":", 1)[1] for d in s.depends_on[:6]) or "nothing"
        lines.append(f"- {s.name} ({s.layer}, {s.files} files) depends on {deps}")
    return "Static subsystem summary (deterministic, from imports):\n" + "\n".join(lines)


# -- context assembly -------------------------------------------------------------------------
def _focus_rows(conn: sqlite3.Connection, focus: str) -> list[ChunkRow]:
    kind, _, ident = focus.partition(":")
    if not ident.isdigit():
        return []
    if kind == "symbol":
        cid = symbol_chunks(conn, [int(ident)]).get(int(ident))
        return list(chunk_rows(conn, [cid]).values()) if cid is not None else []
    if kind == "file":
        ids = [
            r[0]
            for r in conn.execute(
                "SELECT id FROM chunks WHERE file_id = ? ORDER BY start_line LIMIT 3", (int(ident),)
            )
        ]
        rows = chunk_rows(conn, ids)
        return [rows[i] for i in ids if i in rows]
    return []


def search_rows(
    env: SearchEnv,
    query: str,
    k: int = ASK_TOP_K,
    mode: SearchMode = "hybrid_graph",
    *,
    searched: list[str] | None = None,
) -> list[ChunkRow]:
    """Top chunks for the selected retrieval mode, excluding secret-like files."""
    cands, notice, signals = ranked_candidates(
        env, SearchRequest(q=query, mode=mode, for_ai=True), semantic_status(env.conn)
    )
    if searched is not None:
        searched.append("Retrieval signals: " + (", ".join(signals) if signals else "none"))
        if notice:
            searched.append(notice)
    ids: list[int] = []
    for c in cands:
        kind, _, ident = c.key.partition(":")
        cid: int | None = None
        if kind == "chunk":
            cid = int(ident)
        elif kind == "symbol":
            cid = symbol_chunks(env.conn, [int(ident)]).get(int(ident))
        elif kind == "file":
            row = env.conn.execute("SELECT id FROM files WHERE path = ?", (ident,)).fetchone()
            cid = file_chunk(env.conn, row[0]) if row else None
        if cid is not None and cid not in ids:
            ids.append(cid)
        if len(ids) >= k:
            break
    rows = chunk_rows(env.conn, ids)
    return [rows[i] for i in ids if i in rows and not rows[i].is_secret_like]


def ask_context(
    env: SearchEnv,
    question: str,
    *,
    focus: str | None,
    budget_tokens: int,
    commit: str | None,
    group_depth: int,
    mode: SearchMode = "hybrid_graph",
) -> BuiltContext:
    builder = ContextBuilder(env.conn, commit, budget_tokens)
    graph = GRAPHS.get(env.db_path)
    excluded = secret_paths(env.conn)
    symbols = named_symbols(env.conn, question)
    files = named_files(env.conn, question)
    builder.ctx.question_kind = classify_question(question, symbols, files)
    if focus:
        builder.add_rows(_focus_rows(env.conn, focus), "focus")
        builder.ctx.searched.append(f"focus {focus}")
        builder.ctx.graph_summary = graph_summary(graph, focus, excluded=excluded)
    for sid in symbols:
        builder.add_rows(_focus_rows(env.conn, f"symbol:{sid}"), "named symbol")
    if symbols:
        names = [builder._symbol_name(s) or str(s) for s in symbols]
        builder.ctx.searched.append("named symbols: " + ", ".join(names))
        if builder.ctx.graph_summary is None:
            builder.ctx.graph_summary = graph_summary(
                graph, f"symbol:{symbols[0]}", excluded=excluded
            )
    for fid in files:
        builder.add_rows(_focus_rows(env.conn, f"file:{fid}"), "named file")
    if files:
        paths = [
            r[0]
            for r in env.conn.execute(
                f"SELECT path FROM files WHERE id IN ({','.join('?' * len(files))})",  # noqa: S608
                files,
            )
        ]
        builder.ctx.searched.append("named files: " + ", ".join(paths))
    label = "hybrid+graph" if mode == "hybrid_graph" else mode
    builder.add_rows(
        search_rows(env, question, mode=mode, searched=builder.ctx.searched), f"{label} search"
    )
    builder.ctx.searched.append(f"{label} search for {question[:120]!r} (top {ASK_TOP_K})")
    if builder.ctx.question_kind == "architecture" and builder.ctx.graph_summary is None:
        builder.ctx.graph_summary = architecture_summary(env, group_depth)
    return builder.ctx


def file_context(
    conn: sqlite3.Connection,
    file_ids: Sequence[int],
    *,
    budget_tokens: int,
    commit: str | None,
    per_file: int = 3,
    reason: str = "file",
) -> BuiltContext:
    """The first chunks of each file, in order, within the budget."""
    builder = ContextBuilder(conn, commit, budget_tokens)
    for fid in file_ids:
        ids = [
            r[0]
            for r in conn.execute(
                "SELECT id FROM chunks WHERE file_id = ? ORDER BY start_line LIMIT ?",
                (fid, per_file),
            )
        ]
        rows = chunk_rows(conn, ids)
        builder.add_rows((rows[i] for i in ids if i in rows), reason)
    return builder.ctx


def symbol_context(
    env: SearchEnv, symbol_id: int, *, budget_tokens: int, commit: str | None
) -> BuiltContext:
    """The symbol's chunk, then its direct callers and callees."""
    builder = ContextBuilder(env.conn, commit, budget_tokens)
    node = f"symbol:{symbol_id}"
    builder.add_rows(_focus_rows(env.conn, node), "symbol")
    graph = GRAPHS.get(env.db_path)
    related: list[int] = []
    for e in graph.out_edges().get(node, []) + graph.in_edges().get(node, []):
        other = e.target if e.source == node else e.source
        if e.type in ("calls", "inherits", "implements") and other.startswith("symbol:"):
            related.append(int(other.split(":", 1)[1]))
    where = symbol_chunks(env.conn, related[:8])
    rows = chunk_rows(env.conn, list(where.values()))
    builder.add_rows((rows[c] for c in where.values() if c in rows), "caller or callee")
    builder.ctx.graph_summary = graph_summary(graph, node, excluded=secret_paths(env.conn))
    builder.ctx.searched.append(f"symbol {node} with its callers and callees")
    return builder.ctx
