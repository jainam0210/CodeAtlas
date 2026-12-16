"""The provider protocol shared by Gemini, Groq and the Mock provider (SPEC §11.1).

Providers translate SDK failures into :mod:`codeatlas.ai.errors` classes and never retry
themselves; retries, caching, usage and consent live in :class:`codeatlas.ai.client.AiClient`.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

type Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class Message:
    role: Role
    content: str


@dataclass(slots=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True, slots=True)
class GenerateResult:
    text: str
    usage: Usage
    model: str


class Provider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def supports_embeddings(self) -> bool: ...

    @property
    def supports_structured_output(self) -> bool: ...

    def generate(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
    ) -> GenerateResult: ...

    def stream(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        json_schema: dict[str, Any] | None,
        timeout: float,
        usage: Usage,
    ) -> Iterator[str]:
        """Yield text as it is generated; fill ``usage`` when the stream ends."""
        ...

    def embed(self, texts: Sequence[str], *, model: str, timeout: float) -> list[list[float]]: ...


def inline_refs(schema: dict[str, Any]) -> dict[str, Any]:
    """Resolve ``$ref``/``$defs`` in a Pydantic JSON schema (providers accept a subset)."""
    defs = schema.get("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                return walk(defs[ref.rsplit("/", 1)[-1]])
            # The keys under "properties" are field names, not schema keywords: a field
            # called "title" must survive, or "required" names a property that is missing.
            return {
                k: {name: walk(prop) for name, prop in v.items()}
                if k == "properties" and isinstance(v, dict)
                else walk(v)
                for k, v in node.items()
                if k not in ("$defs", "title") and not k.startswith("x-")
            }
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    out: dict[str, Any] = walk(schema)
    return out


def split_system(messages: Sequence[Message]) -> tuple[str, list[Message]]:
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    return system, [m for m in messages if m.role != "system"]
