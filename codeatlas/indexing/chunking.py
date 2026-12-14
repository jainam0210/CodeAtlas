"""Symbol-aware chunking (SPEC §10.2).

* One chunk per function or method.
* Classes become a header chunk (the lines before their first method); methods are chunks.
* Everything else (module-level code, Basic-tier files) is windowed: 60 lines with a
  10-line overlap.
* No chunk is longer than 120 lines; longer symbols are split into windows.

``content_hash`` covers the path, qualified name and text: exactly what an embedder will
see (SPEC §10.2), so unchanged code is never re-embedded (SPEC §10.3).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from codeatlas.parsing.facts import FileFacts

WINDOW = 60
OVERLAP = 10
MAX_LINES = 120
FUNCTION_KINDS = frozenset({"function", "method"})
CONTAINER_KINDS = frozenset({"class", "interface", "struct", "enum", "trait"})

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")


@dataclass(slots=True)
class Chunk:
    symbol_index: int | None
    start_line: int  # 1-based, inclusive
    end_line: int
    text: str
    content_hash: str


def split_identifier(ident: str) -> list[str]:
    """``parseHTTPRequest_v2`` -> ``parse http request v2``."""
    parts: list[str] = []
    for piece in ident.split("_"):
        parts.extend(m.group(0).lower() for m in _CAMEL.finditer(piece))
    return [p for p in parts if p]


def identifier_terms(text: str, limit: int = 2000) -> str:
    """Split-identifier tokens for the FTS ``identifiers`` column (deduplicated)."""
    seen: dict[str, None] = {}
    for m in _IDENT.finditer(text):
        ident = m.group(0)
        parts = split_identifier(ident)
        if len(parts) > 1:
            for p in parts:
                if len(p) > 1:
                    seen.setdefault(p, None)
        seen.setdefault(ident.lower(), None)
        if len(seen) >= limit:
            break
    return " ".join(seen)


def _hash(path: str, qn: str, text: str) -> str:
    return hashlib.sha256(f"{path}\n{qn}\n{text}".encode()).hexdigest()


def _windows(start: int, end: int, size: int, overlap: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    s = start
    while s <= end:
        e = min(end, s + size - 1)
        out.append((s, e))
        if e >= end:
            break
        s = e - overlap + 1
    return out


def chunk_file(path: str, text: str, facts: FileFacts | None) -> list[Chunk]:
    lines = text.splitlines()
    n = len(lines)
    if n == 0:
        return []
    covered = [False] * (n + 2)
    pieces: list[tuple[int | None, int, int]] = []

    symbols = facts.symbols if facts is not None else []
    for i, sym in enumerate(symbols):
        start, end = max(1, sym.start_line), min(n, sym.end_line)
        if end < start:
            continue
        if sym.kind in FUNCTION_KINDS:
            # Nested functions stay inside their enclosing function's chunk.
            parent = sym.parent
            if parent is not None and symbols[parent].kind in FUNCTION_KINDS:
                continue
            pieces.append((i, start, end))
        elif sym.kind in CONTAINER_KINDS and (
            sym.parent is None or symbols[sym.parent].kind not in FUNCTION_KINDS
        ):
            children = [c.start_line for c in symbols if c.parent == i and c.kind in FUNCTION_KINDS]
            header_end = min(children) - 1 if children else end
            if header_end >= start:
                pieces.append((i, start, header_end))
    for _, start, end in pieces:
        for line in range(start, end + 1):
            covered[line] = True

    # Uncovered runs (module-level code, Basic-tier files) are windowed.
    run_start: int | None = None
    for line in range(1, n + 2):
        if line <= n and not covered[line]:
            if run_start is None:
                run_start = line
        elif run_start is not None:
            run_end = line - 1
            if any(lines[k - 1].strip() for k in range(run_start, run_end + 1)):
                pieces.extend(
                    (None, s, e) for s, e in _windows(run_start, run_end, WINDOW, OVERLAP)
                )
            run_start = None

    out: list[Chunk] = []
    for sym_index, start, end in sorted(pieces, key=lambda p: (p[1], p[2], p[0] or -1)):
        qn = symbols[sym_index].qualified_name if sym_index is not None else ""
        spans = (
            [(start, end)]
            if end - start + 1 <= MAX_LINES
            else _windows(start, end, MAX_LINES, OVERLAP)
        )
        for s, e in spans:
            body = "\n".join(lines[s - 1 : e])
            if not body.strip():
                continue
            out.append(Chunk(sym_index, s, e, body, _hash(path, qn, body)))
    return out
