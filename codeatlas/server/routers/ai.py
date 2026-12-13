"""AI Q&A, consent, explanations and saved answers (SPEC §11)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Path, status

from codeatlas.server.models.ai import (
    AskRequest,
    ConsentRequest,
    ConsentResponse,
    ExplainRequest,
    ExplainResponse,
    SaveAnswerRequest,
    SavedAnswer,
    SavedAnswerList,
)
from codeatlas.server.models.events import AskEvent
from codeatlas.server.problems import not_implemented, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, SSE_OPENAPI, RepoIdPath, api_router

PHASE = "Phase 2"
AI_PROBLEMS = REPO_PROBLEMS | problem_responses(403, 429, 502, 503, 504)

router = api_router("ai")


@router.post(
    "/repos/{repo_id}/ask",
    response_model=None,
    responses={
        200: {"model": AskEvent, "description": "text/event-stream of AskEvent"},
        **AI_PROBLEMS,
    },
    openapi_extra=SSE_OPENAPI,
    summary="Ask a question; streams context, answer deltas, then the validated answer",
    description="403 when the repository has no AI consent; 503 when no provider is set up.",
)
def ask(repo_id: RepoIdPath, body: AskRequest) -> None:
    raise not_implemented("ask", PHASE)


@router.post(
    "/repos/{repo_id}/consent",
    responses=REPO_PROBLEMS,
    summary="Grant or revoke consent to send selected excerpts to an AI provider",
)
def set_consent(repo_id: RepoIdPath, body: ConsentRequest) -> ConsentResponse:
    raise not_implemented("set_consent", PHASE)


@router.post(
    "/repos/{repo_id}/explain",
    responses=AI_PROBLEMS,
    summary="Explain a file, symbol or learning stage at a chosen level",
)
def explain(repo_id: RepoIdPath, body: ExplainRequest) -> ExplainResponse:
    raise not_implemented("explain", PHASE)


@router.post(
    "/repos/{repo_id}/saved-answers",
    status_code=status.HTTP_201_CREATED,
    responses=REPO_PROBLEMS,
    summary="Save an answer for later and for export",
)
def create_saved_answer(repo_id: RepoIdPath, body: SaveAnswerRequest) -> SavedAnswer:
    raise not_implemented("create_saved_answer", PHASE)


@router.get("/repos/{repo_id}/saved-answers", responses=REPO_PROBLEMS, summary="List saved answers")
def list_saved_answers(repo_id: RepoIdPath) -> SavedAnswerList:
    raise not_implemented("list_saved_answers", PHASE)


@router.delete(
    "/repos/{repo_id}/saved-answers/{answer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=REPO_PROBLEMS,
    summary="Delete a saved answer",
)
def delete_saved_answer(repo_id: RepoIdPath, answer_id: Annotated[int, Path(ge=1)]) -> None:
    raise not_implemented("delete_saved_answer", PHASE)
