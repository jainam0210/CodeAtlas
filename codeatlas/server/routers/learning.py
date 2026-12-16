"""Learning path and interview preparation (SPEC §13)."""

from __future__ import annotations

from fastapi import Request

from codeatlas.ai.errors import AiError
from codeatlas.ai.grounded import not_requested
from codeatlas.learning import interview as iv
from codeatlas.learning.path import learning_stages, skeleton
from codeatlas.learning.progress import (
    ProgressError,
    UnknownItemError,
    item_progress,
    record_progress,
)
from codeatlas.search.service import SearchEnv
from codeatlas.server.models.common import Level
from codeatlas.server.models.learning import (
    GradeRequest,
    GradeResponse,
    InterviewCategory,
    InterviewResponse,
    LearningResponse,
    ProgressRequest,
    ProgressResponse,
    RatingRequest,
    RatingResponse,
)
from codeatlas.server.problems import ProblemError, problem_responses
from codeatlas.server.routers.ai import ai_problem
from codeatlas.server.routers.params import REPO_PROBLEMS, AiQuery, RepoIdPath, api_router
from codeatlas.server.services import search_env

router = api_router("learning")


def _depth(env: SearchEnv) -> int:
    return int(env.settings["architecture"]["group_depth"])


@router.get(
    "/repos/{repo_id}/learning",
    responses=REPO_PROBLEMS,
    summary="Ten-stage learning path with reading order, exercises and quizzes",
    description="ai=true adds cited AI quiz questions; AI failures are reported in ai_status.",
)
def get_learning(
    repo_id: RepoIdPath, request: Request, level: Level = "beginner", ai: AiQuery = False
) -> LearningResponse:
    with search_env(request, repo_id) as env:
        stages, section = learning_stages(env, level, ai=ai, group_depth=_depth(env))
        progress = item_progress(env.conn)
        items = [q.id for s in stages for q in s.quizzes] + [
            e.id for s in stages for e in s.exercises
        ]
        done = sum(1 for s in stages if s.status == "completed")
        done += sum(1 for i in items if i in progress and progress[i].status == "correct")
        return LearningResponse(
            repo_id=env.repo.id,
            commit=env.conn.execute(
                "SELECT value FROM meta WHERE key = 'indexed_commit'"
            ).fetchone()[0]
            if env.conn.execute("SELECT 1 FROM meta WHERE key = 'indexed_commit'").fetchone()
            else None,
            level=level,
            stages=stages,
            completed_items=done,
            total_items=len(stages) + len(items),
            ai_status=section.status,
            ai_error=section.error,
            item_progress={k: v for k, v in progress.items() if k in set(items)},
        )


@router.post(
    "/repos/{repo_id}/learning/progress",
    responses=REPO_PROBLEMS,
    summary="Record progress; answers to quizzes/exercises are checked server-side",
)
def post_learning_progress(
    repo_id: RepoIdPath, body: ProgressRequest, request: Request
) -> ProgressResponse:
    with search_env(request, repo_id) as env:
        try:
            return record_progress(env, body, group_depth=_depth(env))
        except ProgressError as exc:
            raise ProblemError(422, str(exc), slug="validation") from exc
        except UnknownItemError as exc:
            raise ProblemError(404, str(exc), slug="learning-item-not-found") from exc


@router.get(
    "/repos/{repo_id}/interview",
    responses=REPO_PROBLEMS,
    tags=["interview"],
    summary="Interview questions with grounded answers and weak areas",
    description="ai=true adds cited AI answers; AI failures are reported in ai_status.",
)
def get_interview(
    repo_id: RepoIdPath,
    request: Request,
    category: InterviewCategory | None = None,
    ai: AiQuery = False,
) -> InterviewResponse:
    with search_env(request, repo_id) as env:
        facts = iv.gather(env, _depth(env))
        rated = iv.ratings(env.conn)
        built = iv.build_questions(facts, rated, category)
        section = iv.ai_answers(env, built) if ai else not_requested()
        for b in built:
            if section.value and b.question.id in section.value:
                b.question.answer = section.value[b.question.id]
        all_built = built if category is None else iv.build_questions(facts, rated, None)
        return InterviewResponse(
            repo_id=env.repo.id,
            commit=facts.graph.commit,
            category=category,
            questions=[b.question for b in built],
            weak_areas=iv.weak_areas(all_built, rated),
            ai_status=section.status,
            ai_error=section.error,
        )


@router.post(
    "/repos/{repo_id}/interview/rating",
    responses=REPO_PROBLEMS,
    tags=["interview"],
    summary="Self-rate a practice answer (1-5)",
)
def post_interview_rating(
    repo_id: RepoIdPath, body: RatingRequest, request: Request
) -> RatingResponse:
    with search_env(request, repo_id) as env:
        try:
            return iv.rate(env.conn, body.question_id, body.rating)
        except LookupError as exc:
            raise ProblemError(404, str(exc), slug="interview-question-not-found") from exc


@router.post(
    "/repos/{repo_id}/interview/grade",
    responses=REPO_PROBLEMS | problem_responses(403, 413, 429, 502, 503, 504),
    tags=["interview"],
    summary="AI grades an explain-back answer against cited evidence",
    description="403 without AI consent, 503 without a provider; other AI failures are "
    "reported in ai_status.",
)
def post_interview_grade(
    repo_id: RepoIdPath, body: GradeRequest, request: Request
) -> GradeResponse:
    with search_env(request, repo_id) as env:
        facts = iv.gather(env, _depth(env))
        try:
            return iv.grade(env, facts, body.question_id, body.answer_text)
        except AiError as exc:
            raise ai_problem(exc) from exc
        except LookupError as exc:
            raise ProblemError(404, str(exc), slug="interview-question-not-found") from exc


__all__ = ["router", "skeleton"]
