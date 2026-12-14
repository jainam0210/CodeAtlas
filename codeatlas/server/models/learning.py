"""Learning path, exercises, quizzes and interview preparation (SPEC §13)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from codeatlas.server.models.common import (
    AiStatus,
    ApiModel,
    Citation,
    GroundedAnswer,
    Level,
    NodeId,
    ProgressKind,
    ProgressStatus,
    SymbolRef,
)
from codeatlas.server.models.graph import CallPath

type StageKey = Literal[
    "purpose",
    "stack",
    "entry_points",
    "major_components",
    "core_domain",
    "execution_paths",
    "persistence_integrations",
    "testing_errors",
    "algorithms",
    "tradeoffs",
]
type ExerciseKind = Literal["trace", "locate", "predict_impact"]
type Origin = Literal["graph", "ai"]
type InterviewCategory = Literal[
    "motivation",
    "architecture",
    "technology_choices",
    "data_structures",
    "algorithms",
    "database_design",
    "api_design",
    "concurrency",
    "security",
    "error_handling",
    "testing",
    "performance",
    "scalability",
    "tradeoffs",
    "limitations",
    "future_improvements",
]


class ReadingItem(ApiModel):
    order: int
    path: str
    reason: str
    subsystem: str | None


class Concept(ApiModel):
    name: str
    description: str
    triggered_by: list[str] = Field(description="Detected technologies that imply this concept")
    general_knowledge: bool = Field(default=True, description="Always general, not from the repo")


class Exercise(ApiModel):
    id: str
    kind: ExerciseKind
    prompt: str
    target: NodeId | None
    answer_format: Literal["node", "nodes", "path", "text"]
    deterministic_check: bool = Field(description="Answer is checked against the graph")
    hint: str | None


class QuizOption(ApiModel):
    id: str
    text: str


class QuizQuestion(ApiModel):
    id: str
    origin: Origin
    question: str
    options: list[QuizOption]
    multiple: bool
    evidence: list[Citation] = Field(description="Source supporting the correct answer")


class WalkthroughCache(ApiModel):
    """Whether an AI stage walkthrough is already cached, per level."""

    beginner: bool
    technical: bool


class Stage(ApiModel):
    id: str
    key: StageKey
    order: int
    title: str
    objectives: list[str]
    reading_order: list[ReadingItem]
    key_symbols: list[SymbolRef]
    call_paths: list[CallPath]
    prerequisites: list[Concept]
    exercises: list[Exercise]
    quizzes: list[QuizQuestion]
    status: ProgressStatus
    walkthrough_cached: WalkthroughCache


class ItemProgress(ApiModel):
    """Last recorded outcome of one quiz or exercise (from ``learning_progress``)."""

    kind: Literal["quiz", "exercise"]
    status: ProgressStatus
    score: float | None
    updated_at: datetime


class LearningResponse(ApiModel):
    repo_id: str
    commit: str | None
    level: Level
    stages: list[Stage]
    completed_items: int
    total_items: int
    ai_status: AiStatus
    ai_error: str | None = None
    item_progress: dict[str, ItemProgress] = Field(
        default_factory=dict,
        description="Recorded quiz and exercise progress keyed by item id; items without a "
        "recorded outcome are absent",
    )


class ProgressRequest(ApiModel):
    item_id: str = Field(min_length=1, max_length=200)
    kind: ProgressKind
    status: ProgressStatus | None = Field(
        default=None, description="Explicit status (stages); omit when submitting an answer"
    )
    answer: list[str] | None = Field(
        default=None,
        description="Quiz option ids, node ids, or free text for exercises; checked server-side",
    )


class ProgressResponse(ApiModel):
    item_id: str
    kind: ProgressKind
    status: ProgressStatus
    score: float | None
    correct: bool | None = Field(description="None when no answer was submitted")
    expected: list[str] | None = Field(description="Correct answer, revealed after submission")
    explanation: str | None
    evidence: list[Citation]
    updated_at: datetime


class InterviewQuestion(ApiModel):
    id: str
    category: InterviewCategory
    question: str
    probing: str = Field(description="What the interviewer is probing")
    established: bool = Field(description="False → 'Not established by the code'")
    deterministic_answer: str | None = Field(
        description="Template answer filled from detected facts (no AI)"
    )
    evidence: list[Citation]
    answer: GroundedAnswer | None = Field(description="AI answer when requested and available")
    followups: list[str]
    related_stage: StageKey | None
    last_rating: int | None = Field(ge=1, le=5)


class WeakArea(ApiModel):
    category: InterviewCategory
    average_rating: float
    ratings: int
    related_stages: list[StageKey]
    related_files: list[str]


class InterviewResponse(ApiModel):
    repo_id: str
    commit: str | None
    category: InterviewCategory | None
    questions: list[InterviewQuestion]
    weak_areas: list[WeakArea]
    ai_status: AiStatus
    ai_error: str | None = None


class RatingRequest(ApiModel):
    question_id: str = Field(min_length=1, max_length=200)
    rating: int = Field(ge=1, le=5)


class RatingResponse(ApiModel):
    question_id: str
    rating: int
    updated_at: datetime


class GradeRequest(ApiModel):
    question_id: str = Field(min_length=1, max_length=200)
    answer_text: str = Field(min_length=1, max_length=8000)


class RubricItem(ApiModel):
    criterion: str
    met: Literal["yes", "partly", "no"]
    comment: str
    citations: list[Citation]


class GradeResponse(ApiModel):
    question_id: str
    ai_status: AiStatus
    ai_error: str | None = None
    score: int | None = Field(ge=1, le=5)
    rubric: list[RubricItem]
    feedback: GroundedAnswer | None
