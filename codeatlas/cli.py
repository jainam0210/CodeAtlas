"""Command-line interface (SPEC D1, §5.4, §14, §18).

Phase 0: every command parses and validates its arguments, then reports which SPEC
phase implements it and exits with status 2. ``serve``'s network-exposure guard is
already enforced.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from codeatlas import __version__
from codeatlas.config import AppConfig
from codeatlas.server.security import LOOPBACK_HOSTS

NOT_IMPLEMENTED_EXIT = 2

app = typer.Typer(
    name="codeatlas",
    help="Local-first, read-only codebase understanding. Never executes repository code.",
    no_args_is_help=True,
    add_completion=False,
)


class ExportKindOpt(StrEnum):
    overview = "overview"
    architecture = "architecture"
    dependencies = "dependencies"
    learning = "learning"
    interview = "interview"
    saved_answers = "saved_answers"
    normalized = "normalized"


class ExportFormatOpt(StrEnum):
    md = "md"
    json = "json"


class EvalSuite(StrEnum):
    static = "static"
    retrieval = "retrieval"
    impact = "impact"
    ai = "ai"


class EvalSplit(StrEnum):
    dev = "dev"
    test = "test"


class BenchSize(StrEnum):
    small = "small"
    medium = "medium"
    large = "large"


def _not_implemented(command: str, phase: str) -> NoReturn:
    typer.echo(f"codeatlas {command} is not implemented yet (planned for {phase}).", err=True)
    raise typer.Exit(NOT_IMPLEMENTED_EXIT)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"codeatlas {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show version."),
    ] = False,
) -> None:
    """CodeAtlas command-line interface."""


@app.command()
def serve(
    host: Annotated[str | None, typer.Option(help="Bind address (default 127.0.0.1).")] = None,
    port: Annotated[int | None, typer.Option(min=1, max=65535, help="Port.")] = None,
    i_understand_network_exposure: Annotated[
        bool,
        typer.Option(
            "--i-understand-network-exposure",
            help="Required to bind anything other than a loopback address.",
        ),
    ] = False,
    no_browser: Annotated[
        bool, typer.Option("--no-browser", help="Do not open a browser.")
    ] = False,
) -> None:
    """Start the local web app on 127.0.0.1 and print the tokenized URL."""
    cfg = AppConfig()
    bind = host or cfg.host
    if bind not in LOOPBACK_HOSTS and not i_understand_network_exposure:
        raise typer.BadParameter(
            f"binding to {bind!r} exposes CodeAtlas beyond this machine; "
            "pass --i-understand-network-exposure to confirm",
            param_hint="--host",
        )
    _not_implemented("serve", "Phase 1")


@app.command("import")
def import_repo(
    source: Annotated[str, typer.Argument(help="https URL or local directory path.")],
    branch: Annotated[str | None, typer.Option(help="Branch to clone (URL imports).")] = None,
) -> None:
    """Register a repository and run a full index."""
    _not_implemented("import", "Phase 1")


@app.command()
def index(repo: Annotated[str, typer.Argument(help="Repository id.")]) -> None:
    """Re-run a full index of an imported repository."""
    _not_implemented("index", "Phase 1")


@app.command()
def refresh(repo: Annotated[str, typer.Argument(help="Repository id.")]) -> None:
    """Incrementally re-index changed files (fetches first for URL imports)."""
    _not_implemented("refresh", "Phase 1")


@app.command()
def export(
    repo: Annotated[str, typer.Argument(help="Repository id.")],
    kind: Annotated[ExportKindOpt, typer.Option(help="What to export.")] = ExportKindOpt.overview,
    format: Annotated[ExportFormatOpt, typer.Option(help="Output format.")] = ExportFormatOpt.md,
    out: Annotated[
        Path | None, typer.Option(help="Output file; default stdout.", dir_okay=False)
    ] = None,
) -> None:
    """Export Markdown/JSON (overview, architecture, dependencies, learning, ...)."""
    _not_implemented("export", "Phase 2")


@app.command("eval")
def eval_(
    suite: Annotated[EvalSuite, typer.Argument(help="Evaluation suite (SPEC §18).")],
    split: Annotated[EvalSplit, typer.Option(help="Retrieval split.")] = EvalSplit.dev,
    out: Annotated[Path, typer.Option(help="Results directory.")] = Path("benchmarks/results"),
) -> None:
    """Run an evaluation suite and write raw JSON plus a Markdown summary."""
    _not_implemented("eval", "Phase 3")


@app.command()
def bench(
    size: Annotated[BenchSize, typer.Argument(help="Benchmark repository size (SPEC §18.3).")],
    runs: Annotated[int, typer.Option(min=1, max=20, help="Repetitions; median reported.")] = 3,
    out: Annotated[Path, typer.Option(help="Results directory.")] = Path("benchmarks/results"),
) -> None:
    """Run indexing benchmarks."""
    _not_implemented("bench", "Phase 3")
