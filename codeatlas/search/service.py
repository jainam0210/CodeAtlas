"""All five search modes behind one function (SPEC §10, §15 Search).

* ``keyword``: FTS5 bm25 (``store/fts.py``).
* ``symbol``: exact > prefix > substring > fuzzy (``store/fts.py``).
* ``semantic``: cosine top-k over chunk embeddings (``search/vectors.py``).
* ``hybrid``: Reciprocal Rank Fusion (k = 60) over the keyword, semantic and symbol
  rankings. The fusion unit is a chunk: a symbol hit maps to the chunk that holds it, a
  path hit stays a file result.
* ``hybrid_graph``: ``hybrid`` plus the 1-hop ``imports``/``calls`` neighbours of the top 5
  results at 0.5x their parent's score, and a small PageRank prior.

Every result carries its per-signal scores and ranks (``SignalScores``).
"""

from __future__ import annotations

import fnmatch
import heapq
import sqlite3
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from codeatlas.config import AppConfig
from codeatlas.graph.model import GRAPHS, RepoGraph
from codeatlas.search.embeddings import EmbeddingUnavailableError
from codeatlas.search.refs import symbol_ref
from codeatlas.search.semantic import SemanticStatus, query_embedder, semantic_status
from codeatlas.search.vectors import VECTORS
from codeatlas.server.models.common import SearchMode, SymbolRef
from codeatlas.server.models.search import (
    HighlightRange,
    SearchPage,
    SearchResult,
    SearchSignal,
    SignalScores,
)
from codeatlas.store.app_store import RepoRow
from codeatlas.store.fts import (
    keyword_search,
    make_snippet,
    query_terms,
    sql_filters,
    symbol_search,
)

RRF_K = 60
#: Candidates taken from each signal before fusion.
CANDIDATES = 200
GRAPH_SEEDS = 5
GRAPH_NEIGHBOURS_PER_SEED = 40
GRAPH_DECAY = 0.5
GRAPH_EDGE_TYPES = frozenset({"imports", "calls"})
#: Weight of the normalized PageRank prior in ``hybrid_graph``. RRF scores of top results
#: are about 1/61, so the prior can reorder near-ties but never outranks a real hit.
#: Not tuned: the SPEC §18.2 dev run only compared the modes as they are.
PAGERANK_PRIOR = 0.002


@dataclass
class SearchRequest:
    q: str
    mode: SearchMode
    langs: list[str] | None = None
    path_glob: str | None = None
    exclude_secrets: bool = False
    page: int = 1
    page_size: int = 20
    #: AI context retrieval never includes secret-like files (SPEC §11.2).
    for_ai: bool = False


@dataclass
class SearchEnv:
    conn: sqlite3.Connection
    db_path: Path
    repo: RepoRow
    config: AppConfig
    settings: dict[str, Any]


@dataclass
class _Cand:
    key: str  # chunk:<id> | file:<path> | symbol:<id>
    signals: SignalScores = field(default_factory=SignalScores)
    score: float = 0.0


@dataclass(frozen=True, slots=True)
class ChunkRow:
    id: int
    file_id: int
    path: str
    language: str | None
    start_line: int
    end_line: int
    text: str
    symbol_id: int | None
    content_hash: str
    is_secret_like: bool
    provider_text: str | None


def chunk_rows(
    conn: sqlite3.Connection, ids: Sequence[int], *, text: bool = True
) -> dict[int, ChunkRow]:
    out: dict[int, ChunkRow] = {}
    columns = "c.text, c.provider_text" if text else "'', NULL"
    for start in range(0, len(ids), 500):
        part = list(ids[start : start + 500])
        marks = ",".join("?" * len(part))
        sql = (
            "SELECT c.id, c.file_id, f.path, f.language, c.start_line, c.end_line, "  # noqa: S608
            f"c.symbol_id, c.content_hash, f.is_secret_like, {columns} FROM chunks c "
            f"JOIN files f ON f.id = c.file_id WHERE c.id IN ({marks})"
        )
        rows = conn.execute(sql, part).fetchall()
        for r in rows:
            out[r[0]] = ChunkRow(
                r[0], r[1], r[2], r[3], r[4], r[5], r[9], r[6], r[7], bool(r[8]), r[10]
            )
    return out


def _allowed(row_path: str, language: str | None, secret: bool, req: SearchRequest) -> bool:
    if req.langs and language not in req.langs:
        return False
    if req.path_glob and not fnmatch.fnmatchcase(row_path, req.path_glob):
        return False
    return not (secret and (req.exclude_secrets or req.for_ai))


def _filtered_chunk_ids(conn: sqlite3.Connection, req: SearchRequest) -> set[int] | None:
    if not (req.langs or req.path_glob or req.exclude_secrets or req.for_ai):
        return None
    where, args = sql_filters(conn, req.langs, req.path_glob, req.exclude_secrets or req.for_ai)
    rows = conn.execute(
        "SELECT c.id FROM chunks c JOIN files f ON f.id = c.file_id WHERE 1=1" + where,  # noqa: S608
        args,
    )
    return {r[0] for r in rows}


def symbol_chunks(conn: sqlite3.Connection, symbol_ids: Sequence[int]) -> dict[int, int]:
    """The chunk holding each symbol: its own chunk, else the smallest chunk covering its
    first line (module-level variables live in windowed chunks)."""
    out: dict[int, int] = {}
    ids = list(dict.fromkeys(symbol_ids))
    for start in range(0, len(ids), 500):
        part = ids[start : start + 500]
        marks = ",".join("?" * len(part))
        for sid, cid in conn.execute(
            f"SELECT symbol_id, MIN(id) FROM chunks WHERE symbol_id IN ({marks}) "  # noqa: S608
            "GROUP BY symbol_id",
            part,
        ):
            out[sid] = cid
        missing = [s for s in part if s not in out]
        if missing:
            marks = ",".join("?" * len(missing))
            rows = conn.execute(
                "SELECT s.id, (SELECT c.id FROM chunks c WHERE c.file_id = s.file_id "  # noqa: S608
                "AND c.start_line <= s.start_line AND c.end_line >= s.start_line "
                "ORDER BY c.end_line - c.start_line, c.id LIMIT 1) "
                f"FROM symbols s WHERE s.id IN ({marks})",
                missing,
            )
            out.update((sid, cid) for sid, cid in rows if cid is not None)
    return out


def file_chunks(conn: sqlite3.Connection, file_ids: Sequence[int]) -> dict[int, int]:
    if not file_ids:
        return {}
    marks = ",".join("?" * len(file_ids))
    rows = conn.execute(
        "SELECT f.id, (SELECT c.id FROM chunks c WHERE c.file_id = f.id "  # noqa: S608
        "ORDER BY c.start_line, c.id LIMIT 1) "
        f"FROM files f WHERE f.id IN ({marks})",
        file_ids,
    )
    return {fid: cid for fid, cid in rows if cid is not None}


def file_chunk(conn: sqlite3.Connection, file_id: int) -> int | None:
    return file_chunks(conn, [file_id]).get(file_id)


def rrf(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal Rank Fusion: ``sum(1 / (k + rank))`` with 1-based ranks."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return scores


class SemanticUnavailableError(Exception):
    pass


def _semantic(
    env: SearchEnv, req: SearchRequest, status: SemanticStatus
) -> list[tuple[int, float]]:
    if not status.available or status.model is None:
        raise SemanticUnavailableError(status.reason or "Semantic search is unavailable.")
    try:
        embedder = query_embedder(env.config, env.settings, env.repo, status)
        query = embedder.embed_query(req.q)
    except EmbeddingUnavailableError as exc:
        raise SemanticUnavailableError(str(exc)) from exc
    index = VECTORS.get(env.db_path, status.model)
    return index.top_k(query, CANDIDATES, _filtered_chunk_ids(env.conn, req))


def _keyword_cands(env: SearchEnv, req: SearchRequest, cands: dict[str, _Cand]) -> list[str]:
    hits, _ = keyword_search(
        env.conn,
        req.q,
        langs=req.langs,
        path_glob=req.path_glob,
        exclude_secrets=req.exclude_secrets or req.for_ai,
        page=1,
        page_size=CANDIDATES,
        snippets=False,
    )
    order: list[str] = []
    for rank, h in enumerate(hits, 1):
        key = f"chunk:{h.chunk_id}" if h.kind == "chunk" else f"file:{h.path}"
        if key in cands and cands[key].signals.keyword_rank is not None:
            continue
        c = cands.setdefault(key, _Cand(key))
        c.signals.keyword = h.bm25
        c.signals.keyword_rank = rank
        order.append(key)
    return order


def _symbol_cands(env: SearchEnv, req: SearchRequest, cands: dict[str, _Cand]) -> list[str]:
    hits, _ = symbol_search(
        env.conn,
        req.q,
        langs=req.langs,
        path_glob=req.path_glob,
        exclude_secrets=req.exclude_secrets or req.for_ai,
        pagerank=symbol_pageranks(GRAPHS.get(env.db_path)),
        page=1,
        page_size=CANDIDATES,
        signatures=False,
    )
    where = symbol_chunks(env.conn, [h.id for h in hits])
    order: list[str] = []
    for rank, h in enumerate(hits, 1):
        cid = where.get(h.id)
        key = f"chunk:{cid}" if cid is not None else f"symbol:{h.id}"
        c = cands.setdefault(key, _Cand(key))
        if c.signals.symbol_rank is None:
            c.signals.symbol = round(h.score, 6)
            c.signals.symbol_rank = rank
            c.signals.pagerank = h.pagerank
            order.append(key)
    return order


def _secret_paths(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT path FROM files WHERE is_secret_like = 1")}


def symbol_pageranks(graph: RepoGraph) -> dict[int, float]:
    return {int(k.split(":", 1)[1]): v for k, v in graph.pagerank("symbol").items()}


def _node_for(conn: sqlite3.Connection, key: str, rows: dict[int, ChunkRow]) -> str | None:
    kind, _, ident = key.partition(":")
    if kind == "symbol":
        return key
    if kind == "chunk":
        row = rows.get(int(ident))
        if row is None:
            return None
        return f"symbol:{row.symbol_id}" if row.symbol_id is not None else f"file:{row.file_id}"
    found = conn.execute("SELECT id FROM files WHERE path = ?", (ident,)).fetchone()
    return f"file:{found[0]}" if found else None


def _graph_boost(
    env: SearchEnv, req: SearchRequest, cands: dict[str, _Cand], ranked: list[str]
) -> bool:
    graph = GRAPHS.get(env.db_path)
    seeds = ranked[:GRAPH_SEEDS]
    rows = chunk_rows(
        env.conn, [int(k.split(":")[1]) for k in seeds if k.startswith("chunk:")], text=False
    )
    secret = _secret_paths(env.conn) if (req.exclude_secrets or req.for_ai) else set()
    outs, ins = graph.out_edges(), graph.in_edges()
    limited = False
    for seed in seeds:
        node = _node_for(env.conn, seed, rows)
        if node is None:
            continue
        parent_score = cands[seed].score
        neighbours: set[str] = set()
        for e in outs.get(node, []):
            if e.type in GRAPH_EDGE_TYPES:
                neighbours.add(e.target)
        for e in ins.get(node, []):
            if e.type in GRAPH_EDGE_TYPES:
                neighbours.add(e.source)
        allowed = (
            nid
            for nid in neighbours
            if (n := graph.nodes.get(nid)) is not None
            and n.path is not None
            and _allowed(n.path, n.language, n.path in secret, req)
        )
        nearby = heapq.nsmallest(GRAPH_NEIGHBOURS_PER_SEED + 1, allowed)
        if len(nearby) > GRAPH_NEIGHBOURS_PER_SEED:
            limited = True
            nearby.pop()
        file_ids = [int(nid.split(":")[1]) for nid in nearby if nid.startswith("file:")]
        symbol_ids = [int(nid.split(":")[1]) for nid in nearby if nid.startswith("symbol:")]
        files = file_chunks(env.conn, file_ids)
        symbols = symbol_chunks(env.conn, symbol_ids)
        for cid in dict.fromkeys([*files.values(), *symbols.values()]):
            key = f"chunk:{cid}"
            boost = GRAPH_DECAY * parent_score
            c = cands.setdefault(key, _Cand(key))
            if c.signals.graph is None or boost > c.signals.graph:
                c.signals.graph = round(boost, 6)
                c.signals.graph_parent = seed
            c.score = max(c.score, boost)
    pr_file = graph.pagerank("file")
    pr_sym = graph.pagerank("symbol")
    max_f = max(pr_file.values(), default=0.0) or 1.0
    max_s = max(pr_sym.values(), default=0.0) or 1.0
    chunk_info = chunk_rows(
        env.conn, [int(k.split(":")[1]) for k in cands if k.startswith("chunk:")], text=False
    )
    for key, c in cands.items():
        node = _node_for(env.conn, key, chunk_info)
        if node is None:
            continue
        if node.startswith("symbol:"):
            pr = pr_sym.get(node, 0.0) / max_s
        else:
            pr = pr_file.get(node, 0.0) / max_f
        c.signals.pagerank = round(pr_sym.get(node) or pr_file.get(node) or 0.0, 6)
        c.score += PAGERANK_PRIOR * pr
    return limited


def ranked_candidates(
    env: SearchEnv, req: SearchRequest, status: SemanticStatus
) -> tuple[list[_Cand], str | None, list[SearchSignal]]:
    """Ranked candidates, an optional notice, and the signals actually used."""
    cands: dict[str, _Cand] = {}
    notice = status.reason if status.available else None
    if req.mode in ("keyword", "symbol"):
        ranker = _keyword_cands if req.mode == "keyword" else _symbol_cands
        order = ranker(env, req, cands)
        for rank, key in enumerate(order, 1):
            cands[key].score = 1.0 / rank
        return [cands[k] for k in order], None, [req.mode]
    if req.mode == "semantic":
        try:
            hits = _semantic(env, req, status)
        except SemanticUnavailableError as exc:
            return [], f"Semantic search is unavailable: {exc}", []
        out = []
        for rank, (cid, cos) in enumerate(hits, 1):
            c = _Cand(f"chunk:{cid}")
            c.signals.semantic = cos
            c.signals.semantic_rank = rank
            c.score = cos
            out.append(c)
        return out, status.reason, ["semantic"]
    signals: list[SearchSignal] = ["keyword", "symbol"]
    rankings = [_keyword_cands(env, req, cands)]
    try:
        semantic: list[str] = []
        for rank, (cid, cos) in enumerate(_semantic(env, req, status), 1):
            key = f"chunk:{cid}"
            c = cands.setdefault(key, _Cand(key))
            c.signals.semantic = cos
            c.signals.semantic_rank = rank
            semantic.append(key)
        rankings.append(semantic)
        signals.append("semantic")
    except SemanticUnavailableError as exc:
        unavailable = f"The semantic signal is unavailable ({exc}); fused keyword and symbol only."
        notice = f"{unavailable} {notice}" if notice else unavailable
    rankings.append(_symbol_cands(env, req, cands))
    for key, score in rrf(rankings).items():
        cands[key].signals.rrf = round(score, 6)
        cands[key].score = score
    if req.mode == "hybrid_graph":
        ranked = sorted(cands, key=lambda k: (-cands[k].score, k))
        if _graph_boost(env, req, cands, ranked):
            capped = (
                f"Graph expansion considers up to {GRAPH_NEIGHBOURS_PER_SEED} neighbours per seed."
            )
            notice = f"{notice} {capped}" if notice else capped
        signals.append("graph")
    return sorted(cands.values(), key=lambda c: (-c.score, c.key)), notice, signals


def _results(env: SearchEnv, cands: list[_Cand], q: str) -> list[SearchResult]:
    words = query_terms(q)
    rows = chunk_rows(
        env.conn, [int(c.key.split(":")[1]) for c in cands if c.key.startswith("chunk:")]
    )
    out: list[SearchResult] = []
    for c in cands:
        kind, _, ident = c.key.partition(":")
        if kind == "chunk" and int(ident) in rows:
            row = rows[int(ident)]
            snippet, snippet_start, highlights = make_snippet(row.text, row.start_line, words)
            out.append(
                SearchResult(
                    kind="chunk",
                    path=row.path,
                    language=row.language,
                    start_line=row.start_line,
                    end_line=row.end_line,
                    snippet=snippet,
                    snippet_start_line=snippet_start,
                    highlights=[
                        HighlightRange(line=h.line, start_col=h.start_col, end_col=h.end_col)
                        for h in highlights
                    ],
                    symbol=symbol_ref(env.conn, row.symbol_id)
                    if row.symbol_id is not None
                    else None,
                    score=round(c.score, 6),
                    signals=c.signals,
                )
            )
        elif kind == "symbol":
            ref: SymbolRef | None = symbol_ref(env.conn, int(ident))
            if ref is None:
                continue
            lang = env.conn.execute(
                "SELECT language FROM files WHERE path = ?", (ref.path,)
            ).fetchone()
            out.append(
                SearchResult(
                    kind="symbol",
                    path=ref.path,
                    language=lang[0] if lang else None,
                    start_line=ref.start_line,
                    end_line=ref.end_line,
                    snippet=None,
                    snippet_start_line=None,
                    highlights=[],
                    symbol=ref,
                    score=round(c.score, 6),
                    signals=c.signals,
                )
            )
        elif kind == "file":
            lang = env.conn.execute(
                "SELECT language FROM files WHERE path = ?", (ident,)
            ).fetchone()
            out.append(
                SearchResult(
                    kind="file",
                    path=ident,
                    language=lang[0] if lang else None,
                    start_line=None,
                    end_line=None,
                    snippet=None,
                    snippet_start_line=None,
                    highlights=[],
                    symbol=None,
                    score=round(c.score, 6),
                    signals=c.signals,
                )
            )
    return out


def run_search(env: SearchEnv, req: SearchRequest, *, notice: str | None = None) -> SearchPage:
    started = time.perf_counter()
    status = semantic_status(env.conn)
    signals: list[SearchSignal]
    if req.mode == "symbol":
        signals = ["symbol"]
        items, total = symbol_page(env, req)
    elif req.mode == "keyword":
        signals = ["keyword"]
        items, total = keyword_page(env, req)
    else:
        cands, extra, signals = ranked_candidates(env, req, status)
        total = len(cands)
        start = (req.page - 1) * req.page_size
        items = _results(env, cands[start : start + req.page_size], req.q)
        notice = " ".join(x for x in (notice, extra) if x) or None
    return SearchPage(
        page=req.page,
        page_size=req.page_size,
        total=total,
        mode=req.mode,
        query=req.q,
        items=items,
        took_ms=round((time.perf_counter() - started) * 1000, 2),
        semantic_available=status.available,
        effective_signals=signals,
        embedding_model=status.model if "semantic" in signals else None,
        notice=notice,
    )


def keyword_page(env: SearchEnv, req: SearchRequest) -> tuple[list[SearchResult], int]:
    hits, total = keyword_search(
        env.conn,
        req.q,
        langs=req.langs,
        path_glob=req.path_glob,
        exclude_secrets=req.exclude_secrets or req.for_ai,
        page=req.page,
        page_size=req.page_size,
    )
    out = []
    for h in hits:
        out.append(
            SearchResult(
                kind=h.kind,  # type: ignore[arg-type]
                path=h.path,
                language=h.language,
                start_line=h.start_line,
                end_line=h.end_line,
                snippet=h.snippet,
                snippet_start_line=h.snippet_start_line,
                highlights=[
                    HighlightRange(line=x.line, start_col=x.start_col, end_col=x.end_col)
                    for x in h.highlights
                ],
                symbol=symbol_ref(env.conn, h.symbol_id) if h.symbol_id is not None else None,
                score=round(h.score, 6),
                signals=SignalScores(keyword=h.bm25, keyword_rank=h.rank),
            )
        )
    return out, total


def symbol_page(env: SearchEnv, req: SearchRequest) -> tuple[list[SearchResult], int]:
    hits, total = symbol_search(
        env.conn,
        req.q,
        langs=req.langs,
        path_glob=req.path_glob,
        exclude_secrets=req.exclude_secrets or req.for_ai,
        pagerank=symbol_pageranks(GRAPHS.get(env.db_path)),
        page=req.page,
        page_size=req.page_size,
    )
    out = []
    for rank, h in enumerate(hits, (req.page - 1) * req.page_size + 1):
        out.append(
            SearchResult(
                kind="symbol",
                path=h.path,
                language=h.language,
                start_line=h.start_line,
                end_line=h.end_line,
                snippet=h.signature,
                snippet_start_line=h.start_line if h.signature else None,
                highlights=[],
                symbol=SymbolRef(
                    id=h.id,
                    name=h.name,
                    qualified_name=h.qualified_name,
                    kind=h.kind,  # type: ignore[arg-type]
                    path=h.path,
                    start_line=h.start_line,
                    end_line=h.end_line,
                ),
                score=round(h.score, 6),
                signals=SignalScores(
                    symbol=round(h.score, 6), symbol_rank=rank, pagerank=h.pagerank
                ),
            )
        )
    return out, total
