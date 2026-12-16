"""Markdown renderings of the export payloads (SPEC §14).

Repository text and AI output are untrusted: every such string is HTML-escaped and has its
Markdown link and image syntax neutralised, so an export cannot carry active content or
exfiltration links. Citations are written ``path:start-end@commit``. Extracted facts and
AI interpretation are labelled separately.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from codeatlas.server.models.ai import SavedAnswer
from codeatlas.server.models.common import Citation, Evidence, GroundedAnswer
from codeatlas.server.models.graph import GraphResponse
from codeatlas.server.models.learning import InterviewResponse, LearningResponse
from codeatlas.server.models.overview import (
    AIInterpretation,
    ArchitectureResponse,
    OverviewResponse,
)

MERMAID_TOP_N = 30
_MD_SPECIAL = re.compile(r"([\\`*_\[\]!|#])")


def esc(text: str | None) -> str:
    """Untrusted text -> inert Markdown: no HTML, no links, no images, no emphasis tricks."""
    if not text:
        return ""
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    out = _MD_SPECIAL.sub(r"\\\1", out)
    return " ".join(out.split())


def code(text: str | None) -> str:
    """Untrusted identifier or path as inline code (backticks inside are replaced)."""
    inline = " ".join((text or "").splitlines()).replace("`", "'").replace("|", "\\|")
    return f"`{inline}`" if inline else ""


def fenced_text(text: str, indent: str = "") -> list[str]:
    length = max((len(m.group()) for m in re.finditer(r"~+", text)), default=0)
    fence = "~" * max(3, length + 1)
    return [f"{indent}{fence}text", *(indent + line for line in text.splitlines()), indent + fence]


def cite(c: Citation | Evidence, commit: str | None = None) -> str:
    start: int | None
    end: int | None
    if isinstance(c, Citation):
        start, end, at = c.start_line, c.end_line, c.commit
    else:
        start, end, at = c.line, c.end_line, commit
    lines = "" if start is None else f":{start}" + (f"-{end}" if end and end != start else "")
    return code(f"{c.path}{lines}" + (f"@{at}" if at else ""))


def cites(items: Iterable[Citation | Evidence], commit: str | None = None) -> str:
    shown = [cite(c, commit) for c in items]
    return " (" + ", ".join(shown) + ")" if shown else ""


def header(
    title: str, repo_name: str, commit: str | None, generated_at: str, version: str
) -> list[str]:
    return [
        f"# {esc(title)}: {esc(repo_name)}",
        "",
        f"- Commit: {code(commit) if commit else 'not a git repository'}",
        f"- Generated: {generated_at} by CodeAtlas {version}",
        "- Static analysis shows structure, not runtime behaviour.",
        "",
    ]


def grounded(answer: GroundedAnswer, level: int = 3) -> list[str]:
    h = "#" * level
    out = [esc(answer.answer_markdown), ""]
    if answer.insufficient_evidence:
        out += [f"> Insufficient evidence: {esc(answer.missing)}", ""]
    if answer.claims:
        out += [f"{h} Claims", ""]
        for c in answer.claims:
            out.append(f"- [{c.validation}] {esc(c.text)}{cites(c.citations)}")
            out += [f"  - note: {esc(n)}" for n in c.validation_notes]
        out.append("")
    out += [
        f"_AI answer from {esc(answer.provider)} / {esc(answer.model)}; "
        f"{answer.validation.supported} of {answer.validation.claims} claims supported._",
        "",
    ]
    return out


def interpretation(ai: AIInterpretation | None, status: str) -> list[str]:
    out = ["## AI interpretation (inferred, not extracted)", ""]
    if ai is None:
        reason = (
            "not generated yet (exports include AI content only when it is already cached)"
            if status in ("not_requested", "ready")
            else status.replace("_", " ")
        )
        return [*out, f"_AI interpretation {reason}._", ""]
    for label, item in (("Purpose", ai.purpose), ("Architectural style", ai.architectural_style)):
        if item is not None:
            confidence = "unsupported" if item.supported is False else item.confidence
            out.append(f"- **{label}** ({confidence}): {esc(item.text)}{cites(item.citations)}")
    for p in ai.patterns:
        confidence = "unsupported" if p.supported is False else p.confidence
        out.append(
            f"- **Pattern: {esc(p.title)}** ({confidence}): {esc(p.text)}{cites(p.citations)}"
        )
    if ai.not_enough_evidence:
        out += [
            "",
            "Not established by the code:",
            *[f"- {esc(x)}" for x in ai.not_enough_evidence],
        ]
    return [*out, "", *grounded(ai.answer)]


# -- kinds ------------------------------------------------------------------------------------
def overview_md(p: OverviewResponse, head: list[str]) -> str:
    x = p.extracted
    c = p.commit
    out = [*head, "## Extracted from the repository", ""]
    if x.changed_evidence_files:
        out += [
            "Overview evidence changed since indexing: "
            + ", ".join(code(path) for path in x.changed_evidence_files),
            "",
        ]
    if x.description:
        ev = cites([x.description_evidence], c) if x.description_evidence else ""
        out += [f"> {esc(x.description)}{ev}", ""]
    out += [
        "### Languages",
        "",
        "| Language | Tier | Files | LOC | Share |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {esc(lang.language)} | {lang.tier} | {lang.files} | {lang.loc} | {lang.share:.1%} |"
        for lang in x.languages
    ]
    out += ["", "### Frameworks", ""]
    out += [
        f"- {esc(f.name)} ({esc(f.category)}"
        + (f", {code(f.version_spec)}" if f.version_spec else "")
        + f"){cites(f.evidence, c)}"
        for f in x.frameworks
    ] or ["- none detected"]
    out += ["", "### Major modules", ""]
    out += [
        f"- {code(m.name)}: {m.files} files, layer hint {m.layer}, PageRank {m.pagerank:.4f}"
        for m in x.major_modules
    ]
    out += ["", "### Important files", ""]
    out += [f"- {code(f.path)}: {esc('; '.join(f.reasons))}" for f in x.important_files]
    out += ["", "### Entry points", ""]
    for e in x.entry_points:
        out.append(f"- {esc(e.kind)}: {code(e.label)}" + cites([e.evidence], c))
        if e.target:
            out[-1] += " · indexed target " + cite(e.target, c)
        if e.command:
            if len(e.command.splitlines()) > 1:
                out += ["", *fenced_text(e.command, "  "), ""]
            else:
                out[-1] += " · declared value " + code(e.command)
    if not x.entry_points:
        out.append("- none detected")
    if x.endpoints:
        out += ["", "### Endpoints", ""]
        out += [
            f"- {code(f'{e.method} {e.path}')} ({esc(e.framework)})"
            + (f" handled by {code(e.handler_label)}" if e.handler_label else "")
            + cites([e.evidence], c)
            for e in x.endpoints
        ]
    out += ["", "### External dependencies", ""]
    out += [
        f"- {code(d.name)} ({esc(d.ecosystem)}"
        + (f", {esc(d.category)}" if d.category else "")
        + (f", {code(d.version_spec)}" if d.version_spec else "")
        + f"): imported by {d.importers} file(s)"
        + (" · " + esc(", ".join(d.declaration_scopes)) if d.declaration_scopes else "")
        + cites(d.evidence, c)
        for d in x.external_dependencies[:50]
    ] or ["- none"]
    out += ["", "### Tests and configuration", ""]
    out.append("- Test directories: " + (", ".join(code(t) for t in x.test_directories) or "none"))
    out.append("- Config files: " + (", ".join(code(t) for t in x.config_files[:30]) or "none"))
    if x.build_instructions:
        out += ["", "### Build and run instructions (as written; never executed)", ""]
        for b in x.build_instructions:
            out += [
                f"- **{esc(b.title)}** ({b.source}){cites([b.evidence], c)}",
                "",
                *fenced_text(b.text, "  "),
                "",
            ]
    out += ["", "### Import cycles", ""]
    out += [
        f"- {cy.size} files: " + ", ".join(code(m) for m in cy.members[:8]) for cy in x.cycles
    ] or ["- none"]
    out += ["", "### Where to start reading", ""]
    out += [f"1. {code(s.path)}: {esc(s.reason)}" for s in x.starting_points]
    out += ["", *interpretation(p.ai, p.ai_status)]
    return "\n".join(out).rstrip() + "\n"


def architecture_md(p: ArchitectureResponse, head: list[str]) -> str:
    out = [*head, f"## Subsystems (grouping depth {p.group_depth})", ""]
    out += [
        "| Subsystem | Layer hint | Files | LOC | PageRank | Depends on |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(p.subsystems, key=lambda s: -s.pagerank):
        deps = ", ".join(code(d.split(":", 1)[1]) for d in s.depends_on) or "none"
        out.append(
            f"| {code(s.name)} | {s.layer} ({esc(s.layer_evidence)}) | {s.files} | {s.loc} "
            f"| {s.pagerank:.4f} | {deps} |"
        )
    out += ["", "## Layers", ""]
    out += [
        f"{layer.order + 1}. **{layer.name}**: "
        + ", ".join(code(x.split(":", 1)[1]) for x in layer.subsystems)
        for layer in p.layers
    ]
    out += ["", "## Layer observations (not errors)", ""]
    out += [
        f"- {code(v.source.split(':', 1)[1])} ({v.source_layer}) imports "
        f"{code(v.target.split(':', 1)[1])} ({v.target_layer}) {v.edge_count} time(s)"
        f"{cites(v.examples, p.commit)}"
        for v in p.violations
    ] or ["- none"]
    out += ["", "## Integrations", ""]
    out += [
        f"- {esc(g.category)}: " + ", ".join(code(e) for e in g.externals) for g in p.integrations
    ] or ["- none detected"]
    out += ["", "## Import cycles", ""]
    out += [
        f"- {c.size} files: " + ", ".join(code(m) for m in c.members[:8]) for c in p.cycles
    ] or ["- none"]
    out += ["", *interpretation(p.ai, p.ai_status)]
    return "\n".join(out).rstrip() + "\n"


def _mermaid_label(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_./\- ]", "_", text)[:80]


def dependencies_md(p: GraphResponse, head: list[str]) -> str:
    files = [n for n in p.nodes if n.kind == "file"]
    top = sorted(files, key=lambda n: (-(n.metrics.pagerank or 0.0), n.path or n.label))[
        :MERMAID_TOP_N
    ]
    ids = {n.id: f"n{i}" for i, n in enumerate(top)}
    out = [
        *head,
        f"## File dependency graph (top {len(top)} files by PageRank)",
        "",
        "Solid arrows are confirmed imports, dotted arrows inferred ones.",
        "",
        "```mermaid",
        "graph LR",
    ]
    out += [f'  {ids[n.id]}["{_mermaid_label(n.path or n.label)}"]' for n in top]
    for e in p.edges:
        if e.type == "imports" and e.source in ids and e.target in ids:
            arrow = "-->" if e.confidence == "confirmed" else "-.->"
            out.append(f"  {ids[e.source]} {arrow} {ids[e.target]}")
    out += [
        "```",
        "",
        "## All files",
        "",
        "| File | Imports | Imported by | PageRank |",
        "|---|---|---|---|",
    ]
    outs: dict[str, int] = {}
    ins: dict[str, int] = {}
    for e in p.edges:
        if e.type == "imports":
            outs[e.source] = outs.get(e.source, 0) + 1
            ins[e.target] = ins.get(e.target, 0) + 1
    for n in sorted(files, key=lambda n: n.path or n.label):
        out.append(
            f"| {code(n.path)} | {outs.get(n.id, 0)} | {ins.get(n.id, 0)} | "
            f"{(n.metrics.pagerank or 0.0):.4f} |"
        )
    externals = sorted(n.label for n in p.nodes if n.kind == "external")
    out += ["", "## External packages", ""]
    out += [f"- {code(x)}" for x in externals] or ["- none"]
    return "\n".join(out).rstrip() + "\n"


def learning_md(
    p: LearningResponse, head: list[str], walkthroughs: dict[str, GroundedAnswer]
) -> str:
    out = [*head, f"Level: {p.level}. Progress: {p.completed_items} of {p.total_items} items.", ""]
    for s in p.stages:
        out += [
            f"## {s.order}. {esc(s.title)} ({s.status.replace('_', ' ')})",
            "",
            "Objectives:",
            "",
        ]
        out += [f"- {esc(o)}" for o in s.objectives]
        out += ["", "Reading order:", ""]
        out += [f"{r.order}. {code(r.path)}: {esc(r.reason)}" for r in s.reading_order] or [
            "- nothing selected for this stage"
        ]
        if s.key_symbols:
            out += ["", "Key symbols:", ""]
            for k in s.key_symbols:
                loc = f"{k.path}:{k.start_line}-{k.end_line}" + (f"@{p.commit}" if p.commit else "")
                out.append(f"- {code(k.qualified_name)} ({k.kind}) {code(loc)}")
        for cp in s.call_paths:
            if not cp.edges:
                continue
            chain = " → ".join(
                [code(cp.edges[0].source_label)] + [code(e.target_label) for e in cp.edges]
            )
            out += ["", f"Call path ({cp.confidence}): {chain}", ""]
            for edge in cp.edges:
                if edge.path:
                    location = cite(Evidence(path=edge.path, line=edge.line), p.commit)
                    out.append(
                        f"- {code(edge.source_label)} → {code(edge.target_label)} {location}"
                    )
        if s.prerequisites:
            out += ["", "Prerequisites (general knowledge):", ""]
            out += [f"- **{esc(c.name)}**: {esc(c.description)}" for c in s.prerequisites]
        if s.exercises:
            out += ["", "Exercises:", ""]
            out += [f"- ({e.kind}) {esc(e.prompt)}" for e in s.exercises]
        if s.quizzes:
            out += ["", "Quiz:", ""]
            for q in s.quizzes:
                out.append(f"- {esc(q.question)}{cites(q.evidence, p.commit)}")
                out += [f"  - {esc(o.text)}" for o in q.options]
        if s.id in walkthroughs:
            out += [
                "",
                "### AI walkthrough (inferred, cached)",
                "",
                *grounded(walkthroughs[s.id], 4),
            ]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def interview_md(p: InterviewResponse, head: list[str]) -> str:
    out = list(head)
    if p.weak_areas:
        out += ["## Weak areas", ""]
        out += [
            f"- {w.category.replace('_', ' ')}: average {w.average_rating} over {w.ratings} "
            f"rating(s); review stage(s) {', '.join(w.related_stages) or 'none'}"
            for w in p.weak_areas
        ]
        out.append("")
    for q in p.questions:
        out += [f"## {esc(q.question)}", "", f"- Category: {q.category.replace('_', ' ')}"]
        out.append(f"- Probing: {esc(q.probing)}")
        if q.last_rating is not None:
            out.append(f"- Your last rating: {q.last_rating}/5")
        out += ["", f"**From the code:** {esc(q.deterministic_answer)}{cites(q.evidence)}", ""]
        if q.answer is not None:
            out += ["### Suggested answer (AI, cached)", "", *grounded(q.answer, 4)]
        if q.followups:
            out += ["Likely follow-ups:", *[f"- {esc(f)}" for f in q.followups], ""]
    return "\n".join(out).rstrip() + "\n"


def saved_answers_md(items: list[SavedAnswer], head: list[str]) -> str:
    out = list(head)
    if not items:
        out.append("_No saved answers._")
    for a in items:
        out += [f"## {esc(a.question)}", "", f"_Saved {a.created_at.isoformat()}_", ""]
        out += grounded(a.answer, 3)
    return "\n".join(out).rstrip() + "\n"
