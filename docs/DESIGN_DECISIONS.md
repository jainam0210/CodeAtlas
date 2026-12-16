# Design decisions

This file has one section per key choice. Each section covers what was decided, why, and what was rejected. Where SPEC.md is ambiguous, the choice made is recorded here (SPEC preamble).

## Phase 0: contract interpretations

### Jobs are index runs
SPEC §15 exposes `/jobs/{id}`, but §4 has no jobs table.

- **Decision:** a job is an `index_runs` row, and its id is the job id.
- **Added columns:** `index_runs` gained `phase`, `progress_json` and `errors_json`. A `clone` phase runs before `discover` for URL imports and refreshes.
- **Why:** one table, one lifecycle.
- **Rejected:** a separate jobs table that duplicates run state.

### Requested branch and repo ids
- **Requested branch:** `repos.branch` stores the branch the user asked for. It is separate from `default_branch`, which is the remote default.
- **Repo id format:** `<slug(name)>-<8 hex chars of sha256(normalized source + branch)>`, which must match `^[a-z0-9][a-z0-9-]{0,79}$`. Because the id is also a directory name, `AppConfig.repo_dir` rejects anything else.
- **Duplicate imports:** importing the same source and branch twice returns 409 with the existing `repo_id`. A unique index enforces this.

### Graph node ids
- **Format:** every graph-facing id is a string `kind:id`. The kinds are `file:12`, `symbol:345`, `external:7`, `package:<dir>`, `subsystem:<name>` and `layer:<name>`.
- **Where they appear:** the parameters `focus`, `target`, `from`, `to` and `entry`, and the response fields `GraphNode.id` and `GraphEdge.source` / `target`.
- **Why:** one id space for Cytoscape, impact and call paths.

### Lazy AI content
SPEC §15 has no endpoints for generating optional AI content. That content is:

- the overview and architecture interpretation
- AI quiz questions
- interview answers

Chosen design:

- **`ai=true` query parameter:** `GET` overview, architecture, learning and interview accept `ai=true`. Generation is cached per index revision and gated by consent.
- **`ai_status` field:** each response reports one of `not_requested`, `ready`, `no_consent`, `no_provider`, `insufficient_evidence`, `quota_exhausted` or `error`.
- **Stage walkthroughs:** a stage walkthrough is requested through `POST /explain` with `stage_id`.

Rejected: one extra endpoint per AI artefact.

### Small additive endpoints and fields
- **Saved answers:** the UI and export need to list and remove saved answers, so `GET` and `DELETE` were added under `/repos/{id}/saved-answers`.
- **Quiz and exercise checking:** `POST /learning/progress` accepts `answer` and returns `correct`, `expected` and evidence. No new endpoint.
- **Weak areas:** the weak-areas view is a field of `GET /interview`.
- **Other parameters:** these are optional and have safe defaults:
  - `page_size` on paginated endpoints (default 50, max 200)
  - `path` and `depth` on `/tree`
  - `limit` on metrics and git endpoints
  - `max_nodes` on impact and call graph
  - `group_depth` on architecture

### API keys
- **Decision:** there is no endpoint to set keys. Keys come only from the `GEMINI_API_KEY` / `GROQ_API_KEY` environment variables or the OS keyring. Settings and providers report only `configured` and `key_source`.
- **Why:** keys never cross HTTP.

### Non-git directories
- `RepoDetail.capabilities.git` is `false`, with a `git_reason`.
- The `/git/*` endpoints return a 409 problem (`not-a-git-repository`).

### Errors
- **Format:** every error is RFC 7807 `application/problem+json` with a user-readable `detail`. That includes validation (422, which echoes locations and messages, never input values), auth (401) and Host rejection (400).
- **Stubs:** each Phase 0 stub returns 501 with `operation` and `phase` members.
- **Import rejections:** they use `ImportProblem`, which carries `routes` for Codespace URLs and `repo_id` for duplicates.

### Export
- **JSON:** a JSON export is an envelope `{kind, schema_version, repo_id, repo_name, commit, generated_at, codeatlas_version, payload}`, discriminated on `kind`. The `payload` is the same model as the matching `GET` endpoint.
- **`kind=normalized`:** the SPEC §9.4 / evals dump of symbols and edges.
- **Markdown:** returned as `text/markdown`.

### Server-sent events
- **Wire format:** `event: <type>` followed by `data: <json>`. The JSON's `type` field equals the event name.
- **Event unions:** `JobEvent` (`phase | progress | file_error | done | failed`) and `AskEvent` (`context | delta | final | error`). They are documented in OpenAPI under `text/event-stream`, so the TypeScript types are generated.
- **Ask transport:** ask is `POST` and is read with fetch streaming, because `EventSource` cannot POST.

### Security already enforced in Phase 0
- **Host-header validation:** loopback hosts on any port are accepted. Anything else gets a 400.
- **Session cookie:** `codeatlas_session` is checked with `hmac.compare_digest` on every `/api` route.
- **No CORS.**
- **Not yet built:** exchanging `?token=` for the cookie and printing the URL arrive with `codeatlas serve` in Phase 1.
- **Why now:** this is security-critical, and it keeps contract tests honest.

### Schema details
- **CHECK constraints:** every enum column has a CHECK constraint. `tests/test_models.py` asserts that the API `Literal` types match them.
- **Cascades:** `files` deletes cascade to `file_facts`, `symbols`, `chunks`, `endpoints` and edges with that `origin_file_id`. This mirrors the invalidation in SPEC §9.2.
- **No FKs on edge endpoints:** `src_id` / `dst_id` point into different tables depending on their kind, so they carry no foreign key.
- **FTS tables:** they store their own text, with `rowid` = `chunks.id` / `symbols.id`. The indexer maintains them.
- **`learning_progress`:** gained `data_json` (the submitted answer and interview category) and a status enum: `not_started`, `in_progress`, `completed`, `correct`, `incorrect`, `rated`.
- **`git_commits`:** stores only an author hash, as SPEC §4 says names are kept "only if needed". Author counts never need names.

### Enum schemas
- **Decision:** API enums are PEP 695 `type` aliases of `Literal[...]`. That makes them named OpenAPI components, such as `components['schemas']['Confidence']` in TypeScript.
- **Shared answer models:** `Citation`, `Claim`, `ValidationStats` and `GroundedAnswer` appear in both requests and responses, so they declare no defaults. That avoids `-Input` / `-Output` schema splits.

### CLI semantics
- **Commands:**
  - `import` registers a repository and runs a full index.
  - `index` forces a full re-index.
  - `refresh` runs an incremental re-index.
- **Guard already active:** `serve --host` with a non-loopback address is refused without `--i-understand-network-exposure`.
- **Stubs:** the other commands exit with status 2 and a "not implemented yet (Phase N)" message.

## Phase 1: static analysis and indexing

### Parsing engine and grammars
- **Decision:** `tree-sitter` with `tree-sitter-language-pack`, pinned `<0.14` because that line bundles compiled grammars and loads them offline. There is one query directory per language under `codeatlas/parsing/queries/`.
- **Python:** the deep pass uses the standard-library `ast`. On a syntax error the file falls back to tree-sitter and is marked `partial`, with the error line.
- **Rust macros:** tree-sitter keeps macro arguments as flat token trees, so calls inside `println!(...)` and `format!(...)` are recovered from the token sequence (`a.b(`, `A::b(`, `b(`).
- **Kotlin:** the bundled grammar reports a syntax error for bodiless interface functions. Those files are `partial`, but their symbols are still extracted. The language matrix says so.
- **Parser pool:** a `ProcessPoolExecutor` with the spawn context and at most `2 × workers` jobs in flight. Batches of 24 files or fewer parse in-process. If a worker dies (`BrokenProcessPool`), its files become `error` and a new pool continues, up to 3 restarts. *Replaced in Step 8 by supervised workers.*
- **Rejected:** language servers and anything that runs build scripts (CLAUDE.md §3).

### Re-resolution set (SPEC §9.2)
SPEC defines R by edges into changed files and by unresolved names. That set misses some cases, for example a re-export chain, a `tsconfig` path or a Go package that gains a file.

- **Decision:** every lookup a resolver makes into repository-wide state is recorded as a key, such as `file:12`, `name:helper`, `path:src/a.ts`, `pymod:app.core` or `gopkg:<import path>`. Keys are stored as 64-bit hashes in a new, additive migration `0002_resolve_deps.sql`.
- **The set:** R = changed files, plus files whose recorded keys intersect the old or new keys of changed files, plus the SPEC's two sets.
- **Collisions:** a hash collision only causes extra re-resolution, never a missed one.
- **Test:** `tests/test_incremental.py` runs 50 seeded sequences, 4 refreshes each with 1–3 edits per refresh. The edits add, modify, delete, rename and move files. After every refresh the test compares the §9.4 dump plus files, symbol details, edge lines and metadata, chunks, endpoints, externals and FTS rows against a fresh full index. Removing the dependency term from R makes 7 tests fail.
- **Global passes:** `tests`, `routes_to` and endpoint edges are recomputed for the whole repository on every run, which is cheap.
- **Rejected:** re-resolving every file on each refresh (correct, but slow).

### Edge confidence rules (SPEC §6.4)
- **`confirmed`:** resolved through scopes and imports to a single definition. Examples: `self.m()` through the MRO, `super()`, a module-qualified call, `this.m()`, `new X()`, a same-package function.
- **`inferred`:**
  - a receiver whose type is guessed from a local constructor assignment (`order = Order(); order.save()`)
  - a method matched by name to a single repository method
  - C/C++ calls to functions declared in an included header
  - Go/Java/Kotlin/Rust method calls on values
- **`unresolved` (always with a `reason`):** dynamic access (`getattr`, `eval`, computed callees), ambiguous names with their `candidates`, and imports of missing repository modules.
- **No edge:** a call on a receiver of unknown type for which no repository method has that name. Examples are `json.dumps`, `t.Fatal`, `System.out.println` and Gradle DSL calls. The target is outside the repository, and recording it as `unresolved` would only add noise.
- **Rejected:** treating every unknown call as `unresolved`. On this repository that produced 1,757 unresolved calls, almost all of them standard library calls.

### Graph, impact and architecture
- **Graph cache:** NetworkX graphs are built from SQLite and cached per index database. The cache is keyed by `index_revision`, which each run increments.
- **Metrics:** PageRank uses scipy. Betweenness is exact up to 2,000 nodes. Above that it is sampled (k=200, seed 0) and the API says `betweenness_sampled`.
- **Impact score:** `confidence_weight × 0.7^(depth−1) × edge_type_weight`.
  - Confidence weights: confirmed 1.0, inferred 0.6, unresolved 0.2.
  - Edge-type weights: calls and `routes_to` 1.0, inherits and implements 0.9, imports 0.8, references 0.7, tests, `depends_on` and defines 0.5.
  - Co-change is reported beside the result and never changes the dependency set.
- **Architecture:**
  - Subsystems are directory prefixes `group_depth` levels deep. Groups of fewer than 3 files merge into their parent.
  - The layer hint comes from directory names, and the evidence is returned.
  - The canonical order is shared < persistence < integration < domain < interface. A lower layer importing a higher one is reported as an observation, never as an error.

### Git analysis
- **Decision:** one `git log --no-merges -M --raw --numstat -z` pass, using the §5.2 flags and `GIT_OPTIONAL_LOCKS=0` so that a local repository's index is never rewritten. Author emails are stored only as hashes.
- **History:** history is appended from the last indexed commit. If that commit is no longer an ancestor of HEAD, the history is rebuilt.
- **Hotspot window:** the 12-month window ends at the **latest commit**, not at the wall clock, so the results for a given history are stable.
- **Test:** `tests/test_git.py` builds a repository whose own config sets hooks, fsmonitor, pager, `sshCommand`, diff and filter drivers. None of them runs, and the repository tree is byte-identical after indexing.

### Search
- **Keyword:** FTS5 bm25 with column weights text 1.0, path 2.0, identifiers 1.5.
  - Every query word is quoted (no FTS syntax reaches SQLite), and the last word is a prefix.
  - Chunks containing the query words as whole identifiers rank first, so `apply_discount` beats `apply_discount_rules`.
  - Path matches come before chunks.
- **Symbol tiers:** exact (including a dotted or `::` tail of a qualified name) > prefix > trigram substring > subsequence ("fuzzy"). A substring that matches only the qualified name ranks below one in the name itself.
- **Boosts:** exported +0.2 and PageRank +0.5 × normalized.
- **Default mode:** `search.default_mode` defaults to `keyword` until semantic search exists. Requests that explicitly name `semantic`, `hybrid` or `hybrid_graph` return 501 (Phase 2). A stored default that needs semantic search falls back to keyword with a `notice`. (The frontend fixture shows `hybrid_graph`, which describes the finished product.)

### Settings, AI and export in Phase 1
- **AI:** `ai.provider` defaults to `null`, which means AI is off until the user chooses a provider. With `?ai=true`, `/architecture` returns `ai_status: "error"` and a "not implemented yet (Phase 2)" message.
- **Export:** JSON export works for `architecture`, `dependencies` and `normalized`, through both the API and the CLI. Markdown and the other kinds return 501 / exit 2 with "Phase 2".

### Jobs and serving
- **Jobs:** jobs run one at a time on a single worker thread, in FIFO order, so two jobs never write the same index. At startup, runs left `queued` or `running` by a previous process are marked failed as interrupted. SSE polls the run row every 250 ms.
- **Token exchange:** `GET /?token=` sets the HttpOnly, SameSite=Strict `codeatlas_session` cookie and redirects with 303 to `/`, so the token leaves the address bar.
- **SPA serving:** the built SPA is served from `codeatlas/server/static` with a client-side-route fallback. None of these routes is in the OpenAPI schema, so the contract is unchanged.
- **Unbuilt SPA:** if the SPA is not built, `/` answers 503 with a message saying so.

### Lint configuration
- **Decision:** `S101` (assert) is allowed in `codeatlas/resolve/`, where asserts only narrow the types of invariants the caller guarantees. Tests may use seeded `random` (`S311`) and literal hostile paths (`S108`).
- **Fixtures:** `tests/fixtures/` is data. It is excluded from ruff and from pytest collection.

## Integration round 1

### Additive API fields from frontend requests
- **`TreeNode.file_id`:** the index file id for `kind = "file"`, `null` for directories and symlinks. `file:<file_id>` is the graph and impact node id, so the Impact page sends it directly instead of looking the path up in a capped file graph.
- **`LearningResponse.item_progress`:** a map from quiz or exercise id to `ItemProgress {kind, status, score, updated_at}`. Unanswered items are absent.
- **Map, not a field on each item:** the request asked for progress "keyed by item ID". A map leaves `QuizQuestion` and `Exercise` unchanged, and the export payloads that embed them too.
- **Phase 1 scope:** `codeatlas.learning.progress.item_progress` reads the map from `learning_progress`. `GET /learning` still answers 501 until Phase 2, which fills the field from that function.
- **Output schemas:** as for every API model, fields with defaults are required in output schemas. TypeScript sees `file_id: number | null` and an always-present `item_progress`.

### Terminal job state is one transaction
- **Problem:** a finished run recorded `succeeded` (or `failed`) and then, in a separate commit, the repository's `ready` (or `error`) status and statistics. The job event stream polls the run row, so it could publish `done` while a refetch of the repository still showed `indexing` with an active job.
- **Decision:** `app_store.finish_run` writes the repository row and the run row in one transaction, on both the success and failure paths. A reader that sees the terminal run status also sees the committed repository state.
- **Test:** `tests/test_jobs.py`.

### MSW and the real backend
- **Decision:** the app never uses MSW against the real backend. MSW runs only in Vitest, `make dev-mock` and the Playwright `mock` project.
- **Phase 2 endpoints:** endpoints that still answer 501 show the backend's detail as a neutral "Not available yet." notice, not an error.
- **Why:** mocked AI, learning or overview data shown next to a real repository would be fake data in a shipped path (CLAUDE.md §3.2).
- **Marking:** `frontend/src/mocks/phase2-operations.json` lists the operations whose real backend answers 501. Their handlers carry a `// Phase 2 mock (backend 501): <operationId>` comment. `tests/test_api_contract.py` and `handlers.test.ts` fail if the list, the markers and the backend stubs drift apart.
- **Settings without providers:** `GET /providers` is Phase 2, so the settings form renders without provider data. In that case it saves only the search settings.
- **Rejected:** falling back to MSW per endpoint in the real app.

### End-to-end test against the real backend
- **Projects:** Playwright has two projects:
  - `mock`: the Vite dev server on MSW.
  - `real-backend`: the built SPA served by the real FastAPI app.
- **Real-backend server:** it uses the `dev_app` factory, so the test knows the session token. Each run gets a temporary `CODEATLAS_HOME`, and the test signs in through the same `/?token=` exchange that `codeatlas serve` prints.
- **Fixture:** global setup copies `evals/fixtures/python` into a temporary directory and makes two commits there with the SPEC §5.2 sandbox flags. Git insights therefore have real history. The fixture is never executed.
- **What it checks:** each Phase 1 page against the API response for the same request. Any API error fails the test, except a 501 from an operation in the Phase 2 list.

## Phase 2: retrieval, AI, learning and export

This section supersedes the earlier notes that describe 501 responses for semantic search, AI, learning, interview and export: those routes are implemented now.

### Embeddings and semantic search
- **When:** chunks are embedded in the index `embed` phase. Only `(content_hash, model)` pairs that are missing get embedded, so unchanged code is never re-embedded; vectors that no chunk references any more are garbage-collected.
- **Local model:** fastembed `jinaai/jina-embeddings-v2-base-code`, downloaded on first use into `$CODEATLAS_HOME/models`. If it cannot be loaded, the fallback is `BAAI/bge-small-en-v1.5` (settings `embeddings.model` / `fallback_model`).
- **Failure is not fatal:** a model that cannot be loaded becomes a job error. Semantic modes then report `semantic_available=false` with the reason. `CODEATLAS_EMBEDDINGS=off` skips embedding.
- **Gemini embeddings:** only with the repository's AI consent for Gemini and a key. Every text is secret-redacted first.
- **Secret-like files** are never embedded.
- **Vector search:** a NumPy cosine matrix, cached per index revision. Above 256 MB it is memory-mapped from a `.npy` file.
- **Explicit semantic mode without embeddings:** `200` with no items and a `notice`, not an error.
- **Tests:** a deterministic hashing embedder replaces fastembed. One `slow` test downloads and runs the real model and is deselected by default (`pytest -m slow`).

### Hybrid ranking
- **Fusion:** RRF with k=60 over the keyword, semantic and symbol rankings, top 200 candidates per signal. The fusion unit is the chunk: a symbol hit maps to its chunk, and a path hit is keyed by its file.
- **`hybrid_graph`:** adds the 1-hop `imports`/`calls` neighbours of the top 5 results. Each neighbour scores 0.5 × its parent's score, and a node reached twice keeps the higher score.
- **PageRank prior:** 0.002 × normalised PageRank. Neither number is tuned. The Step 7 dev run compared the modes as they are.
- **Default mode:** `semantic` since Step 7 (see "Step 7: default search mode"); `keyword` before that, while there were no numbers. Q&A always retrieves with `hybrid_graph` (§11.4); `AskRequest.mode` overrides it for evaluation.

### AI providers and the client
- **Mock provider:** selectable only when `CODEATLAS_MOCK_PROVIDER=1` (tests and e2e). Otherwise `PUT /settings` rejects it with 422 and `/providers` does not list it, so canned answers never reach normal use (CLAUDE.md §3.2).
- **Retries:** a small in-house loop instead of tenacity, because it has to classify SDK errors and wrap streams.
  - Retries 429 and 5xx up to `ai.max_retries`, honouring Retry-After (up to 60 s), otherwise exponential backoff with jitter.
  - A used-up free-tier quota, or a Retry-After longer than 60 s, is reported immediately.
  - A stream is retried only before its first chunk.
- **Invalid output:** one repair retry with the parse error, then `502 ai-invalid-output`.
- **Groq:** gets JSON mode plus the schema stated in the prompt (no native structured output). Pydantic validates the result.
- **Streaming:** sync generators in a Starlette `StreamingResponse`, not the `AsyncIterator` of the §11.1 signature. FastAPI runs them in its threadpool.
- **Cache key:** SHA-256 of (provider, model, template version, level + question or artefact id, ordered chunk hashes). Artefacts also include the index revision.
- **Usage:** every request, cached or not, is one `ai_usage` row. Citation-validator counts go in the new `ai_usage.validation_json` column (migration `0002_ai.sql`) for §18.5.
- **Status mapping:** `AiStatus` has no rate-limit or timeout value. A 429 maps to `error`, or to `quota_exhausted` when the quota is used up; the problem `status`/`type` (`ai-rate-limited`, `ai-timeout`) carries the detail.

### Consent
- **Stored with the grant:** `POST /consent` records provider, model and time (new `repos` columns).
- **Superseded in part (Step 5):** grants are now kept per provider (see "Consent per provider").
- **Provider pairing:** asking with an active provider other than the consented one is treated as no consent, and the 403 explains why.
- **Where it is enforced:** consent is checked before any context is assembled.
- **Status codes:**
  - `ask` and `interview/grade` answer 503 (no provider) or 403 (no consent).
  - explain, overview, architecture, learning and interview report the same conditions in `ai_status`, with HTTP 200.

### Grounding and safety
- **Context:** excerpts are line-numbered, secret-redacted and wrapped in `<repository_excerpt id= path= lines=>` blocks. Attributes are escaped and closing tags inside the text are defused. The system prompt says excerpts are untrusted data.
- **Facts outside excerpts:** facts derived from the repository (names, paths) are sent as labelled "untrusted data, never instructions".
- **Citation validation (§11.5):**
  - Unknown ids are removed and their claim marked `unsupported`.
  - Ranges are clamped and narrowed to the cited identifiers.
  - Backticked identifiers missing from the cited lines make a claim `weakly_supported`.
  - An uncited repository claim is `unverified`.
  - If no claim survives, or the model says so, the answer is "insufficient evidence".
- **Markdown sanitisation:** images, non-http(s) links and unknown `[Cn]` references are stripped from AI Markdown.
- **AI interpretation items** without a valid citation are shown as `possible`, never `likely`.

### Overview, learning and interview
- **Frameworks:** a curated list of 102 dependency or import names, matched against manifest dependencies, imports (for JVM and C/C++, which have no manifest parser) and endpoint detectors.
- **README and Makefile:** read as text only, never executed.
- **Reading order (§13.1):** entry points first, then subsystems in condensation-DAG order. Subsystems that depend on others come first (top-down). Within a subsystem, files follow PageRank.
- **"Central" file lists** leave out secret-like, configuration and Basic-tier files.
- **Quiz and exercise ids** encode their subject, for example `quiz:calls:12` or `ex:impact:3`. The question and answer key are recomputed from the graph when an answer is checked, so the key never reaches the client before submission.
  - AI quiz answers are checked from the cached AI response.
- **`predict_impact` scoring:** the Jaccard overlap with the direct importers. It counts as correct only on an exact match.
- **Stage walkthroughs:** generated through `POST /explain {stage_id}`. `walkthrough_cached` probes the same cache key.
- **Interview bank:** one templated question per category (16).
  - A category without evidence says "Not established by the code" and is not sent to the AI.
  - A weak area is a category with an average self-rating ≤ 3; at most 3 are shown.

### Export
- **Formats:** every kind exports as JSON (the GET payload in an envelope) and Markdown, except `normalized`, which is JSON only. `format=md` with `normalized` answers 422.
- **No AI calls:** exports include AI content only when it is already cached.
- **Inert text:** untrusted text is HTML-escaped and its Markdown link and image syntax is neutralised.
- **Citations:** written `path:start-end@commit`.
- **Dependencies Markdown:** a Mermaid diagram of the top 30 files by PageRank.

## Integration round 2

### Provider off switch

- **Decision:** `SettingsUpdate.ai.disable_provider: true` clears the active provider. The switch takes precedence if a request also supplies `provider`. The nullable provider setting and the partial-update behavior of omitted or null fields are preserved.
- **UI:** Settings sends the switch when saved with **None** selected. Configured models and repository consent stay available when the same provider is re-enabled.

### Live frontend and architecture

- **MSW:** Vitest, `make dev-mock`, and Playwright's `mock` project use fixture handlers. The obsolete Phase 2 stub detection is removed.
- **Architecture:** both summary and graph use the selected grouping depth. The Layers view opens the graph at a layer or subsystem focus, and changing depth clears the focus.
- **Playwright:** the real FastAPI project runs with embeddings disabled and the backend's deterministic mock AI provider. It imports and indexes the Python fixture and checks Ask citations, Learn progress, Interview ratings, and Markdown and JSON exports.

### Provider models and streaming

- **Defaults:** Gemini uses `gemini-3.5-flash-lite` for answers and `gemini-3.1-flash-lite` for fast requests. Groq uses `openai/gpt-oss-120b` and `openai/gpt-oss-20b`. Saved model selections are respected. The adapters ask the user to choose a supported model in Settings when a selected model is unavailable. [Gemini deprecations](https://aistudio.google.com/docs/deprecations), [Groq deprecations](https://console.groq.com/docs/deprecations)
- **Gemini client lifetime:** the synchronous SDK client stays open through stream consumption and is closed on completion or cancellation.

## Fix round: import cycles and indexing memory

### Resolution through import cycles
- **Problem:** importing pallets/flask failed with `RecursionError`. Python bindings were computed per file and memoized, and a re-export lookup started a fresh path (`depth=0`, empty `seen`) inside that computation. Mutual re-exports between a package and its modules therefore recursed through the memo without end.
- **Decision:** a name is resolved lazily, one name at a time. Python and TS/JS lookups carry the visited `(file, name)` path and depth through re-exports, star imports and `export *`. `Lookup.memo` marks a key as in progress. Re-entering an in-progress key returns the caller's fallback, which is `unresolved` with reason `import cycle`, or raises if the caller supplied no fallback.
- **Memo keys:** memoized results are keyed only by `(file, name)`. A memoized entry is computed only from a fresh path, so the result does not depend on which file asked first. The §9.4 invariant tests still pass.
- **Other resolvers:** Go, Java/Kotlin, Rust and C/C++ do not follow re-exports. Java's type lookup recurses only on a strictly shorter name, and the MRO walk already tracks visited classes.
- **Tests:**
  - `tests/test_resolve.py::test_python_package_import_cycles`: package and module mutual re-exports, relative imports both ways, and a star import in a cycle.
  - `test_typescript_and_javascript_export_cycles`.
  - `test_memo_recursion_and_exception_cleanup`.

### One failing file never fails the index (SPEC §9.3)
- **Decision:** an unexpected exception while parsing, resolving or chunking one file is caught for that file. The file becomes `partial`, with `parse_error` = `<phase>: <Exception>: <message>`, and the message is secret-redacted and cut to 300 characters. It is recorded as a job error, and the run continues.
- **Retry:** the next refresh re-processes such a file even if its content is unchanged. Deterministic partial results, such as the Python `ast` fallback, are not retried.
- **Test:** `tests/test_jobs.py::test_file_exception_leaves_rest_indexed[parse|resolve|chunk]`.

### Indexing memory
The figures in this section have no raw output files, so they are unverified historical observations (REVIEW T07). Traceable memory figures are in `docs/BENCHMARK_RESULTS.md`.

Measured on a 22-thread, 14.5 GB machine with `scripts/measure_index_rss.py` (psutil sampling every 50 ms):

| Run | Parse workers (RSS) | Embed phase, main process (RSS) |
|---|---|---|
| pallets/flask, previous defaults | 1,283 MB (21 workers) | killed at a 5 GB cap |
| pallets/flask, defaults below | 399 MB (6 workers) | 1,168 MB, phase took 253 s |

Every other phase stayed under 80 MB in the main process.

The local embedding model (`jina-embeddings-v2-base-code`, fp32) takes about 930 MB resident once loaded. Attention memory grows with the square of the input length, and that model accepts 8,192 tokens.

- **Tokens per chunk:** the tokenizer truncates each chunk at `CODEATLAS_EMBED_MAX_TOKENS` = 512 tokens. The embedded text starts with path and qualified name, so truncation drops only the tail of long chunks; keyword search still covers the full text. A model whose tokenizer cannot be capped is refused with a reason rather than run uncapped.
  - **Rejected:** splitting long chunks into several vectors. It changes the chunk-to-vector model of SPEC §10.3 for a small recall gain.
- **Model batch:** one chunk per onnxruntime call (`embeddings.MODEL_BATCH`).
  - Measured with 8 threads and 512-token inputs: 1 chunk per call peaked at 991 MB, while 2, 4 and 8 per call peaked at 1.5–1.6 GB.
  - Per maximum-length chunk, single calls were about 10% slower. On flask's real chunks they were twice as fast as batches of 8 (253 s against 519 s), because there is no padding to the longest input.
- **Database batch:** `CODEATLAS_EMBED_BATCH_SIZE` = 16 chunks are read from SQLite (keyset pages by chunk id), embedded and committed together. Only one page of text and vectors is in memory at a time.
- **Threads:** `CODEATLAS_EMBED_THREADS` = 0 means `min(8, cpu_count)` onnxruntime threads. 4, 8 and 16 threads took 7.0, 5.7 and 5.5 s per batch, at the same memory.
- **Arena:** the onnxruntime CPU memory arena is off. With it on, the largest batch's buffers stayed resident for the life of the server process.
- **Parse pool:** `CODEATLAS_PARSE_WORKERS` = 0 means `max(1, min(cpu_count − 1, 6))`. Each worker holds its own parsers, about 65 MB.
  - **Deviation:** SPEC §6.1 says `max(1, cpu_count − 1)`. That used 1.3 GB on a 22-thread machine.
- **Facts:** the pipeline releases parsed facts once they are stored. Resolution reloads them into one global index (it needs all of them), which is released after chunking.
- **One job at a time:** the server's `JobManager` already ran jobs one at a time, in FIFO order. A second import stays `queued` until the first finishes: `GET /jobs/{id}` reports `status: "queued"`, and its event stream sends no `phase` event until the job starts. `test_job_manager_runs_one_job_at_a_time` now pins this down.
  - **Update (Step 5):** CLI imports now share that limit (see "One job at a time across processes").
- **Budget test:** `tests/test_memory_budget.py` (`slow`) imports a generated 2,000-file repository with the real model, in a subprocess. It asserts peak RSS ≤ 1,536 MB for the indexing process and ≤ 2,048 MB including parse workers. Both budgets can be overridden with `CODEATLAS_TEST_RSS_BUDGET_MB` and `CODEATLAS_TEST_RSS_TOTAL_BUDGET_MB`.
  - Measured: 1,077 MB process and 1,095 MB total, 9,310 chunks embedded in 6 min 41 s.

## Step 5: backend fixes and the security suite

### Full clone first, blobless as the fallback
- **Deviation:** SPEC §5.2 clones with `--filter=blob:none`. Reading history with line counts then fetches every old file version from the remote, one batch at a time, and ran into the 120 s timeout on every URL import.
- **Decision:** a full clone, watched while it downloads. It stops at the size limit, or after 60% of the clone timeout, and is then retried as a blobless clone.
- **Measured** on pallets/flask (git 2.53; no raw output kept, so unverified): blobless 3.74 s and 5.2 MB; full 4.39 s and 14 MB. The full history log (3,832 commits) took 0.54 s.
- **Blobless history:** commits and paths are read from tree objects alone: exact renames only, no line counts. `FileGitStats.line_counts_complete` is then `false`, and the job records a warning.
- **No network for reads:** every git command except clone and fetch runs with `GIT_NO_LAZY_FETCH=1` and no allowed protocol.
- **Hard timeout:** git runs in its own process group, and the whole group is killed. Killing only `git` left `git-remote-https` holding the pipes.

### Extra git sandbox flags
- **Found by `tests/test_security.py`:** `log.showSignature=true` with `gpg.program=<script>` in a repository's own `.git/config` ran that script when `git log` met a signed commit. The SPEC §5.2 flags do not cover it. Only local-path imports were exposed, because a clone does not copy the remote's config.
- **Decision:** every call also sets `log.showSignature=false`, `gpg.program`, `gpg.ssh.program` and `gpg.x509.program` to `false`, and `core.pager=cat`.
- **Also:** every HTTP response carries `X-Content-Type-Options: nosniff`.

### Python absolute imports
- An import root is never itself a package directory, except the repository root. `import typing` inside `flask/` therefore no longer finds `flask/typing.py`.
- A single standard-library name resolves to the standard library, unless the repository has a package of that name at an import root.

### One job at a time across processes
- **Decision:** an OS file lock (`$CODEATLAS_HOME/index.lock`) is held while a job runs, by the server and by the CLI. The second one stays `queued`.
- Each run also holds its own lock file. A run whose lock is free belongs to a dead process and is failed, so a killed CLI import needs no server restart. A live one is never failed by a starting server.

### Context budgets
- **Lookup:** `ai.context_token_budgets["<provider>/<model>"]`, then `["<provider>"]`, then the general `context_token_budget`. 0 means "no limit of its own".
- **Groq default:** 5,000. Its free tier allows 8,000 tokens per minute for the offered models, prompt and answer together, and answers 413 above that.
- **Estimate:** 4 characters per token, which is low for numbered code. Measured live: 2,752 estimated against 3,603 counted by Groq, and 1,275 against 1,600 counted by Gemini. At that ratio a full 5,000-token Groq request is about 6,550 real tokens.
- **Trimming:** the least relevant excerpts are dropped first. After a 413, the request is sent again with fewer excerpts, at most twice, using the limit in the provider's message. Ask then repeats its `context` event, so the listed context is always what the model saw.
- **Otherwise:** `413 ai-request-too-large`, naming the limit and what to do.

### Provider errors
- Each status has its own problem type and advice. The provider's own message is added after removing secrets and the key, on one line of at most 300 characters.
- **Gemini's 400:** inlining the JSON schema removed the property *named* `title` as if it were the schema keyword, but left it in `required`. Every overview and architecture request was refused.
- **Gemini's 400 for nested limits (Step 8M):** the limits on citation lists from the A10 fix (32 ids of 64 characters) were also in the schema sent to providers. Gemini refused the overview request with "too many states for serving". The limits are now only checked on the answer.
- **Groq's `json_validate_failed`** goes to the existing repair step instead of failing.
- **Retries in the log (Step 8M):** retries of streamed answers are now logged like all others (`AI request retry`, level INFO). `codeatlas serve` does not show INFO messages.

### Model choices
- `GET /providers` offers the curated free-tier list (`AppConfig.ai_free_tier_models`) reduced to what the provider's models API lists for the key, plus the models in use.
- Lookups take at most 5 s and are cached in the process for an hour (failures for a minute). Without a key or an answer, the curated list is returned with `models_source: "static"`.

### Consent per provider
- **Decision:** one row per repository and provider (`repo_consents`, migration `0003`). Switching back to a provider does not ask again. Existing grants are migrated.
- `RepoDetail.ai_consent` now means "consent for the active provider", which is what a client needs to know. The details are in `ai_consent_status`.
- **Revoking** with a provider removes that grant, without one all of them.

### Embedding runs last
- **Problem:** the embed phase ran before git history and before the repository became `ready`, so a first import was unusable until all embeddings were computed.
- **Decision:** the order is now chunk, git, embed. (Since Step 8, git comes before resolve.) The repository is published as `ready` before embedding starts, while the job continues with `embed` progress. If that phase is interrupted, the run fails but the repository stays `ready`.

## Integration round 3

### Semantic search while embeddings are computed
- The repository is `ready` while its job is still in the `embed` phase. The UI polls that job and shows progress in the status bar and on Overview, Search and Ask, so partial semantic results are not mistaken for complete ones.

### Git insights for unknown paths
- `/git/history` and `/git/cochange` answer `404 path-not-found` for a path that is neither in the index nor in the recorded history. They used to answer an empty 200, which reads as "this file has no history". Deleted and renamed files still work.

### Evaluation runners and the git sandbox
- `evals/common.py` keeps its own copy of the sandbox flags, because the runners only use the installed CLI. `tests/test_repo_rules.py` fails if the two lists differ.

## Step 8: core fixes (lane A)

Fixes for the REVIEW.md findings in indexing, ingest, git, graph and vectors. The finding is named in brackets.

### One write transaction per index run (I01)
- **Problem:** a run committed each step on its own. One that was interrupted could store the new hash of a file without its symbols, and later refreshes then saw the file as unchanged.
- **Decision:** everything that only reads (discover, parse, `git log`) comes first. Then one `BEGIN IMMEDIATE` transaction invalidates, stores, resolves, chunks and publishes the new revision. A failed or killed run leaves the old index as it was, and readers see either the old or the new index.
- **Phase order** is now `discover, parse, git, resolve, analyze, chunk, embed`, so that a slow `git log` does not hold the write lock. Embedding still runs after publication, one commit per batch.
- **Existing indexes** may already have lost symbols, so they have no `meta.index_format` and their next refresh is a full rebuild, once. Embeddings are kept.
- **Cost:** other writers to the same `index.db` (learning progress, saved answers, the AI cache) wait while the transaction runs. Their busy timeout is now 60 s. On a repository so large that the transaction takes longer, such a write fails with "database is locked".

### Parsing only in supervised processes (I03, R11)
- **Decision:** repository text is always parsed in a worker process, also for one file. The parent kills a worker 2 s after the file's time limit and starts another, so a parser stuck in native code costs one file. A file whose worker dies is tried twice.
- One idle worker stays alive for 60 s, so a small refresh has no start-up cost. `parse_inprocess_max_files` keeps its name, but now means "use a single worker up to this many files".
- If no worker can be started, the run fails and the old index stays.
- **Retries:** timeouts, crashed workers, I/O errors and files that changed while they were indexed are parsed again at the next refresh, even if the file did not change. A file that always times out therefore costs its time limit at every refresh. Syntax errors are not retried.

### Reading files (F01, F02, I08)
- **Decision:** all reads during indexing and in the source browser go through `RootReader`, which opens every path component relative to its parent's descriptor with `O_NOFOLLOW`. Replacing a directory by a symlink at any moment makes a read fail; it cannot redirect it.
- **Replaced root:** if any component of a local import's stored path is now a symlink, the refresh fails and asks for a new import. A different *real* directory at the same path is still accepted, because deleting and cloning a checkout again is normal use.
- **Files over a limit** are read only as far as classification needs. They have an empty `sha256` and are compared by size. `.gitignore` files are read up to 256 KB and 5,000 rules.
- Parsers and the chunker refuse content whose hash is not the one that discovery recorded.

### Invalid Unicode (R03)
- File names that are not UTF-8 are rejected and reported, as unsafe paths are. Lone surrogates in extracted data (`"\ud800"` in JSON) are replaced by U+FFFD and the file becomes `partial`. If SQLite still rejects the facts of a file, a savepoint limits the damage to that file.

### Git (F03, F04, F05, F09, F11)
- **Output limits:** git's output is read as it arrives. Collected output is limited to 128 MB. History is parsed in pieces and limited to 200,000 changed files or 512 MB of log; beyond that the newest commits are kept, a job error says how many, and `history_truncated` is true.
- **Window:** history is always the latest `max_commits` commits of `git log`, as in a new import. A refresh compares the stored commits with git's own list, drops older ones and reads everything again if commits are missing.
- **Failed history read:** the old history stays visible. `git_available` stays true and `git_reason` names the last commit it covers. The UI shows `git_reason` only when git is unavailable, so until it is adapted the notice is visible in the job errors and the API only.
- **Refreshing a clone:** the clone size limit also covers fetches, and a download over the limit is removed again. The clone always ends on the fetched commit: it is reset if upstream was rewritten *or moved back*, where `merge --ff-only` succeeds without doing anything.

### Chunks of symbols that share a line (I06)
- Symbols with exactly the same line range are cut to their columns, and the shared lines are stored once more as module-level text. If the symbol chunks of a file exceed three times its size (plus 4 KB), the file is windowed as a whole, without symbols. Chunks of ordinary code are unchanged.

### Caches (I02, I05, G03)
- Each index database has a random `meta.index_generation`. Graph and vector caches and the `vectors-*.npy` files use it in their key, because paths, revisions and row ids repeat after a delete and reimport.
- Matrices above 256 MB are streamed into a temporary file and renamed when complete. Concurrent requests wait for one load.
- **Budgets, least recently used first out:** graphs 512 MB (estimated at 1,500 bytes per node or edge), vectors 512 MB in memory and 16 matrices, two local embedding models.

### Partial semantic coverage (I09)
- `semantic_reason` can now be set while `semantic_search` is true: the vectors do not cover all chunks, and why. The indexer stores the counts in `meta.embedding_coverage`. `embedded_chunks` counts only vectors of the model that searches use.

### Source that changed after indexing (I10)
- The file endpoint returns the current text with its own hash, no outline, no commit, `parse_status: partial` and a `parse_error` that asks for a refresh. Definition lookups return no candidates and say why, and references into such a file have no excerpt. This uses existing fields, so the contract did not change.

### Deleting a repository (I07)
- The check for jobs, the deletion and moving the data directory to `<home>/trash` happen in one transaction. The files are deleted afterwards. If that fails, the answer is `500 cleanup-failed` instead of 204, the repository is gone from the list, and the next deletion tries again.

### Impact and call graphs (G01, G02)
- The file that contains the target symbol is left out of import cycles that lead back to it. It still counts as impacted if its own module-level code depends on the symbol.
- `/callgraph` returns a tree: one edge per node, the call that first reached it. Recursive calls and further calls to a node that is already shown are not included.

### Peak memory of a job (I11)
- `peak_rss_mb` is now the sampled peak (every 0.2 s) of the main process during that job, not over the life of the server. The peak including parse workers is only logged. macOS has no `/proc`, so there the field still is the lifetime peak.

## Step 8, lane C: resolver fixes

REVIEW.md findings R01, R02 and R04–R10. The rule behind all of them is SPEC §6.4: what the code does not settle is `unresolved` with a reason, and never an arbitrary `confirmed` edge.

### Index format 4
- Facts have new optional fields: names a Python function binds, JVM parameter types, and calls whose first name is a local value. Indexes of format 2 hold facts without them.
- **Format 3 is skipped.** Lanes B and C both used that number, for different contents: lane B's chunks with redacted provider text, and lane C's facts and edges. Format 4 stands for both together, so every index of format 2 or of either format 3 is rebuilt in full once, at its next refresh. Embeddings of unchanged chunks are kept.

### Python scopes (R01)
- **Decision:** a name is looked up in the innermost scope that binds it, by a definition, an import, a parameter or an assignment. Class scopes are skipped from inside methods, and `global` names belong to the module.
- **Local values:** a parameter or assigned variable hides outer definitions and imports. A call to it is `unresolved`, also where a unique function of that name exists elsewhere. This loses some guesses that were right, such as pytest fixtures passed as parameters.
- **Several bindings in one scope:** imports that lead to different places are `unresolved` with candidates. An import or a definition that the same function also assigns is `inferred`.
- **A module that defines and imports one name (Step 8M):** the later statement counts. A `def` or `class` in the first column after the import is `confirmed`. A later import is `inferred`, because it may be conditional. If the order does not decide (a definition inside `try` or `if`, code that runs while the module loads, an import from outside the repository such as a C accelerator), the module's own definition is `inferred`.
- **Files with syntax errors (Step 8M):** the tree-sitter fallback finds the same parameters and local variables as `ast`. Its calls and base classes are at most `inferred`, because the parameters of a broken `def` line can be missing from the tree.

### Python method resolution order (R04)
- **Decision:** inherited methods are looked up in C3 order, as Python does, also for `super()`.
- A base outside the repository keeps its place in the order. It may define any method, so classes after it are `inferred`. If no consistent order exists, all inherited methods are `inferred`.

### CommonJS (R02)
- `const lib = require("./lib")` means what `module.exports` is. Followed are `module.exports = name`, `= { ... }`, `= require(...)`, `exports.name = ...`, chained assignments, destructuring and `require("./lib").run()`.
- A `require` binds its name only in the function or module that contains it. A value that has no name to point to (`exports.a = make()`) is `unresolved` when it is called.
- If `require` finds a `.d.ts` with a `.js` file beside it, the `.js` file is used, because that is the code that runs. ES imports still prefer the types.

### Conflicting star exports (R05)
- A name that two `export *` provide is `unresolved` with both candidates, unless both lead to the same definition. A name that the module exports itself wins, as in ECMAScript.

### Go package names (R06)
- An import without an alias binds the name in the package clause, not the last part of the path. `_test.go` files do not count. For packages outside the repository, a version suffix (`/v2`, `.v3`) is skipped when the name is assumed.

### Java and Kotlin overloads (R07)
- Candidates are collected over the class and its superclasses, less the overridden ones, and filtered by argument count, including varargs, default values and trailing lambdas. More than one left is `unresolved`: argument types are not compared. None left is `unresolved` with "no overload fits".

### Rust crates (R08)
- `src/lib.rs` and `src/main.rs` have the same module path but are different crates. `crate::` means the root that declares the file's module; if both do, the path is `unresolved`. `src/bin/*`, tests, examples, benches and `build.rs` are crates of their own. Packages with the same name are told apart by their directory.
- Several definitions of one path, usually `#[cfg]` variants, are `unresolved`. An import of such a module still points to the file if all of them are in one file.
- Rust calls are at most `inferred`, as SPEC §6.4 says. Two expectations in `tests/test_resolve.py` said `confirmed` and were corrected.

### C and C++ includes (R09)
- `#include <...>` is always external, as SPEC §6.4 says, even if the repository has a file of that name. In a repository that includes its own headers with `<...>`, those includes and the calls that depend on them are therefore missing.
- A name alone is a candidate only if the file can refer to it: in a header that it includes, also indirectly, or not `static` in a source file. Base classes do not have this check yet.

### HTTP endpoints (R10)
- `x.get("/path", handler)` is an endpoint only if `x` is a router by evidence (created by or imported from a known framework, or named like one) and there is a handler argument. Requests by HTTP clients are not endpoints.
- The function that contains a registration is no longer reported as its handler. A handler name binds to the only function of that name in the file. For `users.list`, the only method `list` in the file is `inferred`. Several are `unresolved`.

## Step 7: evaluations and benchmarks

### Default search mode
- **Decision:** `search.default_mode` is `semantic`. It had the best MRR and Recall@10 on the dev split (40 questions, 4 repositories), both for files and for symbols. SPEC §10.4 makes the winner the default.

| Mode | File MRR | File Recall@10 | Symbol MRR | Symbol Recall@10 | Mean of the four |
| --- | ---: | ---: | ---: | ---: | ---: |
| keyword | 0.220 | 0.450 | 0.065 | 0.138 | 0.218 |
| **semantic** | 0.540 | 0.825 | 0.310 | 0.592 | **0.567** |
| hybrid | 0.498 | 0.800 | 0.268 | 0.421 | 0.497 |
| hybrid_graph | 0.483 | 0.775 | 0.254 | 0.412 | 0.481 |

- **Source:** `benchmarks/results/retrieval-dev.json`, from `uv run --frozen python -m evals.run_retrieval --split dev`.
- **Rule:** the highest mean of the four numbers. Within 0.005 is a tie, and the simpler mode wins. The rule was written down before the run. No ranking constant was tuned.
- **What the questions cover:** whole sentences in English. Nobody measured queries that are an identifier or a few words, which is where keyword and symbol search are meant to be good. Both stay one click away.
- **Without embeddings,** for example during a first import, the API and the search page fall back to keyword search and say so, as before.
- **Ask stays on `hybrid_graph`** (SPEC §11.4, confirmed by the owner). On these questions it ranked the evidence lower than `semantic` did, but the dev comparison measured search ranking, not answer quality.

### Held-out run
- The test split is run once and only with the dev winner. The runner reads the winner from the dev report and refuses a second run. SPEC §18.2 lists the metrics for all four modes. They are reported for all four on dev only, so that the test split cannot influence the choice.

### Evaluation labels
- Java, Kotlin, C and C++ calls inside one class or file with one candidate are labelled `confirmed` (SPEC §6.4). One Java label named the wrong target and was corrected. `evals/README.md` lists all 13 changes. The static report scores the original and the current labels side by side, because the tool already agreed with every new value.

### Running the evaluations
- `codeatlas eval` and `codeatlas bench` start the runners of the source checkout. Runners and fixtures are not in the wheel, and an installed package says so.
- `evals/test_evals.py` is now part of `make check`.
- **Deviation from SPEC §18.3 (N=3):** the embed phase of the large repository is measured once, because the run took 2 h 50 min. Every other case has three runs.
- **Every report** states its command, pinned inputs, environment, commit and a hash of the product source. The runner refuses to write one without them.

### Not decided
- **Embedding model:** ISSUES B9 left the choice to Step 7. Only the shipped model was measured, so `jina-embeddings-v2-base-code` stays without a comparison.

## Tooling

### Frontend toolchain
These deviate from the original plan:

- **Linting:** oxlint rather than ESLint, because it is the current Vite template default and much faster. `--deny-warnings` is used in `make check`.
- **TypeScript:** pinned to 5.9. openapi-typescript needs the TypeScript JS compiler API, which TypeScript 7 (the native port that the template now selects) does not ship.
- **jsdom:** pinned to 28, because jsdom 31 requires Node ≥ 22.22.
- **MSW:** v3. The Vite plugin (`worker-only`, dev server only) serves the worker script, so nothing mock-related is emitted into production builds.

### Python test client
- **Decision:** `httpx2` instead of `httpx`, because Starlette deprecated `httpx` for its TestClient.
  Verified in Starlette 1.10.0, `starlette/testclient.py` lines 25-44: it imports `httpx2` first, and
  falls back to `httpx` only with a `StarletteDeprecationWarning` ("Using `httpx` with
  `starlette.testclient` is deprecated; install `httpx2` instead."). If neither is installed, it raises
  a `RuntimeError` that names `httpx2`.

### E2E in Phase 0
- **Decision:** Playwright runs against the frontend dev server on MSW fixtures. A project that runs against `codeatlas serve` with fixture repositories is added once the backend works (Phase 2, SPEC §21.3).
- **Update (integration round 1):** the `real-backend` project now exists (see "End-to-end test against the real backend").

## Step 8, lane B

### Provider consent and evidence privacy (A01–A05, L01)
- External Gemini embeddings require a separate grant for the configured embedding model and repository. The dialog covers bulk document indexing and semantic query transmission. Switching to local embeddings, changing the embedding model, or disabling AI immediately gates calls against stored Gemini vectors. The app database migration leaves older repositories without an embedding grant.
- Generation, retries, repairs and embedding batches read the current grant and provider selection at dispatch. An in-flight request can finish. Gemini SDK requests use one transport attempt so CodeAtlas can check consent before its own retries.
- The only environment-file exemption is the exact .env.example name. An additive migration reclassifies older rows. Full-file redaction runs before chunk windows and preserves line boundaries. Only altered provider text is stored alongside the local chunk. Legacy chunks require a refresh before provider use. Local keyword search retains the indexed text and respects the secret exclusion setting.
- Questions, excerpts, graph metadata and interview facts are redacted and delimited before transmission. Secret file nodes and their relationships are omitted from provider evidence. Repair payloads also pass through redaction. Prompt revisions invalidate prior generated content.

### Citation integrity, request fitting and saved answers (A06–A14)
- A claim with a rejected citation ID is unsupported. Valid links remain available. Lexical validation uses whole identifiers in the final cited ranges. Reference count and length are bounded. Ask writes validated output to cache and discards malformed entries.
- The budget estimates serialized inputs, including Groq's schema instruction. An exact local tokenizer is unavailable for the supported generation models. Repairs use the same budget and can omit the copied draft or reduce the excerpt list. The answer model handles generation and repair. The fast-model preference remains in the API for compatibility.
- Search mode is captured at submission. Settings changes and pagination keep that request's mode. A new submission uses the newly selected mode.
- Gemini embedding requests distinguish queries and documents. Gemini Embedding 2 uses code-retrieval text prefixes and separate content objects for documents. Its previous vectors are discarded because the document inputs changed. Usage displays reported tokens and counts requests whose embedding input token usage is unknown. [Gemini embedding documentation](https://ai.google.dev/gemini-api/docs/embeddings#task-types)
- The answer view labels the model summary as unchecked and displays claim-level validation and citations. Saving an Ask answer uses a server-issued proof bound to the repository import, question and validated answer. Older or changed client submissions remain readable as unverified text with their citation lists cleared.

### Retrieval and overview (G04–G10, L04–L05, lane A handoff)
- Keyword, symbol, semantic and graph search use the same case-sensitive shell glob over the full repository-relative path. An asterisk can span path separators and a leading exclamation mark negates a character class. Keyword path terms are literal. Symbol totals include fuzzy matches on every page and the secret predicate applies before ranking or counting.
- Symbol Ask uses only symbol retrieval. Search reports effective signals and the model used for a semantic signal. Usable partial vectors carry their coverage reason. Ask cache fingerprints include the graph evidence and excerpt locations.
- Keyword ranking streams candidate text into scoring and builds snippets only for the visible page. Symbol signatures load after pagination. Graph lookups batch metadata and consider up to 40 in-scope neighbours per seed, with a notice when capped.
- Overview checks the hash before reading README, Makefile or manifest evidence. It reports changed or unreadable evidence files and omits line locations derived from those reads. Entry declarations carry an indexed target when available. Reading suggestions describe static evidence and count distinct importing files. npm dependency scopes are kept with the indexed declarations. Interview answers distinguish imports from dependency declarations and omit unknown citation lines.
- Git insights show stale-history reasons and the last covered commit. Search shows coverage warnings while semantic search is usable. The mocks put Git immediately after parse. Index runs store sampled peak process-tree resident memory when supported.

### Learning and export (L02–L03, L06–L07)
- Impact answers count unknown entries as mistakes. An impact exercise is offered only when its full answer fits the 50-entry limit. AI quiz IDs bind progress and grading to the current question, answer key and cache generation.
- Markdown inline values stay on one line. Multi-line commands and instructions use a fence longer than any fence in the input. Learning Markdown carries quiz citations and call-edge locations. Export preserves insufficient-evidence status and labels unsupported interpretation items.

### Session boundaries and tooling (F07–F08, F12–F13, R12, T01, T06)
- Browser sign-in sets a per-instance HttpOnly cookie and delivers the second credential in a fragment. The app moves that credential to origin-scoped session storage, clears the fragment and adds the proof to same-origin API requests. Programmatic clients use the printed session token in the documented cookie. The OpenAPI document uses the same session gate.
- Host validation checks the complete authority and requires a single Host header. Development Uvicorn runs without access logs. Source navigation converts CodeMirror positions to the API's zero-based Unicode code-point columns.
- Playwright allocates an owned child under the configured scratch parent. Teardown verifies the directory and ownership marker before removal. Dev test stand-ins inherit already-bound sockets. Evaluation starts CodeAtlas on port zero and reads the address that the server reserved and announced.

## Known limitations after review

Cases that the Step 8 fixes leave open. Each resolver case was reproduced on a small synthetic repository after the three lanes were merged.

### Resolvers (lane C)
- **Python, order of star imports:** if two `from x import *` in one scope provide the same name, the first one wins and the edge is `inferred`. Python uses the last one, so the target can be wrong.
- **Python, import and later variable of one name:** after `from a import run`, a module-level `run = other` is ignored. Calls to `run` stay `confirmed` calls to the import, which is wrong if the assignment always runs. The usual `except ImportError: run = None` is the reason why the import is preferred. Inside functions this case is `inferred`.
- **Rust, `use` inside functions:** these are merged per file. If two functions import different items under one name, the last import is used for both. The edges are `inferred`, as all Rust calls are.
- **Rust, child modules of `src/bin/*.rs`:** `mod helper;` in `src/bin/tool.rs` is not found at `src/bin/helper.rs`. The import is `unresolved`, and calls through `helper::` are missing. In `src/bin/tool/main.rs`, `mod` works, but `crate::` paths inside its child modules are `unresolved`.
- **C++ base classes:** a base class is found by its name, also if no included header declares it. Such an `inherits` edge is `inferred`.

### Indexing and jobs (lane A)
- **Writes during a refresh:** learning progress, saved answers and the AI cache share the database with the index. They wait up to 60 s for the transaction of a running refresh. On a repository so large that the transaction takes longer, such a write fails with "database is locked". Reads are not blocked.
- **Replaced import root:** if a component of a local import's path has become a symlink, the refresh fails and asks for a new import. A different real directory at the same path is accepted and indexed under the existing repository, including its AI consent.
- **Peak memory on macOS:** per-job memory is sampled from `/proc`. Without it, `peak_rss_mb` is the peak over the life of the server process, and the peak that includes the parse workers is not reported.

### Search and Ask (found by the Step 7 spot check)
- **Documentation instead of code:** for questions about where or how the code does something, Ask often retrieves and cites documentation. This happened in 7 of 10 spot-checked answers, and in 4 of them documentation was the only source. The citations are valid, because the text exists, but the grounding is in the wrong kind of source. Planned, not implemented: prefer code chunks over documentation in the Ask context for such questions.
- **Generated mirrors:** generated files are recognised by a marker in the header. A committed copy without one, such as Zod's `deno/lib`, is indexed beside its source and takes up result places. Planned, not implemented: detect such mirrors as generated files.
