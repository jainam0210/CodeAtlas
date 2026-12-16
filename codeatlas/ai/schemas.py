"""JSON shapes the models must return (SPEC §11.4). Validated with Pydantic; anything else
is invalid output (one repair retry, then a structured error)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

MAX_CITATION_LENGTH = 64
MAX_CITATIONS = 32
#: The limits are checked on the answer, but not stated in the schema that providers get:
#: Gemini refuses nested arrays with length limits ("too many states for serving", 400).
type CitationIds = Annotated[
    list[Annotated[str, Field(max_length=MAX_CITATION_LENGTH)]],
    Field(max_length=MAX_CITATIONS),
    WithJsonSchema({"type": "array", "items": {"type": "string"}}),
]


def _tag(name: str) -> dict[str, Any]:
    # Lets the Mock provider shape its default reply; stripped before real providers see it.
    return {"x-codeatlas-schema": name}


class ClaimOut(BaseModel):
    text: str
    kind: Literal["repository", "general"]
    citations: CitationIds = Field(default_factory=list)


class AnswerOut(BaseModel):
    model_config = ConfigDict(json_schema_extra=_tag("answer"))

    answer_markdown: str
    claims: list[ClaimOut] = Field(default_factory=list)
    insufficient_evidence: bool = False
    missing: str | None = None
    followups: list[str] = Field(default_factory=list, max_length=10)


class InterpretationItemOut(BaseModel):
    title: str
    text: str
    confidence: Literal["likely", "possible"]
    citations: CitationIds = Field(default_factory=list)


class InterpretationOut(AnswerOut):
    model_config = ConfigDict(json_schema_extra=_tag("interpretation"))

    purpose: InterpretationItemOut | None = None
    architectural_style: InterpretationItemOut | None = None
    patterns: list[InterpretationItemOut] = Field(default_factory=list, max_length=10)
    not_enough_evidence: list[str] = Field(default_factory=list)


class QuizQuestionOut(BaseModel):
    question: str
    options: list[str] = Field(min_length=2, max_length=6)
    correct: list[int] = Field(min_length=1)
    explanation: str
    citations: CitationIds = Field(default_factory=list)


class QuizOut(BaseModel):
    model_config = ConfigDict(json_schema_extra=_tag("quiz"))

    questions: list[QuizQuestionOut] = Field(default_factory=list, max_length=20)


class InterviewAnswerOut(BaseModel):
    question_id: str
    answer: AnswerOut


class InterviewOut(BaseModel):
    model_config = ConfigDict(json_schema_extra=_tag("interview"))

    answers: list[InterviewAnswerOut] = Field(default_factory=list)


class RubricOut(BaseModel):
    criterion: str
    met: Literal["yes", "partly", "no"]
    comment: str
    citations: CitationIds = Field(default_factory=list)


class GradeOut(BaseModel):
    model_config = ConfigDict(json_schema_extra=_tag("grade"))

    score: int = Field(ge=1, le=5)
    rubric: list[RubricOut] = Field(default_factory=list, max_length=10)
    feedback: AnswerOut
