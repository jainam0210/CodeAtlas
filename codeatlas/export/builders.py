"""Export documents (SPEC §14) shared by ``GET /export`` and ``codeatlas export``.

JSON exports are envelopes whose payload is the model the matching GET endpoint returns.
Markdown is rendered from the same payloads. Exports never call an AI provider: AI content
is included only when it is already cached for the current index revision.
``normalized`` (the evals form) is JSON only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from codeatlas import __version__
from codeatlas.ai.budget import context_budget
from codeatlas.ai.grounded import cached_artefact
from codeatlas.ai.saved import saved_answers
from codeatlas.ai.schemas import AnswerOut
from codeatlas.export import markdown as md
from codeatlas.graph.architecture import architecture
from codeatlas.graph.model import RepoGraph
from codeatlas.graph.views import scoped_graph
from codeatlas.learning import interview as iv
from codeatlas.learning.path import learning_stages, skeleton, stage_context
from codeatlas.learning.progress import item_progress
from codeatlas.overview.facts import extract_overview
from codeatlas.overview.interpret import cached_interpretation
from codeatlas.search.service import SearchEnv
from codeatlas.server.models.common import GroundedAnswer
from codeatlas.server.models.learning import LearningResponse
from codeatlas.server.models.overview import OverviewResponse
from codeatlas.store.index_store import get_meta, normalized_dump

TITLES = {
    "overview": "Repository overview",
    "architecture": "Architecture summary",
    "dependencies": "Dependency data",
    "learning": "Learning guide",
    "interview": "Interview question bank",
    "saved_answers": "Saved AI answers",
}
MEDIA_TYPES = {"json": "application/json", "md": "text/markdown; charset=utf-8"}


class ExportFormatError(ValueError):
    """The kind cannot be exported in the requested format (maps to 422)."""


@dataclass
class ExportDocument:
    kind: str
    fmt: str
    envelope: dict[str, Any]
    markdown: str | None

    def text(self, *, indent: int | None = None) -> str:
        if self.markdown is not None:
            return self.markdown
        return json.dumps(self.envelope, ensure_ascii=False, indent=indent)

    @property
    def media_type(self) -> str:
        return MEDIA_TYPES[self.fmt]


def _payload(kind: str, env: SearchEnv, graph: RepoGraph, group_depth: int) -> Any:
    if kind == "overview":
        extracted = extract_overview(env.conn, graph, env.repo, group_depth=group_depth)
        ai = cached_interpretation(env, "overview", extracted)
        return OverviewResponse(
            repo_id=env.repo.id,
            commit=graph.commit,
            extracted=extracted,
            ai_status=("insufficient_evidence" if ai.answer.insufficient_evidence else "ready")
            if ai
            else "not_requested",
            ai=ai,
        )
    if kind == "architecture":
        arch = architecture(graph, repo_id=env.repo.id, group_depth=group_depth)
        ai = cached_interpretation(env, "architecture", arch)
        if ai is not None:
            arch.ai = ai
            arch.ai_status = "insufficient_evidence" if ai.answer.insufficient_evidence else "ready"
        return arch
    if kind == "dependencies":
        total = sum(1 for n in graph.nodes.values() if n.kind in ("file", "external"))
        return scoped_graph(
            graph,
            view="file",
            focus=None,
            depth=1,
            direction="both",
            node_types=None,
            edge_types=None,
            min_confidence="unresolved",
            max_nodes=max(total, 1),
        )
    if kind == "learning":
        stages, _ = learning_stages(env, "beginner", ai=False, group_depth=group_depth)
        progress = item_progress(env.conn)
        items = [q.id for s in stages for q in s.quizzes] + [
            e.id for s in stages for e in s.exercises
        ]
        done = sum(1 for s in stages if s.status == "completed") + sum(
            1 for i in items if i in progress and progress[i].status == "correct"
        )
        return LearningResponse(
            repo_id=env.repo.id,
            commit=graph.commit,
            level="beginner",
            stages=stages,
            completed_items=done,
            total_items=len(stages) + len(items),
            ai_status="not_requested",
            item_progress={k: v for k, v in progress.items() if k in set(items)},
        )
    if kind == "interview":
        facts = iv.gather(env, group_depth)
        rated = iv.ratings(env.conn)
        built = iv.build_questions(facts, rated, None)
        answers = iv.cached_ai_answers(env, built)
        for b in built:
            b.question.answer = answers.get(b.question.id)
        from codeatlas.server.models.learning import InterviewResponse

        return InterviewResponse(
            repo_id=env.repo.id,
            commit=graph.commit,
            category=None,
            questions=[b.question for b in built],
            weak_areas=iv.weak_areas(built, rated),
            ai_status=(
                "insufficient_evidence"
                if all(a.insufficient_evidence for a in answers.values())
                else "ready"
            )
            if answers
            else "not_requested",
        )
    if kind == "saved_answers":
        return saved_answers(env.conn)
    return normalized_dump(env.conn)


def _walkthroughs(env: SearchEnv, group_depth: int) -> dict[str, GroundedAnswer]:
    """Cached stage walkthroughs (beginner first, then technical)."""
    budget = context_budget(env.settings)
    out: dict[str, GroundedAnswer] = {}
    for stage in skeleton(env, group_depth):
        ctx = stage_context(env, stage, budget)
        for level in ("beginner", "technical"):
            hit = cached_artefact(
                env.settings,
                env.conn,
                "walkthrough",
                f"stage:{stage.id}",
                ctx,
                AnswerOut,
                level=level,
            )
            if hit is not None:
                out[stage.id] = hit[1]
                break
    return out


def build_export(
    kind: str, fmt: str, *, env: SearchEnv, graph: RepoGraph, group_depth: int
) -> ExportDocument:
    if kind == "normalized" and fmt != "json":
        raise ExportFormatError(
            "The normalized export (symbols and edges for evals/) is available as JSON only."
        )
    payload = _payload(kind, env, graph, group_depth)
    generated = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    commit = get_meta(env.conn, "indexed_commit") or None
    data: Any
    if isinstance(payload, list):
        data = [p.model_dump(mode="json") for p in payload]
    elif hasattr(payload, "model_dump"):
        data = payload.model_dump(mode="json")
    else:
        data = payload
    envelope = {
        "kind": kind,
        "schema_version": 1,
        "repo_id": env.repo.id,
        "repo_name": env.repo.name,
        "commit": commit,
        "generated_at": generated,
        "codeatlas_version": __version__,
        "payload": data,
    }
    if fmt == "json":
        return ExportDocument(kind, fmt, envelope, None)
    head = md.header(TITLES[kind], env.repo.name, commit, generated, __version__)
    if kind == "overview":
        text = md.overview_md(payload, head)
    elif kind == "architecture":
        text = md.architecture_md(payload, head)
    elif kind == "dependencies":
        text = md.dependencies_md(payload, head)
    elif kind == "learning":
        text = md.learning_md(payload, head, _walkthroughs(env, group_depth))
    elif kind == "interview":
        text = md.interview_md(payload, head)
    else:
        text = md.saved_answers_md(payload, head)
    return ExportDocument(kind, fmt, envelope, text)


def suggested_filename(repo_id: str, kind: str, fmt: str) -> str:
    return f"{repo_id}-{kind}.{fmt}"
