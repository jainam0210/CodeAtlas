# Interview question bank: codeatlas

- Commit: `1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- Generated: 2026-12-16T17:57:19.052856Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Why does this project exist, and who is it for?

- Category: motivation
- Probing: Whether you understand the problem the code solves

**From the code:** The README describes it as: CodeAtlas is a local-first, read-only tool for understanding codebases. You import a Git repository, by URL or local path, and browse it through these features: (`README.md:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- What alternatives did you consider?

## Walk me through the high-level architecture.

- Category: architecture
- Probing: Whether you can explain how the parts fit together

**From the code:** Static imports group the code into these main subsystems: \`frontend/src\` (other, 58 files), \`tests/fixtures\` (tests, 60 files), \`evals/fixtures\` (other, 72 files), \`codeatlas/server\` (interface, 33 files), \`codeatlas/parsing\` (other, 46 files), \`codeatlas\` (other, 5 files).

Likely follow-ups:
- Which subsystem would you change first to add a feature?
- Where are the boundaries between layers?

## Why were these languages and frameworks chosen?

- Category: technology choices
- Probing: Your reasoning about tools and their trade-offs

**From the code:** Languages: json, python, typescript, markdown. Frameworks and libraries: Vite (build), Click (cli), Typer (cli), NumPy (data), HTTPX (http-client), Requests (http-client), Serde (serialization), TanStack Query (state). (`frontend/package.json:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/conftest.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml:17@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- What would you replace if you started again?

## What are the core data structures and why?

- Category: data structures
- Probing: Whether you know the central types and their invariants

**From the code:** The most central types are \`codeatlas.server.models.common.ApiModel\`, \`codeatlas.resolve.common.Target\`, \`evals.common.RunnerError\`, \`codeatlas.config.AppConfig\`, \`codeatlas.ai.errors.AiError\`, \`codeatlas.store.migrator.MigrationError\`. (`codeatlas/server/models/common.py:93-96@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/resolve/common.py:32-65@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `evals/common.py:86-87@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/config.py:28-126@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- How are these types validated?

## Explain the most important algorithm in the code.

- Category: algorithms
- Probing: Depth of understanding of the core logic and its cost

**From the code:** The largest central functions are \`codeatlas.graph.impact.impact\`, \`codeatlas.learning.path.build\_skeleton\`, \`codeatlas.indexing.jobs.\_run\_sampled\`, \`codeatlas.resolve.rustlang.RustResolver.resolve\_file\`; read them to explain the algorithms involved. (`codeatlas/graph/impact.py:123-330@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/learning/path.py:316-519@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/indexing/jobs.py:304-479@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/resolve/rustlang.py:243-416@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- What is its time complexity?

## How is data stored and accessed?

- Category: database design
- Probing: Understanding of persistence, schemas and queries

**From the code:** Not established by the code

Likely follow-ups:
- How are schema changes handled?

## How is the API designed?

- Category: api design
- Probing: Understanding of the external interface and its conventions

**From the code:** 49 endpoint(s) were detected (ANY 1, DELETE 2, GET 35, POST 10, PUT 1), for example \`GET /\`, \`GET /{path:path}\`, \`POST /repos/{repo\_id}/ask\`, \`POST /repos/{repo\_id}/consent\`, \`POST /repos/{repo\_id}/explain\`. (`codeatlas/server/app.py:154@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/app.py:174@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/routers/ai.py:61@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/routers/ai.py:101@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- How are errors returned to clients?
- How is the API versioned?

## How does the code handle concurrency?

- Category: concurrency
- Probing: Awareness of shared state, locking and async behaviour

**From the code:** Concurrency-related imports: \`asyncio\`, \`multiprocessing\`, \`threading\`. (`codeatlas/server/routers/repos.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/parsing/worker.py:17@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `benchmarks/run_indexing.py:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- Where could a race condition occur?

## How does the code handle security?

- Category: security
- Probing: Awareness of authentication, secrets and input validation

**From the code:** Security-related imports: \`hashlib\`, \`hmac\`, \`secrets\`. (`codeatlas/ai/cache.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/saved.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/cli.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- How are credentials stored?

## How are errors represented and handled?

- Category: error handling
- Probing: Whether failures are handled deliberately

**From the code:** Custom error types: \`codeatlas.ai.errors.AiError\`, \`codeatlas.ai.errors.NoProviderError\`, \`codeatlas.ai.errors.NoConsentError\`, \`codeatlas.ai.errors.RateLimitedError\`, \`codeatlas.ai.errors.ProviderTimeoutError\`, \`codeatlas.ai.errors.UpstreamError\` and 2 more. (`codeatlas/ai/errors.py:16-39@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/errors.py:42-45@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/errors.py:48-51@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/errors.py:54-71@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- Which errors reach the user?

## How is the code tested?

- Category: testing
- Probing: Testing strategy and coverage of critical paths

**From the code:** Tests live in \`e2e\`, \`evals\`, \`frontend/src\`, \`frontend/tests\`, \`tests\`. Test frameworks: Playwright, pytest, Vitest. (`e2e/package.json:14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `evals/test_evals.py:11@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/package.json:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- Which part is hardest to test, and why?

## Where are the performance-sensitive parts?

- Category: performance
- Probing: Ability to reason about hot paths and caching

**From the code:** Caching-related imports: \`functools\`. (`codeatlas/parsing/treesitter.py:20@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- How would you measure it?

## How would this scale with more load or data?

- Category: scalability
- Probing: Thinking about bottlenecks and horizontal scaling

**From the code:** Scaling-related building blocks: \`asyncio\`, \`multiprocessing\`, \`threading\`. (`codeatlas/server/routers/repos.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/parsing/worker.py:17@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

Likely follow-ups:
- What breaks first at ten times the load?

## What trade-offs does the design make?

- Category: tradeoffs
- Probing: Ability to weigh alternatives honestly

**From the code:** 5 import cycle(s) were found, e.g. \`tests/fixtures/import\_cycles/python/flasklike/\_\_init\_\_.py\`, \`tests/fixtures/import\_cycles/python/flasklike/helpers.py\`, \`tests/fixtures/import\_cycles/python/flasklike/stars.py\`, \`tests/fixtures/import\_cycles/python/flasklike/views.py\`.

Likely follow-ups:
- What would you do differently?

## What are the known limitations?

- Category: limitations
- Probing: Honesty about weaknesses

**From the code:** Static analysis limits: 1360 call(s) could not be resolved statically; 11 file(s) parsed only partially or failed. These are analysis limits, not necessarily product limitations.

Likely follow-ups:
- Which limitation matters most to users?

## What would you improve next?

- Category: future improvements
- Probing: Prioritisation and ownership

**From the code:** Candidates suggested by the structure: break the import cycles.

Likely follow-ups:
- How would you sequence the work?
