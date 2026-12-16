"""Full and incremental indexing (SPEC §9).

Order of work::

    discover -> classify changes (hash diff, renames) -> parse changed manifests
    -> parse contexts (go.mod / Cargo.toml) -> invalidate -> parse code
    -> resolve the re-resolution set R -> analyze (tests edges, endpoints, entry points)
    -> chunk + FTS -> embedding GC -> git history -> meta (structure is usable from here)
    -> embed missing chunks

Re-resolution set: every lookup a resolver makes is recorded as a dependency key (see
:mod:`codeatlas.resolve.context`). R is the changed files, plus every file whose recorded
keys intersect the keys the changed files provided before or after the change, plus
SPEC §9.2's own conditions (edges into changed files, unresolved names matching new
names). That makes an incremental refresh produce the same index as a full rebuild
(SPEC §9.4), which the test suite checks on randomized edit sequences.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from codeatlas.ai.redaction import redact
from codeatlas.config import AppConfig
from codeatlas.gitinfo import repo as gitrepo
from codeatlas.gitinfo.history import line_counts_complete, update_history
from codeatlas.gitinfo.runner import GitError
from codeatlas.indexing.chunking import chunk_file, identifier_terms
from codeatlas.ingest.discovery import DiscoveredFile, Limits, discover
from codeatlas.ingest.safety import safe_open_bytes
from codeatlas.ingest.sources import redact_credentials
from codeatlas.parsing.configs import config_kind
from codeatlas.parsing.facts import FileFacts
from codeatlas.parsing.worker import (
    ContextIndex,
    ParseJob,
    default_workers,
    needs_parse,
    parse_many,
)
from codeatlas.resolve.common import RANK
from codeatlas.resolve.context import FileRow, GlobalIndex, Lookup, file_keys
from codeatlas.resolve.registry import resolve_file
from codeatlas.search.embeddings import EmbedderFactory, EmbeddingUnavailableError, embed_missing
from codeatlas.store import index_store as st

log = logging.getLogger(__name__)
_HANDLER_NAME = re.compile(r"[A-Za-z_$][\w$]*(?:(?:\.|::)[A-Za-z_$][\w$]*)*")

type ProgressFn = Callable[[str, int, int], None]
PHASES = ("discover", "parse", "resolve", "analyze", "chunk", "git", "embed")
CONTEXT_LANGUAGES = frozenset({"go", "rust"})
EMBEDDING_PENDING = (
    "Embeddings are still being computed; every other feature works already. If no indexing "
    "job is running, refresh the repository to finish them."
)
NO_LINE_COUNTS = (
    "Lines added and deleted are not available for every commit: the clone does not contain "
    "the old file versions, or reading them took too long. Commit counts are complete."
)


class IndexCancelledError(Exception):
    pass


@dataclass(slots=True)
class IndexReport:
    kind: str
    files_total: int = 0
    added: int = 0
    modified: int = 0
    deleted: int = 0
    renamed: int = 0
    parsed: int = 0
    resolved: int = 0
    symbols: int = 0
    edges: int = 0
    commit: str | None = None
    #: Current branch of a git work tree (None for non-git directories or a detached HEAD).
    branch: str | None = None
    git_available: bool = False
    git_reason: str | None = None
    #: Chunks embedded in this run (only missing ``(content_hash, model)`` pairs).
    embedded: int = 0
    embedding_model: str | None = None
    errors: list[dict[str, str]] = field(default_factory=list)
    timings_ms: dict[str, int] = field(default_factory=dict)
    duration_ms: int = 0


@dataclass(slots=True)
class _Changes:
    added: list[DiscoveredFile] = field(default_factory=list)
    modified: list[tuple[int, DiscoveredFile]] = field(default_factory=list)
    renamed: list[tuple[int, str, DiscoveredFile]] = field(default_factory=list)  # id, old path
    deleted: list[tuple[int, str]] = field(default_factory=list)
    unchanged: list[tuple[int, DiscoveredFile]] = field(default_factory=list)


def _skip_state(f: DiscoveredFile) -> tuple[str, str | None]:
    return ("skipped", f.skip_reason) if f.skip_reason else ("ok", None)


def _classify(discovered: list[DiscoveredFile], stored: dict[str, st.StoredFile]) -> _Changes:
    ch = _Changes()
    current = {f.path: f for f in discovered}
    new_files: list[DiscoveredFile] = []
    for f in sorted(discovered, key=lambda x: x.path):
        old = stored.get(f.path)
        if old is None:
            new_files.append(f)
            continue
        old_skip = (
            old.parse_status == "skipped",
            old.parse_error if old.parse_status == "skipped" else None,
        )
        new_skip = (f.skip_reason is not None, f.skip_reason)
        retry = old.parse_status == "partial" and (old.parse_error or "").startswith(
            ("parse: ", "resolve: ", "chunk: ")
        )
        if old.sha256 != f.sha256 or old_skip != new_skip or old.language != f.language or retry:
            ch.modified.append((old.id, f))
        else:
            ch.unchanged.append((old.id, f))
    gone = sorted((s for p, s in stored.items() if p not in current), key=lambda s: s.path)
    # Renames: a deleted file and an added file with identical content (SPEC §9.1).
    by_hash: dict[str, list[st.StoredFile]] = {}
    for s in gone:
        by_hash.setdefault(s.sha256, []).append(s)
    matched: set[int] = set()
    for f in new_files:
        pool = by_hash.get(f.sha256)
        if pool:
            old = pool.pop(0)
            matched.add(old.id)
            ch.renamed.append((old.id, old.path, f))
        else:
            ch.added.append(f)
    ch.deleted = [(s.id, s.path) for s in gone if s.id not in matched]
    return ch


def _load_facts(conn: sqlite3.Connection, ids: list[int]) -> dict[int, FileFacts]:
    out: dict[int, FileFacts] = {}
    for i in range(0, len(ids), 500):
        batch = ids[i : i + 500]
        for fid, raw in conn.execute(
            "SELECT file_id, facts_json FROM file_facts "  # noqa: S608
            f"WHERE file_id IN ({','.join('?' * len(batch))})",
            batch,
        ):
            out[fid] = FileFacts.from_json(raw)
    return out


class Indexer:
    def __init__(
        self,
        conn: sqlite3.Connection,
        root: Path,
        config: AppConfig,
        *,
        progress: ProgressFn | None = None,
        run_id: int | None = None,
        cancelled: Callable[[], bool] | None = None,
        use_git: bool = True,
        embedder: EmbedderFactory | None = None,
        on_structure_ready: Callable[[IndexReport], None] | None = None,
    ):
        self.embedder = embedder
        self.on_structure_ready = on_structure_ready or (lambda report: None)
        self.conn = conn
        self.root = root.resolve()
        self.config = config
        self.progress = progress or (lambda phase, done, total: None)
        self.run_id = run_id
        self.cancelled = cancelled or (lambda: False)
        self.use_git = use_git

    def _check(self) -> None:
        if self.cancelled():
            raise IndexCancelledError

    def run(self, *, full: bool = False) -> IndexReport:
        started = time.perf_counter()
        has_index = st.get_meta(self.conn, "index_revision") is not None
        full = full or not has_index
        report = IndexReport(kind="full" if full else "incremental")
        tick = time.perf_counter()

        def lap(name: str) -> None:
            nonlocal tick
            now = time.perf_counter()
            report.timings_ms[name] = report.timings_ms.get(name, 0) + int((now - tick) * 1000)
            tick = now

        # -- discover ------------------------------------------------------------------
        self.progress("discover", 0, 0)
        status = (
            gitrepo.probe(self.root)
            if self.use_git
            else gitrepo.GitStatus(False, "Git analysis disabled.")
        )
        git_files: list[str] | None = None
        if status.is_git:
            try:
                git_files = gitrepo.ls_files(self.root)
            except GitError as exc:
                status = gitrepo.GitStatus(False, f"Git could not list files ({exc}).")
        report.git_available, report.git_reason, report.commit, report.branch = (
            status.is_git,
            status.reason,
            status.head,
            status.branch if status.is_git else None,
        )
        limits = Limits(
            self.config.max_file_size_bytes, self.config.max_files, self.config.max_total_text_bytes
        )
        found = discover(self.root, limits, git_files=git_files)
        for path in found.rejected:
            report.errors.append(
                {"path": path, "phase": "discover", "message": "unsafe path rejected"}
            )
        report.files_total = len(found.files)
        self.progress("discover", len(found.files), len(found.files))
        lap("discover")
        self._check()

        with self.conn:
            if full:
                st.wipe_index(self.conn)
            changes = _classify(found.files, st.stored_files(self.conn))

        # -- parse ---------------------------------------------------------------------
        self.progress("parse", 0, 0)
        changed_paths = (
            {f.path for f in changes.added}
            | {f.path for _, f in changes.modified}
            | {f.path for _, _, f in changes.renamed}
        )
        manifest_files = [
            f
            for f in found.files
            if config_kind(f.path) and not f.skip_reason and not f.metadata_only
        ]
        changed_manifests = [f for f in manifest_files if f.path in changed_paths]
        changed_manifest_paths = {f.path for f in changed_manifests}
        manifest_facts: dict[str, FileFacts] = {}
        for job, facts in parse_many(
            [ParseJob(str(self.root), f.path, f.language) for f in changed_manifests],
            workers=1,
            timeout_s=self.config.parse_timeout_s,
            inprocess_max=len(changed_manifests),
        ):
            manifest_facts[job.path] = facts
        unchanged_ids = {f.path: fid for fid, f in changes.unchanged}
        stored_manifest = _load_facts(
            self.conn, [unchanged_ids[f.path] for f in manifest_files if f.path in unchanged_ids]
        )
        for facts in stored_manifest.values():
            manifest_facts.setdefault(facts.path, facts)
        contexts = ContextIndex(manifest_facts)

        # Unchanged Go/Rust files whose parse context (module path, crate) changed.
        ctx_ids = [
            fid
            for fid, f in changes.unchanged
            if f.language in CONTEXT_LANGUAGES and not f.skip_reason
        ]
        if ctx_ids:
            stored_ctx = _load_facts(self.conn, ctx_ids)
            keep: list[tuple[int, DiscoveredFile]] = []
            for fid, f in changes.unchanged:
                prior = stored_ctx.get(fid)
                if (
                    prior is not None
                    and contexts.for_file(f.path, f.language)[1] != prior.context_key
                ):
                    changes.modified.append((fid, f))
                else:
                    keep.append((fid, f))
            changes.unchanged = keep

        report.added, report.modified = len(changes.added), len(changes.modified)
        report.deleted, report.renamed = len(changes.deleted), len(changes.renamed)

        touched_ids = [fid for fid, _ in changes.modified] + [fid for fid, _, _ in changes.renamed]
        deleted_ids = [fid for fid, _ in changes.deleted]
        with self.conn:
            # Keys and inbound-edge origins of the old content, before it is removed.
            old_facts = _load_facts(self.conn, touched_ids + deleted_ids)
            old_paths = dict(changes.deleted) | {fid: p for fid, p, _ in changes.renamed}
            old_paths.update({fid: f.path for fid, f in changes.modified})
            affected_keys: set[str] = set()
            for fid in touched_ids + deleted_ids:
                affected_keys |= file_keys(fid, old_paths[fid], old_facts.get(fid))
            inbound = (
                st.files_with_edges_into(self.conn, touched_ids + deleted_ids)
                if not full
                else set()
            )

            st.clear_file_content(self.conn, touched_ids)
            st.delete_files(self.conn, deleted_ids)
            id_of: dict[str, int] = {}
            for fid, f in changes.modified:
                st.update_file(self.conn, fid, f, self.run_id)
                id_of[f.path] = fid
            # Renamed rows move in two steps so a path swap (a->b, b->a) cannot collide.
            for fid, _, _ in changes.renamed:
                self.conn.execute(
                    "UPDATE files SET path = ? WHERE id = ?", (f"\0rename:{fid}", fid)
                )
            for fid, _, f in changes.renamed:
                st.update_file(self.conn, fid, f, self.run_id)
                id_of[f.path] = fid
            for f in changes.added:
                id_of[f.path] = st.insert_file(self.conn, f, self.run_id)

        to_parse: list[DiscoveredFile] = [
            f
            for f in [
                *changes.added,
                *(f for _, f in changes.modified),
                *(f for _, _, f in changes.renamed),
            ]
            if not f.skip_reason and not f.metadata_only and needs_parse(f.path, f.language, f.tier)
        ]
        jobs = []
        for f in to_parse:
            context, key = contexts.for_file(f.path, f.language)
            jobs.append(ParseJob(str(self.root), f.path, f.language, context, key))
        total = len(jobs)
        workers = default_workers(self.config.parse_workers)
        results = []
        stream = parse_many(
            [j for j in jobs if j.path not in changed_manifest_paths],
            workers=workers,
            timeout_s=self.config.parse_timeout_s,
            inprocess_max=self.config.parse_inprocess_max_files,
        )
        for done, (job, facts) in enumerate(stream, 1):
            results.append((job, facts))
            if done % 50 == 0 or done == total:
                self.progress("parse", done, total)
                self._check()
        results.extend(
            (j, manifest_facts[j.path]) for j in jobs if j.path in changed_manifest_paths
        )
        with self.conn:
            for job, facts in sorted(results, key=lambda r: r[0].path):
                fid = id_of[job.path]
                st.write_facts(self.conn, fid, facts)
                st.set_parse_status(self.conn, fid, facts.parse_status, facts.parse_error)
                if facts.parse_status in ("error", "partial") and facts.parse_error:
                    report.errors.append(
                        {"path": job.path, "phase": "parse", "message": facts.parse_error}
                    )
        report.parsed = len(results)
        # The facts are stored now; resolution reloads them into one global index.
        del results, manifest_facts, stored_manifest, old_facts
        self.progress("parse", total, total)
        lap("parse")
        self._check()

        # -- resolve ---------------------------------------------------------------------
        index = st.load_global_index(self.conn)
        changed_ids = set(id_of.values())
        if full:
            resolve_ids = set(index.files)
        else:
            new_names: set[str] = set()
            for fid in changed_ids:
                row = index.files.get(fid)
                if row is None:
                    continue
                affected_keys |= file_keys(fid, row.path, row.facts)
                if row.facts is not None:
                    new_names.update(s.name for s in row.facts.symbols)
                    new_names.add(row.facts.module)
            resolve_ids = (
                changed_ids
                | st.dependents(self.conn, affected_keys)
                | inbound
                | st.files_with_unresolved_names(self.conn, new_names)
            )
            resolve_ids &= set(index.files)
        order = sorted((index.files[i].path, i) for i in resolve_ids)
        report.resolved = self._resolve(index, [i for _, i in order], report)
        lap("resolve")
        self._check()

        # -- analyze ---------------------------------------------------------------------
        self.progress("analyze", 0, 1)
        with self.conn:
            self._analyze(index)
            st.set_meta_json(
                self.conn,
                "symlinks",
                [{"path": s.path, "target": s.target} for s in found.symlinks],
            )
        self.progress("analyze", 1, 1)
        lap("analyze")

        # -- chunk -----------------------------------------------------------------------
        chunk_ids = set(index.files) if full else changed_ids
        self._chunk(index, found.files, chunk_ids, report)
        del index  # every remaining phase reads SQLite
        lap("chunk")
        with self.conn:
            st.gc_embeddings(self.conn)
        self._check()

        # -- git -------------------------------------------------------------------------
        self.progress("git", 0, 1)
        if status.is_git:
            try:
                with self.conn:
                    update_history(
                        self.conn,
                        self.root,
                        max_commits=self.config.git_max_commits,
                        timeout=self.config.git_command_timeout_s,
                        cochange_max_files=self.config.cochange_max_files_per_commit,
                        cochange_min_support=self.config.cochange_min_support,
                    )
                if not line_counts_complete(self.conn):
                    report.errors.append({"path": "", "phase": "git", "message": NO_LINE_COUNTS})
            except GitError as exc:
                message = f"Git history could not be read ({exc})."
                report.errors.append({"path": "", "phase": "git", "message": message})
                has_history = self.conn.execute("SELECT 1 FROM git_commits LIMIT 1").fetchone()
                if not has_history:
                    # Say why instead of showing a repository without commits.
                    report.git_available, report.git_reason = False, message
                    with self.conn:
                        st.set_meta(self.conn, "git_available", "0")
        else:
            with self.conn:
                self.conn.execute("DELETE FROM cochange")
                self.conn.execute("DELETE FROM git_file_changes")
                self.conn.execute("DELETE FROM git_commits")
                st.set_meta(self.conn, "git_available", "0")
                self.conn.execute("DELETE FROM meta WHERE key = 'git_last_commit'")
        self.progress("git", 1, 1)
        lap("git")

        with self.conn:
            revision = int(st.get_meta(self.conn, "index_revision") or "0") + 1
            st.set_meta(self.conn, "index_revision", str(revision))
            st.set_meta(self.conn, "indexed_commit", status.head or "")
            st.set_meta(self.conn, "git_reason", report.git_reason or "")
            st.set_meta(self.conn, "indexed_at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        report.symbols = self.conn.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
        report.edges = self.conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
        # -- embed -----------------------------------------------------------------------
        # Last, because it is by far the slowest phase and only semantic search needs it.
        # Everything above is committed and published first.
        self.on_structure_ready(report)
        self._embed(report)
        lap("embed")
        report.duration_ms = int((time.perf_counter() - started) * 1000)
        return report

    # -- phases ----------------------------------------------------------------------------
    def _embed(self, report: IndexReport) -> None:
        """Embed chunks whose ``(content_hash, model)`` pair is missing (SPEC §10.3).

        Failures never fail the run: the reason is a job error and ``meta.embedding_error``,
        which semantic search reports as the reason it is unavailable.
        """
        self.progress("embed", 0, 0)
        if self.embedder is None:
            with self.conn:
                st.set_meta(self.conn, "embedding_error", "Embedding was not requested.")
            return
        with self.conn:
            # Replaced when the phase ends; until then it explains why there are no vectors.
            st.set_meta(self.conn, "embedding_error", EMBEDDING_PENDING)
        try:
            embedder = self.embedder()
            report.embedded = embed_missing(
                self.conn,
                embedder,
                progress=self.progress,
                batch_size=self.config.embed_batch_size,
            )
        except IndexCancelledError:
            raise
        except EmbeddingUnavailableError as exc:
            reason = str(exc)
        except Exception as exc:  # model runtime or provider failure: never fatal
            log.warning("embedding failed: %s", type(exc).__name__)
            reason = f"Embedding failed ({type(exc).__name__}: {str(exc)[:200]})."
        else:
            report.embedding_model = embedder.model_id
            with self.conn:
                st.set_meta(self.conn, "embedding_model", embedder.model_id)
                st.set_meta(
                    self.conn, "embedding_provider", "gemini" if embedder.external else "local"
                )
                st.set_meta(self.conn, "embedding_error", "")
                # Vector matrices are cached per revision; new vectors need a new one.
                st.set_meta(
                    self.conn,
                    "embedding_revision",
                    str(int(st.get_meta(self.conn, "embedding_revision") or "0") + 1),
                )
            return
        report.errors.append({"path": "", "phase": "embed", "message": reason})
        with self.conn:
            st.set_meta(self.conn, "embedding_error", reason)

    def _file_failure(self, row: FileRow, phase: str, exc: Exception, report: IndexReport) -> None:
        detail = redact(redact_credentials(str(exc)))[0][:300]
        message = f"{type(exc).__name__}: {detail}"
        report.errors.append({"path": row.path, "phase": phase, "message": message})
        (prior,) = self.conn.execute(
            "SELECT parse_error FROM files WHERE id = ?", (row.id,)
        ).fetchone()
        error = f"{phase}: {message}"
        st.set_parse_status(self.conn, row.id, "partial", f"{error}\n{prior}" if prior else error)

    def _resolve(self, index: GlobalIndex, ids: list[int], report: IndexReport) -> int:
        ctx = Lookup(index)
        ext_cache: dict[tuple[str, str], int] = {}
        total = len(ids)
        self.progress("resolve", 0, total)
        with self.conn:
            for n, fid in enumerate(ids, 1):
                row = index.files[fid]
                with ctx.tracking() as tracker:
                    try:
                        edges = resolve_file(ctx, row)
                    except IndexCancelledError:
                        raise
                    except Exception as exc:
                        self._file_failure(row, "resolve", exc, report)
                        edges = []
                st.replace_edges(self.conn, fid, edges, ext_cache)
                st.replace_deps(self.conn, fid, tracker.keys)
                if n % 200 == 0:
                    self.progress("resolve", n, total)
                    self._check()
        self.progress("resolve", total, total)
        return total

    def _analyze(self, index: GlobalIndex) -> None:
        self._tests_edges(index)
        self._endpoints(index)
        st.gc_externals(self.conn)
        entries: list[dict[str, Any]] = []
        for row in sorted(index.files.values(), key=lambda r: r.path):
            if row.facts is None:
                continue
            for e in row.facts.entry_points:
                entries.append(
                    {
                        "kind": e.kind,
                        "label": e.label,
                        "path": row.path,
                        "line": e.line,
                        "command": e.command,
                    }
                )
        st.set_meta_json(self.conn, "entry_points", entries)

    def _tests_edges(self, index: GlobalIndex) -> None:
        """``tests`` edges (SPEC §6.4): imports from test files, plus naming conventions."""
        self.conn.execute("DELETE FROM edges WHERE type = 'tests'")
        best: dict[tuple[int, int], str] = {}
        test_ids = {fid for fid, row in index.files.items() if row.is_test}
        if not test_ids:
            return
        for origin, dst, conf in self.conn.execute(
            "SELECT origin_file_id, dst_id, confidence FROM edges "
            "WHERE type = 'imports' AND dst_kind = 'file' AND dst_id IS NOT NULL"
        ):
            if (
                origin in test_ids
                and dst != origin
                and dst in index.files
                and not index.files[dst].is_test
            ):
                key = (origin, dst)
                if key not in best or RANK[conf] > RANK[best[key]]:
                    best[key] = conf
        for fid in test_ids:
            row = index.files[fid]
            for candidate in _tested_paths(row.path):
                target = index.by_path.get(candidate)
                if target is not None and target != fid and not index.files[target].is_test:
                    best.setdefault((fid, target), "inferred")
        self.conn.executemany(
            "INSERT INTO edges (type, src_kind, src_id, dst_kind, dst_id, dst_name, confidence, "
            "origin_file_id, line, meta_json) "
            "VALUES ('tests', 'file', ?, 'file', ?, ?, ?, ?, NULL, '{}')",
            [(o, d, index.files[d].path, c, o) for (o, d), c in sorted(best.items())],
        )

    def _endpoints(self, index: GlobalIndex) -> None:
        self.conn.execute("DELETE FROM endpoints")
        self.conn.execute("DELETE FROM edges WHERE type = 'routes_to'")
        rows: list[tuple[Any, ...]] = []
        edges: list[tuple[Any, ...]] = []
        for fid, row in sorted(index.files.items(), key=lambda kv: kv[1].path):
            if row.facts is None:
                continue
            syms = index.syms_by_file.get(fid, [])
            for ep in row.facts.endpoints:
                # An inline handler (closure, lambda, func literal) has no name to resolve.
                handler_name = (
                    ep.handler_name
                    if ep.handler_name and _HANDLER_NAME.fullmatch(ep.handler_name)
                    else None
                )
                handler = (
                    syms[ep.handler].id
                    if ep.handler is not None and ep.handler < len(syms)
                    else None
                )
                if handler is None and handler_name:
                    local = [
                        s
                        for s in syms
                        if s.name == handler_name.rsplit(".", 1)[-1]
                        and s.kind in ("function", "method")
                    ]
                    handler = local[-1].id if len(local) >= 1 else None
                rows.append((ep.framework, ep.method, ep.path, handler, fid, ep.line))
                if handler is not None:
                    edges.append(
                        (
                            "file",
                            fid,
                            "symbol",
                            handler,
                            f"{ep.method} {ep.path}",
                            "confirmed",
                            fid,
                            ep.line,
                            json.dumps({"framework": ep.framework}),
                        )
                    )
                elif handler_name:
                    edges.append(
                        (
                            "file",
                            fid,
                            None,
                            None,
                            handler_name,
                            "unresolved",
                            fid,
                            ep.line,
                            json.dumps(
                                {
                                    "framework": ep.framework,
                                    "reason": "handler is not defined in this file",
                                    "route": f"{ep.method} {ep.path}",
                                }
                            ),
                        )
                    )
        self.conn.executemany(
            "INSERT INTO endpoints (framework, method, path, handler_symbol_id, file_id, line) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        self.conn.executemany(
            "INSERT INTO edges (type, src_kind, src_id, dst_kind, dst_id, dst_name, confidence, "
            "origin_file_id, line, meta_json) "
            "VALUES ('routes_to', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            edges,
        )

    def _chunk(
        self, index: GlobalIndex, files: list[DiscoveredFile], ids: set[int], report: IndexReport
    ) -> None:
        by_path = {f.path: f for f in files}
        targets = sorted((index.files[i] for i in ids if i in index.files), key=lambda r: r.path)
        total = len(targets)
        self.progress("chunk", 0, total)
        with self.conn:
            for n, row in enumerate(targets, 1):
                self.conn.execute(
                    "DELETE FROM chunks_fts WHERE rowid IN "
                    "(SELECT id FROM chunks WHERE file_id = ?)",
                    (row.id,),
                )
                self.conn.execute("DELETE FROM chunks WHERE file_id = ?", (row.id,))
                f = by_path.get(row.path)
                if f is None or f.skip_reason or f.metadata_only:
                    continue
                try:
                    source = safe_open_bytes(self.root, row.path).decode("utf-8", "replace")
                    chunks = [
                        (chunk, identifier_terms(chunk.text))
                        for chunk in chunk_file(row.path, source, row.facts)
                    ]
                except IndexCancelledError:
                    raise
                except Exception as exc:
                    self._file_failure(row, "chunk", exc, report)
                    continue
                syms = index.syms_by_file.get(row.id, [])
                for chunk, terms in chunks:
                    sym_id = (
                        syms[chunk.symbol_index].id
                        if chunk.symbol_index is not None and chunk.symbol_index < len(syms)
                        else None
                    )
                    cur = self.conn.execute(
                        "INSERT INTO chunks (file_id, symbol_id, start_line, end_line, "
                        "content_hash, text) VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            row.id,
                            sym_id,
                            chunk.start_line,
                            chunk.end_line,
                            chunk.content_hash,
                            chunk.text,
                        ),
                    )
                    self.conn.execute(
                        "INSERT INTO chunks_fts (rowid, text, path, identifiers) "
                        "VALUES (?, ?, ?, ?)",
                        (cur.lastrowid, chunk.text, row.path, terms),
                    )
                if n % 200 == 0:
                    self.progress("chunk", n, total)
                    self._check()
        self.progress("chunk", total, total)


def _tested_paths(path: str) -> list[str]:
    """Naming conventions: test_x.py/x_test.py -> x.py, x.test.ts/x.spec.ts -> x.ts,
    x_test.go -> x.go, XTest.java/XTests.kt -> X.java/X.kt (same or mirrored main dir)."""
    directory, _, name = path.rpartition("/")
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return []
    bases: list[str] = []
    if stem.startswith("test_"):
        bases.append(stem[5:])
    for suffix in ("_test", ".test", ".spec", "Test", "Tests", "_spec"):
        if stem.endswith(suffix) and len(stem) > len(suffix):
            bases.append(stem[: -len(suffix)])
    exts = [ext]
    if ext in ("ts", "tsx", "js", "jsx", "mjs", "cjs"):
        exts = list(dict.fromkeys([ext, "ts", "tsx", "js", "jsx"]))
    dirs = [directory]
    parts = directory.split("/") if directory else []
    for i, part in enumerate(parts):
        if part in ("tests", "test", "__tests__", "spec"):
            rest = parts[:i] + parts[i + 1 :]
            dirs.append("/".join(rest))
            dirs.append("/".join([*parts[:i], "src", *parts[i + 1 :]]))
            for main_root in ("src", "lib", "app"):
                dirs.append("/".join([main_root, *parts[i + 1 :]]))
        if part == "test" and i > 0 and parts[i - 1] == "src":
            dirs.append("/".join([*parts[:i], "main", *parts[i + 1 :]]))
    out: list[str] = []
    for b in bases:
        for d in dirs:
            for e in exts:
                out.append(f"{d}/{b}.{e}" if d else f"{b}.{e}")
    return list(dict.fromkeys(out))


def index_repository(
    conn: sqlite3.Connection,
    root: Path,
    config: AppConfig,
    *,
    full: bool = False,
    progress: ProgressFn | None = None,
    run_id: int | None = None,
    cancelled: Callable[[], bool] | None = None,
    use_git: bool = True,
    embedder: EmbedderFactory | None = None,
    on_structure_ready: Callable[[IndexReport], None] | None = None,
) -> IndexReport:
    """Index ``root``. ``on_structure_ready`` is called when everything except embeddings is
    committed: from then on every feature but semantic search can be used."""
    return Indexer(
        conn,
        root,
        config,
        progress=progress,
        run_id=run_id,
        cancelled=cancelled,
        use_git=use_git,
        embedder=embedder,
        on_structure_ready=on_structure_ready,
    ).run(full=full)


__all__ = ["PHASES", "IndexCancelledError", "IndexReport", "Indexer", "index_repository"]
