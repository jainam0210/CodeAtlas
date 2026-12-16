"""Symbol-aware chunking (SPEC §10.2).

* One chunk per function or method.
* Classes become a header chunk (the lines before their first method); methods are chunks.
* Everything else (module-level code, Basic-tier files) is windowed: 60 lines with a
  10-line overlap.
* No chunk is longer than 120 lines; longer symbols are split into windows.
* Symbols that share exactly the same lines (several on one line) are cut to their columns,
  and the shared lines are windowed once like module-level code, so nothing is lost.
* A file whose symbol chunks would together be more than :data:`MAX_GROWTH` times its size
  (deeply nested containers, for example) is windowed as a whole instead.

``content_hash`` covers the path, qualified name and text: exactly what an embedder will
see (SPEC §10.2), so unchanged code is never re-embedded (SPEC §10.3).
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass

from codeatlas.ai.redaction import redact
from codeatlas.parsing.facts import FileFacts, SymbolFact

WINDOW = 60
OVERLAP = 10
MAX_LINES = 120
MAX_GROWTH = 3
#: Small files may exceed :data:`MAX_GROWTH` by this much.
GROWTH_ALLOWANCE = 4096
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
    provider_text: str = ""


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


def _symbol_ranges(symbols: list[SymbolFact], n: int) -> list[tuple[int, int, int]]:
    """``(symbol index, first line, last line)`` of every symbol with chunks of its own."""
    first_child: dict[int, int] = {}
    for c in symbols:
        if c.parent is not None and c.kind in FUNCTION_KINDS:
            first_child[c.parent] = min(c.start_line, first_child.get(c.parent, c.start_line))
    out: list[tuple[int, int, int]] = []
    for i, sym in enumerate(symbols):
        start, end = max(1, sym.start_line), min(n, sym.end_line)
        if end < start:
            continue
        # Functions and classes nested in a function stay inside its chunk.
        if sym.parent is not None and symbols[sym.parent].kind in FUNCTION_KINDS:
            continue
        if sym.kind in CONTAINER_KINDS:
            end = min(end, first_child.get(i, end + 1) - 1)
        elif sym.kind not in FUNCTION_KINDS:
            continue
        if end >= start:
            out.append((i, start, end))
    return out


def _cut(lines: list[str], sym: SymbolFact, start: int, end: int) -> str:
    """The symbol's own text. Columns are UTF-8 byte offsets."""
    rows = [line.encode("utf-8", "replace") for line in lines[start - 1 : end]]
    if end == sym.end_line:
        rows[-1] = rows[-1][: sym.end_col]
    if start == sym.start_line:
        rows[0] = rows[0][sym.start_col :]
    return b"\n".join(rows).decode("utf-8", "replace")


def chunk_file(path: str, text: str, facts: FileFacts | None) -> list[Chunk]:
    lines = text.splitlines()
    if not lines:
        return []
    out = _chunks(path, lines, facts.symbols if facts is not None else [])
    if sum(len(c.text) for c in out) > MAX_GROWTH * len(text) + GROWTH_ALLOWANCE:
        out = _chunks(path, lines, [])

    masked, count = redact("\n".join(lines))
    if count:
        # Split on the original line boundaries, including an unterminated last line.
        masked_lines = masked.split("\n")
        changed = {
            i
            for i, (raw, safe) in enumerate(zip(lines, masked_lines, strict=True), 1)
            if raw != safe
        }
        for chunk in out:
            if any(n in changed for n in range(chunk.start_line, chunk.end_line + 1)):
                # Whole lines keep the original numbering even for column-cut chunks.
                chunk.provider_text = "\n".join(masked_lines[chunk.start_line - 1 : chunk.end_line])
                chunk.content_hash = _hash(chunk.content_hash, "redacted-v1", chunk.provider_text)
    return out


def _chunks(path: str, lines: list[str], symbols: list[SymbolFact]) -> list[Chunk]:
    n = len(lines)
    ranges = _symbol_ranges(symbols, n)
    sharing = Counter((start, end) for _, start, end in ranges)
    covered = [False] * (n + 2)
    pieces: list[tuple[int | None, int, int]] = []
    for i, start, end in ranges:
        pieces.append((i, start, end))
        if sharing[(start, end)] == 1:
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
        sym = symbols[sym_index] if sym_index is not None else None
        qn = sym.qualified_name if sym is not None else ""
        own = _cut(lines, sym, start, end) if sym and sharing[(start, end)] > 1 else None
        spans = (
            [(start, end)]
            if end - start + 1 <= MAX_LINES
            else _windows(start, end, MAX_LINES, OVERLAP)
        )
        for s, e in spans:
            if own is None:
                body = "\n".join(lines[s - 1 : e])
            else:
                body = "\n".join(own.split("\n")[s - start : e - start + 1])
            if body.strip():
                out.append(Chunk(sym_index, s, e, body, _hash(path, qn, body)))
    return out
