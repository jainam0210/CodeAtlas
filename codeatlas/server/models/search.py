"""Keyword, symbol, semantic and hybrid search (SPEC §10, §15 Search)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from codeatlas.server.models.common import ApiModel, PageInfo, SearchMode, SymbolRef

type SearchSignal = Literal["keyword", "symbol", "semantic", "graph"]


class SignalScores(ApiModel):
    """Per-signal scores for transparency. ``None`` = signal not used or no hit."""

    keyword: float | None = Field(default=None, description="bm25 (lower is better in SQLite)")
    keyword_rank: int | None = None
    semantic: float | None = Field(default=None, description="Cosine similarity")
    semantic_rank: int | None = None
    symbol: float | None = None
    symbol_rank: int | None = None
    rrf: float | None = Field(default=None, description="Reciprocal Rank Fusion score, k=60")
    graph: float | None = Field(default=None, description="Graph-neighbour boost")
    graph_parent: str | None = Field(default=None, description="Result this neighbour came from")
    pagerank: float | None = None


class HighlightRange(ApiModel):
    line: int
    start_col: int
    end_col: int


class SearchResult(ApiModel):
    kind: Literal["chunk", "symbol", "file"]
    path: str
    language: str | None
    start_line: int | None
    end_line: int | None
    snippet: str | None = Field(description="Plain text; render as text")
    snippet_start_line: int | None
    highlights: list[HighlightRange]
    symbol: SymbolRef | None
    score: float
    signals: SignalScores


class SearchPage(PageInfo):
    mode: SearchMode
    query: str
    items: list[SearchResult]
    took_ms: float
    semantic_available: bool
    effective_signals: list[SearchSignal] | None = None
    embedding_model: str | None = None
    notice: str | None = Field(
        default=None, description="e.g. why a semantic mode fell back or was unavailable"
    )
