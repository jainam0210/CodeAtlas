# Design decisions

Each section is one decision: what was chosen, why, and the alternatives that were rejected. Some alternatives were weighed when the decision was made; where none had been written down, this file names the obvious one and why it loses. Where `SPEC.md` is ambiguous or the code deviates from it, the choice is recorded here. Sections are ordered by topic, not by date; a name in brackets such as (I01) is a finding in [REVIEW.md](REVIEW.md), and one such as (B3) is an item in [ISSUES.md](ISSUES.md).

**Contents**

- [Deviations from SPEC](#deviations-from-spec) · [Known limitations after review](#known-limitations-after-review)
- [Scope and data model](#scope-and-data-model)
- [Importing and Git](#importing-and-git)
- [Indexing pipeline](#indexing-pipeline)
- [Parsing](#parsing)
- [Symbol resolution](#symbol-resolution)
- [Graph, impact and architecture](#graph-impact-and-architecture)
- [Search and retrieval](#search-and-retrieval)
- [AI layer](#ai-layer)
- [Consent and privacy](#consent-and-privacy)
- [Overview, learning, interview and export](#overview-learning-interview-and-export)
- [Server, sessions and API](#server-sessions-and-api)
- [Frontend and tooling](#frontend-and-tooling)
- [Evaluation](#evaluation)

Figures marked *unverified* were seen during development but have no raw output file. Every other measurement is in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md).

## Deviations from SPEC

| SPEC | What the code does | Section |
| --- | --- | --- |
| §5.2 clones with `--filter=blob:none` | Full clone first, blobless as the fallback | [Full clone first](#full-clone-first-blobless-as-the-fallback) |
| §5.2 sandbox flags | The same flags plus signature, GPG and pager overrides | [Git sandbox](#git-sandbox) |
| §6.1 `max(1, cpu_count − 1)` parse workers | At most 6 by default | [Indexing memory](#indexing-memory) |
| §11.1 `AsyncIterator` streaming | Synchronous generators in the server's threadpool | [Provider client](#provider-client-and-retries) |
| §18.3 three runs per benchmark | Django with embeddings was run once | [Running the evaluations](#running-the-evaluations) |
| §18.2 all four modes on the held-out split | The held-out split was run for the chosen mode only | [Held-out split](#held-out-split) |

## Scope and data model

### A job is an index run
- **Decision:** a job is an `index_runs` row and its id is the job id. The table gained `phase`, `progress_json` and `errors_json`. URL imports and refreshes have a `clone` phase before `discover`.
- **Why:** SPEC §15 exposes `/jobs/{id}`, but §4 has no jobs table. One table means one lifecycle.
- **Rejected:** a separate jobs table, which duplicates run state.

### Repository ids and requested branches
- **Decision:** the id is `<slug(name)>-<8 hex characters of sha256(normalized source + branch)>` and must match `^[a-z0-9][a-z0-9-]{0,79}$`. It is also a directory name, so `AppConfig.repo_dir` rejects anything else.
- `repos.branch` is the branch the user asked for; `default_branch` is the remote's default.
- **Duplicates:** importing the same source and branch twice answers 409 with the existing `repo_id`. A unique index enforces it.
- **Rejected:** auto-increment ids (they say nothing in a path) and the bare name (two forks collide).

### Node ids are `kind:id` strings
- **Decision:** graph-facing ids are `file:12`, `symbol:345`, `external:7`, `package:<dir>`, `subsystem:<name>` and `layer:<name>`, in both parameters and responses.
- **Why:** one id space for Cytoscape, impact and call paths.
- **Rejected:** separate integer id spaces, where every parameter would also need a kind.

### Database layout
- **Decision:** one `app.db` for the application and one `index.db` per repository, with these rules:
  - every enum column has a CHECK constraint, and `tests/test_models.py` compares them with the API's `Literal` types
  - deleting a file cascades to its facts, symbols, chunks, endpoints and the edges it owns, as SPEC §9.2 describes
  - edge endpoints have no foreign keys, because `src_id` and `dst_id` point into different tables
  - FTS tables store their own text, with `rowid` equal to the chunk or symbol id
  - `git_commits` keeps an author hash, never a name
- **Why:** deleting a repository is deleting a directory, and a damaged index cannot harm the others.
- **Rejected:** one database with a `repo_id` column everywhere, which makes deletion and locking shared problems.

### Learning progress holds the submitted answer
- **Decision:** `learning_progress.data_json` stores the answer and the interview category. Status is `not_started`, `in_progress`, `completed`, `correct`, `incorrect` or `rated`.
- **Rejected:** a table per exercise type.

## Importing and Git

### Full clone first, blobless as the fallback
- **Deviation:** SPEC §5.2 clones with `--filter=blob:none`.
- **Problem (B1):** reading history with line counts then fetches every old file version from the remote in batches, and ran into the 120 s timeout on every URL import.
- **Decision:** make a full clone and watch it while it downloads. It stops at the size limit or after 60% of the clone timeout and is then retried as a blobless clone.
- **Blobless history:** commits and paths come from tree objects alone, with exact renames and no line counts. `line_counts_complete` is `false` and the job records a warning.
- **No network for reads:** every Git command except clone and fetch runs with `GIT_NO_LAZY_FETCH=1` and no allowed protocol.
- **Measured** on pallets/flask (*unverified*): blobless 3.74 s and 5.2 MB; full 4.39 s and 14 MB; full history log of 3,832 commits 0.54 s.
- **Rejected:** a shallow clone (no history), and blobless with a longer timeout (a network dependency in every refresh).

### Git sandbox
- **Decision:** one function, `codeatlas/gitinfo/runner.py`, starts Git. It uses the SPEC §5.2 flags and also sets `log.showSignature=false`, `gpg.program`, `gpg.ssh.program` and `gpg.x509.program` to `false`, and `core.pager=cat`.
- **Why:** `tests/test_security.py` found that `log.showSignature=true` with `gpg.program=<script>` in a repository's own config ran that script on a signed commit. Only local imports were exposed, because a clone does not copy the remote's config.
- **Hard timeout:** Git runs in its own process group and the whole group is killed. Killing only `git` left `git-remote-https` holding the pipes.
- **Output limit (F03):** output is read as it arrives and is limited to 128 MB.
- **Runners:** `evals/common.py` keeps its own copy of the flags, because the runners use only the installed CLI. `tests/test_repo_rules.py` fails if the lists differ.
- **Rejected:** a Git library, which would be a second implementation of untrusted-format parsing with its own config handling.

### Non-Git directories
- **Decision:** they can be imported. `capabilities.git` is `false` with a `git_reason`, and `/git/*` answers 409 `not-a-git-repository`.
- **Rejected:** requiring Git, which would exclude downloaded archives.

### Git history
- **Decision:** one pass of `git log --no-merges -M --raw --numstat -z`, with `GIT_OPTIONAL_LOCKS=0` so a local repository's index is never rewritten.
- **Hotspot window:** the 12 months end at the **latest commit**, not at today's date, so results for one history are stable.
- **Window (F05):** history is always the latest `git_max_commits` commits, as in a new import. A refresh compares the stored commits with Git's own list, drops older ones, and reads everything again if commits are missing.
- **Limits:** 200,000 changed files or 512 MB of log. Beyond that the newest commits are kept, a job error says how many, and `history_truncated` is true.
- **Failed read (F11):** the old history stays visible and `git_reason` names the last commit it covers.
- **Evidence:** `tests/test_git.py` indexes a repository whose own config sets hooks, fsmonitor, pager, `sshCommand`, diff and filter drivers. None runs, and the tree is byte-identical afterwards.
- **Rejected:** one `git log` per file, which starts a process for every file.

### Refreshing a clone
- **Decision (F04, F09):** the size limit also covers fetches, and a download over the limit is removed again. The clone always ends on the fetched commit: it is reset if upstream was rewritten *or moved back*.
- **Rejected:** `merge --ff-only`, which succeeds without doing anything when upstream moved back.

### Git insights for unknown paths
- **Decision:** `/git/history` and `/git/cochange` answer `404 path-not-found` for a path that is neither indexed nor in the recorded history. Deleted and renamed files still work.
- **Rejected:** an empty 200, which reads as "this file has no history".

## Indexing pipeline

### One write transaction per index run
- **Problem (I01):** each step was committed on its own. An interrupted run could store a file's new hash without its symbols, and later refreshes saw the file as unchanged.
- **Decision:** everything that only reads (discover, parse, `git log`) comes first. One `BEGIN IMMEDIATE` transaction then invalidates, stores, resolves, chunks and publishes the new revision. A failed or killed run leaves the old index as it was, and readers see the old or the new index, never a mixture.
- **Phase order:** `discover, parse, git, resolve, analyze, chunk, embed`. Git comes before the transaction so that a slow log does not hold the write lock.
- **Cost:** other writers to the same `index.db` (learning progress, saved answers, the AI cache) wait while it runs, up to 60 s.
- **Rejected:** per-step commits with a repair pass, which has to recognise every possible half-finished state.

### Which files are resolved again
- **Problem:** SPEC §9.2 re-resolves changed files, files with edges into them, and files with unresolved names. That misses a re-export chain, a `tsconfig` path or a Go package that gains a file.
- **Decision:** every lookup into repository-wide state is recorded as a key, such as `file:12`, `name:helper`, `path:src/a.ts`, `pymod:app.core` or `gopkg:<import path>`, stored as a 64-bit hash (migration `0002_resolve_deps.sql`). The set is the changed files, the files whose recorded keys intersect the old or new keys of the changed files, and SPEC's two sets.
- **Collisions** cause extra work, never a missed file.
- **Global passes:** `tests`, `routes_to` and endpoint edges are recomputed on every run, which is cheap.
- **Evidence:** `tests/test_incremental.py` applies seeded sequences of edits, additions, deletions, renames and moves, and after each refresh compares the index with a fresh full build.
- **Rejected:** re-resolving every file on each refresh (correct, but slow).

### Index format number
- **Decision:** `meta.index_format` is `4`. An index with another format is rebuilt in full once, at its next refresh; embeddings of unchanged chunks are kept.
- **Why 4:** two review branches both used 3, for different contents (redacted provider text, and new resolver facts). Format 4 stands for both together. Indexes from before the single transaction have no number and may have lost symbols.
- **Rejected:** converting old facts, which do not contain the new information.

### One failing file never fails the index
- **Decision:** an unexpected exception while parsing, resolving or chunking one file is caught for that file. It becomes `partial` with `parse_error` = `<phase>: <Exception>: <message>`, redacted and cut to 300 characters, and the run continues.
- **Retry:** such a file is processed again at the next refresh even if it did not change. Deterministic partial results, such as a syntax error, are not.
- **Evidence:** `tests/test_jobs.py::test_file_exception_leaves_rest_indexed`.
- **Rejected:** failing the run, which is what made one cycle in Flask block the whole import (I1 in ISSUES).

### Parsing only in supervised processes
- **Problem (I03, R11):** small refreshes parsed inside the main process, where a parser stuck in native code cannot be stopped.
- **Decision:** repository text is always parsed in a worker process. The parent kills a worker 2 s after the file's time limit and starts another. A file whose worker dies is tried twice. One idle worker stays alive for 60 s, so small refreshes have no start-up cost.
- `parse_inprocess_max_files` keeps its name but now means "use a single worker up to this many files".
- If no worker can be started, the run fails and the old index stays.
- **Retries:** timeouts, crashed workers, I/O errors and files that changed while being indexed are parsed again at the next refresh. A file that always times out costs its time limit each time.
- **Rejected:** `ProcessPoolExecutor`, the first implementation. It cannot kill one stuck worker.

### One job at a time across processes
- **Problem (B3):** a CLI import ran beside the server's queue, and two imports doubled the memory.
- **Decision:** an OS file lock, `$CODEATLAS_HOME/index.lock`, is held while a job runs, by the server and the CLI. The second job stays `queued`.
- Each run also holds its own lock file. A run whose lock is free belongs to a dead process and is marked failed, so a killed CLI import needs no server restart.
- **Rejected:** a PID file (PIDs are reused) and a lock row in the database (it survives a crash).

### Terminal job state is one transaction
- **Problem:** the run was recorded as finished before the repository row was. The event stream could publish `done` while a refetch still showed `indexing`.
- **Decision:** `app_store.finish_run` writes both rows in one transaction, on success and on failure.
- **Evidence:** `tests/test_jobs.py`.
- **Rejected:** a delay or a refetch loop in the client.

### Embedding runs last
- **Problem (B9):** a first import was unusable until all embeddings were computed.
- **Decision:** the repository is published as `ready` before embedding starts. The job continues with `embed` progress, one commit per batch. If that phase is interrupted, the run fails but the repository stays `ready`.
- **UI:** progress is shown in the status bar and on Overview, Search and Ask, so partial results are not mistaken for complete ones.
- **Rejected:** a separate embedding job, which would need its own lifecycle and ordering rules.

### Indexing memory
- **Problem (I2):** the server was killed for using too much memory while it indexed two repositories. Attention memory grows with the square of the input length, and the embedding model accepts 8,192 tokens.
- **Decision:**
  - **Tokens per chunk:** truncated at `CODEATLAS_EMBED_MAX_TOKENS` = 512. The embedded text starts with the path and qualified name, so only the tail of a long chunk is lost; keyword search covers the full text. A model whose tokenizer cannot be capped is refused.
  - **Model batch:** one chunk per onnxruntime call. There is no padding to the longest input.
  - **Database batch:** `CODEATLAS_EMBED_BATCH_SIZE` = 16 chunks are read, embedded and committed together.
  - **Threads:** `CODEATLAS_EMBED_THREADS` = 0 means `min(8, cpu_count)`.
  - **Arena:** onnxruntime's CPU memory arena is off; with it, the largest batch's buffers stayed resident.
  - **Parse workers:** `CODEATLAS_PARSE_WORKERS` = 0 means `max(1, min(cpu_count − 1, 6))`. **Deviation** from SPEC §6.1.
  - **Facts** are released once stored, and the global index after chunking.
- **Rejected:** splitting a long chunk into several vectors (it changes SPEC §10.3's chunk-to-vector model), and batches of 2 to 8 (more memory, and slower on real chunks).
- **Budget test:** `tests/test_memory_budget.py` (`slow`) imports a generated 2,000-file repository with the real model and asserts a peak RSS of at most 1,536 MB for the indexing process and 2,048 MB including workers.
- **Traceable figures** are in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md#indexing). The measurements that led to these defaults are *unverified* (T07), from a 22-thread, 14.5 GB machine:

| *Unverified* observation | Before | After |
| --- | --- | --- |
| Flask, parse workers | 1,283 MB (21 workers) | 399 MB (6 workers) |
| Flask, embed phase | killed at a 5 GB cap | 1,168 MB, 253 s |
| 512-token inputs per model call | 1.5–1.6 GB (2, 4 or 8) | 991 MB (1) |
| Flask's chunks, batch of 8 against 1 | 519 s | 253 s |
| Seconds per batch with 4, 8, 16 threads | | 7.0, 5.7, 5.5 |
| Budget test (9,310 chunks) | | 1,077 MB process, 1,095 MB total, 6 min 41 s |

### Peak memory of a job
- **Decision (I11):** `peak_rss_mb` is the sampled peak (every 0.2 s) of the main process during that job. The peak of the whole process tree is stored separately where `/proc` exists.
- **Rejected:** `getrusage`, whose value is the maximum over the life of the server. macOS still uses it, because there is no `/proc`.

### Reading files
- **Decision (F01, F02, I08):** all reads go through `RootReader`, which opens every path component relative to its parent's descriptor with `O_NOFOLLOW`. Replacing a directory by a symlink at any moment makes the read fail; it cannot redirect it.
- **Replaced root:** if a component of a local import's stored path has become a symlink, the refresh fails. A different *real* directory is accepted, because deleting and cloning a checkout again is normal.
- **Files over a limit** are read only as far as classification needs. They have an empty `sha256` and are compared by size. `.gitignore` files are read up to 256 KB and 5,000 rules.
- Parsers and the chunker refuse content whose hash is not the one discovery recorded.
- **Rejected:** `realpath` followed by `open`, which leaves a moment between check and use.

### Invalid Unicode
- **Decision (R03):** file names that are not UTF-8 are rejected and reported. Lone surrogates in extracted data are replaced by U+FFFD and the file becomes `partial`. A savepoint limits a rejected insert to one file.
- **Rejected:** `surrogateescape` throughout, which moves the failure to SQLite and JSON.

### Chunks of symbols that share a line
- **Decision (I06):** symbols with the same line range are cut to their columns, and the shared lines are stored once as module-level text. If the symbol chunks of a file exceed three times its size plus 4 KB, the whole file is windowed without symbols.
- **Why:** a minified file with many functions on one line stored that line once per function.
- **Rejected:** skipping such files, which makes them unsearchable.

### Source that changed after indexing
- **Decision (I10):** the file endpoint returns the current text with its own hash, no outline, `parse_status: partial` and a `parse_error` that asks for a refresh. Definition lookups return no candidates and say why.
- **Rejected:** old line numbers on new text, and a new field (these existing ones are enough).

### Deleting a repository
- **Decision (I07):** the check for jobs, the deletion and the move of the data to `<home>/trash` are one transaction. Files are deleted afterwards. If that fails, the answer is `500 cleanup-failed`, the repository is gone from the list, and the next deletion tries again.
- **Rejected:** deleting the files first, which can leave a listed repository without data.

## Parsing

### tree-sitter for all languages, `ast` for Python
- **Decision:** `tree-sitter` with `tree-sitter-language-pack` pinned `<0.14`, the line that bundles compiled grammars and loads them offline. Queries are in `codeatlas/parsing/queries/`.
- **Python** uses the standard `ast`. On a syntax error the file falls back to tree-sitter and is `partial`, with the error line.
- **Rust macros:** tree-sitter keeps macro arguments as flat tokens, so calls inside `println!(...)` are recovered from the token sequence.
- **Kotlin:** the grammar reports an error for bodiless interface functions. Those files are `partial`, but their symbols are extracted.
- **Rejected:** language servers and anything that runs build scripts. They execute repository code (CLAUDE.md §3).

## Symbol resolution

The rule behind this chapter is SPEC §6.4: what the code does not settle is `unresolved` with a reason, never an arbitrary `confirmed` edge.

### Edge confidence rules
- **`confirmed`:** resolved through scopes and imports to a single definition, such as `self.m()` through the MRO, `super()`, a module-qualified call, `new X()` or a same-package function.
- **`inferred`:** a receiver whose type is guessed from a local constructor call; a method matched by name to the only method of that name; C/C++ calls to functions declared in an included header; Go, Java, Kotlin and Rust method calls on values.
- **`unresolved`, always with a reason:** dynamic access (`getattr`, `eval`, computed callees), ambiguous names with their candidates, and imports of missing repository modules.
- **No edge:** a call on a receiver of unknown type when no method in the repository has that name, such as `json.dumps` or `t.Fatal`.
- **Rejected:** recording every unknown call as `unresolved`. On this repository that was 1,757 edges (*unverified*), almost all to the standard library.

### Resolution through import cycles
- **Problem (I1):** importing pallets/flask failed with `RecursionError`. Bindings were computed per file and memoized, and a re-export lookup started a new path inside that computation, so mutual re-exports recursed without end.
- **Decision:** names are resolved one at a time. Python and TS/JS lookups carry the visited `(file, name)` path through re-exports and star imports. `Lookup.memo` marks a key as in progress; re-entering it returns the caller's fallback, `unresolved` with reason `import cycle`.
- **Order-independent:** only results computed from a fresh path are memoized, so the answer does not depend on which file asked first.
- **Evidence:** `test_python_package_import_cycles`, `test_typescript_and_javascript_export_cycles` and `test_memo_recursion_and_exception_cleanup` in `tests/test_resolve.py`.
- **Rejected:** a higher recursion limit, and a depth limit alone (a correct long chain would fail).

### Python absolute imports
- **Problem (B2):** `import typing` inside Flask resolved to `flask/typing.py`.
- **Decision:** an import root is never itself a package directory, except the repository root. A standard-library name resolves to the standard library, unless the repository has a package of that name at an import root.
- **Rejected:** trying the sibling module first, which is Python 2 behaviour.

### Python scopes
- **Decision (R01):** a name is looked up in the innermost scope that binds it, by definition, import, parameter or assignment. Class scopes are skipped from inside methods, and `global` names belong to the module.
- **Local values** hide outer definitions. A call to one is `unresolved`, even if a unique function of that name exists elsewhere. This loses some guesses that were right, such as pytest fixtures passed as parameters.
- **Several bindings in one scope:** imports that lead to different places are `unresolved` with candidates. An import or definition that the same function also assigns is `inferred`.
- **A module that defines and imports one name:** the later statement counts. A `def` or `class` in the first column after the import is `confirmed`. A later import is `inferred`, because it may be conditional. If the order does not decide, the module's own definition is `inferred`.
- **Files with syntax errors:** calls and base classes are at most `inferred`, because parameters of a broken `def` can be missing from the tree.
- **Rejected:** matching any unique name in the repository, which produced confirmed edges to the wrong function.

### Python method resolution order
- **Decision (R04):** inherited methods are looked up in C3 order, also for `super()`. A base outside the repository keeps its place and may define any method, so classes after it are `inferred`. If no consistent order exists, all inherited methods are `inferred`.
- **Rejected:** depth-first search, which is wrong for diamond inheritance.

### CommonJS
- **Decision (R02):** `const lib = require("./lib")` means what `module.exports` is. Followed are `module.exports = name`, `= { ... }`, `= require(...)`, `exports.name = ...`, chained assignments, destructuring and `require("./lib").run()`.
- A `require` binds only in the function or module that contains it. A value without a name (`exports.a = make()`) is `unresolved` when called.
- If `require` finds a `.d.ts` with a `.js` beside it, the `.js` is used, because that is what runs. ES imports still prefer the types.
- **Rejected:** treating `require` as a namespace import, which misses `module.exports = fn`.

### Conflicting star exports
- **Decision (R05):** a name that two `export *` provide is `unresolved` with both candidates, unless both lead to one definition. The module's own export wins, as in ECMAScript.
- **Rejected:** the first match.

### Go package names
- **Decision (R06):** an import without an alias binds the name in the package clause. `_test.go` files do not count. For packages outside the repository, a version suffix (`/v2`, `.v3`) is skipped when the name is assumed.
- **Rejected:** the last part of the import path, which is wrong for versioned and renamed packages.

### Java and Kotlin overloads
- **Decision (R07):** candidates come from the class and its superclasses, less the overridden ones, and are filtered by argument count, including varargs, defaults and trailing lambdas. More than one left is `unresolved`; none left is `unresolved` with "no overload fits".
- **Rejected:** comparing argument types, which needs a type checker and the classpath.

### Rust crates
- **Decision (R08):** `src/lib.rs` and `src/main.rs` are different crates with the same module path. `crate::` means the root that declares the file's module; if both do, the path is `unresolved`. `src/bin/*`, tests, examples, benches and `build.rs` are crates of their own.
- Several definitions of one path, usually `#[cfg]` variants, are `unresolved`. Rust calls are at most `inferred`, as SPEC §6.4 says.
- **Rejected:** rust-analyzer, which runs build scripts, and evaluating `cfg`, which needs the build configuration.

### C and C++ includes
- **Decision (R09):** `#include <...>` is always external, as SPEC §6.4 says. In a repository that includes its own headers that way, those includes and the calls through them are missing.
- A name is a candidate only if the file can refer to it: in a header it includes, also indirectly, or not `static` in a source file.
- **Rejected:** guessing include paths without the build system.

### HTTP endpoints
- **Decision (R10):** `x.get("/path", handler)` is an endpoint only if `x` is a router by evidence (created by or imported from a known framework, or named like one) and there is a handler argument. Requests by HTTP clients are not endpoints.
- The function that contains a registration is not reported as its handler. A handler name binds to the only function of that name in the file; for `users.list`, the only method `list` is `inferred`; several are `unresolved`.
- **Rejected:** any `.get(string, …)` call, which reported HTTP clients and caches.

## Graph, impact and architecture

### NetworkX in memory, built from SQLite
- **Decision:** graphs are built from the edge table and cached. PageRank uses scipy. Betweenness is exact up to 2,000 nodes and sampled above (k=200, seed 0), and the API says `betweenness_sampled`.
- **Rejected:** a graph database (a server to run for data that fits in memory) and recursive SQL (no centrality or cycle algorithms).

### Impact score
- **Decision:** `confidence_weight × 0.7^(depth−1) × edge_type_weight`.
  - Confidence: confirmed 1.0, inferred 0.6, unresolved 0.2.
  - Edge type: calls and `routes_to` 1.0, inherits and implements 0.9, imports 0.8, references 0.7, tests, `depends_on` and defines 0.5.
- The weights are judgements, not fitted values. They order results and never remove one.
- Co-change is reported beside the result and never changes the dependency set.
- **Rejected:** mixing co-change into the score, which hides the difference between "depends on" and "was edited together".

### Impact and call graphs around cycles
- **Decision (G01, G02):** the file that contains the target symbol is left out of import cycles that lead back to it. It still counts if its own module-level code depends on the symbol.
- `/callgraph` returns a tree: one edge per node, the call that first reached it. Recursive and repeated calls are not included.
- **Rejected:** enumerating every path, which repeated without end in an ordinary two-file cycle.

### Architecture from directories
- **Decision:** subsystems are directory prefixes `group_depth` levels deep; groups of fewer than 3 files merge into their parent. Layer hints come from directory names and are returned as evidence. The order is shared < persistence < integration < domain < interface. A lower layer importing a higher one is an observation, never an error.
- The graph and the summary use the same grouping depth. Changing it clears the focus.
- **Rejected:** community detection. Its groups have no names and change with small edits.

### Cache keys and budgets
- **Decision (I02, I05, G03):** every index has a random `meta.index_generation`, which is part of every graph and vector cache key and file name. Paths, revisions and row ids repeat after a delete and reimport.
- **Budgets,** least recently used out first: graphs 512 MB (estimated at 1,500 bytes per node or edge), vectors 512 MB and 16 matrices, two local models.
- Concurrent requests wait for one load.
- **Rejected:** keys of path and revision, which returned the vectors of a deleted repository.

## Search and retrieval

### SQLite FTS5 for keywords
- **Decision:** bm25 with column weights text 1.0, path 2.0, identifiers 1.5. Every query word is quoted, so no FTS syntax reaches SQLite, and the last word is a prefix. Chunks with the query words as whole identifiers rank first. Path matches come before chunks.
- **Symbols:** exact > prefix > trigram substring > subsequence. A match in the name ranks above one only in the qualified name. Exported symbols get +0.2 and PageRank +0.5 × its normalized value.
- **Rejected:** Elasticsearch or Tantivy, a second store to keep consistent with the index.

### Local embeddings and exact cosine search
- **Decision:** fastembed with `jinaai/jina-embeddings-v2-base-code`, downloaded on first use to `$CODEATLAS_HOME/models`. The fallback is `BAAI/bge-small-en-v1.5`. Vectors are compared by exact cosine in NumPy; matrices above 256 MB are memory-mapped, streamed to a temporary file and renamed when complete.
- Only missing `(content_hash, model)` pairs are embedded, and vectors no chunk refers to are removed.
- Secret-like files are never embedded.
- **Failure is not fatal:** a model that cannot be loaded becomes a job error, and semantic modes report the reason. `CODEATLAS_EMBEDDINGS=off` skips the phase. An explicit semantic request then answers 200 with no items and a `notice`.
- **Tests** use a deterministic hashing embedder; one `slow` test runs the real model.
- **Rejected:** a vector database or approximate index. The largest repository measured has 53,119 vectors, which exact search handles.
- **Not decided by measurement:** B9 left the model choice to Step 7, but only the shipped model was measured.

### Hybrid ranking
- **Decision:** RRF with k=60 over the keyword, semantic and symbol rankings, 200 candidates per signal, fused per chunk. `hybrid_graph` adds the 1-hop `imports` and `calls` neighbours of the top 5 at 0.5 × the parent's score, at most 40 per seed. A PageRank prior adds 0.002 × its normalized value.
- None of these numbers was tuned.
- **Rejected:** a weighted sum of scores. bm25 and cosine have different scales, and the weights would need tuning data.

### Default search mode
- **Decision:** `search.default_mode` is `semantic`. SPEC §10.4 makes the winner on the dev split the default.

| Mode | File MRR | File Recall@10 | Symbol MRR | Symbol Recall@10 | Mean of the four |
| --- | ---: | ---: | ---: | ---: | ---: |
| keyword | 0.220 | 0.450 | 0.065 | 0.138 | 0.218 |
| **semantic** | 0.540 | 0.825 | 0.310 | 0.592 | **0.567** |
| hybrid | 0.498 | 0.800 | 0.268 | 0.421 | 0.497 |
| hybrid_graph | 0.483 | 0.775 | 0.254 | 0.412 | 0.481 |

- **Source:** [retrieval-dev.json](../benchmarks/results/retrieval-dev.json), 40 questions on 4 repositories.
- **Rule, written down before the run:** the highest mean. Within 0.005 is a tie, and the simpler mode wins.
- **Limit:** the questions are whole English sentences. Queries of an identifier or a few words were not measured.
- **Without embeddings** the API and the search page fall back to keyword search and say so.
- **Before Step 7** the default was `keyword`, because there were no numbers.
- **Rejected:** `hybrid_graph`, which the early UI fixtures assumed. It ranked third.

### Ask keeps `hybrid_graph`
- **Decision:** Ask retrieves with `hybrid_graph` (SPEC §11.4, confirmed by the owner). `AskRequest.mode` overrides it, and `symbol` then uses symbol retrieval alone (G05).
- **Why:** the dev comparison measured search ranking, not answer quality.
- **Rejected for now:** `semantic`. Whether it gives better answers was not measured.

### Partial semantic coverage
- **Decision (I09):** `semantic_reason` can be set while `semantic_search` is true: the vectors do not cover all chunks, and why. Counts are in `meta.embedding_coverage`, for the model that searches use.
- **Rejected:** hiding semantic search until it is complete.

### Filters and paging
- **Decision (G04, G07–G10):** all modes use the same case-sensitive shell glob over the full relative path, and an asterisk can span separators. Symbol totals include fuzzy matches on every page, and the secret filter applies before ranking and counting. Keyword ranking streams candidates and builds snippets only for the visible page.
- The mode is captured when a search is submitted (A09). A later settings change cannot send an earlier local query to a provider.
- Results report the signals that were really used and the embedding model behind a semantic one.
- **Rejected:** filtering after ranking, which makes totals and pages wrong.

## AI layer

### Optional AI content is generated on request
- **Decision:** `GET` overview, architecture, learning and interview accept `ai=true`. `ai_status` is `not_requested`, `ready`, `no_consent`, `no_provider`, `insufficient_evidence`, `quota_exhausted` or `error`. Stage walkthroughs use `POST /explain` with `stage_id`.
- **Why:** every page works without AI, and no page load spends quota.
- **Rejected:** one endpoint per AI artefact.

### AI is off until a provider is chosen
- **Decision:** `ai.provider` defaults to `null`. `SettingsUpdate.ai.disable_provider: true` clears it and takes precedence over `provider`.
- **Why a switch:** an omitted or null field means "unchanged" in a partial update.
- **Rejected:** choosing the first provider that has a key.

### Keys from the environment or the OS keyring
- **Decision:** no endpoint sets a key. They come from `GEMINI_API_KEY`, `GROQ_API_KEY` or the keyring. The API reports only `configured` and `key_source`.
- **Rejected:** a key field in Settings. Keys never cross HTTP.

### Mock provider
- **Decision:** selectable only with `CODEATLAS_MOCK_PROVIDER=1`. Otherwise settings reject it with 422 and `/providers` does not list it, so canned answers never reach normal use.
- **Rejected:** recorded provider responses, which go stale.

### Provider client and retries
- **Decision:** a small in-house loop. It retries 429 and 5xx up to `ai.max_retries` and honours Retry-After up to 60 s, otherwise with exponential backoff and jitter. A used-up quota is reported immediately. A stream is retried only before its first chunk.
- **Invalid output:** one repair attempt with the parse error, then `502 ai-invalid-output`. Groq's `json_validate_failed` takes the same path.
- **Groq** gets JSON mode plus the schema in the prompt; Pydantic validates the result.
- **Streaming** uses synchronous generators in the threadpool (**deviation** from the §11.1 signature). The Gemini client stays open until the stream ends or is cancelled.
- **Usage:** every request, cached or not, is one `ai_usage` row, with citation counts in `validation_json`.
- **Log:** retries are logged at INFO, which `codeatlas serve` does not show.
- **Rejected:** tenacity, which cannot classify SDK errors and wrap streams without as much code again.

### AI cache key
- **Decision:** SHA-256 of provider, model, template version, level with question or artefact id, and the ordered chunk hashes. Artefacts include the index revision, and Ask includes graph evidence and excerpt locations (G06).
- **Rejected:** a time limit, which keeps wrong answers after a change and drops right ones without one.

### Context budgets
- **Lookup:** `ai.context_token_budgets["<provider>/<model>"]`, then `["<provider>"]`, then `context_token_budget` (12,000). 0 means "no limit of its own".
- **Groq default:** 5,000. Its free tier allowed 8,000 tokens per minute for the offered models, prompt and answer together, and answered 413 above that (B4).
- **Two estimates (A08):** excerpts are selected at 4 characters per token. The assembled request, including the schema, is then checked at 3 UTF-8 bytes per token, because numbered code has more tokens than prose. Live comparison at 4 characters per token (*unverified*): 2,752 estimated against 3,603 counted by Groq, and 1,275 against 1,600 by Gemini.
- **Trimming:** the least relevant excerpts go first. After a 413 the request is sent again with fewer, at most twice, using the limit in the provider's message. Ask repeats its `context` event, so the listed context is what the model saw.
- **Otherwise:** `413 ai-request-too-large`, naming the limit and what to do.
- **Rejected:** an exact tokenizer. None is available locally for these models.

### Provider errors
- **Decision (B5, B6):** each status has its own problem type and advice. The provider's message is added on one line of at most 300 characters, after secrets and the key are removed. `AiStatus` has no rate-limit value, so a 429 maps to `error` or `quota_exhausted` and the problem type carries the detail.
- **Two schema faults found this way:** inlining the JSON schema removed the property *named* `title` as if it were the keyword, so Gemini refused every overview request. Later, nested length limits on citation lists made Gemini answer "too many states for serving"; those limits are now checked only on the answer.
- **Rejected:** one generic message, which hid both faults.

### Model choices
- **Defaults:** `gemini-3.5-flash-lite` for answers and `gemini-3.1-flash-lite` for fast requests; Groq `openai/gpt-oss-120b` and `openai/gpt-oss-20b`. The answer model also does repairs; the fast-model preference has no effect (A13) and stays in the API for compatibility. ([Gemini](https://aistudio.google.com/docs/deprecations) and [Groq](https://console.groq.com/docs/deprecations) list deprecations.)
- **List (B7):** `GET /providers` offers the curated free-tier list reduced to what the provider's API lists for the key, plus the models in use. Lookups take at most 5 s and are cached for an hour (failures for a minute). Otherwise the curated list is returned with `models_source: "static"`.
- **Rejected:** every model the API lists, many of which are paid or cannot answer questions.

### Excerpts are untrusted data
- **Decision:** excerpts are line-numbered, redacted and wrapped in `<repository_excerpt id= path= lines=>` blocks. Attributes are escaped and closing tags inside the text are defused. The system prompt calls them untrusted data, and repository facts outside excerpts carry the same label.
- **Output:** images, links that are not http(s) and unknown `[Cn]` references are removed from AI Markdown.
- **Rejected:** trusting the prompt alone. The answer is also validated and rendered as inert text.

### Citation validation
- **Decision (§11.5; A06, A07, A10, A12):**
  - a claim with an unknown citation id is `unsupported`; valid links remain
  - ranges are clamped, and narrowed to the cited identifiers
  - a claim that names an identifier missing from the cited lines is `weakly_supported`
  - a repository claim without a citation is `unverified`
  - if no claim survives, or the model says so, the answer is "insufficient evidence"
- Interpretation items without a valid citation are `possible`, never `likely`. The model's summary is labelled "unchecked".
- **Limit:** this shows that the cited text exists and was given to the model, not that the claim is true.
- **Rejected:** a second model as the judge on each answer. It costs quota and is no proof either.

### Saved answers carry a server proof
- **Decision (A14):** saving an Ask answer uses a proof issued by the server and bound to the import, question and validated answer. Other submissions are kept as unverified text without citations.
- **Rejected:** trusting the client, which could store an answer marked as validated.

## Consent and privacy

### Consent per repository and provider
- **Decision (B8):** one row per repository and provider (`repo_consents`), with model and time. Switching back does not ask again. `RepoDetail.ai_consent` means consent for the active provider; `ai_consent_status` has the details. Revoking with a provider removes that grant, without one all of them.
- **Status codes:** Ask and interview grading answer 503 (no provider) or 403 (no consent); the other features report the same in `ai_status` with 200.
- **Notice (B11):** the dialog shows how the provider may use the data, and consent cannot be given before it has loaded.
- **Rejected:** one global switch. Repositories differ in how private they are.

### Consent is checked when data is sent
- **Decision (A02):** generation, retries, repairs and embedding batches read the current grant and provider at dispatch. A request in flight can finish. The Gemini SDK makes one attempt, so CodeAtlas can check before its own retries.
- **Rejected:** a check at the start of a job, which kept sending after consent was revoked.

### Gemini embeddings need their own grant
- **Decision (A01):** a separate grant for the configured embedding model and repository covers bulk indexing and semantic queries. Switching to local embeddings, changing the model or disabling AI gates it immediately. Older repositories start without it.
- Requests distinguish queries and documents. Gemini Embedding 2 uses text prefixes and separate content objects ([documentation](https://ai.google.dev/gemini-api/docs/embeddings#task-types)).
- **Rejected:** reusing the Ask grant. Ask sends selected excerpts; indexing sends every chunk.

### Secrets
- **Decision (A03–A05, L01):** secret-like files are left out of provider evidence, graph facts and embeddings. The only exception is the exact name `.env.example`. The whole file is redacted before it is cut into chunks, which keeps line numbers and catches secrets that cross a boundary. Questions, graph metadata, interview facts and repair payloads are redacted too.
- Local keyword search keeps the indexed text.
- **Rejected:** redacting each chunk, which misses a key split over two windows.

## Overview, learning, interview and export

### Facts from manifests and imports
- **Decision:** frameworks come from a curated list matched against manifests, imports and endpoint detectors. README, Makefile and manifests are read as text, never executed. Their hash is checked first; changed files are reported and their line numbers omitted.
- Endpoint and entry declarations link to an indexed target where there is one, and are described as static evidence, not as runtime entry points (L04). npm dependency scopes are kept, and interview answers distinguish an import from a declared dependency (L05).
- "Central" lists leave out secret-like, configuration and Basic-tier files.
- **Rejected:** asking a model for the stack.

### Reading order
- **Decision:** entry points first, then subsystems in the order of the condensed dependency graph, those that depend on others first. Within a subsystem, files follow PageRank.
- **Rejected:** alphabetical order, and dependencies first (bottom-up), which starts with utilities.

### Answer keys stay on the server
- **Decision:** quiz ids encode their subject, such as `quiz:calls:12`. Question and key are recomputed from the graph when an answer is checked. AI quiz ids bind grading to the current question, key and cache generation (L03).
- **`predict_impact`** scores the Jaccard overlap with the direct importers and is correct only on an exact match. Unknown entries count as mistakes (L02). It is offered only when the full answer fits the 50-entry limit.
- **Rejected:** sending the key with the question.

### Progress fields
- **Decision:** `LearningResponse.item_progress` is a map from item id to progress; unanswered items are absent. `POST /learning/progress` accepts `answer` and returns `correct`, `expected` and evidence.
- **Rejected:** a field on each item, which would change the export payloads that embed them.

### Interview bank
- **Decision:** one templated question per category (16). A category without evidence says "Not established by the code" and is not sent to the AI. A weak area has an average self-rating of at most 3; at most 3 are shown.
- **Rejected:** generated questions only, which need AI and have no evidence when it is off.

### Exports
- **Decision:** JSON is an envelope `{kind, schema_version, repo_id, repo_name, commit, generated_at, codeatlas_version, payload}` whose payload is the matching `GET` response. Markdown exists for every kind except `normalized`, the dump of symbols and edges that the evaluations use.
- Exports never call a provider; AI content is included only if cached. Untrusted text is escaped, link syntax is neutralised, and a code fence is longer than any fence inside it (L06). Markdown keeps quiz citations, call-edge locations and the insufficient-evidence status (L07). Citations are `path:start-end@commit`. The dependency export has a Mermaid diagram of the top 30 files by PageRank.
- **Rejected:** a separate export model, which would drift from the API.

## Server, sessions and API

### Local session with two credentials
- **Decision (F07, F12):** `codeatlas serve` prints a URL with a token that is new for every process. Opening it sets a per-instance HttpOnly, SameSite=Strict cookie and returns a second credential in the URL fragment. The app moves it to session storage, clears the fragment and sends it as a header. The OpenAPI document is behind the same gate.
- **Why two:** cookies are shared between ports on one host, so another local server could otherwise use the session.
- **Rejected:** no authentication on localhost. Any web page can send requests there.

### Host validation and no CORS
- **Decision (F13):** a single `Host` header must name a loopback host; anything else gets 400. There are no CORS headers. Every response carries `X-Content-Type-Options: nosniff`. A non-loopback `--host` needs `--i-understand-network-exposure`.
- **Why:** this stops DNS rebinding.
- **Rejected:** a check of `Origin` alone, which is missing on some requests.

### Problem JSON for every error
- **Decision:** RFC 7807 `application/problem+json` with a readable `detail`. Validation errors name the location and never echo input values. `ImportProblem` adds `routes` for Codespace URLs and `repo_id` for duplicates.
- **Rejected:** framework default errors, which echo input.

### Server-sent events
- **Decision:** `event: <type>` and `data: <json>`, where the JSON has the same `type`. `JobEvent` and `AskEvent` are in OpenAPI, so their TypeScript types are generated. Ask is a `POST` read with fetch, because `EventSource` cannot POST. The job stream polls the run row every 250 ms.
- **Rejected:** WebSockets, which add a protocol for one-way data.

### Contract conventions
- **Decision:** enums are PEP 695 aliases of `Literal`, which gives them names in OpenAPI. Answer models used in requests and responses declare no defaults, which avoids split `-Input` and `-Output` schemas. Fields with defaults are required in output schemas.
- **Additive changes:** `TreeNode.file_id`, saved-answer `GET` and `DELETE`, weak areas inside `GET /interview`, and optional parameters with safe defaults (`page_size` 50, at most 200; `path`, `depth`, `limit`, `max_nodes`, `group_depth`).
- **Rejected:** hand-written TypeScript types.

### CLI semantics
- **Decision:** `import` registers and indexes, `index` forces a full rebuild, and `refresh` is incremental.
- **Rejected:** one command with flags, where a typing mistake costs a full rebuild.

### Serving the web app
- **Decision:** the built app is served from `codeatlas/server/static` with a fallback for client-side routes. Without a build, `/` answers 503 and says to run `make build`.
- **Rejected:** committing the build output.

## Frontend and tooling

### Mocks never reach the real app
- **Decision:** MSW runs only in Vitest, `make dev-mock` and Playwright's `mock` project.
- **Rejected:** falling back to mocks per endpoint, which shows invented data beside a real repository.

### End-to-end tests
- **Decision:** Playwright has two projects. `mock` uses the Vite server on MSW. `real-backend` uses the built app on the real server with embeddings off, the mock provider, a temporary home and a fixture with two commits. Any unexpected API error fails the test.
- **Scratch directories (T01):** the run creates its own child directory, and teardown checks an ownership marker before it deletes.
- **Ports (T06):** test servers inherit a bound socket or use port 0 and announce it.
- **Update (Step 9):** a second, unused Playwright suite in `frontend/tests` was moved into `e2e/` and repaired. It had not run since AI became opt-in.
- **Rejected:** only mocked tests, which cannot find contract errors.

### Frontend toolchain
- **Linting:** oxlint with `--deny-warnings`. It is the Vite template default and fast. **Rejected:** ESLint.
- **TypeScript 5.9:** openapi-typescript needs the JavaScript compiler API, which TypeScript 7 does not ship.
- **jsdom 28:** jsdom 31 needs Node 22.22 or newer.
- **MSW 3:** its Vite plugin serves the worker only in development, so no mock code is in production builds.
- **Editor columns (R12):** CodeMirror positions are converted to zero-based Unicode code points, which is what the API uses.

### Python tooling
- **Test client:** `httpx2`, because Starlette 1.10 falls back to `httpx` only with a deprecation warning. **Rejected:** `httpx`.
- **Lint:** asserts are allowed in `codeatlas/resolve/`, where they narrow types. Tests may use seeded `random` and literal hostile paths. `tests/fixtures/` is data and is excluded from ruff and pytest.
- **Access logs (F08):** the development server runs without them, so the sign-in token is not logged.

### One source for agent rules
- **Decision:** `CLAUDE.md` and `AGENTS.md` are identical, and a test compares them.
- **Rejected:** a symlink, which some tools and Windows checkouts do not follow.

### Licence
- **Decision:** MIT, chosen by the owner before publishing. SPEC D7 first said that there was no licence yet, and a test enforced it; both now describe the MIT licence. The test checks that `LICENSE`, the README and `pyproject.toml` agree.
- **Rejected:** licence headers in every source file, because one `LICENSE` file covers the repository.

## Evaluation

### Held-out split
- **Decision:** the 20 held-out questions are run once, only with the winner on dev. The runner reads the winner from the dev report and refuses a second run. **Deviation:** SPEC §18.2 lists metrics for all four modes; they exist for dev only, so that the held-out split cannot influence the choice.
- **Rejected:** running all modes on both splits.

### Labels changed after the first run
- **Decision:** 13 call labels were changed, with reasons in [evals/README.md](../evals/README.md#label-changes-after-the-first-run). The tool already agreed with every new value, so the report scores the original and the current labels side by side.
- **Rejected:** reporting only the better score.

### Running the evaluations
- **Decision:** `codeatlas eval` and `codeatlas bench` start the runners of the source checkout; they are not in the wheel, and an installed package says so. Every report has its command, pinned inputs, environment, commit and a hash of the product source, and the runner refuses to write one without them (T07). `evals/test_evals.py` is part of `make check`.
- **Deviation from SPEC §18.3 (N=3):** Django with embeddings was measured once, because the run takes hours. Every other case has three runs.
- **Rejected:** numbers copied by hand.

## Known limitations after review

Cases that the fixes leave open. Each resolver case was reproduced on a small synthetic repository.

### Resolvers
- **Python, order of star imports:** if two `from x import *` in one scope provide the same name, the first one wins and the edge is `inferred`. Python uses the last one, so the target can be wrong.
- **Python, import and later variable of one name:** after `from a import run`, a module-level `run = other` is ignored. Calls to `run` stay `confirmed` calls to the import, which is wrong if the assignment always runs. The usual `except ImportError: run = None` is the reason why the import is preferred. Inside functions this case is `inferred`.
- **Rust, `use` inside functions:** these are merged per file. If two functions import different items under one name, the last import is used for both. The edges are `inferred`, as all Rust calls are.
- **Rust, child modules of `src/bin/*.rs`:** `mod helper;` in `src/bin/tool.rs` is not found at `src/bin/helper.rs`. The import is `unresolved`, and calls through `helper::` are missing. In `src/bin/tool/main.rs`, `mod` works, but `crate::` paths inside its child modules are `unresolved`.
- **C++ base classes:** a base class is found by its name, also if no included header declares it. Such an `inherits` edge is `inferred`.
- **TSX grammar:** valid TypeScript such as `fn<import('./x').T>()` is reported as a syntax error in `.tsx` files. The file is `partial`.

The errors on the evaluation fixtures are listed in [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md#what-is-wrong).

### Indexing and jobs
- **Writes during a refresh:** learning progress, saved answers and the AI cache share the database with the index. They wait up to 60 s for the transaction of a running refresh. If it takes longer, such a write fails with "database is locked". Reads are not blocked.
- **Replaced import root:** a different real directory at the same path is accepted and indexed under the existing repository, including its AI consent.
- **Peak memory on macOS:** without `/proc`, `peak_rss_mb` is the peak over the life of the server process, and the peak that includes the parse workers is not reported.
- **Embedding time:** on the measured laptop, a first full index with embeddings took 4 minutes for httpx and 2 h 51 min for Django. Everything else is usable meanwhile.

### Search and Ask
- **Documentation instead of code:** for questions about where or how the code does something, Ask often retrieves and cites documentation. This happened in 7 of 10 spot-checked answers, and in 4 of them documentation was the only source. The citations are valid, because the text exists, but the grounding is in the wrong kind of source. Planned, not implemented: prefer code chunks over documentation in the Ask context for such questions.
- **Generated mirrors:** generated files are recognised by a marker in the header. A committed copy without one, such as Zod's `deno/lib`, is indexed beside its source and takes up result places. Planned, not implemented: detect such mirrors as generated files.
