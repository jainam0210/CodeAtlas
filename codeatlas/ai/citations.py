"""Citation validation (SPEC §11.5).

* Cited ids must exist in the provided context; unknown ids are removed and the claim is
  flagged ``unsupported``.
* Cited line ranges are clamped to the chunk and narrowed to the lines that contain the
  claim's backticked identifiers when present.
* Lexical support: backticked identifiers and paths in a repository claim must appear in at
  least one cited excerpt, else the claim is ``weakly_supported``.
* Repository claims without citations are ``unverified``; ``general`` claims are labelled
  general programming knowledge.
* If the model reports insufficient evidence, or no claim survives validation, the answer
  is marked insufficient ("The indexed source does not establish this").

Valid citations show where a claim points; they do not prove the claim is correct.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from codeatlas.ai.schemas import MAX_CITATION_LENGTH, MAX_CITATIONS, AnswerOut, ClaimOut
from codeatlas.server.models.common import Citation, Claim, GroundedAnswer, ValidationStats

NOT_ESTABLISHED = "The indexed source does not establish this."

_CITE = re.compile(r"^\s*\[?\s*(C\d+)\s*(?::\s*L?(\d+)\s*(?:-\s*L?(\d+))?)?\s*\]?\s*$", re.I)
_INLINE_CITE = re.compile(r"\[(C\d+)(?::[^\]\n]*)?\]")
_BACKTICK = re.compile(r"`([^`\n]{1,200})`")
_IMAGE = re.compile(r"!\[([^\]\n]*)\]\([^)\n]*\)")
_LINK = re.compile(r"\[([^\]\n]*)\]\(\s*([^)\s]*)[^)\n]*\)")
_AUTOLINK = re.compile(r"<\s*((?:javascript|data|vbscript|file):[^>\s]*)>", re.I)
_BARE_SCHEME = re.compile(r"\b(?:javascript|vbscript|data):", re.I)


@dataclass(frozen=True, slots=True)
class ContextChunk:
    """One excerpt as sent to the model (``text`` is what the model saw, line-numbered or
    not; ``lines`` maps line numbers to their raw text)."""

    id: str
    path: str
    start_line: int
    end_line: int
    symbol: str | None
    commit: str | None
    lines: dict[int, str]

    @property
    def text(self) -> str:
        return "\n".join(self.lines[n] for n in sorted(self.lines))


def sanitize_markdown(text: str, known: Iterable[str]) -> tuple[str, list[str]]:
    """Strip images, non-http(s) links and inline references to unknown excerpt ids.

    Images could exfiltrate data through their URL as soon as they render, and links with
    script schemes are active content; both are what injected excerpts typically ask for.
    """
    known_ids = {k.upper() for k in known}
    removed: list[str] = []

    def inline(m: re.Match[str]) -> str:
        cid = m.group(1).upper()
        if cid in known_ids:
            return m.group(0)
        removed.append(cid)
        return ""

    text = _INLINE_CITE.sub(inline, text)
    text = _IMAGE.sub(lambda m: m.group(1), text)

    def link(m: re.Match[str]) -> str:
        target = m.group(2).lower()
        return m.group(0) if target.startswith(("https://", "http://")) else m.group(1)

    text = _LINK.sub(link, text)
    text = _AUTOLINK.sub("", text)
    text = _BARE_SCHEME.sub("", text)
    return text, removed


def _identifiers(text: str) -> list[str]:
    return [m.group(1).strip() for m in _BACKTICK.finditer(text) if m.group(1).strip()]


def _mentions(ident: str, line: str) -> bool:
    return re.search(rf"(?<![\w$]){re.escape(ident)}(?![\w$])", line) is not None


def _present(ident: str, chunk: ContextChunk, citation: Citation) -> bool:
    if chunk.path == ident or chunk.path.endswith("/" + ident.removeprefix("./")):
        return True
    return any(
        _mentions(ident, chunk.lines.get(n, ""))
        for n in range(citation.start_line, citation.end_line + 1)
    )


def _narrow(
    chunk: ContextChunk, idents: Sequence[str], lo: int | None, hi: int | None
) -> tuple[int, int, bool]:
    start, end = chunk.start_line, chunk.end_line
    clamped = False
    if lo is not None:
        hi = hi if hi is not None else lo
        if lo > hi:
            lo, hi = hi, lo
        if lo < start or hi > end:
            clamped = True
        start, end = max(start, lo), min(end, hi)
        if start > end:
            start, end = chunk.start_line, chunk.end_line
    hits = [
        n
        for n in range(start, end + 1)
        if any(_mentions(i, chunk.lines.get(n, "")) for i in idents)
    ]
    if hits:
        start, end = min(hits), max(hits)
    return start, end, clamped


def validate_claim(claim: ClaimOut, context: dict[str, ContextChunk]) -> tuple[Claim, list[str]]:
    notes: list[str] = []
    removed: list[str] = []
    idents = _identifiers(claim.text)
    citations: list[Citation] = []
    seen: set[tuple[str, int, int]] = set()
    if len(claim.citations) > MAX_CITATIONS:
        removed.append("citation limit exceeded")
    for raw in claim.citations[:MAX_CITATIONS]:
        if len(raw) > MAX_CITATION_LENGTH:
            removed.append("overlong citation")
            continue
        m = _CITE.match(raw)
        cid = m.group(1).upper() if m else (raw or "").strip()
        chunk = context.get(cid)
        if m is None or chunk is None:
            removed.append(cid or "?")
            continue
        lo = int(m.group(2)) if m.group(2) else None
        hi = int(m.group(3)) if m.group(3) else None
        start, end, clamped = _narrow(chunk, idents, lo, hi)
        if clamped:
            notes.append(f"Line range of {cid} was clamped to the excerpt.")
        key = (cid, start, end)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            Citation(
                id=cid,
                path=chunk.path,
                start_line=start,
                end_line=end,
                symbol=chunk.symbol,
                commit=chunk.commit,
            )
        )
    if removed:
        notes.append(
            "Removed citation ids not in the provided context: " + ", ".join(sorted(set(removed)))
        )
    if claim.kind == "general" and not removed:
        return (
            Claim(
                text=claim.text,
                kind="general",
                citations=citations,
                validation="general",
                validation_notes=[*notes, "General programming knowledge"],
            ),
            removed,
        )
    if removed:
        validation = "unsupported"
    elif not citations:
        validation = "unverified"
        notes.append("Repository claim without citations.")
    else:
        missing = [i for i in idents if not any(_present(i, context[c.id], c) for c in citations)]
        if missing:
            validation = "weakly_supported"
            notes.append(
                "Not found in the cited excerpts: " + ", ".join(f"`{i}`" for i in missing[:5])
            )
        else:
            validation = "supported"
    return (
        Claim(
            text=claim.text,
            kind=claim.kind,
            citations=citations,
            validation=validation,  # type: ignore[arg-type]
            validation_notes=notes,
        ),
        removed,
    )


def validate_answer(
    out: AnswerOut,
    context: dict[str, ContextChunk],
    *,
    searched: list[str],
    provider: str,
    model: str,
    cached: bool,
) -> GroundedAnswer:
    claims: list[Claim] = []
    removed: list[str] = []
    for raw in out.claims:
        claim, gone = validate_claim(raw, context)
        claims.append(claim)
        removed.extend(gone)
    markdown, inline_removed = sanitize_markdown(out.answer_markdown, context)
    removed.extend(inline_removed)
    counts = {
        k: sum(1 for c in claims if c.validation == k)
        for k in ("supported", "weakly_supported", "unsupported", "unverified", "general")
    }
    surviving = counts["supported"] + counts["weakly_supported"] + counts["general"]
    insufficient = out.insufficient_evidence or surviving == 0
    missing = (out.missing or "").strip() or None
    if insufficient and missing is None:
        missing = NOT_ESTABLISHED
    unique: dict[tuple[str, int, int], Citation] = {}
    for c in claims:
        for cit in c.citations:
            unique.setdefault((cit.id, cit.start_line, cit.end_line), cit)
    return GroundedAnswer(
        answer_markdown=markdown,
        claims=claims,
        insufficient_evidence=insufficient,
        missing=missing,
        followups=[f.strip() for f in out.followups if f.strip()][:5],
        searched=searched,
        citations=list(unique.values()),
        provider=provider,
        model=model,
        cached=cached,
        validation=ValidationStats(
            claims=len(claims),
            removed_citation_ids=sorted(set(removed)),
            **counts,
        ),
    )


def map_citation_ids(ids: Sequence[str], context: dict[str, ContextChunk]) -> list[Citation]:
    """Valid citations for a list of ids (used by quiz evidence and rubric items)."""
    claim, _ = validate_claim(
        ClaimOut.model_construct(text="", kind="repository", citations=list(ids)), context
    )
    return claim.citations
