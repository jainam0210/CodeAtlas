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
