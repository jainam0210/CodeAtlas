"""Symbol index (SPEC §6, §10.1, §15 Symbols)."""

from __future__ import annotations

from pydantic import Field

from codeatlas.server.models.common import (
    ApiModel,
    Confidence,
    EdgeType,
    PageInfo,
    SymbolKind,
    SymbolRef,
)


class SymbolSummary(ApiModel):
    id: int
    name: str
    qualified_name: str
    kind: SymbolKind
    path: str
    start_line: int
    end_line: int
    signature: str | None
    exported: bool
    pagerank: float | None = Field(description="Symbol-graph PageRank, None before analysis")
    match: str | None = Field(
        default=None, description="Which matcher hit: exact, prefix, substring, fuzzy"
    )


class SymbolPage(PageInfo):
    items: list[SymbolSummary]


class RelatedSymbol(ApiModel):
    """A caller/callee/base/subclass with the confidence of the connecting edge."""

    symbol: SymbolRef | None = Field(description="None when the edge is unresolved")
    name: str = Field(description="Target text as written when unresolved")
    edge_type: EdgeType
    confidence: Confidence
    line: int | None
    path: str = Field(description="File that contains the edge's source")


class SymbolDetail(SymbolSummary):
    parent: SymbolRef | None
    children: list[SymbolRef]
    docstring: str | None
    decorators: list[str]
    start_col: int
    end_col: int
    language: str | None
    callers: list[RelatedSymbol]
    callees: list[RelatedSymbol]
    bases: list[RelatedSymbol]
    subclasses: list[RelatedSymbol]
    references_count: int
    unresolved_calls: int = Field(description="Call sites inside this symbol with no target")
    endpoint: str | None = Field(default=None, description="'METHOD /path' if this handles one")
