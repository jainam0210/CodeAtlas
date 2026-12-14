"""Curated prerequisite concepts (SPEC §13.1), triggered by detected technologies. They
are general programming knowledge, never claims about the repository."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from codeatlas.server.models.learning import Concept, StageKey


@dataclass(frozen=True, slots=True)
class ConceptDef:
    name: str
    description: str
    #: Matched against detected framework names and categories, languages and features
    #: (``feature:endpoints``, ``feature:docker``, ``feature:cycles``), case-insensitively.
    triggers: tuple[str, ...]
    stages: tuple[StageKey, ...]


CONCEPTS: tuple[ConceptDef, ...] = (
    ConceptDef(
        "HTTP request handling",
        "A web framework maps an HTTP method and path to a handler function that builds "
        "the response.",
        ("category:web", "feature:endpoints"),
        ("stack", "entry_points", "execution_paths"),
    ),
    ConceptDef(
        "REST API design",
        "Resources are addressed by URL paths and manipulated with HTTP methods such as GET "
        "and POST; status codes report the outcome.",
        ("feature:endpoints",),
        ("execution_paths", "tradeoffs"),
    ),
    ConceptDef(
        "Object-relational mapping",
        "An ORM maps database tables to classes so rows can be read and written as objects.",
        ("category:orm", "category:migrations"),
        ("persistence_integrations",),
    ),
    ConceptDef(
        "Database migrations",
        "Versioned scripts change a database schema step by step so every environment can "
        "be brought to the same state.",
        ("category:migrations",),
        ("persistence_integrations",),
    ),
    ConceptDef(
        "Data validation with schemas",
        "Declared schemas check and convert incoming data before the program uses it.",
        ("category:validation",),
        ("core_domain",),
    ),
    ConceptDef(
        "Asynchronous programming",
        "async/await lets one thread interleave many I/O-bound tasks instead of blocking on "
        "each one.",
        (
            "fastapi",
            "aiohttp",
            "starlette",
            "sanic",
            "tokio",
            "kotlinx.coroutines",
            "category:async-runtime",
            "litestar",
        ),
        ("execution_paths", "algorithms"),
    ),
    ConceptDef(
        "Background job queues",
        "Work is put on a queue and processed later by separate worker processes.",
        ("category:queue",),
        ("persistence_integrations", "tradeoffs"),
    ),
    ConceptDef(
        "Component-based user interfaces",
        "The UI is built from reusable components that render from their inputs and state.",
        ("react", "vue", "svelte", "angular", "solid", "category:ui"),
        ("stack", "major_components"),
    ),
    ConceptDef(
        "Client-side state management",
        "A store keeps shared application state in one place and notifies the views that "
        "depend on it.",
        ("category:state",),
        ("core_domain",),
    ),
    ConceptDef(
        "Automated testing",
        "Tests call the code with known inputs and assert on the outputs, so regressions are "
        "caught automatically.",
        ("category:testing", "feature:tests"),
        ("testing_errors",),
    ),
    ConceptDef(
        "Command-line interfaces",
        "A CLI parses arguments and options from the command line and dispatches to subcommands.",
        ("category:cli",),
        ("entry_points",),
    ),
    ConceptDef(
        "HTTP clients",
        "Programs call other services over HTTP, handling timeouts, retries and errors.",
        ("category:http-client",),
        ("persistence_integrations",),
    ),
    ConceptDef(
        "Remote procedure calls",
        "RPC frameworks generate client and server code from a service definition.",
        ("category:rpc",),
        ("persistence_integrations",),
    ),
    ConceptDef(
        "Containers",
        "A container image packages the program with its runtime so it runs the same way "
        "everywhere.",
        ("feature:docker",),
        ("stack",),
    ),
    ConceptDef(
        "Static typing in Python",
        "Type hints document the expected types and let tools check them before running.",
        ("python",),
        ("core_domain",),
    ),
    ConceptDef(
        "TypeScript types",
        "TypeScript adds static types to JavaScript; the compiler checks them and emits "
        "plain JavaScript.",
        ("typescript",),
        ("core_domain",),
    ),
    ConceptDef(
        "Goroutines and channels",
        "Go runs functions concurrently as goroutines and passes values between them over "
        "channels.",
        ("go",),
        ("algorithms", "tradeoffs"),
    ),
    ConceptDef(
        "Ownership and borrowing",
        "Rust tracks which part of the code owns each value, so memory is freed without a "
        "garbage collector.",
        ("rust",),
        ("core_domain",),
    ),
    ConceptDef(
        "Classes and interfaces on the JVM",
        "Java and Kotlin organise code in packages of classes; interfaces define contracts "
        "that classes implement.",
        ("java", "kotlin"),
        ("core_domain",),
    ),
    ConceptDef(
        "Headers and translation units",
        "C and C++ declare interfaces in headers that are included into separately compiled "
        "source files.",
        ("c", "cpp"),
        ("major_components",),
    ),
    ConceptDef(
        "Module dependency cycles",
        "When modules import each other in a cycle, none can be understood or changed alone.",
        ("feature:cycles",),
        ("tradeoffs",),
    ),
    ConceptDef(
        "Dependency injection",
        "Components receive their dependencies from outside instead of creating them, which "
        "makes them easier to replace in tests.",
        ("fastapi", "spring", "nestjs", "angular", "micronaut", "quarkus"),
        ("major_components",),
    ),
)


def detect_concepts(signals: Iterable[str]) -> list[tuple[ConceptDef, list[str]]]:
    """Concepts whose triggers appear in ``signals``, with the matching signals."""
    have = {s.lower() for s in signals}
    out = []
    for c in CONCEPTS:
        hits = sorted(t for t in c.triggers if t.lower() in have)
        if hits:
            out.append((c, hits))
    return out


def to_concept(c: ConceptDef, triggered_by: list[str]) -> Concept:
    shown = [t.split(":", 1)[1] if ":" in t else t for t in triggered_by]
    return Concept(
        name=c.name, description=c.description, triggered_by=shown, general_knowledge=True
    )
