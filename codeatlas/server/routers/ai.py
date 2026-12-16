"""AI Q&A, consent, explanations and saved answers (SPEC §11)."""

from __future__ import annotations

import hmac
import json
from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Path, Request, Response, status
from fastapi.responses import StreamingResponse

from codeatlas.ai.consent import consent_granted, consent_status
from codeatlas.ai.errors import AiError
from codeatlas.ai.qa import TargetNotFoundError, ask_events, prepare_ask
from codeatlas.ai.qa import explain as explain_target
from codeatlas.ai.saved import parse_stamp, save_proof, saved_answers, unverified_answer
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
from codeatlas.server.models.common import ApiModel
from codeatlas.server.models.events import AskEvent, AskFinalEvent
from codeatlas.server.problems import ProblemError, problem_responses
from codeatlas.server.routers.params import REPO_PROBLEMS, SSE_OPENAPI, RepoIdPath, api_router
from codeatlas.server.services import (
    app_db,
    index_db,
    open_search_env,
    require_repo,
    search_env,
    services,
)
from codeatlas.store import app_store

AI_PROBLEMS = REPO_PROBLEMS | problem_responses(403, 413, 429, 502, 503, 504)

router = api_router("ai")


def ai_problem(exc: AiError) -> ProblemError:
    return ProblemError(exc.http_status, str(exc), slug=exc.slug, **exc.problem_members())


def _group_depth(settings: dict[str, object]) -> int:
    return int(settings["architecture"]["group_depth"])  # type: ignore[index]


def _sse(event: ApiModel) -> str:
    payload = event.model_dump(mode="json")
    return f"event: {payload['type']}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"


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
def ask(repo_id: RepoIdPath, body: AskRequest, request: Request) -> StreamingResponse:
    env = open_search_env(request, repo_id)
    try:
        session = prepare_ask(env, body, group_depth=_group_depth(env.settings))
    except AiError as exc:
        env.conn.close()
        raise ai_problem(exc) from exc
    except BaseException:
        env.conn.close()
        raise

    def stream() -> Iterator[str]:
        try:
            for event in ask_events(session):
                if isinstance(event, AskFinalEvent):
                    event.save_proof = save_proof(
                        request.app.state.session_token, env.repo, body.question, event.answer
                    )
                yield _sse(event)
        finally:
            env.conn.close()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/repos/{repo_id}/consent",
    responses=REPO_PROBLEMS,
    summary="Grant or revoke consent to send selected excerpts to an AI provider",
)
def set_consent(repo_id: RepoIdPath, body: ConsentRequest, request: Request) -> ConsentResponse:
    svc = services(request)
    with app_db(request) as conn:
        repo = require_repo(conn, repo_id)
        model = body.model
        settings = app_store.get_settings(conn, svc.config)
        if body.granted and model is None and body.provider is not None:
            model = settings["ai"]["models"][body.provider]["answer"]
        if body.embeddings:
            emb = settings["embeddings"]
            if body.granted and (
                not settings["ai"]["provider"]
                or emb["provider"] != "gemini"
                or model != emb["model"]
            ):
                raise ProblemError(409, "Select this Gemini embedding model in Settings first.")
            with conn:
                conn.execute(
                    "UPDATE repos SET embedding_consent_model = ?, updated_at = ? WHERE id = ?",
                    (model if body.granted else None, app_store.now_iso(), repo.id),
                )
            repo = require_repo(conn, repo.id)
        else:
            repo = app_store.set_consent(
                conn, repo.id, granted=body.granted, provider=body.provider, model=model
            )
    return ConsentResponse(
        repo_id=repo.id,
        ai_consent=repo.embedding_consent_model is not None
        if body.embeddings
        else body.provider in repo.consents
        if body.provider is not None
        else consent_granted(repo, settings),
        provider=body.provider if body.granted else None,
        model=model if body.granted else None,
        updated_at=datetime.fromisoformat(
            (repo.updated_at if body.embeddings else repo.ai_consent_at or repo.updated_at).replace(
                "Z", "+00:00"
            )
        ),
        ai_consent_status=consent_status(repo, settings),
    )


@router.post(
    "/repos/{repo_id}/explain",
    responses=AI_PROBLEMS,
    summary="Explain a file, symbol or learning stage at a chosen level",
    description="AI failures (no consent, no provider, quota) are reported in ai_status.",
)
def explain(repo_id: RepoIdPath, body: ExplainRequest, request: Request) -> ExplainResponse:
    with search_env(request, repo_id) as env:
        try:
            return explain_target(env, body, group_depth=_group_depth(env.settings))
        except TargetNotFoundError as exc:
            raise ProblemError(404, str(exc), slug="explain-target-not-found") from exc


@router.post(
    "/repos/{repo_id}/saved-answers",
    status_code=status.HTTP_201_CREATED,
    responses=REPO_PROBLEMS,
    summary="Save an answer for later and for export",
)
def create_saved_answer(
    repo_id: RepoIdPath, body: SaveAnswerRequest, request: Request
) -> SavedAnswer:
    with index_db(request, repo_id) as (repo, conn, _):
        expected = save_proof(request.app.state.session_token, repo, body.question, body.answer)
        verified = body.save_proof is not None and hmac.compare_digest(
            body.save_proof.encode(), expected.encode()
        )
        answer = body.answer if verified else unverified_answer(body.answer)
        stamp = app_store.now_iso()
        with conn:
            cur = conn.execute(
                "INSERT INTO saved_answers (question, answer_json, created_at, server_verified) "
                "VALUES (?, ?, ?, ?)",
                (body.question, answer.model_dump_json(), stamp, verified),
            )
        return SavedAnswer(
            id=int(cur.lastrowid or 0),
            question=body.question,
            answer=answer,
            created_at=parse_stamp(stamp),
        )


@router.get("/repos/{repo_id}/saved-answers", responses=REPO_PROBLEMS, summary="List saved answers")
def list_saved_answers(repo_id: RepoIdPath, request: Request) -> SavedAnswerList:
    with index_db(request, repo_id) as (_, conn, _):
        return SavedAnswerList(items=saved_answers(conn))


@router.delete(
    "/repos/{repo_id}/saved-answers/{answer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=REPO_PROBLEMS,
    summary="Delete a saved answer",
)
def delete_saved_answer(
    repo_id: RepoIdPath, answer_id: Annotated[int, Path(ge=1)], request: Request
) -> Response:
    with index_db(request, repo_id) as (_, conn, _):
        with conn:
            cur = conn.execute("DELETE FROM saved_answers WHERE id = ?", (answer_id,))
        if cur.rowcount == 0:
            raise ProblemError(
                404, f"Saved answer {answer_id} was not found.", slug="saved-answer-not-found"
            )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
