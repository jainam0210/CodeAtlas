"""Parse dispatch and the supervised parse workers (SPEC §6.1).

Repository text is only ever parsed in worker processes, also for a one-file refresh: a
parser stuck in native code cannot be interrupted from inside its own process, and the
server indexes on a thread, where the in-process alarm does not work at all.

Workers receive a :class:`ParseJob` (paths and parse context only), read the file
themselves without following symlinks, and return plain :class:`FileFacts`. ``SIGALRM``
inside the worker turns a slow file into a parse error. If that does not help, the parent
kills the worker :data:`KILL_GRACE_S` after the time limit, records the error and starts a
new worker, so one pathological file can never stall a job.
"""

from __future__ import annotations

import hashlib
import multiprocessing
import os
import signal
import threading
import time
from collections.abc import Callable, Generator, Iterable
from dataclasses import dataclass
from multiprocessing.connection import Connection, wait
from multiprocessing.process import BaseProcess
from pathlib import Path
from types import FrameType

from codeatlas.ai.redaction import redact
from codeatlas.ingest.languages import grammar_for
from codeatlas.ingest.safety import RootId, RootReader, UnsafePathError, printable
from codeatlas.ingest.sources import redact_credentials
from codeatlas.parsing.configs import config_kind, extract_config
from codeatlas.parsing.facts import FileFacts

FILE_CHANGED = "the file changed while it was being indexed"
CRASHED = "the parser process failed while parsing this file"
INVALID_UNICODE = "some names or strings are not valid Unicode; those characters were replaced"
#: Starts of error messages that another attempt may not produce again (a busy machine, an
#: I/O error, a file being written). The next refresh processes these files again even if
#: they did not change; other failures are properties of the content.
TRANSIENT_ERRORS = (
    "parse: ", "resolve: ", "chunk: ", "store: ",
    "parsing exceeded ", "could not be read: ", FILE_CHANGED, CRASHED,
)  # fmt: skip


class ParserUnavailableError(OSError):
    """No parse worker can be started. That says nothing about any file, so the run fails and
    the previous index stays, instead of publishing one without symbols."""


def is_transient(parse_status: str, parse_error: str | None) -> bool:
    return parse_status in ("partial", "error") and (parse_error or "").startswith(TRANSIENT_ERRORS)


@dataclass(frozen=True, slots=True)
class ParseJob:
    root: str  # repository root (realpath)
    path: str  # repo-relative path
    language: str | None
    context: tuple[tuple[str, str], ...] = ()
    context_key: str = ""
    #: What discovery saw. A worker refuses another root directory or other content, so
    #: facts always belong to the recorded hash. Empty values are not checked.
    root_id: RootId | None = None
    sha256: str = ""
    max_bytes: int | None = None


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
        with RootReader(Path(job.root), job.root_id) as reader:
            limit = None if job.max_bytes is None else job.max_bytes + 1
            source = reader.read(job.path, limit)
        if job.sha256 and hashlib.sha256(source).hexdigest() != job.sha256:
            return _error(job, FILE_CHANGED)
        return _valid_unicode(parse_source(job, source))
    except ParseTimeoutError:
        return _error(job, _timeout_message(timeout_s))
    except RecursionError:
        return _error(job, "file is too deeply nested to parse")
    except (OSError, UnsafePathError) as exc:
        return _error(job, f"could not be read: {type(exc).__name__}: {str(exc)[:300]}")
    except Exception as exc:  # one bad file must never abort the run
        return _unexpected_error(job, exc)
    finally:
        if use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, previous)


def _timeout_message(timeout_s: float) -> str:
    return f"parsing exceeded the {timeout_s:g} s per-file timeout"


def _valid_unicode(facts: FileFacts) -> FileFacts:
    """Facts that SQLite can store. Parsers decode escapes such as ``"\\ud800"`` to lone
    surrogates, which have no UTF-8 form."""
    text = facts.to_json()
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        facts = FileFacts.from_json(printable(text))
        if facts.parse_status == "ok":
            facts.parse_status, facts.parse_error = "partial", INVALID_UNICODE
    return facts


def _error(job: ParseJob, message: str) -> FileFacts:
    return FileFacts(
        path=job.path,
        language=job.language or "text",
        module=job.path,
        parse_status="error",
        parse_error=printable(message),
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


#: How long after a file's time limit its worker is killed. The worker's own alarm normally
#: ends the parse first, and keeps the worker.
KILL_GRACE_S = 2.0
#: A new worker imports the parsers before it accepts work; files are not timed meanwhile.
START_TIMEOUT_S = 60.0
#: One worker stays alive between jobs, so small refreshes have no start-up cost. It exits
#: by itself after this long without work.
IDLE_EXIT_S = 60.0

type ParseFn = Callable[[ParseJob, float], FileFacts]


def _serve(conn: Connection, parse: ParseFn) -> None:
    """Worker process: answer jobs until the parent closes the pipe, dies or stops asking."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is the parent's to handle
    from codeatlas.parsing import lang_std, lang_ts, python_ast  # noqa: F401 - before timing

    try:
        conn.send(None)  # ready
        while conn.poll(IDLE_EXIT_S):
            job, timeout_s = conn.recv()
            try:
                facts = parse(job, timeout_s)
            except Exception as exc:
                facts = _unexpected_error(job, exc)
            conn.send(facts)
    except (EOFError, OSError):
        return


class _Worker:
    """One worker process and the file it is working on."""

    def __init__(self) -> None:
        ctx = multiprocessing.get_context("spawn")  # no state or locks leak from the parent
        self.parse = parse_one
        self.conn, child = ctx.Pipe()
        self.process: BaseProcess = ctx.Process(
            target=_serve, args=(child, self.parse), name="codeatlas-parser", daemon=True
        )
        try:
            self.process.start()
        except BaseException:
            self.conn.close()
            raise
        finally:
            child.close()  # so that the worker's death closes the pipe
        self.ready = False
        self.job: ParseJob | None = None
        self.deadline = time.monotonic() + START_TIMEOUT_S

    def assign(self, job: ParseJob, timeout_s: float) -> bool:
        """Hand over one file. False if the worker is gone (an idle one may have exited)."""
        try:
            self.conn.send((job, timeout_s))
        except OSError:
            return False
        self.job = job
        self.deadline = time.monotonic() + timeout_s + KILL_GRACE_S
        return True

    def stop(self) -> None:
        """Kill the process. It only reads files, so there is nothing to clean up."""
        self.conn.close()
        self.process.kill()
        self.process.join()


_idle: list[_Worker] = []
_idle_lock = threading.Lock()


def _take_idle() -> _Worker | None:
    with _idle_lock:
        worker = _idle.pop() if _idle else None
    if worker is None:
        return None
    if worker.parse is parse_one and worker.process.is_alive():
        return worker
    worker.stop()
    return None


def _retire(worker: _Worker) -> None:
    """Keep one idle worker for the next job; stop any other."""
    with _idle_lock:
        if not _idle and worker.ready and worker.job is None:
            _idle.append(worker)
            return
    worker.stop()


def stop_idle_workers() -> None:
    with _idle_lock:
        workers, _idle[:] = list(_idle), []
    for worker in workers:
        worker.stop()


#: Attempts per file when its worker dies: the first death may have had another reason.
MAX_ATTEMPTS = 2
#: Workers that may fail to start before the run is given up.
MAX_FAILED_STARTS = 3


def parse_many(
    jobs: Iterable[ParseJob],
    *,
    workers: int,
    timeout_s: float,
    single_max: int,
) -> Generator[tuple[ParseJob, FileFacts]]:
    """Parse ``jobs`` in worker processes, yielding results as they complete.

    Batches of at most ``single_max`` files use one worker (more would cost more to start
    than they save). Each worker has one file at a time, so memory stays flat on huge
    repositories, and a worker that hangs or dies only affects the file it was parsing.
    """
    queue = list(jobs)[::-1]
    if not queue:
        return
    size = 1 if len(queue) <= single_max else max(1, min(workers, len(queue)))
    attempts: dict[str, int] = {}
    failed_starts = 0
    pool: list[_Worker] = []
    try:
        while queue or any(w.job is not None for w in pool):
            waiting = sum(1 for w in pool if w.job is None)
            while len(pool) < size and waiting < len(queue):
                pool.append(_take_idle() or _Worker())
                waiting += 1
            for worker in list(pool):
                if not (worker.ready and worker.job is None and queue):
                    continue
                if worker.assign(queue[-1], timeout_s):
                    queue.pop()
                else:
                    pool.remove(worker)
                    worker.stop()
            busy = [w for w in pool if w.job is not None or not w.ready]
            if not busy:
                continue
            pause = max(0.0, min(w.deadline for w in busy) - time.monotonic())
            answered = set(wait([w.conn for w in busy], timeout=pause))
            for worker in busy:
                job = worker.job
                if worker.conn in answered:
                    try:
                        facts = worker.conn.recv()
                    except (EOFError, OSError):
                        pass  # it died: handled below
                    else:
                        worker.job = None
                        if job is None:
                            worker.ready = True
                        else:
                            yield job, facts
                        continue
                elif time.monotonic() < worker.deadline or worker.conn.poll():
                    continue  # still in time, or it answered while a result was consumed
                elif job is not None:
                    pool.remove(worker)
                    worker.stop()
                    yield job, _error(job, _timeout_message(timeout_s))
                    continue
                pool.remove(worker)
                worker.stop()
                if job is None:
                    failed_starts += 1
                    if failed_starts >= MAX_FAILED_STARTS:
                        raise ParserUnavailableError(
                            "The parser processes could not be started, so nothing was changed. "
                            "The machine may be short of memory or processes; try again."
                        )
                    continue
                attempts[job.path] = attempts.get(job.path, 0) + 1
                if attempts[job.path] < MAX_ATTEMPTS:
                    queue.append(job)
                else:
                    yield job, _error(job, CRASHED)
    finally:  # also when the consumer stops early
        for worker in pool:
            _retire(worker)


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
