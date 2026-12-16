"""Command-line interface (SPEC D1, §5.4, §14, §18).

``eval`` and ``bench`` start the runners in ``evals/`` and ``benchmarks/``, which are part of
the source checkout and not of the installed package.
"""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from codeatlas import __version__
from codeatlas.config import AppConfig
from codeatlas.server.security import LOOPBACK_HOSTS

FAILED_EXIT = 1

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


class AiProviderOpt(StrEnum):
    gemini = "gemini"
    groq = "groq"


class BenchSize(StrEnum):
    small = "small"
    medium = "medium"
    large = "large"


def _fail(message: str, code: int = FAILED_EXIT) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


class _Progress:
    """Prints one line per phase and a final count to stderr (stdout stays clean)."""

    def __init__(self) -> None:
        self.phase: str | None = None
        self.last: tuple[int, int] = (0, 0)

    def __call__(self, phase: str, done: int, total: int) -> None:
        if phase != self.phase:
            self._finish()
            self.phase = phase
            typer.echo(f"  {phase} ...", err=True, nl=False)
        self.last = (done, total)

    def _finish(self) -> None:
        if self.phase is not None:
            done, total = self.last
            typer.echo(f" {done}/{total}" if total else " done", err=True)

    def close(self) -> None:
        self._finish()
        self.phase = None


def _run(cfg: AppConfig, repo_id: str, kind: str) -> None:
    """Queue a run for ``repo_id`` and execute it in the foreground."""
    from codeatlas.indexing.jobs import queue_run, run_job
    from codeatlas.store import app_store

    conn = app_store.open_app(cfg.app_db)
    try:
        repo = app_store.get_repo(conn, repo_id)
        if repo is None:
            _fail(f"no repository with id {repo_id!r} (see the web app's repository list)")
        try:
            run = queue_run(conn, cfg, repo.id, kind)
        except app_store.JobActiveError:
            _fail("an indexing job for this repository is already queued or running")
    finally:
        conn.close()
    typer.echo(f"{'Full' if kind == 'full' else 'Incremental'} index of {repo_id}", err=True)
    progress = _Progress()
    report = run_job(
        cfg,
        run.id,
        echo=progress,
        on_wait=lambda: typer.echo("  waiting for another CodeAtlas indexing job ...", err=True),
    )
    progress.close()
    conn = app_store.open_app(cfg.app_db)
    try:
        finished = app_store.get_run(conn, run.id)
    finally:
        conn.close()
    if report is None or finished is None or finished.status != "succeeded":
        _fail(finished.error if finished and finished.error else "indexing failed")
    for err in report.errors[:20]:
        typer.echo(f"  warning: {err.get('path', '?')}: {err.get('message', '')}", err=True)
    if len(report.errors) > 20:
        typer.echo(f"  ... and {len(report.errors) - 20} more file errors", err=True)
    typer.echo(
        f"indexed {repo_id}: +{report.added} ~{report.modified} -{report.deleted} "
        f"renamed {report.renamed} in {report.duration_ms / 1000:.2f}s"
        + ("" if report.git_available else f" (git: {report.git_reason})")
    )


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
    port: Annotated[
        int | None, typer.Option(min=0, max=65535, help="Port, or 0 to let the OS choose.")
    ] = None,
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
    import uvicorn

    from codeatlas.server.app import create_app

    bind_port = cfg.port if port is None else port
    token = secrets.token_urlsafe(32)
    extra = () if bind in LOOPBACK_HOSTS else (bind,)
    application = create_app(cfg, session_token=token, extra_allowed_hosts=extra)
    url_host = "127.0.0.1" if bind in ("0.0.0.0", "::") else bind  # noqa: S104
    if ":" in url_host:
        url_host = f"[{url_host}]"

    def announce(actual_port: int) -> None:
        url = f"http://{url_host}:{actual_port}/?token={token}"
        typer.echo(f"CodeAtlas {__version__} is running. Open:\n\n  {url}\n", err=True)
        if not no_browser and os.environ.get("CODEATLAS_NO_BROWSER") != "1":
            import threading
            import webbrowser

            threading.Timer(0.8, webbrowser.open, args=(url,)).start()

    if bind_port == 0:
        family = socket.AF_INET6 if ":" in bind else socket.AF_INET
        with socket.create_server((bind, 0), family=family) as listener:
            actual = listener.getsockname()[1]
            announce(actual)
            uvicorn.Server(uvicorn.Config(application, log_level="warning")).run(sockets=[listener])
    else:
        announce(bind_port)
        uvicorn.run(application, host=bind, port=bind_port, log_level="warning")


@app.command("import")
def import_repo(
    source: Annotated[str, typer.Argument(help="https URL or local directory path.")],
    branch: Annotated[str | None, typer.Option(help="Branch to clone (URL imports).")] = None,
) -> None:
    """Register a repository and run a full index."""
    from codeatlas.indexing.jobs import register_repo
    from codeatlas.ingest.sources import SourceRejectedError
    from codeatlas.store import app_store

    cfg = AppConfig()
    is_url = "://" in source or source.startswith("git@")
    if not is_url and branch is not None:
        raise typer.BadParameter("--branch applies to URL imports only", param_hint="--branch")
    conn = app_store.open_app(cfg.app_db)
    try:
        if is_url:
            repo = register_repo(conn, cfg, url=source, branch=branch)
        else:
            repo = register_repo(conn, cfg, path=str(Path(source).expanduser().absolute()))
    except SourceRejectedError as exc:
        lines = [exc.detail, *(f"  - {r.title}: {r.description}" for r in exc.routes)]
        _fail("\n".join(lines))
    except app_store.DuplicateRepoError as exc:
        _fail(
            f"already imported as {exc.repo_id}; use `codeatlas refresh {exc.repo_id}` "
            "or `codeatlas index` to re-index it"
        )
    finally:
        conn.close()
    typer.echo(f"Registered {repo.id} ({repo.source})", err=True)
    _run(cfg, repo.id, "full")


@app.command()
def index(repo: Annotated[str, typer.Argument(help="Repository id.")]) -> None:
    """Re-run a full index of an imported repository."""
    _run(AppConfig(), repo, "full")


@app.command()
def refresh(repo: Annotated[str, typer.Argument(help="Repository id.")]) -> None:
    """Incrementally re-index changed files (fetches first for URL imports)."""
    _run(AppConfig(), repo, "incremental")


@app.command()
def export(
    repo: Annotated[str, typer.Argument(help="Repository id.")],
    kind: Annotated[ExportKindOpt, typer.Option(help="What to export.")] = ExportKindOpt.overview,
    format: Annotated[ExportFormatOpt, typer.Option(help="Output format.")] = ExportFormatOpt.md,
    out: Annotated[
        Path | None, typer.Option(help="Output file; default stdout.", dir_okay=False)
    ] = None,
) -> None:
    """Export Markdown/JSON (overview, architecture, dependencies, learning, interview,
    saved answers; normalized symbols and edges as JSON). AI content is included only when
    it is already cached; export never calls an AI provider."""
    from codeatlas.export.builders import ExportFormatError, build_export
    from codeatlas.graph.model import GRAPHS
    from codeatlas.search.service import SearchEnv
    from codeatlas.store import app_store
    from codeatlas.store.index_store import open_index

    cfg = AppConfig()
    conn = app_store.open_app(cfg.app_db)
    try:
        row = app_store.get_repo(conn, repo)
        settings = app_store.get_settings(conn, cfg)
    finally:
        conn.close()
    if row is None:
        _fail(f"no repository with id {repo!r}")
    db = cfg.index_db(row.id)
    if not db.exists():
        _fail(f"{repo} has not been indexed yet; run `codeatlas index {repo}`")
    index = open_index(db, read_only=True)
    try:
        doc = build_export(
            kind.value,
            format.value,
            env=SearchEnv(index, db, row, cfg, settings),
            graph=GRAPHS.get(db),
            group_depth=settings["architecture"]["group_depth"],
        )
    except ExportFormatError as exc:
        _fail(str(exc))
    finally:
        index.close()
    text = doc.text(indent=2)
    text = text if text.endswith("\n") else text + "\n"
    if out is None:
        sys.stdout.write(text)
    else:
        out.write_text(text, "utf-8")
        typer.echo(f"wrote {out}", err=True)


def _run_checkout_module(module: str, *args: str) -> None:
    """Run an evaluation module of the source checkout and exit with its status."""
    checkout = Path(__file__).resolve().parents[1]
    if not (checkout / Path(*module.split("."))).with_suffix(".py").is_file():
        _fail(
            f"{module} is not part of the installed package; run this command from a "
            "CodeAtlas source checkout (uv run codeatlas ...)"
        )
    command = [sys.executable, "-m", module, *args]
    completed = subprocess.run(command, cwd=checkout, check=False)  # noqa: S603 - own module
    if completed.returncode:
        raise typer.Exit(completed.returncode)


_ResultsDir = Annotated[
    Path | None,
    typer.Option(help="Results directory (default: benchmarks/results in the checkout)."),
]


def _out_args(out: Path | None) -> list[str]:
    return [] if out is None else ["--out", str(out.absolute())]


@app.command("eval")
def eval_(
    suite: Annotated[EvalSuite, typer.Argument(help="Evaluation suite (SPEC §18).")],
    split: Annotated[
        EvalSplit | None,
        typer.Option(help="Retrieval split (default dev). test is held out: it runs once."),
    ] = None,
    provider: Annotated[
        AiProviderOpt | None,
        typer.Option(help="AI suite only: provider that answers (default: the one with a key)."),
    ] = None,
    out: _ResultsDir = None,
) -> None:
    """Run an evaluation suite and write raw JSON plus a Markdown summary."""
    if split is not None and suite is not EvalSuite.retrieval:
        raise typer.BadParameter("applies to the retrieval suite only", param_hint="--split")
    if provider is not None and suite is not EvalSuite.ai:
        raise typer.BadParameter("applies to the ai suite only", param_hint="--provider")
    args = _out_args(out)
    if split is not None:
        args += ["--split", split.value]
    if provider is not None:
        args += ["--provider", provider.value]
    _run_checkout_module(f"evals.run_{suite.value}", *args)


@app.command()
def bench(
    size: Annotated[BenchSize, typer.Argument(help="Benchmark repository size (SPEC §18.3).")],
    runs: Annotated[int, typer.Option(min=1, max=20, help="Repetitions; median reported.")] = 3,
    embed_runs: Annotated[
        int | None,
        typer.Option(
            min=0,
            max=20,
            help="Repetitions with embeddings (default 3, and 1 for large); 0 leaves them out.",
        ),
    ] = None,
    out: _ResultsDir = None,
) -> None:
    """Run the indexing benchmark for one repository size."""
    _run_checkout_module(
        "benchmarks.run_indexing",
        size.value,
        "--runs",
        str(runs),
        *([] if embed_runs is None else ["--embed-runs", str(embed_runs)]),
        *_out_args(out),
    )
