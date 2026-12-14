"""Source browser: tree, file content, go-to-definition, references (SPEC §15 Source)."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from codeatlas.server.models.common import (
    ApiModel,
    Confidence,
    EdgeType,
    PageInfo,
    ParseStatus,
    SymbolKind,
    SymbolRef,
    Tier,
)


class TreeNode(ApiModel):
    name: str
    path: str = Field(description="Repo-relative POSIX path; '' for the root")
    kind: Literal["dir", "file", "symlink"]
    file_id: int | None = Field(
        default=None,
        description="Index file id for kind='file' (None otherwise); `file:<file_id>` is its "
        "graph and impact target id",
    )
    language: str | None = None
    tier: Tier | None = None
    size: int | None = None
    parse_status: ParseStatus | None = None
    skip_reason: str | None = None
    is_test: bool = False
    is_config: bool = False
    is_generated: bool = False
    is_secret_like: bool = False
    symlink_target: str | None = Field(
        default=None, description="Link text, metadata only; symlinks are never followed"
    )
    children: list[TreeNode] | None = Field(default=None, description="None for non-directories")


class SymbolOutline(ApiModel):
    id: int
    name: str
    qualified_name: str
    kind: SymbolKind
    start_line: int
    end_line: int
    exported: bool
    children: list[SymbolOutline]


class FileFlags(ApiModel):
    is_test: bool
    is_config: bool
    is_generated: bool
    is_secret_like: bool


class FileContent(ApiModel):
    path: str
    language: str | None
    tier: Tier
    size: int
    loc: int
    line_count: int
    sha256: str
    text: str | None = Field(description="UTF-8 text (invalid bytes replaced); None if skipped")
    parse_status: ParseStatus
    parse_error: str | None
    flags: FileFlags
    outline: list[SymbolOutline]
    commit: str | None


class DefinitionCandidate(ApiModel):
    symbol: SymbolRef
    confidence: Confidence
    reason: str | None = Field(default=None, description="How the target was resolved")


class DefinitionResponse(ApiModel):
    path: str
    line: int
    col: int
    token: str | None = Field(description="Identifier text under the cursor, if any")
    candidates: list[DefinitionCandidate]
    unresolved_reason: str | None = Field(
        default=None, description="Set when the reference exists but has no resolved target"
    )


class Reference(ApiModel):
    edge_id: int
    edge_type: EdgeType
    confidence: Confidence
    path: str
    line: int | None
    from_symbol: SymbolRef | None = Field(description="Enclosing symbol of the reference site")
    excerpt: str | None = Field(default=None, description="The source line, rendered as text")


class ReferencePage(PageInfo):
    symbol: SymbolRef
    items: list[Reference]
