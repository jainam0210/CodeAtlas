"""Deterministic, scriptable provider for tests and E2E (SPEC §11.1, §17).

It never contacts a network and records every payload it receives, so tests can assert
exactly what would have left the machine. Without a script it answers from the excerpts
it was given (every answer is labelled with provider ``mock``). It is selectable only when
``CODEATLAS_MOCK_PROVIDER=1``.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from codeatlas.ai.providers.base import GenerateResult, Message, Usage

_EXCERPT = re.compile(r'<repository_excerpt id="(C\d+)" path="([^"]*)"')
_QUESTION_ID = re.compile(r"^- id: (\S+)", re.MULTILINE)


@dataclass
class MockStep:
    """One scripted reply: ``text`` to return, or ``error`` to raise, after ``delay`` s."""

    text: str | None = None
    error: BaseException | None = None
    delay: float = 0.0
    usage: Usage = field(default_factory=lambda: Usage(100, 50))


@dataclass
class MockPayload:
    kind: str  # generate | stream | embed
    model: str
    messages: list[Message]
    json_schema: dict[str, Any] | None
    texts: list[str] = field(default_factory=list)

    def text(self) -> str:
        return "\n".join([m.content for m in self.messages] + self.texts)


class MockProvider:
    name = "mock"
    supports_embeddings = True
    supports_structured_output = True

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.steps: list[MockStep] = []
        self.payloads: list[MockPayload] = []

    def reset(self) -> None:
        with self._lock:
            self.steps.clear()
            self.payloads.clear()

    def script(self, *steps: MockStep | str | BaseException) -> None:
        with self._lock:
            for s in steps:
                if isinstance(s, MockStep):
                    self.steps.append(s)
                elif isinstance(s, BaseException):
                    self.steps.append(MockStep(error=s))
                else:
                    self.steps.append(MockStep(text=s))

    def _next(self, messages: Sequence[Message], schema: dict[str, Any] | None) -> MockStep:
        with self._lock:
            step = self.steps.pop(0) if self.steps else None
        if step is None:
            return MockStep(text=default_reply(messages, schema))
        if step.delay:
            time.sleep(step.delay)
        if step.error is not None:
            raise step.error
        return step

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
    ) -> GenerateResult:
        self.payloads.append(MockPayload("generate", model, list(messages), json_schema))
        step = self._next(messages, json_schema)
        return GenerateResult(step.text or "", step.usage, model)

    def stream(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
        usage: Usage,
    ) -> Iterator[str]:
        self.payloads.append(MockPayload("stream", model, list(messages), json_schema))
        step = self._next(messages, json_schema)
        text = step.text or ""
        for i in range(0, len(text), 24):
            yield text[i : i + 24]
        usage.input_tokens, usage.output_tokens = step.usage.input_tokens, step.usage.output_tokens

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]:
        self.payloads.append(MockPayload("embed", model, [], None, list(texts)))
        out = []
        for t in texts:
            digest = hashlib.sha256(t.encode()).digest()
            out.append([b / 255.0 for b in digest[:16]])
        return out


def _excerpts(messages: Sequence[Message]) -> list[tuple[str, str]]:
    return _EXCERPT.findall("\n".join(m.content for m in messages))


def _answer(excerpts: list[tuple[str, str]]) -> dict[str, Any]:
    if not excerpts:
        return {
            "answer_markdown": "Mock provider: no repository excerpts were provided.",
            "claims": [],
            "insufficient_evidence": True,
            "missing": "No excerpts were retrieved for this question.",
            "followups": [],
        }
    first = excerpts[:3]
    listed = ", ".join(f"`{p}` [{cid}]" for cid, p in first)
    return {
        "answer_markdown": f"Mock provider answer based on {listed}.",
        "claims": [
            {
                "text": f"`{p}` is among the excerpts retrieved for this question.",
                "kind": "repository",
                "citations": [cid],
            }
            for cid, p in first
        ],
        "insufficient_evidence": False,
        "missing": None,
        "followups": ["Which other files are related?"],
    }


def default_reply(messages: Sequence[Message], schema: dict[str, Any] | None) -> str:
    """A deterministic JSON reply shaped for the requested schema."""
    excerpts = _excerpts(messages)
    kind = (schema or {}).get("x-codeatlas-schema", "answer")
    answer = _answer(excerpts)
    cids = [c for c, _ in excerpts[:2]]
    if kind == "interpretation":
        item = (
            {
                "title": "Purpose",
                "text": answer["answer_markdown"],
                "confidence": "possible",
                "citations": cids,
            }
            if cids
            else None
        )
        body = {
            **answer,
            "purpose": item,
            "architectural_style": None,
            "patterns": [],
            "not_enough_evidence": ["Mock provider: architectural style not assessed."],
        }
    elif kind == "quiz":
        body = {
            "questions": [
                {
                    "question": f"Which file appears in excerpt {cid}?",
                    "options": [path, f"{path}.orig", "README.unknown"],
                    "correct": [0],
                    "explanation": f"Excerpt {cid} comes from `{path}`.",
                    "citations": [cid],
                }
                for cid, path in excerpts[:1]
            ]
        }
    elif kind == "interview":
        ids = _QUESTION_ID.findall("\n".join(m.content for m in messages))
        body = {"answers": [{"question_id": qid, "answer": answer} for qid in ids]}
    elif kind == "grade":
        body = {
            "score": 3,
            "rubric": [
                {
                    "criterion": "Refers to the cited code",
                    "met": "partly",
                    "comment": "Mock provider rubric.",
                    "citations": cids,
                }
            ],
            "feedback": answer,
        }
    else:
        body = answer
    return json.dumps(body)


MOCK = MockProvider()
