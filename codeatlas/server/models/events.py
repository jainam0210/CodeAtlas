"""Server-sent event payloads (SPEC §9.3 job progress, §11.4 streamed answers).

Wire format: each event is ``event: <type>\\ndata: <json>\\n\\n`` where ``<json>`` is one
of the models below (its ``type`` field equals the SSE event name). The models are
injected into the OpenAPI components so the frontend gets generated types for them.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from codeatlas.server.models.common import ApiModel, Citation, GroundedAnswer, JobPhase, Problem
from codeatlas.server.models.repos import FileError, Job, JobProgress


class JobPhaseEvent(ApiModel):
    type: Literal["phase"]
    job_id: int
    phase: JobPhase
    progress: JobProgress


class JobProgressEvent(ApiModel):
    type: Literal["progress"]
    job_id: int
    progress: JobProgress
    current_path: str | None = None


class JobFileErrorEvent(ApiModel):
    type: Literal["file_error"]
    job_id: int
    error: FileError


class JobDoneEvent(ApiModel):
    type: Literal["done"]
    job: Job


class JobFailedEvent(ApiModel):
    type: Literal["failed"]
    job: Job
    problem: Problem


JobEvent = Annotated[
    JobPhaseEvent | JobProgressEvent | JobFileErrorEvent | JobDoneEvent | JobFailedEvent,
    Field(discriminator="type"),
]


class ContextItem(ApiModel):
    """One excerpt sent to the model; ``citation.id`` is the C<n> label."""

    citation: Citation
    reason: str = Field(description="Why it was retrieved: search hit, named symbol, graph")
    tokens: int


class AskContextEvent(ApiModel):
    type: Literal["context"]
    question_kind: Literal["symbol", "file", "architecture", "general"]
    items: list[ContextItem]
    graph_summary: str | None
    provider: str
    model: str


class AskDeltaEvent(ApiModel):
    type: Literal["delta"]
    text: str = Field(description="Raw streamed text; final validated answer follows")


class AiUsageInfo(ApiModel):
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cached: bool


class AskFinalEvent(ApiModel):
    type: Literal["final"]
    answer: GroundedAnswer
    usage: AiUsageInfo
    save_proof: str | None = None


class AskErrorEvent(ApiModel):
    type: Literal["error"]
    problem: Problem


AskEvent = Annotated[
    AskContextEvent | AskDeltaEvent | AskFinalEvent | AskErrorEvent,
    Field(discriminator="type"),
]
