# Learning guide: codeatlas

- Commit: `1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- Generated: 2026-12-16T17:57:17.516155Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

Level: beginner. Progress: 0 of 40 items.

## 1. Purpose (not started)

Objectives:

- Explain in one or two sentences what this repository is for.
- Name the places where a user or another program starts using it.

Reading order:

1. `README.md`: README: the project's own description
2. `codeatlas/server/app.py`: entry point
3. `codeatlas/server/routers/ai.py`: entry point
4. `codeatlas/server/routers/export.py`: entry point
5. `frontend/src/api/types.ts`: one of the most central files
6. `codeatlas/server/models/common.py`: one of the most central files
7. `codeatlas/config.py`: one of the most central files

Key symbols:

- `codeatlas.server.models.common.ApiModel` (class) `codeatlas/server/models/common.py:93-96@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.config.AppConfig` (class) `codeatlas/config.py:28-126@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app.create_app` (function) `codeatlas/server/app.py:63-134@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.config.AppConfig.repo_dir` (method) `codeatlas/config.py:116-119@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.models.common.Citation` (class) `codeatlas/server/models/common.py:139-147@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.models.common.PageInfo` (class) `codeatlas/server/models/common.py:196-199@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Quiz:

- Which of these does \`codeatlas.server.app.create\_app\` call? Select all that apply. (`codeatlas/server/app.py:74@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/app.py:75@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.cli.\_version
  - codeatlas.parsing.modules.go\_package\_path
  - codeatlas.config.AppConfig
  - codeatlas.indexing.jobs.JobManager.\_\_init\_\_
- Which files import \`codeatlas/server/app.py\`? Select all that apply. (`tests/conftest.py:15@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/support/serve.py:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas/overview/\_\_init\_\_.py
  - codeatlas/ai/providers/groq.py
  - tests/conftest.py
  - e2e/support/serve.py

## 2. Technology stack (not started)

Objectives:

- List the languages and main frameworks, and where each one is declared.
- Know which manifest or configuration file to open for each tool.

Reading order:

1. `codeatlas/server/app.py`: uses the main frameworks
2. `pyproject.toml`: manifest or configuration file
3. `tests/fixtures/repos/pyshop/pyproject.toml`: manifest or configuration file
4. `evals/fixtures/go/go.mod`: manifest or configuration file
5. `evals/fixtures/javascript/package.json`: manifest or configuration file
6. `evals/fixtures/rust/Cargo.toml`: manifest or configuration file
7. `frontend/vite.config.ts`: manifest or configuration file
8. `frontend/package.json`: manifest or configuration file

Key symbols:

- `codeatlas.server.app.create_app` (function) `codeatlas/server/app.py:63-134@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa` (function) `codeatlas/server/app.py:137-182@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa.index` (function) `codeatlas/server/app.py:145-152@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app.dev_app` (function) `codeatlas/server/app.py:208-220@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app.postprocess_openapi` (function) `codeatlas/server/app.py:185-205@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa.home` (function) `codeatlas/server/app.py:154-172@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **HTTP request handling**: A web framework maps an HTTP method and path to a handler function that builds the response.
- **REST API design**: Resources are addressed by URL paths and manipulated with HTTP methods such as GET and POST; status codes report the outcome.
- **Data validation with schemas**: Declared schemas check and convert incoming data before the program uses it.
- **Asynchronous programming**: async/await lets one thread interleave many I/O-bound tasks instead of blocking on each one.
- **Component-based user interfaces**: The UI is built from reusable components that render from their inputs and state.
- **Client-side state management**: A store keeps shared application state in one place and notifies the views that depend on it.
- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.
- **Command-line interfaces**: A CLI parses arguments and options from the command line and dispatches to subcommands.
- **HTTP clients**: Programs call other services over HTTP, handling timeouts, retries and errors.
- **Containers**: A container image packages the program with its runtime so it runs the same way everywhere.
- **Static typing in Python**: Type hints document the expected types and let tools check them before running.
- **TypeScript types**: TypeScript adds static types to JavaScript; the compiler checks them and emits plain JavaScript.
- **Goroutines and channels**: Go runs functions concurrently as goroutines and passes values between them over channels.
- **Ownership and borrowing**: Rust tracks which part of the code owns each value, so memory is freed without a garbage collector.
- **Classes and interfaces on the JVM**: Java and Kotlin organise code in packages of classes; interfaces define contracts that classes implement.
- **Headers and translation units**: C and C++ declare interfaces in headers that are included into separately compiled source files.
- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.
- **Dependency injection**: Components receive their dependencies from outside instead of creating them, which makes them easier to replace in tests.

Exercises:

- (predict_impact) If the public interface of \`codeatlas/server/app.py\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`codeatlas.server.app.\_install\_spa\` call? (`codeatlas/server/app.py:143@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - frontend/src/features/graphs.CallScope
  - codeatlas.graph.model.RepoGraph.memo
  - evals.run\_retrieval.main
  - codeatlas.resolve.python.PythonModules.resolve
- What does \`codeatlas.server.app.dev\_app\` call? (`codeatlas/server/app.py:220@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.store.index\_store.delete\_files
  - frontend/src/App.Palette
  - codeatlas.ai.grounded.cache\_identity
  - codeatlas.server.app.create\_app

## 3. Entry points (not started)

Objectives:

- Find every entry point: scripts, main functions, servers and endpoints.
- Explain what happens first when each entry point starts.

Reading order:

1. `codeatlas/server/app.py`: defines endpoints
2. `codeatlas/server/routers/ai.py`: defines endpoints
3. `codeatlas/server/routers/export.py`: defines endpoints
4. `codeatlas/server/routers/graph.py`: defines endpoints
5. `codeatlas/server/routers/learning.py`: defines endpoints
6. `codeatlas/server/routers/meta.py`: defines endpoints
7. `codeatlas/server/routers/overview.py`: defines endpoints
8. `codeatlas/server/routers/repos.py`: defines endpoints

Key symbols:

- `codeatlas.server.app._install_spa.home` (function) `codeatlas/server/app.py:154-172@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa.spa` (function) `codeatlas/server/app.py:174-182@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.routers.ai.ask` (function) `codeatlas/server/routers/ai.py:61-98@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.routers.ai.set_consent` (function) `codeatlas/server/routers/ai.py:101-147@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.routers.ai.explain` (function) `codeatlas/server/routers/ai.py:150-161@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.routers.ai.create_saved_answer` (function) `codeatlas/server/routers/ai.py:164-191@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **HTTP request handling**: A web framework maps an HTTP method and path to a handler function that builds the response.
- **Command-line interfaces**: A CLI parses arguments and options from the command line and dispatches to subcommands.

Exercises:

- (locate) Which function handles \`GET /\`?

Quiz:

- Which endpoint is handled by \`codeatlas.server.app.\_install\_spa.home\`? (`codeatlas/server/app.py:154@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - POST /repos/{repo\_id}/learning/progress
  - GET /repos/{repo\_id}/overview
  - POST /repos/{repo\_id}/consent
  - GET /
- Which endpoint is handled by \`codeatlas.server.app.\_install\_spa.spa\`? (`codeatlas/server/app.py:174@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - POST /repos/{repo\_id}/refresh
  - GET /repos
  - GET /repos/{repo\_id}/search
  - GET /{path:path}

## 4. Major components (not started)

Objectives:

- Name the main subsystems and what each is responsible for.
- Describe which subsystems depend on which.

Reading order:

1. `frontend/src/api/types.ts`: most central file of subsystem frontend/src
2. `evals/fixtures/c/include/left.h`: most central file of subsystem evals/fixtures
3. `codeatlas/server/models/common.py`: most central file of subsystem codeatlas/server
4. `codeatlas/parsing/facts.py`: most central file of subsystem codeatlas/parsing
5. `codeatlas/config.py`: most central file of subsystem codeatlas
6. `codeatlas/ai/redaction.py`: most central file of subsystem codeatlas/ai

Key symbols:

- `codeatlas.server.models.common.ApiModel` (class) `codeatlas/server/models/common.py:93-96@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.config.AppConfig` (class) `codeatlas/config.py:28-126@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.redaction.redact` (function) `codeatlas/ai/redaction.py:53-71@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.config.AppConfig.repo_dir` (method) `codeatlas/config.py:116-119@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.models.common.Citation` (class) `codeatlas/server/models/common.py:139-147@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.models.common.PageInfo` (class) `codeatlas/server/models/common.py:196-199@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **Component-based user interfaces**: The UI is built from reusable components that render from their inputs and state.
- **Headers and translation units**: C and C++ declare interfaces in headers that are included into separately compiled source files.
- **Dependency injection**: Components receive their dependencies from outside instead of creating them, which makes them easier to replace in tests.

Exercises:

- (predict_impact) If the public interface of \`frontend/src/api/types.ts\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- Which files import \`frontend/src/api/types.ts\`? Select all that apply. (`frontend/src/mocks/fixtures/base.ts:6@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/api/client.ts:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - frontend/src/features/common.ts
  - tests/fixtures/repos/tsweb/src/index.ts
  - frontend/src/mocks/fixtures/base.ts
  - frontend/src/api/client.ts
- Which files import \`evals/fixtures/c/include/left.h\`? Select all that apply. (`evals/fixtures/c/include/right.h:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `evals/fixtures/c/src/leaf.c:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - evals/fixtures/c/include/api.h
  - evals/fixtures/c/src/leaf.c
  - tests/fixtures/repos/cutil/src/main.c
  - evals/fixtures/c/include/right.h

## 5. Core domain logic (not started)

Objectives:

- Identify the central types and functions of the problem domain.
- Explain the main rules the domain code enforces.

Reading order:

1. `frontend/src/api/types.ts`: domain logic (by layer hint and PageRank)
2. `frontend/src/api/schema.d.ts`: domain logic (by layer hint and PageRank)
3. `evals/fixtures/c/include/left.h`: domain logic (by layer hint and PageRank)
4. `evals/fixtures/c/include/right.h`: domain logic (by layer hint and PageRank)
5. `codeatlas/parsing/facts.py`: domain logic (by layer hint and PageRank)
6. `codeatlas/config.py`: domain logic (by layer hint and PageRank)
7. `codeatlas/ai/redaction.py`: domain logic (by layer hint and PageRank)
8. `codeatlas/resolve/context.py`: domain logic (by layer hint and PageRank)

Key symbols:

- `codeatlas.resolve.context.Tracker.add` (method) `codeatlas/resolve/context.py:130-131@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.config.AppConfig` (class) `codeatlas/config.py:28-126@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.redaction.redact` (function) `codeatlas/ai/redaction.py:53-71@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.context.Lookup.file` (method) `codeatlas/resolve/context.py:224-226@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.context.dirname` (function) `codeatlas/resolve/context.py:47-48@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.context.Lookup.path_exists` (method) `codeatlas/resolve/context.py:232-234@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **Data validation with schemas**: Declared schemas check and convert incoming data before the program uses it.
- **Client-side state management**: A store keeps shared application state in one place and notifies the views that depend on it.
- **Static typing in Python**: Type hints document the expected types and let tools check them before running.
- **TypeScript types**: TypeScript adds static types to JavaScript; the compiler checks them and emits plain JavaScript.
- **Ownership and borrowing**: Rust tracks which part of the code owns each value, so memory is freed without a garbage collector.
- **Classes and interfaces on the JVM**: Java and Kotlin organise code in packages of classes; interfaces define contracts that classes implement.

Exercises:

- (locate) Which file defines \`codeatlas.resolve.context.Tracker.add\`?
- (predict_impact) If the public interface of \`frontend/src/api/schema.d.ts\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`codeatlas.resolve.context.Lookup.file\` call? (`codeatlas/resolve/context.py:225@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - benchmarks.run\_indexing.index\_path
  - codeatlas.parsing.lang\_std.JavaAdapter.imports
  - frontend/src/features/ai.Settings
  - codeatlas.resolve.context.Tracker.add
- What does \`codeatlas.resolve.context.Lookup.path\_exists\` call? (`codeatlas/resolve/context.py:233@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.resolve.typescript.TsResolver.module\_export
  - codeatlas.search.embeddings.FastEmbedEmbedder.embed\_query
  - codeatlas.resolve.typescript.TsResolver.resolve\_file
  - codeatlas.resolve.context.Tracker.add

## 6. Key execution paths (not started)

Objectives:

- Trace a request or command from its entry point through the static call graph.
- Point out calls the static analysis could not resolve.

Reading order:

1. `codeatlas/server/app.py`: on a key call path
2. `codeatlas/server/routers/ai.py`: on a key call path
3. `codeatlas/server/routers/export.py`: endpoint handler
4. `codeatlas/server/routers/graph.py`: endpoint handler
5. `codeatlas/server/routers/learning.py`: endpoint handler
6. `codeatlas/server/routers/meta.py`: endpoint handler
7. `codeatlas/server/routers/overview.py`: endpoint handler
8. `codeatlas/server/routers/repos.py`: endpoint handler

Key symbols:

- `codeatlas.server.app.create_app` (function) `codeatlas/server/app.py:63-134@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa` (function) `codeatlas/server/app.py:137-182@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app._install_spa.index` (function) `codeatlas/server/app.py:145-152@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app.dev_app` (function) `codeatlas/server/app.py:208-220@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.app.postprocess_openapi` (function) `codeatlas/server/app.py:185-205@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.routers.learning._depth` (function) `codeatlas/server/routers/learning.py:38-39@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Call path (confirmed): `codeatlas.server.app._install_spa.home` → `codeatlas.server.app._install_spa.index`

- `codeatlas.server.app._install_spa.home` → `codeatlas.server.app._install_spa.index` `codeatlas/server/app.py:157@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Call path (inferred): `codeatlas.server.app._install_spa.spa` → `codeatlas.resolve.python.PythonModules.resolve` → `codeatlas.resolve.python.PythonModules.importable` → `codeatlas.resolve.context.Lookup.python_modules` → `codeatlas.resolve.context.Tracker.add`

- `codeatlas.server.app._install_spa.spa` → `codeatlas.resolve.python.PythonModules.resolve` `codeatlas/server/app.py:178@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.python.PythonModules.resolve` → `codeatlas.resolve.python.PythonModules.importable` `codeatlas/resolve/python.py:160@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.python.PythonModules.importable` → `codeatlas.resolve.context.Lookup.python_modules` `codeatlas/resolve/python.py:101@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.context.Lookup.python_modules` → `codeatlas.resolve.context.Tracker.add` `codeatlas/resolve/context.py:275@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Call path (inferred): `codeatlas.server.routers.ai.ask` → `codeatlas.server.services.open_search_env` → `codeatlas.store.index_store.open_index` → `codeatlas.store.db.connect` → `codeatlas.resolve.python.PythonModules.resolve`

- `codeatlas.server.routers.ai.ask` → `codeatlas.server.services.open_search_env` `codeatlas/server/routers/ai.py:73@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.services.open_search_env` → `codeatlas.store.index_store.open_index` `codeatlas/server/services.py:89@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.store.index_store.open_index` → `codeatlas.store.db.connect` `codeatlas/store/index_store.py:33@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.store.db.connect` → `codeatlas.resolve.python.PythonModules.resolve` `codeatlas/store/db.py:20@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **HTTP request handling**: A web framework maps an HTTP method and path to a handler function that builds the response.
- **REST API design**: Resources are addressed by URL paths and manipulated with HTTP methods such as GET and POST; status codes report the outcome.
- **Asynchronous programming**: async/await lets one thread interleave many I/O-bound tasks instead of blocking on each one.

Exercises:

- (trace) Trace a static call path from \`codeatlas.server.app.\_install\_spa.home\` to \`codeatlas.server.app.\_install\_spa.index\`. List each function in order.
- (trace) Trace a static call path from \`codeatlas.server.app.\_install\_spa.spa\` to \`codeatlas.resolve.context.Tracker.add\`. List each function in order.

Quiz:

- Which files import \`codeatlas/server/routers/ai.py\`? Select all that apply. (`codeatlas/server/app.py:27@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/routers/learning.py:31@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas/learning/progress.py
  - codeatlas/ai/providers/mock.py
  - codeatlas/server/app.py
  - codeatlas/server/routers/learning.py
- Which file imports \`codeatlas/server/routers/export.py\`? (`codeatlas/server/app.py:27@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - tests/fixtures/import\_cycles/python/flasklike/stars.py
  - codeatlas/ai/providers/\_\_init\_\_.py
  - codeatlas/server/git\_service.py
  - codeatlas/server/app.py

## 7. Persistence and integrations (not started)

Objectives:

- Find where data is stored and loaded.
- List the external services and libraries the code talks to.

Reading order:

1. `benchmarks/run_indexing.py`: uses sqlite3 (db-driver)
2. `evals/run_ai.py`: uses openai (ai-sdk)
3. `codeatlas/server/services.py`: uses sqlite3 (db-driver)
4. `codeatlas/server/source_service.py`: uses sqlite3 (db-driver)
5. `codeatlas/server/git_service.py`: uses sqlite3 (db-driver)
6. `codeatlas/ai/client.py`: uses sqlite3 (db-driver)
7. `codeatlas/ai/context.py`: uses sqlite3 (db-driver)
8. `codeatlas/ai/cache.py`: uses sqlite3 (db-driver)

Key symbols:

- `codeatlas.server.services.index_db` (function) `codeatlas/server/services.py:52-64@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.services.services` (function) `codeatlas/server/services.py:31-33@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.services.app_db` (function) `codeatlas/server/services.py:36-42@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.context.file_context` (function) `codeatlas/ai/context.py:393-414@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.server.source_service._read` (function) `codeatlas/server/source_service.py:51-59@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.client.AiClient.generate_json` (method) `codeatlas/ai/client.py:306-331@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **HTTP clients**: Programs call other services over HTTP, handling timeouts, retries and errors.

Exercises:

- (locate) Which file defines \`codeatlas.server.services.index\_db\`?

Quiz:

- Which of these does \`codeatlas.server.services.index\_db\` call? Select all that apply. (`codeatlas/server/services.py:60@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/services.py:59@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.graph.model.RepoGraph.unresolved\_count
  - frontend/src/mocks/fixtures/base.citation
  - codeatlas.store.index\_store.open\_index
  - codeatlas.server.services.services
- Which of these does \`codeatlas.server.services.app\_db\` call? Select all that apply. (`codeatlas/server/services.py:38@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/services.py:38@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.ai.context.symbol\_context
  - codeatlas.server.routers.meta.get\_usage
  - codeatlas.store.app\_store.open\_app
  - codeatlas.server.services.services

## 8. Testing and error handling (not started)

Objectives:

- Find the tests and what they cover.
- Explain how errors are represented and reported.

Reading order:

1. `codeatlas/ai/errors.py`: defines AiError
2. `e2e/tests/real-backend.spec.ts`: test file
3. `tests/test_ai_providers.py`: test file
4. `tests/test_git.py`: test file
5. `tests/test_security.py`: test file
6. `evals/test_evals.py`: test file

Key symbols:

- `codeatlas.ai.errors.AiError` (class) `codeatlas/ai/errors.py:16-39@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.errors.NoProviderError` (class) `codeatlas/ai/errors.py:42-45@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.errors.NoConsentError` (class) `codeatlas/ai/errors.py:48-51@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.errors.RateLimitedError` (class) `codeatlas/ai/errors.py:54-71@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.errors.ProviderTimeoutError` (class) `codeatlas/ai/errors.py:74-77@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.errors.UpstreamError` (class) `codeatlas/ai/errors.py:80-83@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **Automated testing**: Tests call the code with known inputs and assert on the outputs, so regressions are caught automatically.

Exercises:

- (locate) Which file defines \`codeatlas.ai.errors.AiError\`?

Quiz:

- Which files import \`codeatlas/ai/errors.py\`? Select all that apply. (`codeatlas/ai/budget.py:19@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/client.py:33@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas/store/index\_store.py
  - tests/test\_redaction.py
  - codeatlas/ai/client.py
  - codeatlas/ai/budget.py

## 9. Important algorithms (not started)

Objectives:

- Read the largest and most central functions closely.
- Explain the algorithm each one implements and its cost.

Reading order:

1. `frontend/src/App.tsx`: contains Workspace (large and central)
2. `codeatlas/resolve/rustlang.py`: contains resolve\_file (large and central)
3. `codeatlas/learning/path.py`: contains build\_skeleton (large and central)
4. `codeatlas/graph/impact.py`: contains impact (large and central)
5. `codeatlas/indexing/jobs.py`: contains \_run\_sampled (large and central)

Key symbols:

- `codeatlas.graph.impact.impact` (function) `codeatlas/graph/impact.py:123-330@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.learning.path.build_skeleton` (function) `codeatlas/learning/path.py:316-519@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.indexing.jobs._run_sampled` (function) `codeatlas/indexing/jobs.py:304-479@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.resolve.rustlang.RustResolver.resolve_file` (method) `codeatlas/resolve/rustlang.py:243-416@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `frontend/src/App.Workspace` (function) `frontend/src/App.tsx:182-350@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **Asynchronous programming**: async/await lets one thread interleave many I/O-bound tasks instead of blocking on each one.
- **Goroutines and channels**: Go runs functions concurrently as goroutines and passes values between them over channels.

Exercises:

- (locate) Which file defines \`codeatlas.graph.impact.impact\`?

Quiz:

- Which of these does \`codeatlas.graph.impact.impact\` call? Select all that apply. (`codeatlas/graph/impact.py:203@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/graph/impact.py:137@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.overview.facts.languages
  - codeatlas.graph.views.Aggregate.model
  - codeatlas.indexing.jobs.JobManager.join
  - codeatlas.graph.model.RepoGraph.in\_edges
- Which of these does \`codeatlas.learning.path.build\_skeleton\` call? Select all that apply. (`codeatlas/learning/path.py:328@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/learning/path.py:482@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.cli.import\_repo
  - evals.fixtures.python.pkg.rival.shared
  - codeatlas.graph.model.RepoGraph.pagerank
  - codeatlas.graph.model.RepoGraph.sccs

## 10. Trade-offs (not started)

Objectives:

- Spot dependency cycles, layer crossings and highly coupled files.
- Discuss what these choices make easy and what they make hard.

Reading order:

1. `codeatlas/server/app.py`: high betweenness: many dependency paths cross it
2. `evals/fixtures/c/include/left.h`: in an import cycle of 2 files
3. `evals/fixtures/c/include/right.h`: in an import cycle of 2 files
4. `evals/fixtures/rust/src/lib.rs`: in an import cycle of 2 files
5. `evals/fixtures/rust/src/leaf.rs`: in an import cycle of 2 files
6. `codeatlas/ai/budget.py`: in an import cycle of 2 files
7. `codeatlas/ai/context.py`: in an import cycle of 2 files
8. `codeatlas/indexing/pipeline.py`: high betweenness: many dependency paths cross it

Key symbols:

- `codeatlas.server.app.create_app` (function) `codeatlas/server/app.py:63-134@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.indexing.pipeline.index_repository` (function) `codeatlas/indexing/pipeline.py:888-915@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.indexing.pipeline.Indexer.__init__` (method) `codeatlas/indexing/pipeline.py:216-237@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `fixture_rust::leaf::Leaf::cycle_a` (method) `evals/fixtures/rust/src/leaf.rs:12-14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `fixture_rust::leaf::Leaf::cycle_b` (method) `evals/fixtures/rust/src/leaf.rs:16-18@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- `codeatlas.ai.context.file_context` (function) `codeatlas/ai/context.py:393-414@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

Prerequisites (general knowledge):

- **REST API design**: Resources are addressed by URL paths and manipulated with HTTP methods such as GET and POST; status codes report the outcome.
- **Goroutines and channels**: Go runs functions concurrently as goroutines and passes values between them over channels.
- **Module dependency cycles**: When modules import each other in a cycle, none can be understood or changed alone.

Exercises:

- (predict_impact) If the public interface of \`evals/fixtures/c/include/left.h\` changed, which files would be affected first? List the files that import it directly.

Quiz:

- What does \`codeatlas.indexing.pipeline.index\_repository\` call? (`codeatlas/indexing/pipeline.py:905@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - codeatlas.gitinfo.history.history\_limited
  - codeatlas.learning.path.to\_stage
  - codeatlas.gitinfo.history.clear\_history
  - codeatlas.indexing.pipeline.Indexer.\_\_init\_\_
- What does \`fixture\_rust::leaf::Leaf::cycle\_a\` call? (`evals/fixtures/rust/src/leaf.rs:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
  - frontend/src/features/queries.repoQuery
  - codeatlas.search.vectors.VectorCache.invalidate
  - scripts.measure\_index\_rss.Sampler.\_\_enter\_\_
  - fixture\_rust::leaf::Leaf::cycle\_b
