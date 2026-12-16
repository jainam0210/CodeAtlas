"""Git insight responses (SPEC §8, §15 git). Copy and fields describe change frequency,
never productivity or quality."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import UTC, date, datetime

from codeatlas.config import AppConfig
from codeatlas.gitinfo.history import (
    activity,
    cochange_for,
    file_stats,
    history_limited,
    hotspots,
    line_counts_complete,
)
from codeatlas.server.models.git import (
    ActivityResponse,
    ActivityWeek,
    CochangeList,
    CochangePair,
    CommitInfo,
    CommitPage,
    FileGitStats,
    Hotspot,
    HotspotList,
)
from codeatlas.server.problems import ProblemError
from codeatlas.server.services import check_relpath
from codeatlas.store.index_store import get_meta


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _when(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def require_git(conn: sqlite3.Connection) -> None:
    if get_meta(conn, "git_available") != "1":
        reason = get_meta(conn, "git_reason") or "This repository has no Git history."
        raise ProblemError(
            409,
            f"Git features are unavailable: {reason}",
            slug="not-a-git-repository",
        )


def hotspot_list(
    conn: sqlite3.Connection, config: AppConfig, max_commits: int, limit: int
) -> HotspotList:
    require_git(conn)
    spots = hotspots(conn, window_months=config.hotspot_window_months, top=limit)
    totals = {s.path: s for s in file_stats(conn)}
    symbols = dict(
        conn.execute(
            "SELECT f.path, COUNT(s.id) FROM files f LEFT JOIN symbols s ON s.file_id = f.id "
            "GROUP BY f.path"
        ).fetchall()
    )
    commits = int(conn.execute("SELECT COUNT(*) FROM git_commits").fetchone()[0])
    items = []
    for h in spots:
        stats = totals.get(h.path)
        items.append(
            Hotspot(
                path=h.path,
                commits_12m=h.recent_commits,
                commits_total=stats.commits if stats else h.recent_commits,
                loc=h.loc,
                symbols=int(symbols.get(h.path, 0)),
                churn_norm=round(h.churn_norm, 6),
                size_norm=round(h.size_norm, 6),
                score=round(h.score, 6),
                last_modified=_dt(stats.last_modified) if stats else None,
            )
        )
    return HotspotList(
        items=items,
        window_months=config.hotspot_window_months,
        commits_analyzed=commits,
        history_truncated=commits >= max_commits or history_limited(conn),
    )


def _known_path(conn: sqlite3.Connection, path: str) -> str:
    """``path``, validated: a file of the index, or one that only past commits have (deleted or
    renamed since). Anything else is a 404, not an empty history."""
    path = check_relpath(path)
    known = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM files WHERE path = ?) "
        "OR EXISTS (SELECT 1 FROM git_file_changes WHERE path = ?)",
        (path, path),
    ).fetchone()[0]
    if not known:
        raise ProblemError(404, "No indexed file or commit has that path.", slug="path-not-found")
    return path


def history_page(
    conn: sqlite3.Connection, path: str | None, page: int, page_size: int
) -> CommitPage:
    require_git(conn)
    offset = (page - 1) * page_size
    if path is None:
        total = int(conn.execute("SELECT COUNT(*) FROM git_commits").fetchone()[0])
        rows = conn.execute(
            "SELECT sha, committed_at, message_subject, files_changed FROM git_commits "
            "ORDER BY committed_at DESC, sha LIMIT ? OFFSET ?",
            (page_size, offset),
        ).fetchall()
        items = [
            CommitInfo(sha=r[0], committed_at=_when(r[1]), subject=r[2], files_changed=r[3])
            for r in rows
        ]
        return CommitPage(
            page=page, page_size=page_size, total=total, path=None, stats=None, items=items
        )
    path = _known_path(conn, path)
    total = int(
        conn.execute("SELECT COUNT(*) FROM git_file_changes WHERE path = ?", (path,)).fetchone()[0]
    )
    rows = conn.execute(
        "SELECT c.sha, c.committed_at, c.message_subject, c.files_changed, fc.added, fc.deleted, "
        "fc.change_type, fc.old_path FROM git_file_changes fc JOIN git_commits c ON c.sha = fc.sha "
        "WHERE fc.path = ? ORDER BY c.committed_at DESC, c.sha LIMIT ? OFFSET ?",
        (path, page_size, offset),
    ).fetchall()
    items = [
        CommitInfo(
            sha=r[0],
            committed_at=_when(r[1]),
            subject=r[2],
            files_changed=r[3],
            added=r[4],
            deleted=r[5],
            change_type=r[6],
            old_path=r[7],
        )
        for r in rows
    ]
    stats_rows = file_stats(conn, path)
    first = conn.execute(
        "SELECT MIN(c.committed_at) FROM git_file_changes fc JOIN git_commits c ON c.sha = fc.sha "
        "WHERE fc.path = ?",
        (path,),
    ).fetchone()[0]
    stats = (
        FileGitStats(
            path=path,
            commits=stats_rows[0].commits,
            lines_added=stats_rows[0].added,
            lines_deleted=stats_rows[0].deleted,
            first_seen=_dt(first),
            last_modified=_dt(stats_rows[0].last_modified),
            distinct_authors=stats_rows[0].authors,
            line_counts_complete=line_counts_complete(conn),
        )
        if stats_rows
        else None
    )
    return CommitPage(
        page=page, page_size=page_size, total=total, path=path, stats=stats, items=items
    )


def cochange_list(
    conn: sqlite3.Connection, config: AppConfig, path: str | None, limit: int
) -> CochangeList:
    require_git(conn)
    if path is not None:
        path = _known_path(conn, path)
        pairs = [
            CochangePair(
                path=path,
                other=c.path,
                support=c.support,
                confidence=round(c.confidence, 6),
                reverse_confidence=round(_reverse(conn, path, c.path), 6),
            )
            for c in cochange_for(conn, path, limit)
        ]
    else:
        rows = conn.execute(
            "SELECT path_a, path_b, support, confidence_ab, confidence_ba FROM cochange "
            "ORDER BY support DESC, MAX(confidence_ab, confidence_ba) DESC, path_a, path_b LIMIT ?",
            (limit,),
        ).fetchall()
        pairs = [
            CochangePair(
                path=r[0],
                other=r[1],
                support=r[2],
                confidence=round(r[3], 6),
                reverse_confidence=round(r[4], 6),
            )
            for r in rows
        ]
    return CochangeList(path=path, items=pairs, min_support=config.cochange_min_support)


def _reverse(conn: sqlite3.Connection, path: str, other: str) -> float:
    row = conn.execute(
        "SELECT CASE WHEN path_a = ? THEN confidence_ba ELSE confidence_ab END FROM cochange "
        "WHERE (path_a = ? AND path_b = ?) OR (path_a = ? AND path_b = ?)",
        (path, path, other, other, path),
    ).fetchone()
    return float(row[0]) if row else 0.0


def activity_response(conn: sqlite3.Connection, weeks: int | None) -> ActivityResponse:
    require_git(conn)
    series = activity(conn)
    files: dict[str, int] = defaultdict(int)
    for ts, changed in conn.execute("SELECT committed_at, files_changed FROM git_commits"):
        when = _dt(ts)
        if when is None:
            continue
        monday = date.fromordinal(when.date().toordinal() - when.weekday())
        files[monday.isoformat()] += int(changed)
    if weeks is not None:
        series = series[-weeks:]
    first, last, total = conn.execute(
        "SELECT MIN(committed_at), MAX(committed_at), COUNT(*) FROM git_commits"
    ).fetchone()
    return ActivityResponse(
        weeks=[
            ActivityWeek(week_start=date.fromisoformat(w), commits=c, files_changed=files.get(w, 0))
            for w, c in series
        ],
        first_commit=_dt(first),
        last_commit=_dt(last),
        total_commits=int(total),
    )
