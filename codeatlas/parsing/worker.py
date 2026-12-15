"""Parse dispatch and the bounded worker pool (SPEC §6.1).

Workers receive a :class:`ParseJob` (paths and parse context only), read the file
themselves without following symlinks, and return plain :class:`FileFacts`. A per-file
timeout is enforced inside the worker with ``SIGALRM`` where available, so one
pathological file can never stall the pool; it is recorded as a parse error instead.
"""

from __future__ import annotations

import multiprocessing
import os
import signal
import threading
from collections.abc import Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from types import FrameType

from codeatlas.ai.redaction import redact
from codeatlas.ingest.languages import grammar_for
from codeatlas.ingest.safety import UnsafePathError, safe_open_bytes
from codeatlas.ingest.sources import redact_credentials
from codeatlas.parsing.configs import config_kind, extract_config
from codeatlas.parsing.facts import FileFacts


@dataclass(frozen=True, slots=True)
class ParseJob:
    root: str  # repository root (realpath)
    path: str  # repo-relative path
    language: str | None
    context: tuple[tuple[str, str], ...] = ()
    context_key: str = ""


class ParseTimeoutError(Exception):
    pass


def _adapter(language: str, path: str) -> tuple[object, str] | None:
    from codeatlas.parsing import lang_std, lang_ts

    grammar = grammar_for(language, path)
    if grammar is None:
        return None
    adapters: dict[str, object] = {
        "typescript": lang_ts.TYPESCRIPT_ADAPTER,
        "tsx": lang_ts.TSX_ADAPTER,
        "javascript": lang_ts.JAVASCRIPT_ADAPTER,
        "go": lang_std.GO_ADAPTER,
        "java": lang_std.JAVA_ADAPTER,
        "kotlin": lang_std.KOTLIN_ADAPTER,
        "rust": lang_std.RUST_ADAPTER,
        "c": lang_std.C_ADAPTER,
        "cpp": lang_std.CPP_ADAPTER,
    }
    adapter = adapters.get(grammar)
    return (adapter, grammar) if adapter is not None else None


def needs_parse(path: str, language: str | None, tier: str) -> bool:
    return tier in ("deep", "standard") or config_kind(path) is not None


def parse_source(job: ParseJob, source: bytes) -> FileFacts:
    """Extract facts from already-read bytes (no I/O, no timeout)."""
    from codeatlas.parsing.python_ast import extract_python
    from codeatlas.parsing.treesitter import Adapter, extract

    context = dict(job.context)
    if config_kind(job.path) is not None:
        facts = extract_config(job.path, source, job.language)
    elif job.language == "python":
        facts = extract_python(job.path, source)
    else:
        found = _adapter(job.language or "", job.path)
        if found is None:
            return FileFacts(
                path=job.path,
                language=job.language or "text",
                module=job.path,
                parse_status="skipped",
                parse_error="no parser for this language",
            )
        adapter, grammar = found
        if not isinstance(adapter, Adapter):
            raise TypeError("parser adapter registry is inconsistent")
        module = adapter.module_name(job.path, context)
        facts = extract(adapter, grammar, job.path, source, module)
    facts.context_key = job.context_key
    return facts


def _alarm(signum: int, frame: FrameType | None) -> None:
    raise ParseTimeoutError


def parse_one(job: ParseJob, timeout_s: float) -> FileFacts:
    """Read and parse one file; report failures in the returned facts."""
    use_alarm = (
        hasattr(signal, "setitimer") and threading.current_thread() is threading.main_thread()
    )
    previous = signal.signal(signal.SIGALRM, _alarm) if use_alarm else None
    try:
        if use_alarm:
            signal.setitimer(signal.ITIMER_REAL, timeout_s)
        source = safe_open_bytes(Path(job.root), job.path)
        return parse_source(job, source)
    except ParseTimeoutError:
        return _error(job, f"parsing exceeded the {timeout_s:g} s per-file timeout")
    except RecursionError:
        return _error(job, "file is too deeply nested to parse")
    except (OSError, UnsafePathError) as exc:
        return _error(job, f"{type(exc).__name__}: {str(exc)[:300]}")
    except Exception as exc:  # one bad file must never abort the run
        return _unexpected_error(job, exc)
    finally:
        if use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)


def _error(job: ParseJob, message: str) -> FileFacts:
    return FileFacts(
        path=job.path,
        language=job.language or "text",
        module=job.path,
        parse_status="error",
        parse_error=message,
        context_key=job.context_key,
    )


def _unexpected_error(job: ParseJob, exc: Exception) -> FileFacts:
    detail = redact(redact_credentials(str(exc)))[0][:300]
    facts = _error(job, f"parse: {type(exc).__name__}: {detail}")
    facts.parse_status = "partial"
    return facts


#: Default cap on parse workers. Each spawned worker holds its own parsers and grammars,
#: so ``cpu_count - 1`` workers on a 22-thread machine used 1.3 GB for parsing alone.
MAX_DEFAULT_WORKERS = 6


def default_workers(configured: int) -> int:
    """``configured`` when set, else ``max(1, min(cpu_count - 1, MAX_DEFAULT_WORKERS))``."""
    if configured > 0:
        return configured
    return max(1, min((os.cpu_count() or 2) - 1, MAX_DEFAULT_WORKERS))


def parse_many(
    jobs: Iterable[ParseJob],
    *,
    workers: int,
    timeout_s: float,
    inprocess_max: int,
) -> Iterator[tuple[ParseJob, FileFacts]]:
    """Parse ``jobs``, yielding results as they complete.

    Small batches run in-process. Larger ones use a ``ProcessPoolExecutor`` (spawn
    context, so no state leaks from the parent) with at most ``2 * workers`` jobs in
    flight: a bounded queue, so memory stays flat on huge repositories.
    """
    job_list = list(jobs)
    if len(job_list) <= inprocess_max or workers <= 1:
        for job in job_list:
            try:
                facts = parse_one(job, timeout_s)
            except Exception as exc:
                facts = _unexpected_error(job, exc)
            yield job, facts
        return
    ctx = multiprocessing.get_context("spawn")
    pending = iter(job_list)
    restarts = 0
    while True:
        lost: list[ParseJob] = []
        try:
            yield from _pool_round(pending, ctx, min(workers, len(job_list)), timeout_s, lost)
            return
        except BrokenProcessPool:
            # A worker died (OOM killer, a crash in a native parser). The jobs it may have
            # been running are recorded as errors and the remaining work gets a new pool.
            for job in lost:
                yield job, _error(job, "parser worker process failed while parsing this file")
            restarts += 1
            if restarts > MAX_POOL_RESTARTS:
                for job in pending:
                    yield job, _error(job, "parsing aborted: parser workers kept failing")
                return


MAX_POOL_RESTARTS = 3


def _pool_round(
    pending: Iterator[ParseJob],
    ctx: multiprocessing.context.BaseContext,
    max_workers: int,
    timeout_s: float,
    lost: list[ParseJob],
) -> Iterator[tuple[ParseJob, FileFacts]]:
    in_flight: dict[Future[FileFacts], ParseJob] = {}
    with ProcessPoolExecutor(max_workers=max_workers, mp_context=ctx) as pool:

        def submit_next() -> bool:
            job = next(pending, None)
            if job is None:
                return False
            try:
                in_flight[pool.submit(parse_one, job, timeout_s)] = job
            except BrokenProcessPool:
                lost.append(job)
                raise
            return True

        try:
            for _ in range(max_workers * 2):
                if not submit_next():
                    break
            while in_flight:
                done, _ = wait(in_flight, return_when=FIRST_COMPLETED)
                for fut in done:
                    job = in_flight.pop(fut)
                    try:
                        facts = fut.result()
                    except BrokenProcessPool:
                        lost.append(job)
                        raise
                    except Exception as exc:
                        facts = _unexpected_error(job, exc)
                    yield job, facts
                    submit_next()
        except BrokenProcessPool:
            lost.extend(in_flight.values())
            raise


# ---------------------------------------------------------------------------------------
# Parse contexts: global inputs that change a file's qualified names (SPEC §6.3)
# ---------------------------------------------------------------------------------------
def _nearest(path: str, roots: dict[str, FileFacts]) -> tuple[str, FileFacts] | None:
    directory = path.rsplit("/", 1)[0] if "/" in path else ""
    while True:
        if directory in roots:
            return directory, roots[directory]
        if not directory:
            return None
        directory = directory.rsplit("/", 1)[0] if "/" in directory else ""


def _dir(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else ""


class ContextIndex:
    """Parse contexts for every file, built once from parsed manifest facts (by path).

    Only Go (the go.mod module path) and Rust (crate name and src dir) have one.
    """

    def __init__(self, configs: dict[str, FileFacts]):
        self.go_mods: dict[str, FileFacts] = {}
        self.crates: dict[str, FileFacts] = {}
        for p, f in configs.items():
            name = p.rsplit("/", 1)[-1]
            if name == "go.mod" and f.config and f.config.get("module"):
                self.go_mods[_dir(p)] = f
            elif name == "Cargo.toml" and f.config and f.config.get("name"):
                self.crates[_dir(p)] = f

    def for_file(self, path: str, language: str | None) -> tuple[tuple[tuple[str, str], ...], str]:
        """``(context items, context key)``; ``((), "")`` when there is no context."""
        if language == "go":
            found = _nearest(path, self.go_mods)
            if found is None:
                return (), ""
            directory, facts = found
            module = str((facts.config or {}).get("module"))
            return (("go_module", module), ("go_mod_dir", directory)), f"go:{module}@{directory}"
        if language == "rust":
            found = _nearest(path, self.crates)
            if found is None:
                return (), ""
            directory, facts = found
            cfg = facts.config or {}
            crate = str(cfg.get("lib_name") or cfg.get("name")).replace("-", "_")
            src_dir = f"{directory}/src" if directory else "src"
            if not path.startswith(src_dir + "/"):
                src_dir = directory
            items = (("rust_crate", crate), ("rust_src_dir", src_dir))
            return items, f"rust:{crate}@{src_dir}"
        return (), ""
