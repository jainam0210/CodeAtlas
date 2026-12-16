"""Git history analysis (SPEC §8): commits, per-file churn, hotspots, co-change, activity.

History is read with one sandboxed ``git log`` and stored in ``index.db``: the latest
``max_commits`` non-merge commits, exactly those that a new import would read. git's output
is parsed as it arrives and written to temporary tables in batches, so memory does not
depend on the size of the history; :func:`publish_history` then moves the result into the
index as part of the caller's transaction.

Author identities are stored only as SHA-256 hashes and only ever shown as counts. All copy
describes change *frequency*, never productivity or quality.
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path

from codeatlas.gitinfo.repo import commit_exists, is_ancestor
from codeatlas.gitinfo.runner import GitError, run_git
from codeatlas.store.index_store import get_meta, set_meta

log = logging.getLogger(__name__)

_SHA = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
_MARK = "\x01"
LOG_FORMAT = f"--format=%x00{_MARK}%H%x00%ae%x00%ct%x00%s"
CHANGE_TYPES = frozenset("AMDRCT")
#: Share of the time limit for reading history with line counts; the rest is kept for the
#: much cheaper read without them.
LINE_COUNT_TIME_SHARE = 0.75
#: Bounds on one read of the history. The newest commits come first and are kept.
MAX_FILE_CHANGES = 200_000
MAX_LOG_BYTES = 512 * 1024 * 1024
#: Longest field kept (a path or subject line); the rest of a longer one is dropped.
MAX_FIELD_BYTES = 64 * 1024
#: Commits are written to the staging tables in batches of about this many changed files.
BATCH_CHANGES = 5_000


@dataclass(slots=True)
class FileChange:
    path: str
    change_type: str
    old_path: str | None = None
    added: int | None = None
    deleted: int | None = None


@dataclass(slots=True)
class Commit:
    sha: str
    author_hash: str
    committed_at: str
    subject: str
    changes: list[FileChange] = field(default_factory=list)


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class _HistoryLimitError(Exception):
    """The log is larger than CodeAtlas reads; the commits emitted so far are complete."""


class LogParser:
    """Incremental parser for ``git log --raw --numstat -z`` output produced with
    :data:`LOG_FORMAT`. Complete commits are passed to ``emit``, in git's order."""

    def __init__(self, emit: Callable[[Commit], None]) -> None:
        self._emit = emit
        self._rest = b""  # the field that has not ended yet
        self._cutting = False  # its beginning was too long and has been passed on already
        self._read = 0
        self._changes = 0
        self._fields = self._parse()
        next(self._fields)

    def feed(self, data: bytes) -> None:
        self._read += len(data)
        if self._read > MAX_LOG_BYTES:
            raise _HistoryLimitError
        *ended, self._rest = (self._rest + data).split(b"\0")
        for raw in ended:
            if self._cutting:
                self._cutting = False
            else:
                self._send(raw)
        if self._cutting:
            self._rest = b""
        elif len(self._rest) > MAX_FIELD_BYTES:
            self._send(self._rest)
            self._cutting, self._rest = True, b""

    def finish(self) -> None:
        if self._rest:
            self._send(self._rest)
        self._fields.close()

    def _send(self, raw: bytes) -> None:
        self._fields.send(raw[:MAX_FIELD_BYTES].decode("utf-8", "replace"))

    def _changed(self, commit: Commit, change: FileChange) -> None:
        self._changes += 1
        if self._changes > MAX_FILE_CHANGES:
            raise _HistoryLimitError
        commit.changes.append(change)

    def _parse(self) -> Generator[None, str, None]:
        current: Commit | None = None
        pending: dict[str, FileChange] = {}
        try:
            while True:
                tok = (yield).lstrip("\n")
                if tok.startswith(_MARK) and _SHA.match(tok[1:]):
                    if current is not None:
                        self._emit(current)
                        current = None
                    author, ts, subject = (yield), (yield), (yield)
                    current = Commit(
                        sha=tok[1:],
                        author_hash=hashlib.sha256(author.strip().lower().encode()).hexdigest(),
                        committed_at=_iso(int(ts)) if ts.isdigit() else _iso(0),
                        subject=subject[:300],
                    )
                    pending = {}
                elif current is None or not tok:
                    continue
                elif tok.startswith(":"):
                    kind = tok.rsplit(" ", 1)[-1][:1]
                    if kind in ("R", "C"):
                        old = yield
                        change = FileChange((yield), kind, old_path=old)
                    else:
                        change = FileChange((yield), kind if kind in CHANGE_TYPES else "M")
                    self._changed(current, change)
                    pending[change.path] = change
                else:
                    parts = tok.split("\t", 2)  # a path may contain tabs
                    if len(parts) != 3:
                        continue
                    path = parts[2]
                    if not path:  # rename: "added\tdeleted\t", old path, new path
                        yield
                        path = yield
                    target = pending.get(path)
                    if target is not None:
                        target.added = int(parts[0]) if parts[0].isdigit() else None
                        target.deleted = int(parts[1]) if parts[1].isdigit() else None
        except GeneratorExit:  # finish()
            if current is not None:
                self._emit(current)


def parse_log(data: bytes) -> list[Commit]:
    commits: list[Commit] = []
    parser = LogParser(commits.append)
    parser.feed(data)
    parser.finish()
    return commits


@dataclass(frozen=True, slots=True)
class StagedHistory:
    """What :func:`stage_history` read into the temporary tables."""

    head: str
    full: bool  # replaces the stored history instead of extending it
    commits: int
    #: The latest commits a new import would read, newest first.
    window: list[str]
    no_line_counts: bool
    #: The log was larger than :data:`MAX_FILE_CHANGES` or :data:`MAX_LOG_BYTES`.
    limited: bool


def _create_staging(conn: sqlite3.Connection) -> None:
    """Temporary tables live in a file of their own, not in memory and not in the index, so
    filling them blocks nobody."""
    conn.execute(
        "CREATE TEMP TABLE IF NOT EXISTS staged_commits (sha TEXT PRIMARY KEY, author_hash TEXT, "
        "committed_at TEXT, message_subject TEXT, files_changed INTEGER)"
    )
    conn.execute(
        "CREATE TEMP TABLE IF NOT EXISTS staged_changes (sha TEXT, path TEXT, added INTEGER, "
        "deleted INTEGER, change_type TEXT, old_path TEXT)"
    )
    _clear_staging(conn)


def _clear_staging(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM staged_changes")
    conn.execute("DELETE FROM staged_commits")


class _Staging:
    """Writes commits to the staging tables in batches of bounded size."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.commits = 0
        self._batch: list[Commit] = []
        self._size = 0

    def add(self, commit: Commit) -> None:
        self._batch.append(commit)
        self._size += 1 + len(commit.changes)
        if self._size >= BATCH_CHANGES:
            self.flush()

    def flush(self) -> None:
        self.conn.executemany(
            "INSERT OR REPLACE INTO staged_commits VALUES (?, ?, ?, ?, ?)",
            (
                (c.sha, c.author_hash, c.committed_at, c.subject, len(c.changes))
                for c in self._batch
            ),
        )
        self.conn.executemany(
            "INSERT INTO staged_changes VALUES (?, ?, ?, ?, ?, ?)",
            (
                (c.sha, ch.path, ch.added, ch.deleted, ch.change_type, ch.old_path)
                for c in self._batch
                for ch in c.changes
            ),
        )
        self.commits += len(self._batch)
        self._batch, self._size = [], 0


def read_log(
    conn: sqlite3.Connection, root: Path, rev: str, *, max_commits: int, timeout: float
) -> tuple[int, bool, bool]:
    """Stage the commits of ``rev``, newest first, within ``timeout`` seconds in total.

    Returns ``(commits, line counts are missing, the log was cut at a limit)``. Line counts
    and inexact renames need the content of every old file version. A blobless clone does not
    have it, and git is never allowed to download it here, so history is then read from tree
    objects alone: the same commits and paths, exact renames only, no line counts.
    """
    deadline = time.monotonic() + timeout
    tail = ["-z", LOG_FORMAT, f"-n{max_commits}", rev, "--"]

    def attempt(args: list[str], limit: float) -> tuple[int, bool]:
        _clear_staging(conn)
        staging = _Staging(conn)
        parser = LogParser(staging.add)
        limited = False
        try:
            run_git(["log", "--no-merges", *args, *tail], cwd=root, timeout=limit, sink=parser.feed)
            parser.finish()
        except _HistoryLimitError:
            limited = True
        staging.flush()
        return staging.commits, limited

    try:
        commits, limited = attempt(["-M", "--raw", "--numstat"], timeout * LINE_COUNT_TIME_SHARE)
        return commits, False, limited
    except GitError as exc:
        log.info("history with line counts unavailable (%s); reading trees only", exc)
    commits, limited = attempt(["-M100%", "--raw"], max(1.0, deadline - time.monotonic()))
    return commits, True, limited


def compute_cochange(conn: sqlite3.Connection, *, max_files: int, min_support: int) -> int:
    """Pairs of files changed together in commits touching at most ``max_files`` files."""
    by_commit: dict[str, list[str]] = defaultdict(list)
    for sha, path in conn.execute(
        "SELECT fc.sha, fc.path FROM git_file_changes fc JOIN git_commits c ON c.sha = fc.sha "
        "WHERE c.files_changed <= ? AND fc.change_type != 'D'",
        (max_files,),
    ):
        by_commit[sha].append(path)
    touches: Counter[str] = Counter()
    pairs: Counter[tuple[str, str]] = Counter()
    for paths in by_commit.values():
        unique = sorted(set(paths))
        touches.update(unique)
        pairs.update(combinations(unique, 2))
    conn.execute("DELETE FROM cochange")
    rows = [
        (a, b, s, s / touches[a], s / touches[b]) for (a, b), s in pairs.items() if s >= min_support
    ]
    conn.executemany(
        "INSERT INTO cochange (path_a, path_b, support, confidence_ab, confidence_ba) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    return len(rows)


def stage_history(
    conn: sqlite3.Connection, root: Path, *, max_commits: int, timeout: float
) -> StagedHistory:
    """Read what is missing from the stored history into temporary tables. The index itself
    does not change until :func:`publish_history`.

    Only commits after the last indexed one are read, unless history was rewritten or the
    stored commits cannot be completed that way (a larger ``max_commits``, or more new
    commits than the window holds).
    """
    head = run_git(["rev-parse", "HEAD"], cwd=root, timeout=timeout).stdout.decode().strip()
    window = (
        run_git(
            ["log", "--no-merges", "--format=%H", f"-n{max_commits}", head, "--"],
            cwd=root,
            timeout=timeout,
        )
        .stdout.decode()
        .split()
    )
    _create_staging(conn)
    last = get_meta(conn, "git_last_commit")
    was_limited = get_meta(conn, "git_history_limited") == "1"
    if last and commit_exists(root, last) and is_ancestor(root, last, head):
        commits, no_counts, limited = 0, False, False
        if last != head:
            commits, no_counts, limited = read_log(
                conn, root, f"{last}..{head}", max_commits=max_commits, timeout=timeout
            )
        have = {r[0] for r in conn.execute("SELECT sha FROM git_commits")}
        have |= {r[0] for r in conn.execute("SELECT sha FROM staged_commits")}
        # A history cut at a limit ends early by design; reading it again would not help.
        if limited or was_limited or have.issuperset(window):
            return StagedHistory(head, False, commits, window, no_counts, limited or was_limited)
    commits, no_counts, limited = read_log(
        conn, root, head, max_commits=max_commits, timeout=timeout
    )
    return StagedHistory(head, True, commits, window, no_counts, limited)


def publish_history(
    conn: sqlite3.Connection,
    staged: StagedHistory,
    *,
    cochange_max_files: int,
    cochange_min_support: int,
) -> None:
    """Move the staged commits into the index and drop those that left the window. Part of
    the caller's transaction. ``meta.git_line_counts`` is ``"0"`` when any stored commit was
    read without line counts."""
    if staged.full:
        conn.execute("DELETE FROM git_file_changes")
        conn.execute("DELETE FROM git_commits")
    conn.execute("INSERT OR REPLACE INTO git_commits SELECT * FROM staged_commits")
    conn.execute("INSERT OR REPLACE INTO git_file_changes SELECT * FROM staged_changes")
    _clear_staging(conn)
    removed = _keep_window(conn, staged)
    if staged.full or staged.no_line_counts:
        set_meta(conn, "git_line_counts", "0" if staged.no_line_counts else "1")
    if staged.full or staged.commits or removed:
        compute_cochange(conn, max_files=cochange_max_files, min_support=cochange_min_support)
    set_meta(conn, "git_history_limited", "1" if staged.limited else "0")
    set_meta(conn, "git_last_commit", staged.head)
    set_meta(conn, "git_available", "1")


def _keep_window(conn: sqlite3.Connection, staged: StagedHistory) -> int:
    """Delete commits outside the latest window. Returns how many."""
    sizes: dict[str, int] = dict(conn.execute("SELECT sha, files_changed FROM git_commits"))
    keep: set[str] = set()
    changes = 0
    for sha in staged.window:
        if sha not in sizes:
            break  # cut at a limit: only an unbroken run of the newest commits is kept
        changes += sizes[sha]
        if changes > MAX_FILE_CHANGES:
            break
        keep.add(sha)
    gone = [(sha,) for sha in sizes if sha not in keep]
    conn.executemany("DELETE FROM git_file_changes WHERE sha = ?", gone)
    conn.executemany("DELETE FROM git_commits WHERE sha = ?", gone)
    return len(gone)


def clear_history(conn: sqlite3.Connection) -> None:
    """The directory is not a git repository (any more)."""
    for table in ("cochange", "git_file_changes", "git_commits"):
        conn.execute(f"DELETE FROM {table}")  # noqa: S608
    conn.execute("DELETE FROM meta WHERE key IN ('git_last_commit', 'git_history_limited')")
    set_meta(conn, "git_available", "0")


def update_history(
    conn: sqlite3.Connection,
    root: Path,
    *,
    max_commits: int,
    timeout: float,
    cochange_max_files: int,
    cochange_min_support: int,
) -> tuple[int, bool]:
    """Stage and publish in one step. Returns ``(commits read, full rebuild?)``."""
    staged = stage_history(conn, root, max_commits=max_commits, timeout=timeout)
    publish_history(
        conn,
        staged,
        cochange_max_files=cochange_max_files,
        cochange_min_support=cochange_min_support,
    )
    return staged.commits, staged.full


def history_limited(conn: sqlite3.Connection) -> bool:
    """True when the stored history ends early because it has too many changes."""
    return get_meta(conn, "git_history_limited") == "1"


def line_counts_complete(conn: sqlite3.Connection) -> bool:
    """False when some stored commits have no added/deleted line counts."""
    return get_meta(conn, "git_line_counts") != "0"


# -- queries ---------------------------------------------------------------------------------
@dataclass(slots=True)
class FileStats:
    path: str
    commits: int
    added: int
    deleted: int
    authors: int
    last_modified: str | None


def file_stats(conn: sqlite3.Connection, path: str | None = None) -> list[FileStats]:
    where, args = ("WHERE fc.path = ?", (path,)) if path is not None else ("", ())
    rows = conn.execute(
        "SELECT fc.path, COUNT(*) AS commits, COALESCE(SUM(fc.added), 0), "  # noqa: S608
        "COALESCE(SUM(fc.deleted), 0), COUNT(DISTINCT c.author_hash), MAX(c.committed_at) "
        f"FROM git_file_changes fc JOIN git_commits c ON c.sha = fc.sha {where} "
        "GROUP BY fc.path",
        args,
    )
    return [FileStats(*r) for r in rows]


def latest_commit_time(conn: sqlite3.Connection) -> datetime | None:
    row = conn.execute("SELECT MAX(committed_at) FROM git_commits").fetchone()
    if row is None or row[0] is None:
        return None
    return datetime.strptime(row[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


@dataclass(slots=True)
class Hotspot:
    path: str
    score: float
    recent_commits: int
    loc: int
    churn_norm: float
    size_norm: float


def hotspots(conn: sqlite3.Connection, *, window_months: int, top: int) -> list[Hotspot]:
    """Normalized recent churn x normalized size (SPEC §8).

    The window ends at the latest commit, not at the wall clock, so results are stable for
    a given history (an old repository still has hotspots).
    """
    latest = latest_commit_time(conn)
    if latest is None:
        return []
    since = (latest - timedelta(days=round(window_months * 30.44))).strftime("%Y-%m-%dT%H:%M:%SZ")
    churn: dict[str, int] = dict(
        conn.execute(
            "SELECT fc.path, COUNT(*) FROM git_file_changes fc JOIN git_commits c "
            "ON c.sha = fc.sha WHERE c.committed_at >= ? GROUP BY fc.path",
            (since,),
        ).fetchall()
    )
    sizes: dict[str, int] = dict(
        conn.execute(
            "SELECT path, loc FROM files WHERE parse_status != 'skipped' AND is_generated = 0"
        ).fetchall()
    )
    candidates = [(p, c, sizes[p]) for p, c in churn.items() if p in sizes and sizes[p] > 0]
    if not candidates:
        return []
    max_c = max(c for _, c, _ in candidates)
    max_s = max(s for _, _, s in candidates)
    out = [
        Hotspot(p, (c / max_c) * (s / max_s), c, s, c / max_c, s / max_s) for p, c, s in candidates
    ]
    out.sort(key=lambda h: (-h.score, h.path))
    return out[:top]


@dataclass(slots=True)
class HistoryEntry:
    sha: str
    committed_at: str
    subject: str
    change_type: str
    added: int | None
    deleted: int | None
    old_path: str | None


def file_history(conn: sqlite3.Connection, path: str, limit: int = 200) -> list[HistoryEntry]:
    rows = conn.execute(
        "SELECT c.sha, c.committed_at, c.message_subject, fc.change_type, fc.added, fc.deleted, "
        "fc.old_path FROM git_file_changes fc JOIN git_commits c ON c.sha = fc.sha "
        "WHERE fc.path = ? ORDER BY c.committed_at DESC, c.sha LIMIT ?",
        (path, limit),
    )
    return [HistoryEntry(*r) for r in rows]


@dataclass(slots=True)
class CoChange:
    path: str
    support: int
    confidence: float  # P(other | path)


def cochange_for(conn: sqlite3.Connection, path: str, limit: int = 20) -> list[CoChange]:
    rows = conn.execute(
        "SELECT path_b, support, confidence_ab FROM cochange WHERE path_a = ? "
        "UNION ALL SELECT path_a, support, confidence_ba FROM cochange WHERE path_b = ?",
        (path, path),
    ).fetchall()
    out = [CoChange(p, s, c) for p, s, c in rows]
    out.sort(key=lambda x: (-x.confidence, -x.support, x.path))
    return out[:limit]


def activity(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """Commits per ISO week (Monday start), contiguous from first to last week."""
    counts: Counter[str] = Counter()
    first: datetime | None = None
    last: datetime | None = None
    for (ts,) in conn.execute("SELECT committed_at FROM git_commits"):
        when = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        monday = (when - timedelta(days=when.weekday())).date()
        counts[monday.isoformat()] += 1
        first = when if first is None or when < first else first
        last = when if last is None or when > last else last
    if first is None or last is None:
        return []
    out: list[tuple[str, int]] = []
    week = (first - timedelta(days=first.weekday())).date()
    end = (last - timedelta(days=last.weekday())).date()
    while week <= end:
        out.append((week.isoformat(), counts.get(week.isoformat(), 0)))
        week += timedelta(days=7)
    return out
