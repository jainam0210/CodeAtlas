"""Data access for ``app.db``: repositories, index runs (jobs) and settings (SPEC §4)."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from codeatlas.config import AppConfig
from codeatlas.store.db import connect
from codeatlas.store.migrator import apply_migrations

ACTIVE_STATUSES = ("queued", "running")


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def open_app(path: Path) -> sqlite3.Connection:
    conn = connect(path)
    apply_migrations(conn, "app")
    return conn


@dataclass(frozen=True, slots=True)
class Consent:
    provider: str
    model: str | None
    granted_at: str


@dataclass(slots=True)
class RepoRow:
    id: str
    name: str
    source_kind: str
    source: str
    local_path: str
    branch: str | None
    default_branch: str | None
    head_commit: str | None
    status: str
    error: str | None
    ai_consent: bool
    created_at: str
    updated_at: str
    stats: dict[str, Any]
    ai_consent_provider: str | None = None
    ai_consent_model: str | None = None
    ai_consent_at: str | None = None
    #: Providers this repository may be sent to. This, not ``ai_consent``, is the gate.
    consents: dict[str, Consent] = field(default_factory=dict)
    embedding_consent_model: str | None = None


@dataclass(slots=True)
class RunRow:
    id: int
    repo_id: str
    kind: str
    started_at: str
    finished_at: str | None
    status: str
    phase: str | None
    progress: dict[str, Any]
    errors: list[dict[str, Any]]
    commit: str | None
    files_added: int
    files_modified: int
    files_deleted: int
    files_renamed: int
    duration_ms: int | None
    peak_rss_mb: float | None
    error: str | None
    peak_process_tree_rss_mb: float | None = None


_REPO_COLS = (
    "id, name, source_kind, source, local_path, branch, default_branch, head_commit, status, "
    "error, ai_consent, created_at, updated_at, stats_json, ai_consent_provider, "
    "ai_consent_model, ai_consent_at"
)
#: One JSON array per repository, so every reader of a repository sees its consents.
_CONSENTS = (
    "(SELECT json_group_array(json_array(c.provider, c.model, c.granted_at)) "
    "FROM repo_consents c WHERE c.repo_id = repos.id)"
)
_RUN_COLS = (
    "id, repo_id, kind, started_at, finished_at, status, phase, progress_json, errors_json, "
    '"commit", '
    "files_added, files_modified, files_deleted, files_renamed, duration_ms, peak_rss_mb, "
    "error, peak_process_tree_rss_mb"
)


def _repo(row: sqlite3.Row) -> RepoRow:
    values = list(row)
    values[10] = bool(values[10])
    values[13] = json.loads(values[13] or "{}")
    grants = sorted(json.loads(values[17] or "[]"), key=lambda g: g[2])
    values[17] = {g[0]: Consent(*g) for g in grants}
    return RepoRow(*values)


def _run(row: sqlite3.Row) -> RunRow:
    values = list(row)
    values[7] = json.loads(values[7] or "{}")
    values[8] = json.loads(values[8] or "[]")
    return RunRow(*values)


class DuplicateRepoError(Exception):
    def __init__(self, repo_id: str) -> None:
        super().__init__(repo_id)
        self.repo_id = repo_id


def find_repo(
    conn: sqlite3.Connection, source_kind: str, source: str, branch: str | None
) -> str | None:
    row = conn.execute(
        "SELECT id FROM repos WHERE source_kind = ? AND source = ? AND COALESCE(branch, '') = ?",
        (source_kind, source, branch or ""),
    ).fetchone()
    return str(row[0]) if row else None


def create_repo(
    conn: sqlite3.Connection,
    *,
    repo_id: str,
    name: str,
    source_kind: str,
    source: str,
    local_path: str,
    branch: str | None,
) -> RepoRow:
    existing = find_repo(conn, source_kind, source, branch)
    if existing is not None:
        raise DuplicateRepoError(existing)
    ts = now_iso()
    with conn:
        conn.execute(
            f"INSERT INTO repos ({_REPO_COLS}) "  # noqa: S608
            "VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, 'new', NULL, 0, ?, ?, '{}', NULL, NULL, NULL)",
            (repo_id, name, source_kind, source, local_path, branch, ts, ts),
        )
    repo = get_repo(conn, repo_id)
    assert repo is not None  # noqa: S101 - just inserted
    return repo


def get_repo(conn: sqlite3.Connection, repo_id: str) -> RepoRow | None:
    row = conn.execute(
        f"SELECT {_REPO_COLS}, {_CONSENTS}, embedding_consent_model FROM repos WHERE id = ?",  # noqa: S608
        (repo_id,),
    ).fetchone()
    return _repo(row) if row else None


def list_repos(conn: sqlite3.Connection) -> list[RepoRow]:
    return [
        _repo(r)
        for r in conn.execute(
            f"SELECT {_REPO_COLS}, {_CONSENTS}, embedding_consent_model "  # noqa: S608
            "FROM repos ORDER BY created_at, id"
        )
    ]


_REPO_UPDATABLE = frozenset(
    {
        "status",
        "error",
        "head_commit",
        "default_branch",
        "local_path",
        "ai_consent",
        "ai_consent_provider",
        "ai_consent_model",
        "ai_consent_at",
    }
)


def _repo_update(
    repo_id: str, stats: dict[str, Any] | None, fields: dict[str, Any]
) -> tuple[str, tuple[Any, ...]]:
    unknown = set(fields) - _REPO_UPDATABLE
    if unknown:
        raise ValueError(f"cannot update {sorted(unknown)}")
    sets = [f"{k} = ?" for k in fields]
    values = list(fields.values())
    if stats is not None:
        sets.append("stats_json = ?")
        values.append(json.dumps(stats, separators=(",", ":")))
    sets.append("updated_at = ?")
    values.append(now_iso())
    return f"UPDATE repos SET {', '.join(sets)} WHERE id = ?", (*values, repo_id)  # noqa: S608


def update_repo(
    conn: sqlite3.Connection, repo_id: str, *, stats: dict[str, Any] | None = None, **fields: Any
) -> None:
    sql, values = _repo_update(repo_id, stats, fields)
    with conn:
        conn.execute(sql, values)


class JobActiveError(Exception):
    """The repository already has a queued or running job."""


def delete_repo(
    conn: sqlite3.Connection, repo_id: str, *, retire: Callable[[], None] | None = None
) -> None:
    """Delete a repository without an active run (else :class:`JobActiveError`).

    ``retire`` moves its files away before the deletion becomes visible to others. No job can
    be queued and no import can reuse the directory in between, because both need the same
    write lock.
    """
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if active_run(conn, repo_id) is not None:
            raise JobActiveError(repo_id)
        conn.execute("DELETE FROM repos WHERE id = ?", (repo_id,))
        if retire is not None:
            retire()


# -- runs ------------------------------------------------------------------------------------


def create_run(
    conn: sqlite3.Connection,
    repo_id: str,
    kind: str,
    *,
    claim: Callable[[int], None] | None = None,
) -> RunRow:
    """Queue a run. ``claim`` receives its id before the row becomes visible to others.

    Raises :class:`JobActiveError` if the repository already has an active run.
    """
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if active_run(conn, repo_id) is not None:
            raise JobActiveError(repo_id)
        cur = conn.execute(
            "INSERT INTO index_runs (repo_id, kind, started_at, status) VALUES (?, ?, ?, 'queued')",
            (repo_id, kind, now_iso()),
        )
        if claim is not None:
            claim(int(cur.lastrowid or 0))
    run = get_run(conn, int(cur.lastrowid or 0))
    assert run is not None  # noqa: S101 - just inserted
    return run


def get_run(conn: sqlite3.Connection, run_id: int) -> RunRow | None:
    row = conn.execute(f"SELECT {_RUN_COLS} FROM index_runs WHERE id = ?", (run_id,)).fetchone()  # noqa: S608
    return _run(row) if row else None


def active_run(conn: sqlite3.Connection, repo_id: str) -> RunRow | None:
    row = conn.execute(
        f"SELECT {_RUN_COLS} FROM index_runs WHERE repo_id = ? AND status IN ('queued', 'running') "  # noqa: S608
        "ORDER BY id DESC LIMIT 1",
        (repo_id,),
    ).fetchone()
    return _run(row) if row else None


def last_run(conn: sqlite3.Connection, repo_id: str) -> RunRow | None:
    row = conn.execute(
        f"SELECT {_RUN_COLS} FROM index_runs WHERE repo_id = ? ORDER BY id DESC LIMIT 1",  # noqa: S608
        (repo_id,),
    ).fetchone()
    return _run(row) if row else None


_RUN_UPDATABLE = frozenset(
    {
        "status",
        "phase",
        "finished_at",
        "commit",
        "files_added",
        "files_modified",
        "files_deleted",
        "files_renamed",
        "duration_ms",
        "peak_rss_mb",
        "peak_process_tree_rss_mb",
        "error",
    }
)


def _run_update(
    run_id: int,
    progress: dict[str, Any] | None,
    errors: list[dict[str, Any]] | None,
    fields: dict[str, Any],
) -> tuple[str, tuple[Any, ...]] | None:
    unknown = set(fields) - _RUN_UPDATABLE
    if unknown:
        raise ValueError(f"cannot update {sorted(unknown)}")
    sets = [f'"{k}" = ?' for k in fields]
    values = list(fields.values())
    if progress is not None:
        sets.append("progress_json = ?")
        values.append(json.dumps(progress, separators=(",", ":")))
    if errors is not None:
        sets.append("errors_json = ?")
        values.append(json.dumps(errors, separators=(",", ":")))
    if not sets:
        return None
    return f"UPDATE index_runs SET {', '.join(sets)} WHERE id = ?", (*values, run_id)  # noqa: S608


def update_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    progress: dict[str, Any] | None = None,
    errors: list[dict[str, Any]] | None = None,
    **fields: Any,
) -> None:
    update = _run_update(run_id, progress, errors, fields)
    if update is None:
        return
    with conn:
        conn.execute(*update)


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    repo_id: str,
    *,
    run: dict[str, Any],
    repo: dict[str, Any],
    progress: dict[str, Any] | None = None,
    errors: list[dict[str, Any]] | None = None,
    stats: dict[str, Any] | None = None,
) -> None:
    """Record a run's terminal state and the repository's resulting state in one transaction.

    The job SSE stream reads the run row and then the repository row, so a reader that
    sees the terminal run status also sees the committed repository status, statistics
    and ``active_job_id`` (none) before it publishes ``done`` or ``failed``.
    """
    run_sql = _run_update(run_id, progress, errors, run)
    repo_sql = _repo_update(repo_id, stats, repo)
    with conn:
        conn.execute(*repo_sql)
        if run_sql is not None:
            conn.execute(*run_sql)


def fail_interrupted_runs(
    conn: sqlite3.Connection, is_alive: Callable[[int], bool] = lambda run_id: False
) -> int:
    """Mark queued/running runs whose process is gone as failed: they can never finish.

    ``is_alive`` says whether a live process still owns a run (``indexing/locks.py``), so a
    starting server leaves a job of a running ``codeatlas import`` alone.
    """
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        active = conn.execute(
            "SELECT id, repo_id FROM index_runs WHERE status IN ('queued', 'running')"
        ).fetchall()
        dead = [(run_id, repo_id) for run_id, repo_id in active if not is_alive(run_id)]
        for run_id, repo_id in dead:
            conn.execute(
                "UPDATE index_runs SET status = 'failed', finished_at = ?, error = 'Interrupted: "
                "CodeAtlas stopped before the job finished.' WHERE id = ?",
                (now_iso(), run_id),
            )
            conn.execute(
                "UPDATE repos SET status = 'error', error = 'The last indexing job was "
                "interrupted.' WHERE id = ? AND status = 'indexing'",
                (repo_id,),
            )
    return len(dead)


# -- settings --------------------------------------------------------------------------------
def default_settings(config: AppConfig) -> dict[str, Any]:
    """Defaults for the user-editable settings (SPEC §11.1, §10, §7.4). Model ids live here,
    never in logic (SPEC D4). AI is off until the user picks a provider."""
    return {
        "ai": {
            "provider": None,
            "models": {
                "gemini": {"answer": "gemini-3.5-flash-lite", "fast": "gemini-3.1-flash-lite"},
                "groq": {"answer": "openai/gpt-oss-120b", "fast": "openai/gpt-oss-20b"},
                "mock": {"answer": "mock-answer", "fast": "mock-fast"},
            },
            "timeout_s": config.ai_timeout_s,
            "max_retries": config.ai_max_retries,
            "context_token_budget": config.ai_context_token_budget,
            "context_token_budgets": dict(config.ai_context_token_budgets),
        },
        "embeddings": {
            "provider": "local",
            "model": "jinaai/jina-embeddings-v2-base-code",
            "fallback_model": "BAAI/bge-small-en-v1.5",
        },
        "limits": {
            "max_file_size_bytes": config.max_file_size_bytes,
            "max_files": config.max_files,
            "max_total_text_bytes": config.max_total_text_bytes,
            "clone_max_pack_bytes": config.clone_max_pack_bytes,
        },
        "imports": {"host_allowlist": list(config.url_host_allowlist)},
        "git": {"max_commits": config.git_max_commits},
        # The winner on the SPEC §18.2 dev split. Keyword search answers while a repository has
        # no embeddings.
        "search": {"default_mode": "semantic", "exclude_secrets_from_search": False},
        "architecture": {"group_depth": config.architecture_group_depth},
    }


def _merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in patch.items():
        if value is None:
            continue
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def merge_settings(current: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Section-wise merge; ``None`` keeps the current value and the AI switch clears it."""
    out = dict(current)
    for section, patch in update.items():
        if patch is None or section not in out:
            continue
        options = dict(patch)
        disable_provider = section == "ai" and options.pop("disable_provider", False)
        out[section] = _merge(out[section], options)
        if disable_provider:
            out[section]["provider"] = None
    return out


def get_settings(conn: sqlite3.Connection, config: AppConfig) -> dict[str, Any]:
    settings = default_settings(config)
    for key, value in conn.execute("SELECT key, value_json FROM settings"):
        if key in settings:
            settings[key] = _merge(settings[key], json.loads(value))
    return settings


def put_settings(
    conn: sqlite3.Connection, config: AppConfig, update: dict[str, Any]
) -> dict[str, Any]:
    """Merge each supplied section and store its updated value."""
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        merged = merge_settings(get_settings(conn, config), update)
        for section, patch in update.items():
            if patch is None or section not in merged:
                continue
            conn.execute(
                "INSERT INTO settings (key, value_json) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value_json = excluded.value_json",
                (section, json.dumps(merged[section], separators=(",", ":"))),
            )
    return merged


# -- AI usage (SPEC §11.1) -------------------------------------------------------------------
def record_ai_usage(
    conn: sqlite3.Connection,
    *,
    repo_id: str | None,
    provider: str,
    model: str,
    purpose: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int | None,
    cached: bool,
    status: str,
    validation: dict[str, Any] | None = None,
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO ai_usage (repo_id, provider, model, purpose, input_tokens, "
            "output_tokens, latency_ms, cached, status, created_at, validation_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                repo_id,
                provider,
                model,
                purpose,
                input_tokens,
                output_tokens,
                latency_ms,
                int(cached),
                status,
                now_iso(),
                json.dumps(validation, separators=(",", ":")) if validation else None,
            ),
        )


def ai_usage_rows(
    conn: sqlite3.Connection, *, repo_id: str | None, since: str | None
) -> list[sqlite3.Row]:
    clauses, args = [], []
    if repo_id is not None:
        clauses.append("u.repo_id = ?")
        args.append(repo_id)
    if since is not None:
        clauses.append("u.created_at >= ?")
        args.append(since)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return list(
        conn.execute(
            "SELECT u.repo_id, r.name AS repo_name, u.provider, u.model, u.input_tokens, "  # noqa: S608
            "u.output_tokens, u.latency_ms, u.cached, u.status, u.purpose, "
            "substr(u.created_at, 1, 10) AS day "
            f"FROM ai_usage u LEFT JOIN repos r ON r.id = u.repo_id {where} "
            "ORDER BY u.created_at",
            args,
        )
    )


def set_consent(
    conn: sqlite3.Connection,
    repo_id: str,
    *,
    granted: bool,
    provider: str | None,
    model: str | None,
) -> RepoRow:
    """Grant consent for ``provider``, or revoke it (for every provider when ``None``)."""
    if granted and provider is None:
        raise ValueError("a provider is required when granting consent")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if granted:
            conn.execute(
                "INSERT OR REPLACE INTO repo_consents (repo_id, provider, model, granted_at) "
                "VALUES (?, ?, ?, ?)",
                (repo_id, provider, model, now_iso()),
            )
        else:
            conn.execute(
                "DELETE FROM repo_consents WHERE repo_id = ? AND provider = COALESCE(?, provider)",
                (repo_id, provider),
            )
        if not granted and provider is None:
            conn.execute("UPDATE repos SET embedding_consent_model = NULL WHERE id = ?", (repo_id,))
        latest = conn.execute(
            "SELECT provider, model FROM repo_consents WHERE repo_id = ? "
            "ORDER BY granted_at DESC LIMIT 1",
            (repo_id,),
        ).fetchone()
        sql, values = _repo_update(
            repo_id,
            None,
            {
                "ai_consent": int(latest is not None),
                "ai_consent_provider": latest[0] if latest else None,
                "ai_consent_model": latest[1] if latest else None,
                "ai_consent_at": now_iso(),
            },
        )
        conn.execute(sql, values)
    repo = get_repo(conn, repo_id)
    assert repo is not None  # noqa: S101 - just updated
    return repo
