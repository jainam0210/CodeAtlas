"""Source browser and symbol queries (SPEC §15 Source/Symbols) over one ``index.db``.

All paths are validated as repository-relative and files are read with the same
no-symlink, stay-under-root rules as indexing (SPEC §5.3).
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from codeatlas.ingest.discovery import count_loc
from codeatlas.ingest.safety import UnsafePathError, safe_open_bytes
from codeatlas.search.refs import SYMBOL_COLS, ref, symbol_ref
from codeatlas.server.models.source import (
    DefinitionCandidate,
    DefinitionResponse,
    FileContent,
    FileFlags,
    Reference,
    ReferencePage,
    SymbolOutline,
    TreeNode,
)
from codeatlas.server.models.symbols import RelatedSymbol, SymbolDetail, SymbolPage, SymbolSummary
from codeatlas.server.problems import ProblemError
from codeatlas.server.services import check_relpath, commit_of, graph_for
from codeatlas.store.app_store import RepoRow
from codeatlas.store.fts import symbol_search
from codeatlas.store.index_store import get_meta_json, snapshot

_IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_ref = ref


#: Files are re-read at request time; one that grew past this since indexing is not served.
MAX_SOURCE_BYTES = 4 * 1024 * 1024


CHANGED = (
    "This file has changed since it was indexed, so its outline, references and commit are not "
    "shown. Refresh the repository to update them."
)


def _read(repo: RepoRow, path: str) -> bytes | None:
    root = Path(repo.local_path)
    try:
        if repo.source_kind == "url":
            root = root.resolve()  # CodeAtlas's own clone; its home may be behind a symlink
        data = safe_open_bytes(root, path, max_bytes=MAX_SOURCE_BYTES + 1)
    except (OSError, UnsafePathError):
        return None
    return data if len(data) <= MAX_SOURCE_BYTES else None


def read_text(repo: RepoRow, path: str) -> str | None:
    data = _read(repo, path)
    return None if data is None else data.decode("utf-8", "replace")


def _read_indexed(repo: RepoRow, path: str, sha256: str) -> str | None:
    """The text of a file, only if it is still the version that was indexed: stored line
    numbers mean nothing in any other."""
    data = _read(repo, path)
    if data is None or hashlib.sha256(data).hexdigest() != sha256:
        return None
    return data.decode("utf-8", "replace")


# -- tree ------------------------------------------------------------------------------------
def tree(conn: sqlite3.Connection, root: str | None, depth: int | None) -> TreeNode:
    """Directory tree of indexed files and symlinks. Directories below ``depth`` are
    returned with ``children = None`` (not loaded); request them with ``path``."""
    base = check_relpath(root.strip("/")) if root and root.strip("/") else ""
    prefix = f"{base}/" if base else ""
    top = TreeNode(name=base.rsplit("/", 1)[-1], path=base, kind="dir", children=[])
    dirs: dict[str, TreeNode] = {base: top}

    def dir_node(path: str) -> TreeNode:
        node = dirs.get(path)
        if node is None:
            parent = dir_node(path.rsplit("/", 1)[0] if "/" in path else "")
            node = TreeNode(name=path.rsplit("/", 1)[-1], path=path, kind="dir", children=[])
            assert parent.children is not None  # noqa: S101 - directories always have a list
            parent.children.append(node)
            dirs[path] = node
        return node

    entries: list[TreeNode] = []
    for r in conn.execute(
        "SELECT path, language, tier, size, parse_status, parse_error, is_test, is_config, "
        "is_generated, is_secret_like, id FROM files ORDER BY path"
    ):
        if r[0].startswith(prefix):
            entries.append(
                TreeNode(
                    name=r[0].rsplit("/", 1)[-1],
                    path=r[0],
                    kind="file",
                    file_id=r[10],
                    language=r[1],
                    tier=r[2],
                    size=r[3],
                    parse_status=r[4],
                    skip_reason=r[5] if r[4] == "skipped" else None,
                    is_test=bool(r[6]),
                    is_config=bool(r[7]),
                    is_generated=bool(r[8]),
                    is_secret_like=bool(r[9]),
                )
            )
    for link in get_meta_json(conn, "symlinks", []):
        if link["path"].startswith(prefix):
            entries.append(
                TreeNode(
                    name=link["path"].rsplit("/", 1)[-1],
                    path=link["path"],
                    kind="symlink",
                    symlink_target=link["target"],
                )
            )
    if base and not entries:
        raise ProblemError(404, "No indexed files under that path.", slug="path-not-found")
    for entry in entries:
        parent = dir_node(entry.path.rsplit("/", 1)[0] if "/" in entry.path else "")
        assert parent.children is not None  # noqa: S101
        parent.children.append(entry)

    def finish(node: TreeNode, level: int) -> None:
        if node.children is None:
            return
        if depth is not None and level + 1 >= depth:  # children sit at level + 1
            for child in node.children:
                if child.kind == "dir":
                    child.children = None
        node.children.sort(key=lambda c: (c.kind != "dir", c.name))
        for child in node.children:
            finish(child, level + 1)

    finish(top, 0)
    return top


# -- file ------------------------------------------------------------------------------------
def _outline(rows: list[sqlite3.Row]) -> list[SymbolOutline]:
    nodes: dict[int, SymbolOutline] = {}
    roots: list[SymbolOutline] = []
    for r in rows:
        nodes[r[0]] = SymbolOutline(
            id=r[0],
            name=r[1],
            qualified_name=r[2],
            kind=r[3],
            start_line=r[4],
            end_line=r[5],
            exported=bool(r[6]),
            children=[],
        )
    for r in rows:
        parent = nodes.get(r[7]) if r[7] is not None else None
        (parent.children if parent is not None else roots).append(nodes[r[0]])
    return roots


def file_content(conn: sqlite3.Connection, repo: RepoRow, path: str) -> FileContent:
    """The current text. Stored metadata is only added if it belongs to the same version."""
    path = check_relpath(path)
    with snapshot(conn):
        return _file_content(conn, repo, path)


def _file_content(conn: sqlite3.Connection, repo: RepoRow, path: str) -> FileContent:
    row = conn.execute(
        "SELECT id, language, tier, size, loc, sha256, parse_status, parse_error, is_test, "
        "is_config, is_generated, is_secret_like FROM files WHERE path = ?",
        (path,),
    ).fetchone()
    if row is None:
        raise ProblemError(404, "That file is not in the index.", slug="file-not-found")
    data = None if row[6] == "skipped" else _read(repo, path)
    text = None if data is None else data.decode("utf-8", "replace")
    digest = row[5] if data is None else hashlib.sha256(data).hexdigest()
    flags = FileFlags(
        is_test=bool(row[8]),
        is_config=bool(row[9]),
        is_generated=bool(row[10]),
        is_secret_like=bool(row[11]),
    )
    if data is not None and text is not None and digest != row[5]:
        return FileContent(
            path=path,
            language=row[1],
            tier=row[2],
            size=len(data),
            loc=count_loc(data),
            line_count=len(text.splitlines()),
            sha256=digest,
            text=text,
            parse_status="partial",
            parse_error=CHANGED,
            flags=flags,
            outline=[],
            commit=None,
        )
    symbols = conn.execute(
        "SELECT id, name, qualified_name, kind, start_line, end_line, exported, parent_id "
        "FROM symbols WHERE file_id = ? ORDER BY start_line, id",
        (row[0],),
    ).fetchall()
    return FileContent(
        path=path,
        language=row[1],
        tier=row[2],
        size=row[3],
        loc=row[4],
        line_count=len(text.splitlines()) if text is not None else 0,
        sha256=row[5],
        text=text,
        parse_status=row[6],
        parse_error=row[7],
        flags=flags,
        outline=_outline(symbols),
        commit=commit_of(conn),
    )


# -- definition --------------------------------------------------------------------------------
def _token_at(text: str, line: int, col: int) -> tuple[str | None, int, int]:
    lines = text.splitlines()
    if line > len(lines):
        return None, 0, 0
    for m in _IDENT.finditer(lines[line - 1]):
        if m.start() <= col <= m.end():
            return m.group(0), m.start(), m.end()
    return None, 0, 0


def definition(
    conn: sqlite3.Connection, repo: RepoRow, path: str, line: int, col: int
) -> DefinitionResponse:
    path = check_relpath(path)
    with snapshot(conn):
        return _definition(conn, repo, path, line, col)


def _definition(
    conn: sqlite3.Connection, repo: RepoRow, path: str, line: int, col: int
) -> DefinitionResponse:
    frow = conn.execute("SELECT id, sha256 FROM files WHERE path = ?", (path,)).fetchone()
    if frow is None:
        raise ProblemError(404, "That file is not in the index.", slug="file-not-found")
    data = _read(repo, path)
    token, _, _ = _token_at((data or b"").decode("utf-8", "replace"), line, col)
    out = DefinitionResponse(path=path, line=line, col=col, token=token, candidates=[])
    if token is None or data is None:
        return out
    if hashlib.sha256(data).hexdigest() != frow[1]:
        out.unresolved_reason = CHANGED
        return out
    # The cursor is on a definition itself.
    own = conn.execute(
        f"SELECT {SYMBOL_COLS} FROM symbols s JOIN files f ON f.id = s.file_id "  # noqa: S608
        "WHERE s.file_id = ? AND s.start_line = ? AND s.name = ?",
        (frow[0], line, token),
    ).fetchall()
    if own:
        out.candidates = [
            DefinitionCandidate(symbol=_ref(r), confidence="confirmed", reason="definition")
            for r in own
        ]
        return out
    edges = conn.execute(
        "SELECT type, dst_kind, dst_id, dst_name, confidence, meta_json FROM edges "
        "WHERE origin_file_id = ? AND line = ? AND type IN "
        "('calls', 'references', 'imports', 'inherits', 'implements') ORDER BY id",
        (frow[0], line),
    ).fetchall()
    seen: set[int] = set()
    unresolved: str | None = None
    for e in edges:
        name = e[3] or ""
        if not re.search(rf"(^|[^A-Za-z0-9_$]){re.escape(token)}($|[^A-Za-z0-9_$])", name):
            continue
        if e[1] == "symbol" and e[2] is not None and e[2] not in seen:
            ref = symbol_ref(conn, e[2])
            if ref is not None:
                seen.add(e[2])
                meta = json.loads(e[5] or "{}")
                out.candidates.append(
                    DefinitionCandidate(
                        symbol=ref, confidence=e[4], reason=meta.get("via") or f"{e[0]} edge"
                    )
                )
        elif e[1] is None:
            unresolved = (
                json.loads(e[5] or "{}").get("reason") or "the reference could not be resolved"
            )
    if out.candidates:
        return out
    if unresolved is not None:
        out.unresolved_reason = unresolved
        return out
    # No edge at this position: fall back to definitions with the same name (inferred).
    rows = conn.execute(
        f"SELECT {SYMBOL_COLS}, s.file_id = ? AS same "  # noqa: S608
        "FROM symbols s JOIN files f ON f.id = s.file_id "
        "WHERE s.name = ? ORDER BY same DESC, f.path, s.start_line LIMIT 10",
        (frow[0], token),
    ).fetchall()
    out.candidates = [
        DefinitionCandidate(
            symbol=_ref(r),
            confidence="inferred",
            reason="name match" + (" in this file" if r[7] else ""),
        )
        for r in rows
    ]
    return out


# -- references --------------------------------------------------------------------------------
def references(
    conn: sqlite3.Connection, repo: RepoRow, symbol_id: int, page: int, page_size: int
) -> ReferencePage:
    with snapshot(conn):
        return _references(conn, repo, symbol_id, page, page_size)


def _references(
    conn: sqlite3.Connection, repo: RepoRow, symbol_id: int, page: int, page_size: int
) -> ReferencePage:
    target = symbol_ref(conn, symbol_id)
    if target is None:
        raise ProblemError(404, f"Symbol {symbol_id} was not found.", slug="symbol-not-found")
    total = conn.execute(
        "SELECT COUNT(*) FROM edges WHERE dst_kind = 'symbol' AND dst_id = ? AND type != 'defines'",
        (symbol_id,),
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT e.id, e.type, e.confidence, f.path, e.line, e.src_kind, e.src_id, f.sha256 "
        "FROM edges e "
        "JOIN files f ON f.id = e.origin_file_id WHERE e.dst_kind = 'symbol' AND e.dst_id = ? "
        "AND e.type != 'defines' ORDER BY f.path, e.line, e.id LIMIT ? OFFSET ?",
        (symbol_id, page_size, (page - 1) * page_size),
    ).fetchall()
    texts: dict[str, list[str]] = {}
    items = []
    for r in rows:
        if r[3] not in texts:
            texts[r[3]] = (_read_indexed(repo, r[3], r[7]) or "").splitlines()
        lines = texts[r[3]]
        excerpt = lines[r[4] - 1].strip()[:300] if r[4] and 0 < r[4] <= len(lines) else None
        items.append(
            Reference(
                edge_id=r[0],
                edge_type=r[1],
                confidence=r[2],
                path=r[3],
                line=r[4],
                from_symbol=symbol_ref(conn, r[6]) if r[5] == "symbol" else None,
                excerpt=excerpt,
            )
        )
    return ReferencePage(page=page, page_size=page_size, total=total, symbol=target, items=items)


# -- symbols -------------------------------------------------------------------------------------
def _symbol_pagerank(db_path: Path) -> dict[int, float]:
    graph = graph_for(db_path)
    return {int(k.split(":", 1)[1]): v for k, v in graph.pagerank("symbol").items()}


def symbol_page(
    conn: sqlite3.Connection,
    db_path: Path,
    q: str | None,
    kinds: Sequence[str] | None,
    path_glob: str | None,
    exported: bool | None,
    page: int,
    page_size: int,
) -> SymbolPage:
    pr = _symbol_pagerank(db_path)
    hits, total = symbol_search(
        conn,
        q,
        kinds=kinds,
        path_glob=path_glob,
        exported=exported,
        pagerank=pr,
        page=page,
        page_size=page_size,
    )
    return SymbolPage(
        page=page,
        page_size=page_size,
        total=total,
        items=[
            SymbolSummary(
                id=h.id,
                name=h.name,
                qualified_name=h.qualified_name,
                kind=h.kind,  # type: ignore[arg-type]
                path=h.path,
                start_line=h.start_line,
                end_line=h.end_line,
                signature=h.signature,
                exported=h.exported,
                pagerank=h.pagerank,
                match=h.match,
            )
            for h in hits
        ],
    )


def _related(
    conn: sqlite3.Connection, sql: str, params: tuple[Any, ...], endpoint: str
) -> list[RelatedSymbol]:
    out = []
    for r in conn.execute(sql, params).fetchall():
        other_kind, other_id = (r[0], r[1]) if endpoint == "src" else (r[2], r[3])
        ref = (
            symbol_ref(conn, other_id) if other_kind == "symbol" and other_id is not None else None
        )
        out.append(
            RelatedSymbol(
                symbol=ref,
                name=ref.qualified_name if ref else (r[4] or ""),
                edge_type=r[5],
                confidence=r[6],
                line=r[7],
                path=r[8],
            )
        )
    return out


_EDGE_SELECT = (
    "SELECT e.src_kind, e.src_id, e.dst_kind, e.dst_id, e.dst_name, e.type, e.confidence, "
    "e.line, f.path "
    "FROM edges e JOIN files f ON f.id = e.origin_file_id "
)


def symbol_detail(conn: sqlite3.Connection, db_path: Path, symbol_id: int) -> SymbolDetail:
    row = conn.execute(
        "SELECT s.id, s.name, s.qualified_name, s.kind, f.path, s.start_line, s.end_line, "
        "s.signature, s.exported, s.parent_id, s.docstring, s.decorators_json, s.start_col, "
        "s.end_col, f.language "
        "FROM symbols s JOIN files f ON f.id = s.file_id WHERE s.id = ?",
        (symbol_id,),
    ).fetchone()
    if row is None:
        raise ProblemError(404, f"Symbol {symbol_id} was not found.", slug="symbol-not-found")
    children = conn.execute(
        f"SELECT {SYMBOL_COLS} FROM symbols s JOIN files f ON f.id = s.file_id "  # noqa: S608
        "WHERE s.parent_id = ? ORDER BY s.start_line, s.id",
        (symbol_id,),
    ).fetchall()
    sid = (symbol_id,)
    incoming = "WHERE e.dst_kind = 'symbol' AND e.dst_id = ? AND "
    outgoing = "WHERE e.src_kind = 'symbol' AND e.src_id = ? AND "
    hierarchy = "e.type IN ('inherits', 'implements')"
    callers = _related(
        conn, f"{_EDGE_SELECT}{incoming}e.type = 'calls' ORDER BY f.path, e.line", sid, "src"
    )
    callees = _related(
        conn, f"{_EDGE_SELECT}{outgoing}e.type = 'calls' ORDER BY e.line, e.id", sid, "dst"
    )
    bases = _related(conn, f"{_EDGE_SELECT}{outgoing}{hierarchy} ORDER BY e.id", sid, "dst")
    subclasses = _related(
        conn, f"{_EDGE_SELECT}{incoming}{hierarchy} ORDER BY f.path, e.line", sid, "src"
    )
    refs = conn.execute(
        "SELECT COUNT(*) FROM edges WHERE dst_kind = 'symbol' AND dst_id = ? AND type != 'defines'",
        sid,
    ).fetchone()[0]
    unresolved = conn.execute(
        "SELECT COUNT(*) FROM edges WHERE src_kind = 'symbol' AND src_id = ? "
        "AND type = 'calls' AND confidence = 'unresolved'",
        sid,
    ).fetchone()[0]
    ep = conn.execute(
        "SELECT method, path FROM endpoints WHERE handler_symbol_id = ? ORDER BY id LIMIT 1", sid
    ).fetchone()
    pr = _symbol_pagerank(db_path).get(symbol_id)
    return SymbolDetail(
        id=row[0],
        name=row[1],
        qualified_name=row[2],
        kind=row[3],
        path=row[4],
        start_line=row[5],
        end_line=row[6],
        signature=row[7],
        exported=bool(row[8]),
        pagerank=pr,
        match=None,
        parent=symbol_ref(conn, row[9]) if row[9] is not None else None,
        children=[_ref(c) for c in children],
        docstring=row[10],
        decorators=json.loads(row[11] or "[]"),
        start_col=row[12],
        end_col=row[13],
        language=row[14],
        callers=callers,
        callees=callees,
        bases=bases,
        subclasses=subclasses,
        references_count=refs,
        unresolved_calls=unresolved,
        endpoint=f"{ep[0]} {ep[1]}" if ep else None,
    )
