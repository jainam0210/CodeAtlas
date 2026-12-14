"""Keyword, symbol, semantic and hybrid search (SPEC §10)."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Annotated

from fastapi import Query, Request

from codeatlas.server.models.common import SearchMode, SymbolRef
from codeatlas.server.models.search import HighlightRange, SearchPage, SearchResult, SignalScores
from codeatlas.server.problems import not_implemented
from codeatlas.server.routers.params import (
    REPO_PROBLEMS,
    PageQuery,
    PageSizeQuery,
    RepoIdPath,
    api_router,
)
from codeatlas.server.services import app_db, graph_for, index_db, services
from codeatlas.server.source_service import symbol_ref
from codeatlas.store import app_store
from codeatlas.store.fts import keyword_search, symbol_search

router = api_router("search")


@router.get(
    "/repos/{repo_id}/search",
    responses=REPO_PROBLEMS,
    summary="Search code; every result carries its per-signal scores",
)
def search(
    repo_id: RepoIdPath,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    mode: Annotated[
        SearchMode | None, Query(description="Omitted = settings.search.default_mode")
    ] = None,
    lang: Annotated[list[str] | None, Query(description="Repeatable language filter")] = None,
    path: Annotated[str | None, Query(max_length=4096, description="Path glob filter")] = None,
    page: PageQuery = 1,
    page_size: PageSizeQuery = 20,
    *,
    request: Request,
) -> SearchPage:
    started = time.perf_counter()
    with app_db(request) as conn:
        settings = app_store.get_settings(conn, services(request).config)["search"]
    chosen: SearchMode = mode or settings["default_mode"]
    notice = None
    if chosen not in ("keyword", "symbol"):
        if mode is not None:
            raise not_implemented(f"search mode '{chosen}'", "Phase 2")
        notice = (
            f"The default mode '{chosen}' needs semantic search, which is not implemented yet "
            "(Phase 2); showing keyword results."
        )
        chosen = "keyword"
    with index_db(request, repo_id) as (_, conn, db_path):
        if chosen == "keyword":
            items, total = _keyword(
                conn, q, lang, path, settings["exclude_secrets_from_search"], page, page_size
            )
        else:
            items, total = _symbols(conn, db_path, q, lang, path, page, page_size)
    return SearchPage(
        page=page,
        page_size=page_size,
        total=total,
        mode=chosen,
        query=q,
        items=items,
        took_ms=round((time.perf_counter() - started) * 1000, 2),
        semantic_available=False,
        notice=notice,
    )


def _keyword(
    conn: sqlite3.Connection,
    q: str,
    langs: list[str] | None,
    path_glob: str | None,
    exclude_secrets: bool,
    page: int,
    page_size: int,
) -> tuple[list[SearchResult], int]:
    hits, total = keyword_search(
        conn,
        q,
        langs=langs,
        path_glob=path_glob,
        exclude_secrets=exclude_secrets,
        page=page,
        page_size=page_size,
    )
    out = []
    for h in hits:
        symbol = symbol_ref(conn, h.symbol_id) if h.symbol_id is not None else None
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
                symbol=symbol,
                score=round(h.score, 6),
                signals=SignalScores(keyword=h.bm25, keyword_rank=h.rank),
            )
        )
    return out, total


def _symbols(
    conn: sqlite3.Connection,
    db_path: Path,
    q: str,
    langs: list[str] | None,
    path_glob: str | None,
    page: int,
    page_size: int,
) -> tuple[list[SearchResult], int]:
    pagerank = {
        int(k.split(":", 1)[1]): v for k, v in graph_for(db_path).pagerank("symbol").items()
    }
    hits, total = symbol_search(
        conn,
        q,
        langs=langs,
        path_glob=path_glob,
        pagerank=pagerank,
        page=page,
        page_size=page_size,
    )
    out = []
    for rank, h in enumerate(hits, (page - 1) * page_size + 1):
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
