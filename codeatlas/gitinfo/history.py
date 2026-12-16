"""Git history analysis (SPEC §8): commits, per-file churn, hotspots, co-change, activity.

History is read with one sandboxed ``git log`` and stored in ``index.db``. Author
identities are stored only as SHA-256 hashes and only ever shown as counts. All copy
describes change *frequency*, never productivity or quality.
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
import time
from collections import Counter, defaultdict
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


def parse_log(data: bytes) -> list[Commit]:
    """Parse ``git log --raw --numstat -z`` output produced with :data:`LOG_FORMAT`."""
    tokens = data.decode("utf-8", "replace").split("\0")
    commits: list[Commit] = []
    i, n = 0, len(tokens)
    current: Commit | None = None
    pending: dict[str, FileChange] = {}
    while i < n:
        tok = tokens[i].lstrip("\n")
        if tok.startswith(_MARK) and _SHA.match(tok[1:]) and i + 3 < n:
            ts = tokens[i + 2]
            current = Commit(
                sha=tok[1:],
                author_hash=hashlib.sha256(tokens[i + 1].strip().lower().encode()).hexdigest(),
                committed_at=_iso(int(ts)) if ts.isdigit() else _iso(0),
                subject=tokens[i + 3][:300],
            )
            commits.append(current)
            pending = {}
            i += 4
            continue
        if current is None or not tok:
            i += 1
            continue
        if tok.startswith(":"):
            status = tok.rsplit(" ", 1)[-1]
            kind = status[:1]
            if kind in ("R", "C") and i + 2 < n:
                change = FileChange(tokens[i + 2], kind, old_path=tokens[i + 1])
                i += 3
            elif i + 1 < n:
                change = FileChange(tokens[i + 1], kind if kind in CHANGE_TYPES else "M")
                i += 2
            else:
                break
            current.changes.append(change)
            pending[change.path] = change
            continue
        parts = tok.split("\t")
        if len(parts) == 3:
            added = int(parts[0]) if parts[0].isdigit() else None
            deleted = int(parts[1]) if parts[1].isdigit() else None
            if parts[2] == "" and i + 2 < n:  # rename: "a\td\t" old new
                path = tokens[i + 2]
                i += 3
            else:
                path = parts[2]
                i += 1
            target = pending.get(path)
            if target is not None:
                target.added, target.deleted = added, deleted
            continue
        i += 1
    return commits


def read_log(
    root: Path, *, since: str | None, max_commits: int, timeout: float
) -> tuple[list[Commit], str | None]:
    """Commits after ``since`` (or all), newest first, within ``timeout`` seconds in total.

    Returns ``(commits, why line counts are missing or None)``. Line counts and inexact
    renames need the content of every old file version. A blobless clone does not have it,
    and git is never allowed to download it here, so history is then read from tree objects
    alone: the same commits and paths, exact renames only, no line counts.
    """
    deadline = time.monotonic() + timeout
    rev = f"{since}..HEAD" if since else "HEAD"
    tail = ["-z", LOG_FORMAT, f"-n{max_commits}", rev, "--"]
    try:
        proc = run_git(
            ["log", "--no-merges", "-M", "--raw", "--numstat", *tail],
            cwd=root,
            timeout=timeout * LINE_COUNT_TIME_SHARE,
        )
        return parse_log(proc.stdout), None
    except GitError as exc:
        log.info("history with line counts unavailable (%s); reading trees only", exc)
        reason = str(exc)
    proc = run_git(
        ["log", "--no-merges", "-M100%", "--raw", *tail],
        cwd=root,
        timeout=max(1.0, deadline - time.monotonic()),
    )
    return parse_log(proc.stdout), reason


def store_commits(conn: sqlite3.Connection, commits: list[Commit]) -> None:
    conn.executemany(
        "INSERT OR REPLACE INTO git_commits (sha, author_hash, committed_at, message_subject, "
        "files_changed) VALUES (?, ?, ?, ?, ?)",
        [(c.sha, c.author_hash, c.committed_at, c.subject, len(c.changes)) for c in commits],
    )
    conn.executemany(
        "INSERT OR REPLACE INTO git_file_changes (sha, path, added, deleted, change_type, "
        "old_path) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (c.sha, ch.path, ch.added, ch.deleted, ch.change_type, ch.old_path)
            for c in commits
            for ch in c.changes
        ],
    )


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


def update_history(
    conn: sqlite3.Connection,
    root: Path,
    *,
    max_commits: int,
    timeout: float,
    cochange_max_files: int,
    cochange_min_support: int,
) -> tuple[int, bool]:
    """Append commits since the last indexed one, or rebuild when history was rewritten.

    Returns ``(new commit count, full rebuild?)``. ``meta.git_line_counts`` is ``"0"`` when
    any stored commit was read without line counts.
    """
    last = get_meta(conn, "git_last_commit")
    full = True
    since: str | None = None
    if last and commit_exists(root, last) and is_ancestor(root, last, "HEAD"):
        full, since = False, last
    if full:
        conn.execute("DELETE FROM git_file_changes")
        conn.execute("DELETE FROM git_commits")
    commits, no_counts = read_log(root, since=since, max_commits=max_commits, timeout=timeout)
    store_commits(conn, commits)
    if full or no_counts:
        set_meta(conn, "git_line_counts", "0" if no_counts else "1")
    if full or commits:
        compute_cochange(conn, max_files=cochange_max_files, min_support=cochange_min_support)
    head = run_git(["rev-parse", "HEAD"], cwd=root, timeout=timeout).stdout.decode().strip()
    set_meta(conn, "git_last_commit", head)
    set_meta(conn, "git_available", "1")
    return len(commits), full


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
