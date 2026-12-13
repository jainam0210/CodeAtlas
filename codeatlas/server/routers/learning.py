"""Learning path and interview preparation (SPEC §13)."""

from __future__ import annotations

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
from codeatlas.server.problems import not_implemented, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, AiQuery, RepoIdPath, api_router

PHASE = "Phase 2"

router = api_router("learning")


@router.get(
    "/repos/{repo_id}/learning",
    responses=REPO_PROBLEMS,
    summary="Ten-stage learning path with reading order, exercises and quizzes",
)
def get_learning(
    repo_id: RepoIdPath, level: Level = "beginner", ai: AiQuery = False
) -> LearningResponse:
    raise not_implemented("get_learning", PHASE)


@router.post(
    "/repos/{repo_id}/learning/progress",
    responses=REPO_PROBLEMS,
    summary="Record progress; answers to quizzes/exercises are checked server-side",
)
def post_learning_progress(repo_id: RepoIdPath, body: ProgressRequest) -> ProgressResponse:
    raise not_implemented("post_learning_progress", PHASE)


@router.get(
    "/repos/{repo_id}/interview",
    responses=REPO_PROBLEMS,
    tags=["interview"],
    summary="Interview questions with grounded answers and weak areas",
)
def get_interview(
    repo_id: RepoIdPath, category: InterviewCategory | None = None, ai: AiQuery = False
) -> InterviewResponse:
    raise not_implemented("get_interview", PHASE)


@router.post(
    "/repos/{repo_id}/interview/rating",
    responses=REPO_PROBLEMS,
    tags=["interview"],
    summary="Self-rate a practice answer (1-5)",
)
def post_interview_rating(repo_id: RepoIdPath, body: RatingRequest) -> RatingResponse:
    raise not_implemented("post_interview_rating", PHASE)


@router.post(
    "/repos/{repo_id}/interview/grade",
    responses=REPO_PROBLEMS | problem_responses(403, 429, 502, 503, 504),
    tags=["interview"],
    summary="AI grades an explain-back answer against cited evidence",
)
def post_interview_grade(repo_id: RepoIdPath, body: GradeRequest) -> GradeResponse:
    raise not_implemented("post_interview_grade", PHASE)
