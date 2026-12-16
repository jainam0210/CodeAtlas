"""Keeping a request within what the selected model accepts (SPEC §11.4 token budget).

Free tiers differ widely: Gemini takes a 12k-token request, while Groq's free tier allows
8,000 tokens per minute, prompt and answer together, and refuses anything larger with 413.
The budget is therefore looked up per model, then per provider, then the general setting.

Excerpts are ordered by relevance (focus, named symbols and files, then search rank), so a
request is made to fit by dropping them from the end. If the provider still finds it too
large, :meth:`Fitted.shrink` uses the limit the provider reported and tries again.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from codeatlas.ai.errors import LABELS, ContextTooLargeError
from codeatlas.ai.providers.base import Message, inline_refs
from codeatlas.ai.providers.groq import GroqProvider

if TYPE_CHECKING:
    from codeatlas.ai.context import BuiltContext
    from codeatlas.ai.prompts import Excerpt

#: How often a request refused as too large is retried with fewer excerpts.
MAX_SHRINKS = 2
#: Aim below a reported limit: token counts here are estimates.
SAFETY = 0.85


def estimate_tokens(text: str) -> int:
    """About four characters per token. Real counts are higher for numbered code (by about
    a third, see DESIGN_DECISIONS "Context budgets"); provider budgets leave room for that."""
    return len(text) // 4 + 1


def request_tokens(messages: Sequence[Message], provider: str, schema: dict[str, Any]) -> int:
    """Estimate serialized input when the provider tokenizer is unavailable locally."""
    if provider == "groq":
        payload: object = GroqProvider.wire_messages(messages, schema)
    else:
        payload = {
            "messages": [(m.role, m.content) for m in messages],
            "schema": inline_refs(schema),
        }
    return len(json.dumps(payload, ensure_ascii=False).encode()) // 3 + 1


def context_budget(settings: dict[str, Any]) -> int:
    """Input tokens allowed per request for the active provider and answer model."""
    ai = settings["ai"]
    general = int(ai["context_token_budget"])
    name = ai.get("provider")
    if not name:
        return general
    limits = ai.get("context_token_budgets") or {}
    model = ai["models"][name]["answer"]
    return int(limits.get(f"{name}/{model}") or limits.get(name) or general)


@dataclass
class Prompt:
    """A request whose excerpts can still be reduced."""

    ctx: BuiltContext
    build: Callable[[Sequence[Excerpt]], list[Message]]


@dataclass
class Fitted:
    """``prompt`` reduced to ``budget`` tokens. ``sent`` excerpts are in ``messages``."""

    prompt: Prompt
    budget: int
    provider: str
    json_schema: dict[str, Any]
    max_excerpts: int | None = None
    sent: int = 0
    messages: list[Message] = field(default_factory=list)
    shrinks: int = 0

    def __post_init__(self) -> None:
        count = len(self.prompt.ctx.excerpts)
        if self.max_excerpts is not None:
            count = min(count, self.max_excerpts)
        self._fit(count, self.budget)

    def _cost(self, messages: Sequence[Message]) -> int:
        return request_tokens(messages, self.provider, self.json_schema)

    @property
    def tokens(self) -> int:
        return self._cost(self.messages)

    def _fit(self, count: int, budget: int) -> None:
        excerpts = self.prompt.ctx.excerpts
        while True:
            messages = self.prompt.build(excerpts[:count])
            cost = self._cost(messages)
            if cost <= budget:
                self.sent, self.messages = count, messages
                return
            if count <= 1:
                name = LABELS.get(self.provider, self.provider)
                raise ContextTooLargeError(
                    f"This request needs about {cost} tokens, but the limit for the selected "
                    f"{name} model is {budget}. Ask a shorter or narrower question, choose a "
                    "model or provider with a higher limit, or raise the context budget in "
                    "Settings."
                )
            count -= 1

    def shrink(self, exc: ContextTooLargeError) -> None:
        """Drop more excerpts after the provider refused the request, or re-raise ``exc``."""
        if self.shrinks >= MAX_SHRINKS or self.sent <= 1:
            raise exc
        self.shrinks += 1
        if exc.limit and exc.requested and exc.requested > exc.limit:
            target = self.tokens * exc.limit / exc.requested * SAFETY
        else:
            target = self.tokens / 2
        try:
            self._fit(self.sent - 1, int(target))
        except ContextTooLargeError:
            # The target is below the fixed part of the prompt. The provider decides by its
            # own count, so the smallest request is still worth one attempt.
            self.sent = 1
            self.messages = self.prompt.build(self.prompt.ctx.excerpts[:1])
