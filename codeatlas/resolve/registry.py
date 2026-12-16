"""Resolver registry: which resolver handles which language, and the support matrix that
``GET /api/languages`` reports (generated from this table so it cannot drift)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from codeatlas.ingest.languages import LANGUAGES
from codeatlas.resolve.cfamily import resolve_c
from codeatlas.resolve.common import EdgeSink, Target, defines_edges
from codeatlas.resolve.context import EdgeOut, FileRow, Lookup
from codeatlas.resolve.golang import resolve_go
from codeatlas.resolve.jvm import resolve_jvm
from codeatlas.resolve.python import resolve_python
from codeatlas.resolve.rustlang import resolve_rust
from codeatlas.resolve.typescript import resolve_ts

type Resolver = Callable[[Lookup, FileRow], list[EdgeOut]]


type Support = Literal["full", "partial", "none"]


@dataclass(frozen=True, slots=True)
class Capability:
    """What the resolver for one language provides (reported by ``GET /api/languages``).

    ``partial`` means heuristic: e.g. calls are only ``inferred`` by name, or endpoint
    detection covers some frameworks only."""

    resolver: Resolver
    calls: Support
    inheritance: Support
    endpoints: Support
    notes: tuple[str, ...]


RESOLVERS: dict[str, Capability] = {
    "python": Capability(
        resolve_python,
        "full",
        "full",
        "full",
        (
            "Scopes, decorators and signatures from Python's ast; calls resolved through "
            "imports, scopes and the MRO of resolved bases.",
            "Endpoints: FastAPI/Flask-style decorators and Django urls.py.",
        ),
    ),
    "typescript": Capability(
        resolve_ts,
        "full",
        "full",
        "partial",
        (
            "Relative imports with extension probing, tsconfig paths/baseUrl, workspaces and "
            "re-exports; calls through imports, this, super and new.",
            "Endpoints: Express-style routers and Next.js route files.",
        ),
    ),
    "javascript": Capability(
        resolve_ts,
        "full",
        "full",
        "partial",
        (
            "ESM and CommonJS require; same resolver as TypeScript.",
            "Endpoints: Express-style routers and Next.js route files.",
        ),
    ),
    "go": Capability(
        resolve_go,
        "partial",
        "partial",
        "partial",
        (
            "pkg.Func() through go.mod import paths is confirmed; method calls on values are "
            "inferred by method name.",
            "Endpoints: net/http, gin, echo and chi style registrations.",
        ),
    ),
    "java": Capability(
        resolve_jvm,
        "partial",
        "full",
        "partial",
        (
            "Package, single-type and wildcard imports; method calls inferred by name and arity.",
            "Endpoints: Spring @GetMapping/@PostMapping/@RequestMapping.",
        ),
    ),
    "kotlin": Capability(
        resolve_jvm,
        "partial",
        "full",
        "none",
        (
            "Package and import resolution; method calls inferred by name and arity.",
            "Interfaces with bodiless functions can parse as partial (grammar limitation).",
        ),
    ),
    "rust": Capability(
        resolve_rust,
        "partial",
        "partial",
        "none",
        (
            "mod and use paths resolve within the crate (Cargo.toml read as TOML only); "
            "calls are never more than inferred.",
        ),
    ),
    "c": Capability(
        resolve_c,
        "partial",
        "none",
        "none",
        (
            '#include "..." resolved relative to the file, include/, src/ and the root; <...> is '
            "always external. Calls inferred among included files.",
        ),
    ),
    "cpp": Capability(
        resolve_c,
        "partial",
        "partial",
        "none",
        (
            '#include "..." resolution (<...> is always external); calls and base classes '
            "inferred by name.",
        ),
    ),
}

MANIFEST_ECOSYSTEM = {
    "package.json": "npm",
    "pyproject": "pypi",
    "requirements": "pypi",
    "go.mod": "go",
    "cargo": "cargo",
}


def manifest_edges(row: FileRow) -> list[EdgeOut]:
    """``depends_on``: manifest file -> declared external packages (data only)."""
    facts = row.facts
    if facts is None or not facts.config:
        return []
    ecosystem = MANIFEST_ECOSYSTEM.get(str(facts.config.get("kind")))
    deps = facts.config.get("dependencies")
    if ecosystem is None or not isinstance(deps, dict):
        return []
    sink = EdgeSink(row, [])
    for name in sorted(deps):
        sink.add(
            "depends_on",
            ("file", row.id),
            Target.of_external(str(name), ecosystem),
            name=str(name),
            line=None,
            meta={"version": str(deps[name])[:100]} if deps[name] else None,
        )
    return sink.edges


def resolve_file(ctx: Lookup, row: FileRow) -> list[EdgeOut]:
    """All edges originating in ``row`` (except ``tests``, which are global)."""
    facts = row.facts
    if facts is None:
        return []
    if facts.config is not None:
        return manifest_edges(row)
    cap = RESOLVERS.get(facts.language)
    if cap is None or facts.parse_status in ("error", "skipped"):
        if facts.symbols:
            sink = EdgeSink(row, ctx.symbols_of(row.id))
            defines_edges(sink)
            return sink.edges
        return []
    return cap.resolver(ctx, row)


def language_matrix() -> list[dict[str, object]]:
    """The support matrix, one entry per known language."""
    out: list[dict[str, object]] = []
    for spec in LANGUAGES:
        cap = RESOLVERS.get(spec.name)
        notes = list(cap.notes) if cap else ["Browsable, chunked and keyword-searchable."]
        notes.append(
            "Semantic search uses local embeddings of symbol-aware chunks once they are computed."
        )
        out.append(
            {
                "language": spec.name,
                "tier": spec.tier,
                "extensions": list(spec.extensions),
                "filenames": list(spec.filenames),
                "features": {
                    "symbols": "full" if cap else "none",
                    "imports": "full" if cap else "none",
                    "calls": cap.calls if cap else "none",
                    "inheritance": cap.inheritance if cap else "none",
                    "endpoints": cap.endpoints if cap else "none",
                    "tests_mapping": "partial" if cap else "none",
                    "chunking": "full",
                    "keyword_search": "full",
                    "semantic_search": "full",
                },
                "notes": notes,
            }
        )
    return out
