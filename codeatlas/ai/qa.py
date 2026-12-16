"""Source-grounded Q&A and explanations (SPEC §11.4).

Ask: classify -> retrieve (hybrid+graph top 12, named symbols, focus, graph summary) ->
prompt with numbered excerpts -> stream the answer text -> validate citations -> send the
validated final payload. Explain: the same validation for a file, symbol or learning stage.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from codeatlas.ai import cache
from codeatlas.ai.budget import Fitted, Prompt
from codeatlas.ai.citations import validate_answer
from codeatlas.ai.client import AiClient, parse_output
from codeatlas.ai.context import BuiltContext, ask_context, file_context, symbol_context
from codeatlas.ai.errors import AiError, ContextTooLargeError, ui_status
from codeatlas.ai.grounded import grounded_answer
from codeatlas.ai.prompts import TEMPLATE_VERSIONS, build_messages, data_block
from codeatlas.ai.providers.base import Usage
from codeatlas.ai.schemas import AnswerOut
from codeatlas.ai.stream_json import AnswerTextExtractor
from codeatlas.ingest.safety import UnsafePathError, validate_relpath
from codeatlas.search.service import SearchEnv
from codeatlas.server.models.ai import AskRequest, ExplainRequest, ExplainResponse
from codeatlas.server.models.common import ApiModel, Problem
from codeatlas.server.models.events import (
    AiUsageInfo,
    AskContextEvent,
    AskDeltaEvent,
    AskErrorEvent,
    AskFinalEvent,
)
from codeatlas.store.index_store import get_meta

PROBLEM_BASE = "https://codeatlas.local/problems/"

ASK_TASK = "Answer the user's question about this repository using the excerpts.\n{question}"


class TargetNotFoundError(LookupError):
    """The explain target is not in the index (maps to 404)."""


def _commit(conn: sqlite3.Connection) -> str | None:
    return get_meta(conn, "indexed_commit") or None


@dataclass
class AskSession:
    client: AiClient
    ctx: BuiltContext
    fitted: Fitted
    cache_key: str
    use_cache: bool


def prepare_ask(env: SearchEnv, body: AskRequest, *, group_depth: int) -> AskSession:
    """Everything that can fail before streaming starts (404/403/503 stay HTTP errors).

    Consent is checked before any context is assembled, so nothing is prepared for a
    repository the user has not consented for.
    """
    client = AiClient.for_repo(env.config, env.settings, env.repo, env.conn, "ask")
    ctx = ask_context(
        env,
        body.question,
        focus=body.focus,
        budget_tokens=client.resolved.token_budget,
        commit=_commit(env.conn),
        group_depth=group_depth,
        mode=body.mode or "hybrid_graph",
    )
    extra = (
        f"Graph neighbourhood (static analysis):\n{ctx.graph_summary}"
        if ctx.graph_summary
        else None
    )
    task = ASK_TASK.format(question=data_block("question", body.question))
    prompt = Prompt(
        ctx, lambda excerpts: build_messages(task, excerpts, level=body.level, extra=extra)
    )
    key = client.cache_key(
        TEMPLATE_VERSIONS["ask"],
        json.dumps(
            [
                body.level,
                body.mode or "hybrid_graph",
                body.focus,
                body.question,
                ctx.graph_summary,
                [(e.path, e.start_line, e.end_line, e.symbol, e.commit) for e in ctx.excerpts],
            ]
        ),
        ctx.hashes,
    )
    return AskSession(client, ctx, client.fit(prompt, AnswerOut), key, body.use_cache)


def _problem(exc: AiError) -> Problem:
    return Problem.model_validate(
        {
            "type": f"{PROBLEM_BASE}{exc.slug}",
            "title": "AI request failed",
            "status": exc.http_status,
            "detail": str(exc),
            "ai_status": ui_status(exc),
            **exc.problem_members(),
        }
    )


def ask_events(session: AskSession) -> Iterator[ApiModel]:
    client, ctx, fitted = session.client, session.ctx, session.fitted

    def context_event() -> AskContextEvent:
        return AskContextEvent(
            type="context",
            question_kind=ctx.question_kind,
            items=list(ctx.items),
            graph_summary=ctx.graph_summary,
            provider=client.provider,
            model=client.model,
        )

    hit = cache.get(client.conn, session.cache_key) if session.use_cache else None
    cached, _ = parse_output_dict(hit.get("output") if hit else None)
    if hit is not None and cached is None:
        cache.evict(client.conn, session.cache_key)
    if hit is not None and cached is not None:
        ctx.keep_first(cache.excerpt_count(hit))
        yield context_event()
        answer = validate_answer(
            cached,
            ctx.by_id,
            searched=ctx.searched,
            provider=client.provider,
            model=client.model,
            cached=True,
        )
        client.record("ok", Usage(), 0, cached=True, validation=answer.validation)
        yield AskFinalEvent(
            type="final",
            answer=answer,
            usage=AiUsageInfo(input_tokens=0, output_tokens=0, latency_ms=0, cached=True),
        )
        return
    try:
        while True:
            # Sent again when the provider refuses the size and fewer excerpts are used, so
            # the listed context is always what the model was given.
            ctx.keep_first(fitted.sent)
            yield context_event()
            started = time.perf_counter()
            usage = Usage()
            extractor = AnswerTextExtractor()
            try:
                for chunk in client.stream_text(fitted.messages, AnswerOut, usage):
                    text = extractor.feed(chunk)
                    if text:
                        yield AskDeltaEvent(type="delta", text=text)
                break
            except AiError as exc:
                client.record(exc.usage_status, usage, int((time.perf_counter() - started) * 1000))
                if not isinstance(exc, ContextTooLargeError) or extractor.raw:
                    raise
                fitted.shrink(exc)
        latency = int((time.perf_counter() - started) * 1000)
        value, error = parse_output(extractor.raw, AnswerOut)
        if value is None:
            client.record("invalid_output", usage, latency)
            repaired = client.repair(
                fitted.messages,
                extractor.raw,
                error,
                AnswerOut,
                excerpts=fitted.sent,
                fitted=fitted,
            )
            if repaired.excerpts != fitted.sent:
                ctx.keep_first(repaired.excerpts)
                yield context_event()
            value, usage, latency = repaired.value, repaired.usage, repaired.latency_ms
        answer = validate_answer(
            value,
            ctx.by_id,
            searched=ctx.searched,
            provider=client.provider,
            model=client.model,
            cached=False,
        )
        cache.put(
            client.conn,
            session.cache_key,
            cache.entry(value.model_dump(mode="json"), len(ctx.excerpts)),
        )
        client.record("ok", usage, latency, validation=answer.validation)
        yield AskFinalEvent(
            type="final",
            answer=answer,
            usage=AiUsageInfo(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                latency_ms=latency,
                cached=False,
            ),
        )
    except AiError as exc:
        yield AskErrorEvent(type="error", problem=_problem(exc))


def parse_output_dict(data: Any) -> tuple[AnswerOut | None, str]:
    if not isinstance(data, dict):
        return None, "not an object"
    try:
        return AnswerOut.model_validate(data), ""
    except ValueError as exc:
        return None, str(exc)


# -- explain ----------------------------------------------------------------------------------


def explain(env: SearchEnv, body: ExplainRequest, *, group_depth: int) -> ExplainResponse:
    conn = env.conn
    commit = _commit(conn)
    stage_extra: str | None = None
    if body.path is not None:
        try:
            path = validate_relpath(body.path)
        except UnsafePathError as exc:
            raise TargetNotFoundError("The path is not a valid repository-relative path.") from exc
        row = conn.execute(
            "SELECT id, is_secret_like FROM files WHERE path = ?", (path,)
        ).fetchone()
        if row is None:
            raise TargetNotFoundError(f"File {path!r} is not in the index.")
        label = path
        if row[1]:
            return ExplainResponse(
                target=label,
                level=body.level,
                ai_status="error",
                ai_error="Secret-like files are never sent to an AI provider.",
                answer=None,
            )
        task = "Explain the target file using the excerpts."
        stage_extra = f"Target file: {path}"
        cache_q = f"file:{path}"

        def build_ctx(token_budget: int) -> BuiltContext:
            ctx = file_context(
                conn, [row[0]], budget_tokens=token_budget, commit=commit, per_file=8
            )
            ctx.searched.append(f"file {path}")
            return ctx

    elif body.symbol_id is not None:
        sym = conn.execute(
            "SELECT s.qualified_name, s.kind, f.path, f.is_secret_like FROM symbols s "
            "JOIN files f ON f.id = s.file_id WHERE s.id = ?",
            (body.symbol_id,),
        ).fetchone()
        if sym is None:
            raise TargetNotFoundError(f"Symbol {body.symbol_id} is not in the index.")
        label = str(sym[0])
        if sym[3]:
            return ExplainResponse(
                target=label,
                level=body.level,
                ai_status="error",
                ai_error="Secret-like files are never sent to an AI provider.",
                answer=None,
            )
        task = "Explain the target symbol using the excerpts."
        stage_extra = f"Target symbol: {sym[0]} ({sym[1]}) in {sym[2]}"
        cache_q = f"symbol:{sym[0]}"
        symbol_id = body.symbol_id

        def build_ctx(token_budget: int) -> BuiltContext:
            return symbol_context(env, symbol_id, budget_tokens=token_budget, commit=commit)

    else:
        from codeatlas.learning.path import stage_context, stage_explain_target

        target = stage_explain_target(env, str(body.stage_id), group_depth=group_depth)
        if target is None:
            raise TargetNotFoundError(f"Learning stage {body.stage_id!r} does not exist.")
        label, task, stage, stage_extra = target
        # The cache key uses the canonical stage id, so the learning path can probe it.
        cache_q = f"stage:{stage.id}"

        def build_ctx(token_budget: int) -> BuiltContext:
            return stage_context(env, stage, token_budget)

    template = "walkthrough" if body.stage_id is not None else "explain"
    try:
        client = AiClient.for_repo(env.config, env.settings, env.repo, conn, template)
        ctx = build_ctx(client.resolved.token_budget)
        _, answer = grounded_answer(
            client,
            template,
            task,
            ctx,
            cache_question=cache_q,
            schema=AnswerOut,
            level=body.level,
            use_cache=body.use_cache,
            extra=stage_extra,
        )
    except AiError as exc:
        return ExplainResponse(
            target=label, level=body.level, ai_status=ui_status(exc), ai_error=str(exc), answer=None
        )
    return ExplainResponse(
        target=label,
        level=body.level,
        ai_status="insufficient_evidence" if answer.insufficient_evidence else "ready",
        ai_error=None,
        answer=answer,
    )
