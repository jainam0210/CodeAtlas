"""Generate one cited, validated AI artefact (shared by explain, overview, architecture,
walkthroughs and interview answers)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from codeatlas.ai import cache
from codeatlas.ai.budget import Prompt
from codeatlas.ai.citations import validate_answer
from codeatlas.ai.client import AiClient, Generated
from codeatlas.ai.context import BuiltContext
from codeatlas.ai.errors import AiError, ui_status
from codeatlas.ai.prompts import TEMPLATE_VERSIONS, build_messages
from codeatlas.ai.schemas import AnswerOut
from codeatlas.server.models.common import AiStatus, GroundedAnswer, Level


def grounded_answer[T: AnswerOut](
    client: AiClient,
    template: str,
    task: str,
    ctx: BuiltContext,
    *,
    cache_question: str,
    schema: type[T],
    level: Level = "technical",
    use_cache: bool = True,
    extra: str | None = None,
) -> tuple[Generated[T], GroundedAnswer]:
    notes = [x for x in (extra, ctx.graph_summary) if x]
    prompt = Prompt(
        ctx,
        lambda excerpts: build_messages(
            task, excerpts, level=level, extra="\n\n".join(notes) or None
        ),
    )
    key = client.cache_key(TEMPLATE_VERSIONS[template], f"{level}\n{cache_question}", ctx.hashes)
    generated = client.generate_for(prompt, schema, cache_key=key, use_cache=use_cache)
    answer = validate_answer(
        generated.value,
        ctx.by_id,
        searched=ctx.searched,
        provider=client.provider,
        model=client.model,
        cached=generated.cached,
    )
    client.record_success(generated, answer.validation)
    return generated, answer


def cache_identity(settings: dict[str, Any]) -> tuple[str, str] | None:
    """(provider, answer model) from settings, without needing a key or consent."""
    name = settings["ai"].get("provider")
    if not name:
        return None
    return str(name), str(settings["ai"]["models"][name]["answer"])


def cached_artefact[T: AnswerOut](
    settings: dict[str, Any],
    conn: Any,
    template: str,
    cache_question: str,
    ctx: BuiltContext,
    schema: type[T],
    level: Level = "technical",
) -> tuple[T, GroundedAnswer] | None:
    """A previously generated artefact, from the cache only (exports never call AI)."""
    ident = cache_identity(settings)
    if ident is None:
        return None
    key = cache.cache_key(
        ident[0], ident[1], TEMPLATE_VERSIONS[template], f"{level}\n{cache_question}", ctx.hashes
    )
    hit = cache.get(conn, key)
    if hit is None:
        return None
    try:
        value = schema.model_validate(hit["output"])
    except (ValueError, KeyError):
        return None
    ctx.keep_first(cache.excerpt_count(hit))
    answer = validate_answer(
        value, ctx.by_id, searched=ctx.searched, provider=ident[0], model=ident[1], cached=True
    )
    return value, answer


@dataclass
class AiSection[R]:
    status: AiStatus
    error: str | None
    value: R | None


def run_ai_section[R](build: Callable[[], R], insufficient: Callable[[R], bool]) -> AiSection[R]:
    """Run optional AI work; failures become ``ai_status``/``ai_error`` instead of errors."""
    try:
        value = build()
    except AiError as exc:
        return AiSection(ui_status(exc), str(exc), None)
    return AiSection("insufficient_evidence" if insufficient(value) else "ready", None, value)


def not_requested() -> AiSection[Any]:
    return AiSection("not_requested", None, None)
