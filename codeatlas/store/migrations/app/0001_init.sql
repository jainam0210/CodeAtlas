-- app.db: repository registry, index runs (jobs), settings and AI usage (SPEC §4).
-- Timestamps are ISO-8601 UTC strings. Booleans are INTEGER 0/1.

CREATE TABLE repos (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    source_kind     TEXT NOT NULL CHECK (source_kind IN ('url', 'local')),
    source          TEXT NOT NULL,              -- normalized URL (no userinfo) or resolved local path
    local_path      TEXT NOT NULL,              -- directory that is read: clone dir or the local path
    branch          TEXT,                       -- branch requested at import (NULL = remote default)
    default_branch  TEXT,
    head_commit     TEXT,
    status          TEXT NOT NULL DEFAULT 'new'
                    CHECK (status IN ('new', 'indexing', 'ready', 'error')),
    error           TEXT,
    ai_consent      INTEGER NOT NULL DEFAULT 0 CHECK (ai_consent IN (0, 1)),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    stats_json      TEXT NOT NULL DEFAULT '{}'
);
CREATE UNIQUE INDEX repos_source_branch ON repos (source_kind, source, COALESCE(branch, ''));

-- One row per indexing job; the row id is the job id exposed at /api/jobs/{id}.
CREATE TABLE index_runs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id         TEXT NOT NULL REFERENCES repos (id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN ('full', 'incremental')),
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    status          TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    phase           TEXT CHECK (phase IN ('clone', 'discover', 'parse', 'resolve', 'analyze',
                                          'chunk', 'embed', 'git')),
    progress_json   TEXT NOT NULL DEFAULT '{}', -- {"phase": ..., "done": n, "total": n}
    errors_json     TEXT NOT NULL DEFAULT '[]', -- per-file errors [{"path", "phase", "message"}]
    "commit"        TEXT,
    files_added     INTEGER NOT NULL DEFAULT 0,
    files_modified  INTEGER NOT NULL DEFAULT 0,
    files_deleted   INTEGER NOT NULL DEFAULT 0,
    files_renamed   INTEGER NOT NULL DEFAULT 0,
    duration_ms     INTEGER,
    peak_rss_mb     REAL,
    error           TEXT
);
CREATE INDEX index_runs_repo ON index_runs (repo_id, started_at);
CREATE INDEX index_runs_status ON index_runs (status);

-- User preferences. Never stores secrets: API keys come from env or the OS keyring.
CREATE TABLE settings (
    key             TEXT PRIMARY KEY,
    value_json      TEXT NOT NULL
);

CREATE TABLE ai_usage (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_id         TEXT REFERENCES repos (id) ON DELETE CASCADE,
    provider        TEXT NOT NULL,
    model           TEXT NOT NULL,
    purpose         TEXT NOT NULL,              -- ask, explain, overview, architecture, learning, ...
    input_tokens    INTEGER NOT NULL DEFAULT 0,
    output_tokens   INTEGER NOT NULL DEFAULT 0,
    latency_ms      INTEGER,
    cached          INTEGER NOT NULL DEFAULT 0 CHECK (cached IN (0, 1)),
    status          TEXT NOT NULL CHECK (status IN ('ok', 'error', 'rate_limited', 'timeout',
                                                    'invalid_output')),
    created_at      TEXT NOT NULL
);
CREATE INDEX ai_usage_repo_time ON ai_usage (repo_id, created_at);
CREATE INDEX ai_usage_provider_time ON ai_usage (provider, created_at);
