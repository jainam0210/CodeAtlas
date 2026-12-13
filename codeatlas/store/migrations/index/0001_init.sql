-- index.db: per-repository index (SPEC §4). One database per repo at repos/<id>/index.db.
-- Timestamps are ISO-8601 UTC strings. Booleans are INTEGER 0/1. *_json columns hold JSON text.

CREATE TABLE meta (
    key             TEXT PRIMARY KEY,           -- schema_version, indexed_commit, embedding_model, ...
    value           TEXT NOT NULL
);

CREATE TABLE files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    path            TEXT NOT NULL UNIQUE,       -- repo-relative POSIX path
    language        TEXT,
    tier            TEXT NOT NULL CHECK (tier IN ('deep', 'standard', 'basic')),
    size            INTEGER NOT NULL,
    sha256          TEXT NOT NULL,
    loc             INTEGER NOT NULL DEFAULT 0,
    is_test         INTEGER NOT NULL DEFAULT 0 CHECK (is_test IN (0, 1)),
    is_config       INTEGER NOT NULL DEFAULT 0 CHECK (is_config IN (0, 1)),
    is_generated    INTEGER NOT NULL DEFAULT 0 CHECK (is_generated IN (0, 1)),
    is_secret_like  INTEGER NOT NULL DEFAULT 0 CHECK (is_secret_like IN (0, 1)),
    parse_status    TEXT NOT NULL CHECK (parse_status IN ('ok', 'partial', 'error', 'skipped')),
    parse_error     TEXT,                       -- also holds the skip reason when skipped
    index_run_id    INTEGER                     -- app.db index_runs.id (cross-database, no FK)
);
CREATE INDEX files_sha256 ON files (sha256);
CREATE INDEX files_language ON files (language);

-- Raw extracted facts so resolution can re-run without re-parsing (SPEC §9.2).
CREATE TABLE file_facts (
    file_id         INTEGER PRIMARY KEY REFERENCES files (id) ON DELETE CASCADE,
    facts_json      TEXT NOT NULL
);

CREATE TABLE symbols (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id         INTEGER NOT NULL REFERENCES files (id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    qualified_name  TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('module', 'class', 'interface', 'struct', 'enum',
                                                  'trait', 'function', 'method', 'variable',
                                                  'constant', 'type', 'endpoint')),
    parent_id       INTEGER REFERENCES symbols (id) ON DELETE CASCADE,
    start_line      INTEGER NOT NULL,
    start_col       INTEGER NOT NULL DEFAULT 0,
    end_line        INTEGER NOT NULL,
    end_col         INTEGER NOT NULL DEFAULT 0,
    signature       TEXT,
    docstring       TEXT,
    decorators_json TEXT NOT NULL DEFAULT '[]',
    exported        INTEGER NOT NULL DEFAULT 0 CHECK (exported IN (0, 1)),
    content_hash    TEXT
);
CREATE INDEX symbols_qualified_name ON symbols (qualified_name);
CREATE INDEX symbols_name ON symbols (name);
CREATE INDEX symbols_file ON symbols (file_id);
CREATE INDEX symbols_parent ON symbols (parent_id);

CREATE TABLE externals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    ecosystem       TEXT NOT NULL,              -- pypi, npm, go, maven, cargo, stdlib, system, ...
    UNIQUE (name, ecosystem)
);

-- Polymorphic relationship edges. src/dst ids point into files, symbols or externals
-- depending on *_kind, so they carry no FK; origin_file_id is the invalidation key.
CREATE TABLE edges (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    type            TEXT NOT NULL CHECK (type IN ('imports', 'calls', 'inherits', 'implements',
                                                  'defines', 'references', 'depends_on', 'tests',
                                                  'routes_to')),
    src_kind        TEXT NOT NULL CHECK (src_kind IN ('file', 'symbol', 'external')),
    src_id          INTEGER NOT NULL,
    dst_kind        TEXT CHECK (dst_kind IN ('file', 'symbol', 'external')),
    dst_id          INTEGER,                    -- NULL when unresolved
    dst_name        TEXT,                       -- textual target as written in source
    confidence      TEXT NOT NULL CHECK (confidence IN ('confirmed', 'inferred', 'unresolved')),
    origin_file_id  INTEGER NOT NULL REFERENCES files (id) ON DELETE CASCADE,
    line            INTEGER,
    meta_json       TEXT NOT NULL DEFAULT '{}'  -- reason for unresolved, candidates, alias, ...
);
CREATE INDEX edges_src ON edges (src_kind, src_id);
CREATE INDEX edges_dst ON edges (dst_kind, dst_id);
CREATE INDEX edges_origin ON edges (origin_file_id);
CREATE INDEX edges_dst_name ON edges (dst_name);
CREATE INDEX edges_type ON edges (type);

CREATE TABLE endpoints (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    framework           TEXT NOT NULL,
    method              TEXT NOT NULL,          -- GET, POST, ..., ANY
    path                TEXT NOT NULL,
    handler_symbol_id   INTEGER REFERENCES symbols (id) ON DELETE SET NULL,
    file_id             INTEGER NOT NULL REFERENCES files (id) ON DELETE CASCADE,
    line                INTEGER NOT NULL
);
CREATE INDEX endpoints_file ON endpoints (file_id);
CREATE INDEX endpoints_handler ON endpoints (handler_symbol_id);

CREATE TABLE chunks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id         INTEGER NOT NULL REFERENCES files (id) ON DELETE CASCADE,
    symbol_id       INTEGER REFERENCES symbols (id) ON DELETE SET NULL,
    start_line      INTEGER NOT NULL,
    end_line        INTEGER NOT NULL,
    content_hash    TEXT NOT NULL,
    text            TEXT NOT NULL
);
CREATE INDEX chunks_file ON chunks (file_id);
CREATE INDEX chunks_symbol ON chunks (symbol_id);
CREATE INDEX chunks_content_hash ON chunks (content_hash);

-- Keyed by content so unchanged code never re-embeds (SPEC §10.3). float32 little-endian.
CREATE TABLE embeddings (
    content_hash    TEXT NOT NULL,
    model           TEXT NOT NULL,
    dim             INTEGER NOT NULL,
    vector          BLOB NOT NULL,
    PRIMARY KEY (content_hash, model)
) WITHOUT ROWID;

-- Full-text indexes. rowid = chunks.id / symbols.id; rows are maintained by the indexer.
CREATE VIRTUAL TABLE chunks_fts USING fts5 (
    text,
    path,
    identifiers,                                -- camelCase / snake_case split tokens
    tokenize = 'unicode61 remove_diacritics 2'
);
CREATE VIRTUAL TABLE symbols_fts USING fts5 (
    name,
    qualified_name,
    docstring,
    tokenize = 'trigram'
);

CREATE TABLE git_commits (
    sha             TEXT PRIMARY KEY,
    author_hash     TEXT NOT NULL,              -- SHA-256 of the author identity; no names stored
    committed_at    TEXT NOT NULL,
    message_subject TEXT NOT NULL,
    files_changed   INTEGER NOT NULL
);
CREATE INDEX git_commits_time ON git_commits (committed_at);

CREATE TABLE git_file_changes (
    sha             TEXT NOT NULL REFERENCES git_commits (sha) ON DELETE CASCADE,
    path            TEXT NOT NULL,
    added           INTEGER,                    -- NULL for binary changes
    deleted         INTEGER,
    change_type     TEXT NOT NULL CHECK (change_type IN ('A', 'M', 'D', 'R', 'C', 'T')),
    old_path        TEXT,
    PRIMARY KEY (sha, path)
);
CREATE INDEX git_file_changes_path ON git_file_changes (path);

CREATE TABLE cochange (
    path_a          TEXT NOT NULL,
    path_b          TEXT NOT NULL,
    support         INTEGER NOT NULL,
    confidence_ab   REAL NOT NULL,              -- P(B | A)
    confidence_ba   REAL NOT NULL,              -- P(A | B)
    PRIMARY KEY (path_a, path_b)
);
CREATE INDEX cochange_path_b ON cochange (path_b);

CREATE TABLE ai_cache (
    key             TEXT PRIMARY KEY,           -- SHA-256 per SPEC §11.1
    response_json   TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE saved_answers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    question        TEXT NOT NULL,
    answer_json     TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE learning_progress (
    item_id         TEXT PRIMARY KEY,
    kind            TEXT NOT NULL CHECK (kind IN ('stage', 'quiz', 'exercise', 'interview')),
    status          TEXT NOT NULL CHECK (status IN ('not_started', 'in_progress', 'completed',
                                                    'correct', 'incorrect', 'rated')),
    score           REAL,
    updated_at      TEXT NOT NULL,
    data_json       TEXT NOT NULL DEFAULT '{}'  -- submitted answer, interview category, ...
);
CREATE INDEX learning_progress_kind ON learning_progress (kind);
