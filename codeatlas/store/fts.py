"""Keyword and symbol search over SQLite FTS5 (SPEC §10.1).

User input never reaches FTS5 query syntax directly: queries are split into words and
each word is emitted as a quoted string, so operators, column filters and quotes in the
input are inert.
"""

from __future__ import annotations

import fnmatch
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from codeatlas.indexing.chunking import split_identifier

_WORD = re.compile(r"[A-Za-z0-9_]+")
KEYWORD_CANDIDATES = 1000
#: bm25 column weights for (text, path, identifiers).
BM25_WEIGHTS = (1.0, 2.0, 1.5)
SNIPPET_CONTEXT = 1
MAX_HIGHLIGHTS = 20


def query_terms(q: str) -> list[str]:
    """Words of the query plus their camelCase/snake_case parts (deduplicated)."""
    out: dict[str, None] = {}
    for m in _WORD.finditer(q):
        word = m.group(0)
        out.setdefault(word.lower(), None)
        parts = split_identifier(word)
        if len(parts) > 1:
            for p in parts:
                out.setdefault(p, None)
    return list(out)


def _fts_query(words: list[str], *, conjunction: bool) -> str:
    quoted = [f'"{w}"' for w in words]
    if quoted:
        quoted[-1] += "*"  # the word being typed may be a prefix
    return (" AND " if conjunction else " OR ").join(quoted)


@dataclass(slots=True)
class Highlight:
    line: int
    start_col: int
    end_col: int


@dataclass(slots=True)
class KeywordHit:
    kind: str  # chunk | file
    path: str
    language: str | None
    start_line: int | None
    end_line: int | None
    snippet: str | None
    snippet_start_line: int | None
    highlights: list[Highlight]
    symbol_id: int | None
    bm25: float | None
    rank: int
    score: float
    chunk_id: int | None = None


def sql_filters(
    conn: sqlite3.Connection,
    langs: Sequence[str] | None,
    path_glob: str | None,
    exclude_secrets: bool,
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    args: list[object] = []
    if langs:
        clauses.append(f"f.language IN ({','.join('?' * len(langs))})")
        args.extend(langs)
    if path_glob:
        conn.create_function("codeatlas_glob", 2, fnmatch.fnmatchcase, deterministic=True)
        clauses.append("codeatlas_glob(f.path, ?)")
        args.append(path_glob)
    if exclude_secrets:
        clauses.append("f.is_secret_like = 0")
    return (" AND " + " AND ".join(clauses)) if clauses else "", args


def make_snippet(text: str, start_line: int, words: list[str]) -> tuple[str, int, list[Highlight]]:
    lines = text.split("\n")
    lowered = [ln.lower() for ln in lines]
    first = next((i for i, ln in enumerate(lowered) if any(w in ln for w in words)), 0)
    lo = max(0, first - SNIPPET_CONTEXT)
    hi = min(len(lines), first + SNIPPET_CONTEXT + 2)
    highlights: list[Highlight] = []
    for i in range(lo, hi):
        for w in words:
            pos = lowered[i].find(w)
            while pos >= 0 and len(highlights) < MAX_HIGHLIGHTS:
                highlights.append(Highlight(start_line + i, pos, pos + len(w)))
                pos = lowered[i].find(w, pos + len(w))
    highlights.sort(key=lambda h: (h.line, h.start_col))
    return "\n".join(lines[lo:hi]), start_line + lo, highlights


def keyword_search(
    conn: sqlite3.Connection,
    q: str,
    *,
    langs: Sequence[str] | None = None,
    path_glob: str | None = None,
    exclude_secrets: bool = False,
    page: int = 1,
    page_size: int = 20,
    snippets: bool = True,
) -> tuple[list[KeywordHit], int]:
    """Chunks ranked by bm25 (all words must match, else any word) after an exact-word tier,
    preceded by files whose path contains every query word. Returns ``(page items, total)``."""
    words = query_terms(q)
    if not words:
        return [], 0
    where, args = sql_filters(conn, langs, path_glob, exclude_secrets)

    path_words = [m.group(0).lower() for m in _WORD.finditer(q)]
    files: list[KeywordHit] = []
    if path_words:
        like = " AND ".join("instr(LOWER(f.path), ?) > 0" for _ in path_words)
        rows = conn.execute(
            f"SELECT f.path, f.language FROM files f WHERE {like}{where} "  # noqa: S608
            "ORDER BY LENGTH(f.path), f.path LIMIT 20",
            [*path_words, *args],
        ).fetchall()
        for i, (path, language) in enumerate(rows, 1):
            files.append(
                KeywordHit("file", path, language, None, None, None, None, [], None, None, i, 0.0)
            )

    weights = ", ".join(str(w) for w in BM25_WEIGHTS)
    # Keep only scores and metadata in SQLite's ranking sort and in the Python list.
    exact = [
        re.compile(rf"(?<![A-Za-z0-9_$]){re.escape(w)}(?![A-Za-z0-9_$])", re.IGNORECASE)
        for w in dict.fromkeys(path_words)
    ]
    ranked: list[tuple[int, float, str, int, int, str | None, int, int | None]] = []
    for conjunction in (True, False):
        candidates = conn.execute(
            "WITH ranked AS MATERIALIZED ("  # noqa: S608
            "SELECT c.id, f.path, f.language, c.start_line, c.end_line, c.symbol_id, "
            f"bm25(chunks_fts, {weights}) AS score "
            "FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid "
            "JOIN files f ON f.id = c.file_id "
            f"WHERE chunks_fts MATCH ?{where} ORDER BY score, f.path, c.start_line, c.id LIMIT ?) "
            "SELECT ranked.*, c.text FROM ranked JOIN chunks c ON c.id = ranked.id",
            [_fts_query(words, conjunction=conjunction), *args, KEYWORD_CANDIDATES],
        )
        for cid, path, language, start, end, sid, score, body in candidates:
            matching = sum(1 for rx in exact if rx.search(body))
            ranked.append((-matching, score, path, start, cid, language, end, sid))
        if ranked or len(words) == 1:
            break
    ranked.sort()
    for f in files:
        f.score = 1.0 - ranked[0][1] if ranked else 1.0
    total = len(files) + len(ranked)
    offset = (page - 1) * page_size
    selected = files[offset : offset + page_size]
    first = max(0, offset - len(files))
    wanted = ranked[first : first + page_size - len(selected)]
    bodies: dict[int, str] = {}
    if snippets and wanted:
        ids = [r[4] for r in wanted]
        marks = ",".join("?" * len(ids))
        bodies = dict(conn.execute(f"SELECT id, text FROM chunks WHERE id IN ({marks})", ids))  # noqa: S608
    for rank, (_, score, path, start, cid, language, end, sid) in enumerate(wanted, first + 1):
        body = bodies.get(cid)
        snippet, snippet_start, highlights = (
            make_snippet(body, start, words) if body is not None else (None, None, [])
        )
        selected.append(
            KeywordHit(
                "chunk",
                path,
                language,
                start,
                end,
                snippet,
                snippet_start,
                highlights,
                sid,
                float(score),
                rank,
                -float(score),
                cid,
            )
        )
    return selected, total


# -- symbols ---------------------------------------------------------------------------------
MATCH_TIERS = {"exact": 4.0, "prefix": 3.0, "substring": 2.0, "fuzzy": 1.0}
EXPORTED_BOOST = 0.2
PAGERANK_BOOST = 0.5
QN_ONLY_PENALTY = 0.5


@dataclass(slots=True)
class SymbolHit:
    id: int
    name: str
    qualified_name: str
    kind: str
    path: str
    start_line: int
    end_line: int
    signature: str | None
    exported: bool
    match: str | None
    score: float
    pagerank: float | None = None
    language: str | None = None


def _subsequence(needle: str, hay: str) -> bool:
    it = iter(hay)
    return all(ch in it for ch in needle)


def symbol_search(
    conn: sqlite3.Connection,
    q: str | None,
    *,
    kinds: Sequence[str] | None = None,
    langs: Sequence[str] | None = None,
    path_glob: str | None = None,
    exported: bool | None = None,
    exclude_secrets: bool = False,
    pagerank: dict[int, float] | None = None,
    page: int = 1,
    page_size: int = 50,
    signatures: bool = True,
) -> tuple[list[SymbolHit], int]:
    """exact > prefix > substring (trigram) > fuzzy (subsequence); exported and
    high-PageRank symbols are boosted within a tier."""
    clauses: list[str] = []
    args: list[object] = []
    if kinds:
        clauses.append(f"s.kind IN ({','.join('?' * len(kinds))})")
        args.extend(kinds)
    if exported is not None:
        clauses.append("s.exported = ?")
        args.append(int(exported))
    where = (" AND " + " AND ".join(clauses)) if clauses else ""
    scope, scope_args = sql_filters(conn, langs, path_glob, exclude_secrets)
    where += scope
    args.extend(scope_args)
    base = (
        "SELECT s.id, s.name, s.qualified_name, s.kind, f.path, s.start_line, s.end_line, "
        "NULL, s.exported, f.language FROM symbols s JOIN files f ON f.id = s.file_id "
        "WHERE 1=1"
    )
    pr = pagerank or {}
    max_pr = max(pr.values(), default=0.0) or 1.0

    def hit(row: sqlite3.Row, match: str | None) -> SymbolHit:
        sid = int(row[0])
        p = pr.get(sid)
        score = MATCH_TIERS.get(match or "", 0.0)
        score += EXPORTED_BOOST * bool(row[8]) + PAGERANK_BOOST * ((p or 0.0) / max_pr)
        return SymbolHit(
            sid,
            str(row[1]),
            str(row[2]),
            str(row[3]),
            str(row[4]),
            int(row[5]),
            int(row[6]),
            row[7] if row[7] is None else str(row[7]),
            bool(row[8]),
            match,
            score,
            p,
            row[9],
        )

    def with_signatures(hits: list[SymbolHit]) -> list[SymbolHit]:
        if signatures and hits:
            ids = [h.id for h in hits]
            marks = ",".join("?" * len(ids))
            values = dict(
                conn.execute(
                    f"SELECT id, signature FROM symbols WHERE id IN ({marks})",  # noqa: S608
                    ids,
                )
            )
            for h in hits:
                h.signature = values.get(h.id)
        return hits

    start = (page - 1) * page_size
    if not q or not q.strip():
        total = conn.execute(
            "SELECT COUNT(*) FROM symbols s JOIN files f ON f.id = s.file_id WHERE 1=1" + where,  # noqa: S608
            args,
        ).fetchone()[0]
        rows = conn.execute(
            f"{base}{where} ORDER BY s.qualified_name, s.id LIMIT ? OFFSET ?",
            [*args, page_size, start],
        )
        return with_signatures([hit(r, None) for r in rows]), total

    needle = q.strip()
    lowered = needle.lower()
    found: dict[int, SymbolHit] = {}

    def add(sql: str, params: list[object], match: str, penalty: float = 0.0) -> None:
        for r in conn.execute(sql, params):
            if r[0] not in found:
                found[r[0]] = h = hit(r, match)
                h.score -= penalty

    escaped = lowered.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like_name = f"{base} AND LOWER(s.name) LIKE ? ESCAPE '\\'{where}"
    like_qn = f"{base} AND LOWER(s.qualified_name) LIKE ? ESCAPE '\\'{where}"
    add(f"{base} AND (s.name = ? OR s.qualified_name = ?){where}", [needle, needle, *args], "exact")
    add(f"{base} AND LOWER(s.name) = ?{where}", [lowered, *args], "exact")
    if "." in needle or "::" in needle:  # dotted tail of a qualified name: Class.method
        add(like_qn, [f"%.{escaped}", *args], "exact")
        add(like_qn, [f"%::{escaped}", *args], "exact")
    add(like_name, [f"{escaped}%", *args], "prefix")
    if len(needle) >= 3:
        quoted = '"' + needle.replace('"', '""') + '"'
        in_fts = "SELECT rowid FROM symbols_fts WHERE symbols_fts MATCH ?"
        fts = f"{base} AND s.id IN ({in_fts}){where}"
        add(fts, [f"name: {quoted}", *args], "substring")
        # Only the qualified name matches (a member of a matching class): ranked lower.
        add(fts, [f"qualified_name: {quoted}", *args], "substring", QN_ONLY_PENALTY)
    else:
        add(like_name, [f"%{escaped}%", *args], "substring")
    if len(lowered) >= 2:
        for r in conn.execute(f"{base}{where}", args):
            if r[0] not in found and _subsequence(lowered, str(r[1]).lower()):
                found[r[0]] = hit(r, "fuzzy")
    hits = sorted(found.values(), key=lambda h: (-h.score, len(h.name), h.qualified_name, h.id))
    return with_signatures(hits[start : start + page_size]), len(hits)
