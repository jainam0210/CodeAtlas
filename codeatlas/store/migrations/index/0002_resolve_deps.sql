-- Resolution dependencies (SPEC §9.2 re-resolution set), additive to contracts-v1.
--
-- While resolving the facts of one file, every lookup into repository-wide state (another
-- file's symbols, a module name, a path probe, a symbol name) is recorded here as a
-- 64-bit hash of a key such as 'file:12', 'name:helper' or 'path:src/a.ts'. On refresh,
-- any file whose recorded keys intersect the keys of changed files is re-resolved, so an
-- incremental refresh produces exactly what a full index would (SPEC §9.4).
-- Hash collisions only cause extra re-resolution, never a missed one.
CREATE TABLE resolve_deps (
    file_id         INTEGER NOT NULL REFERENCES files (id) ON DELETE CASCADE,
    key_hash        INTEGER NOT NULL,
    PRIMARY KEY (file_id, key_hash)
) WITHOUT ROWID;
CREATE INDEX resolve_deps_key ON resolve_deps (key_hash);
