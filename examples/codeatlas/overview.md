# Repository overview: codeatlas

- Commit: `1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- Generated: 2026-12-16T17:57:13.435726Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Extracted from the repository

> CodeAtlas is a local-first, read-only tool for understanding codebases. You import a Git repository, by URL or local path, and browse it through these features: (`README.md:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

### Languages

| Language | Tier | Files | LOC | Share |
|---|---|---|---|---|
| json | basic | 34 | 59939 | 50.8% |
| python | deep | 193 | 39241 | 33.3% |
| typescript | deep | 85 | 14606 | 12.4% |
| markdown | basic | 22 | 2519 | 2.1% |
| css | basic | 1 | 592 | 0.5% |
| sql | basic | 10 | 295 | 0.2% |
| go | standard | 9 | 88 | 0.1% |
| toml | basic | 5 | 88 | 0.1% |
| java | standard | 12 | 86 | 0.1% |
| cpp | standard | 9 | 67 | 0.1% |
| yaml | basic | 4 | 64 | 0.1% |
| shell | basic | 3 | 63 | 0.1% |
| c | standard | 11 | 61 | 0.1% |
| rust | standard | 10 | 61 | 0.1% |
| gitignore | basic | 4 | 56 | 0.1% |
| javascript | deep | 8 | 49 | 0.0% |
| kotlin | standard | 9 | 43 | 0.0% |
| makefile | basic | 2 | 41 | 0.0% |
| html | basic | 1 | 13 | 0.0% |
| xml | basic | 1 | 13 | 0.0% |
| cmake | basic | 1 | 2 | 0.0% |
| dockerfile | basic | 1 | 2 | 0.0% |
| env | basic | 1 | 1 | 0.0% |

### Frameworks

- Vite (build, `^8.4.0`) (`frontend/package.json:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Click (cli) (`tests/conftest.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Typer (cli, `>=0.15`) (`pyproject.toml:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- NumPy (data, `>=2.5.5`) (`pyproject.toml:17@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- HTTPX (http-client) (`tests/test_ai_client.py:394@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Requests (http-client, `==2.32.3`) (`tests/fixtures/repos/pyshop/pyproject.toml:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Serde (serialization, `1`) (`tests/fixtures/repos/rscli/Cargo.toml:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- TanStack Query (state, `^5.108.7`) (`frontend/package.json:27@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Playwright (testing, `^1.66.0`) (`e2e/package.json:14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/package.json:45@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- pytest (testing) (`evals/test_evals.py:11@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Vitest (testing, `^5.1.2`) (`frontend/package.json:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- React (ui, `^19.3.1`) (`frontend/package.json:19@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- React DOM (ui, `^19.3.1`) (`frontend/package.json:37@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Tailwind CSS (ui, `^4.3.5`) (`frontend/package.json:26@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Pydantic (validation, `>=2.9`) (`pyproject.toml:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- chi (web, `v5.0.12`) (`tests/fixtures/repos/goapi/go.mod:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Express (web, `^4.19.0`) (`tests/fixtures/repos/tsweb/package.json:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/fixtures/repos/tsweb/src/index.ts:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- FastAPI (web, `>=0.115`) (`pyproject.toml:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/fixtures/repos/pyshop/pyproject.toml:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/app.py:154@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- net/http (web) (`tests/fixtures/repos/goapi/main.go:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Spring (web) (`tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- Starlette (web) (`codeatlas/server/problems.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

### Major modules

- `frontend/src`: 58 files, layer hint other, PageRank 0.1645
- `tests/fixtures`: 60 files, layer hint tests, PageRank 0.1324
- `evals/fixtures`: 72 files, layer hint other, PageRank 0.1282
- `codeatlas/server`: 33 files, layer hint interface, PageRank 0.1024
- `codeatlas/parsing`: 46 files, layer hint other, PageRank 0.0748
- `codeatlas`: 5 files, layer hint other, PageRank 0.0536
- `codeatlas/ai`: 23 files, layer hint other, PageRank 0.0532
- `tests`: 35 files, layer hint tests, PageRank 0.0433
- `codeatlas/store`: 16 files, layer hint persistence, PageRank 0.0407
- `codeatlas/resolve`: 10 files, layer hint other, PageRank 0.0245

### Important files

- `codeatlas/config.py`: high PageRank (\#1); imported by 35 files
- `codeatlas/server/models/common.py`: high PageRank (\#2); imported by 49 files
- `frontend/src/api/types.ts`: high PageRank (\#3); imported by 34 files
- `frontend/src/api/schema.d.ts`: high PageRank (\#4); imported by 3 files
- `codeatlas/parsing/facts.py`: high PageRank (\#5); imported by 17 files
- `codeatlas/ai/redaction.py`: high PageRank (\#6); imported by 11 files
- `evals/fixtures/c/include/left.h`: high PageRank (\#7); imported by 2 files
- `evals/fixtures/c/include/right.h`: high PageRank (\#8); imported by 1 file
- `codeatlas/resolve/context.py`: high PageRank (\#9); imported by 12 files
- `codeatlas/store/db.py`: high PageRank (\#10); imported by 4 files
- `benchmarks/run_indexing.py`: static entry-point candidate; imported by 1 file
- `evals/run_ai.py`: static entry-point candidate; imported by 1 file
- `evals/run_impact.py`: static entry-point candidate; imported by 1 file
- `evals/run_retrieval.py`: static entry-point candidate; imported by 1 file
- `evals/run_static.py`: static entry-point candidate; imported by 1 file

### Entry points

- python\_main: `benchmarks.run_indexing (__main__)` (`benchmarks/run_indexing.py:413@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `benchmarks/run_indexing.py:413@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `codeatlas.__main__ (__main__)` (`codeatlas/__main__.py:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `codeatlas/__main__.py:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `evals.run_ai (__main__)` (`evals/run_ai.py:399@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `evals/run_ai.py:399@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `evals.run_impact (__main__)` (`evals/run_impact.py:283@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `evals/run_impact.py:283@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `evals.run_retrieval (__main__)` (`evals/run_retrieval.py:379@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `evals/run_retrieval.py:379@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `evals.run_static (__main__)` (`evals/run_static.py:285@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `evals/run_static.py:285@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- project\_script: `codeatlas` (`pyproject.toml:26@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · declared value `codeatlas.cli:app`
- python\_main: `scripts.export_openapi (__main__)` (`scripts/export_openapi.py:45@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `scripts/export_openapi.py:45@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- python\_main: `scripts.measure_index_rss (__main__)` (`scripts/measure_index_rss.py:149@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `scripts/measure_index_rss.py:149@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- go\_main: `example.com/goapi (func main)` (`tests/fixtures/repos/goapi/main.go:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `tests/fixtures/repos/goapi/main.go:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- jvm\_main: `com.acme.App.main` (`tests/fixtures/repos/javalib/src/main/java/com/acme/App.java:6@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `tests/fixtures/repos/javalib/src/main/java/com/acme/App.java:6@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- jvm\_main: `com.acme.main` (`tests/fixtures/repos/ktapp/src/main/kotlin/com/acme/Main.kt:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `tests/fixtures/repos/ktapp/src/main/kotlin/com/acme/Main.kt:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- project\_script: `pyshop` (`tests/fixtures/repos/pyshop/pyproject.toml:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · declared value `shop.cli:main`
- python\_main: `tests.fixtures.repos.pyshop.shop.cli (__main__)` (`tests/fixtures/repos/pyshop/shop/cli.py:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `tests/fixtures/repos/pyshop/shop/cli.py:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`
- rust\_main: `rscli (fn main)` (`tests/fixtures/repos/rscli/src/main.rs:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`) · indexed target `tests/fixtures/repos/rscli/src/main.rs:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`

### Endpoints

- `GET /` (fastapi) handled by `codeatlas.server.app._install_spa.home` (`codeatlas/server/app.py:154@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /{path:path}` (fastapi) handled by `codeatlas.server.app._install_spa.spa` (`codeatlas/server/app.py:174@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/ask` (fastapi) handled by `codeatlas.server.routers.ai.ask` (`codeatlas/server/routers/ai.py:61@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/consent` (fastapi) handled by `codeatlas.server.routers.ai.set_consent` (`codeatlas/server/routers/ai.py:101@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/explain` (fastapi) handled by `codeatlas.server.routers.ai.explain` (`codeatlas/server/routers/ai.py:150@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/saved-answers` (fastapi) handled by `codeatlas.server.routers.ai.create_saved_answer` (`codeatlas/server/routers/ai.py:164@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/saved-answers` (fastapi) handled by `codeatlas.server.routers.ai.list_saved_answers` (`codeatlas/server/routers/ai.py:194@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `DELETE /repos/{repo_id}/saved-answers/{answer_id}` (fastapi) handled by `codeatlas.server.routers.ai.delete_saved_answer` (`codeatlas/server/routers/ai.py:200@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/export` (fastapi) handled by `codeatlas.server.routers.export.export` (`codeatlas/server/routers/export.py:16@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/graph` (fastapi) handled by `codeatlas.server.routers.graph.get_graph` (`codeatlas/server/routers/graph.py:30@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/callpaths` (fastapi) handled by `codeatlas.server.routers.graph.get_callpaths` (`codeatlas/server/routers/graph.py:111@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/callgraph` (fastapi) handled by `codeatlas.server.routers.graph.get_callgraph` (`codeatlas/server/routers/graph.py:138@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/metrics` (fastapi) handled by `codeatlas.server.routers.graph.get_metrics` (`codeatlas/server/routers/graph.py:162@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/impact` (fastapi) handled by `codeatlas.server.routers.graph.get_impact` (`codeatlas/server/routers/graph.py:178@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/learning` (fastapi) handled by `codeatlas.server.routers.learning.get_learning` (`codeatlas/server/routers/learning.py:42@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/learning/progress` (fastapi) handled by `codeatlas.server.routers.learning.post_learning_progress` (`codeatlas/server/routers/learning.py:76@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/interview` (fastapi) handled by `codeatlas.server.routers.learning.get_interview` (`codeatlas/server/routers/learning.py:93@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/interview/rating` (fastapi) handled by `codeatlas.server.routers.learning.post_interview_rating` (`codeatlas/server/routers/learning.py:126@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/interview/grade` (fastapi) handled by `codeatlas.server.routers.learning.post_interview_grade` (`codeatlas/server/routers/learning.py:142@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /settings` (fastapi) handled by `codeatlas.server.routers.meta.get_settings` (`codeatlas/server/routers/meta.py:48@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `PUT /settings` (fastapi) handled by `codeatlas.server.routers.meta.put_settings` (`codeatlas/server/routers/meta.py:54@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /providers` (fastapi) handled by `codeatlas.server.routers.meta.get_providers` (`codeatlas/server/routers/meta.py:72@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /languages` (fastapi) handled by `codeatlas.server.routers.meta.get_languages` (`codeatlas/server/routers/meta.py:123@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /usage` (fastapi) handled by `codeatlas.server.routers.meta.get_usage` (`codeatlas/server/routers/meta.py:128@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/overview` (fastapi) handled by `codeatlas.server.routers.overview.get_overview` (`codeatlas/server/routers/overview.py:36@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/architecture` (fastapi) handled by `codeatlas.server.routers.overview.get_architecture` (`codeatlas/server/routers/overview.py:58@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/git/hotspots` (fastapi) handled by `codeatlas.server.routers.overview.get_git_hotspots` (`codeatlas/server/routers/overview.py:89@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/git/history` (fastapi) handled by `codeatlas.server.routers.overview.get_git_history` (`codeatlas/server/routers/overview.py:104@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/git/cochange` (fastapi) handled by `codeatlas.server.routers.overview.get_git_cochange` (`codeatlas/server/routers/overview.py:121@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/git/activity` (fastapi) handled by `codeatlas.server.routers.overview.get_git_activity` (`codeatlas/server/routers/overview.py:137@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos` (fastapi) handled by `codeatlas.server.routers.repos.create_repo` (`codeatlas/server/routers/repos.py:55@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos` (fastapi) handled by `codeatlas.server.routers.repos.list_repos` (`codeatlas/server/routers/repos.py:103@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}` (fastapi) handled by `codeatlas.server.routers.repos.get_repo` (`codeatlas/server/routers/repos.py:109@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `DELETE /repos/{repo_id}` (fastapi) handled by `codeatlas.server.routers.repos.delete_repo` (`codeatlas/server/routers/repos.py:178@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /repos/{repo_id}/refresh` (fastapi) handled by `codeatlas.server.routers.repos.refresh_repo` (`codeatlas/server/routers/repos.py:243@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /jobs/{job_id}` (fastapi) handled by `codeatlas.server.routers.repos.get_job` (`codeatlas/server/routers/repos.py:268@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /jobs/{job_id}/events` (fastapi) handled by `codeatlas.server.routers.repos.job_events` (`codeatlas/server/routers/repos.py:277@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/search` (fastapi) handled by `codeatlas.server.routers.search.search` (`codeatlas/server/routers/search.py:28@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/tree` (fastapi) handled by `codeatlas.server.routers.source.get_tree` (`codeatlas/server/routers/source.py:38@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/file` (fastapi) handled by `codeatlas.server.routers.source.get_file` (`codeatlas/server/routers/source.py:54@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/definition` (fastapi) handled by `codeatlas.server.routers.source.get_definition` (`codeatlas/server/routers/source.py:64@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/references` (fastapi) handled by `codeatlas.server.routers.source.get_references` (`codeatlas/server/routers/source.py:80@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/symbols` (fastapi) handled by `codeatlas.server.routers.source.list_symbols` (`codeatlas/server/routers/source.py:97@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /repos/{repo_id}/symbols/{symbol_id}` (fastapi) handled by `codeatlas.server.routers.source.get_symbol` (`codeatlas/server/routers/source.py:117@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `ANY /items` (net/http) (`tests/fixtures/repos/goapi/main.go:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /hello` (spring) handled by `com.acme.web.HelloController.hello` (`tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /orders/{order_id}` (fastapi) handled by `tests.fixtures.repos.pyshop.shop.api.get_order` (`tests/fixtures/repos/pyshop/shop/api.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `POST /orders` (fastapi) handled by `tests.fixtures.repos.pyshop.shop.api.create_order` (`tests/fixtures/repos/pyshop/shop/api.py:15@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `GET /cart` (express) (`tests/fixtures/repos/tsweb/src/index.ts:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

### External dependencies

- `pytest` (pypi): imported by 33 file(s) (`evals/test_evals.py:11@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/conftest.py:6@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/test_ai_client.py:15@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `fastapi` (pypi, `>=0.115`): imported by 27 file(s) (`codeatlas/server/app.py:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/app.py:14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/app.py:21@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `pydantic` (pypi, `>=2.9`): imported by 21 file(s) (`codeatlas/ai/client.py:28@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/schemas.py:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/config.py:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@tanstack/react-query` (npm, `^5.108.7`): imported by 19 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.test.tsx:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `react` (npm, `^19.3.1`): imported by 18 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `lucide-react` (npm, `^1.91.0`): imported by 15 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/ai.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@playwright/test` (npm, `^1.66.0`): imported by 9 file(s) · devDependencies (`e2e/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/playwright.config.ts:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/tests/graph.spec.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `vitest` (npm, `^5.1.2`): imported by 9 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.test.tsx:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/api/sse.test.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@base-ui/react` (npm, `^1.9.0`): imported by 7 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `msw` (npm, `^3.0.10`): imported by 7 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.test.tsx:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/mocks/browser.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `path` (node): imported by 7 file(s) (`e2e/playwright.config.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/support/env.ts:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/support/global-setup.ts:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@testing-library/react` (npm, `^16.3.3`): imported by 6 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.test.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/lane-b.test.tsx:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `fs` (node): imported by 6 file(s) (`e2e/support/env.ts:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/support/global-setup.ts:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/support/global-teardown.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `numpy` (pypi, `>=2.5.5`): imported by 6 file(s) (`codeatlas/ai/embedding.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/search/embeddings.py:29@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/search/embeddings.py:30@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `cn` (npm, `^0.5.2`): imported by 5 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/components/ui/badge.tsx:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/components/ui/button.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `networkx` (pypi, `>=3.4`): imported by 5 file(s) (`codeatlas/graph/architecture.py:17@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/graph/impact.py:14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/graph/model.py:19@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `tree_sitter` (pypi): imported by 5 file(s) (`codeatlas/parsing/lang_python.py:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/parsing/lang_std.py:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/parsing/lang_ts.py:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@testing-library/user-event` (npm, `^14.6.15`): imported by 4 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/App.test.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/ui.test.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `openai` (pypi, ai-sdk, `>=3.68.0`): imported by 4 file(s) (`codeatlas/ai/providers/groq.py:51@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/providers/groq.py:95@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `evals/run_ai.py:191@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `psutil` (pypi): imported by 4 file(s) (`benchmarks/run_indexing.py:18@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `evals/common.py:250@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `scripts/measure_index_rss.py:25@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `google` (pypi, cloud-sdk): imported by 3 file(s) (`codeatlas/ai/providers/gemini.py:36@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/providers/gemini.py:77@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/ai/providers/gemini.py:78@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@codemirror/view` (npm, `^6.44.3`): imported by 2 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:6@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `child_process` (node): imported by 2 file(s) (`e2e/support/global-setup.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/tests/teardown.spec.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `class-variance-authority` (npm, `^0.7.1`): imported by 2 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/components/ui/badge.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/components/ui/button.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `httpx` (pypi, http-client): imported by 2 file(s) (`tests/test_ai_client.py:394@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/test_ai_providers.py:483@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/test_ai_providers.py:588@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `keyring` (pypi, `>=25.7.0`): imported by 2 file(s) (`codeatlas/ai/keys.py:26@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/test_ai_client.py:254@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `os` (node): imported by 2 file(s) (`e2e/support/env.ts:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `e2e/tests/teardown.spec.ts:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `starlette` (pypi): imported by 2 file(s) (`codeatlas/server/problems.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/security.py:18@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `codeatlas/server/security.py:19@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `typer` (pypi, `>=0.15`): imported by 2 file(s) (`codeatlas/cli.py:18@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/conftest.py:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `uvicorn` (pypi, `>=0.32`): imported by 2 file(s) (`codeatlas/cli.py:186@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/test_cli.py:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@/api` (npm): imported by 1 file(s) (`frontend/src/mocks/handlers.test.ts:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@codemirror/language` (npm, `6.13.1`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@codemirror/language-data` (npm, `^6.5.2`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@codemirror/state` (npm, `^6.7.6`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@lezer/highlight` (npm, `1.2.5`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@tailwindcss/vite` (npm, `^4.3.5`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/vite.config.ts:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@testing-library/jest-dom` (npm, `^8.0.0`): imported by 1 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/test/setup.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `@vitejs/plugin-react` (npm, `^6.3.0`): imported by 1 file(s) · devDependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/vite.config.ts:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `click` (pypi): imported by 1 file(s) (`tests/conftest.py:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `codemirror` (npm, `^6.0.2`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/code-editor.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `crypto` (node): imported by 1 file(s) (`e2e/support/env.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `cytoscape` (npm, `^3.35.1`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/graph-canvas.tsx:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/graph-canvas.tsx:2@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `cytoscape-dagre` (npm, `^4.1.0`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/graph-canvas.tsx:3@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `cytoscape-fcose` (npm, `^2.2.0`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/features/graph-canvas.tsx:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `express` (npm, `^4.19.0`): imported by 1 file(s) · dependencies (`tests/fixtures/repos/tsweb/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `tests/fixtures/repos/tsweb/src/index.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `fastembed` (pypi, `>=0.9.1`): imported by 1 file(s) (`codeatlas/search/embeddings.py:153@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `pyproject.toml@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `markdown_it` (pypi): imported by 1 file(s) (`tests/test_export.py:163@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `openapi-fetch` (npm, `^0.17.0`): imported by 1 file(s) · dependencies (`frontend/package.json@1b218c07dc37bf70f9b999e0569a0f4b76b63674`, `frontend/src/api/client.ts:1@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `org.springframework.web.bind.annotation.GetMapping` (maven): imported by 1 file(s) (`tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java:4@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)
- `org.springframework.web.bind.annotation.RestController` (maven): imported by 1 file(s) (`tests/fixtures/repos/javalib/src/main/java/com/acme/web/HelloController.java:5@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

### Tests and configuration

- Test directories: `e2e`, `evals`, `frontend/src`, `frontend/tests`, `tests`
- Config files: `.github/workflows/ci.yml`, `Makefile`, `e2e/package.json`, `e2e/pnpm-lock.yaml`, `e2e/tsconfig.json`, `evals/fixtures/go/go.mod`, `evals/fixtures/javascript/package.json`, `evals/fixtures/rust/Cargo.toml`, `frontend/package.json`, `frontend/pnpm-lock.yaml`, `frontend/tsconfig.app.json`, `frontend/tsconfig.json`, `frontend/tsconfig.node.json`, `frontend/vite.config.ts`, `frontend/vitest.config.ts`, `pyproject.toml`, `tests/fixtures/repos/cppgeo/CMakeLists.txt`, `tests/fixtures/repos/cutil/Makefile`, `tests/fixtures/repos/goapi/go.mod`, `tests/fixtures/repos/javalib/pom.xml`, `tests/fixtures/repos/ktapp/build.gradle.kts`, `tests/fixtures/repos/pyshop/.env.example`, `tests/fixtures/repos/pyshop/Dockerfile`, `tests/fixtures/repos/pyshop/pyproject.toml`, `tests/fixtures/repos/rscli/Cargo.toml`, `tests/fixtures/repos/tsweb/package.json`, `tests/fixtures/repos/tsweb/tsconfig.json`, `uv.lock`

### Build and run instructions (as written; never executed)

- **Development** (readme) (`README.md:19@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  make install    # Python (uv) and Node (pnpm) dependencies
  make dev        # React UI and local FastAPI backend
  make dev-mock   # UI on fixture data at http://127.0.0.1:5173
  make check      # everything CI runs
  make e2e        # Playwright (first run: pnpm --dir e2e exec playwright install chromium)
  ~~~

- **npm run test** (manifest_script) (`e2e/package.json:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  playwright test
  ~~~

- **npm run typecheck** (manifest_script) (`e2e/package.json:11@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  tsc --noEmit
  ~~~

- **npm run dev** (manifest_script) (`frontend/package.json:7@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  vite
  ~~~

- **npm run dev:mock** (manifest_script) (`frontend/package.json:8@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  VITE_USE_MOCKS=1 vite
  ~~~

- **npm run build** (manifest_script) (`frontend/package.json:9@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  tsc -b && vite build
  ~~~

- **npm run preview** (manifest_script) (`frontend/package.json:10@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  vite preview
  ~~~

- **npm run lint** (manifest_script) (`frontend/package.json:11@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  oxlint --deny-warnings
  ~~~

- **npm run typecheck** (manifest_script) (`frontend/package.json:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  tsc -b
  ~~~

- **npm run test** (manifest_script) (`frontend/package.json:13@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  vitest run
  ~~~

- **npm run test:watch** (manifest_script) (`frontend/package.json:14@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  vitest
  ~~~

- **npm run tsc** (manifest_script) (`frontend/package.json:15@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  tsc -b
  ~~~

- **npm run test:e2e** (manifest_script) (`frontend/package.json:16@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  playwright test
  ~~~

- **make help** (makefile_target) (`Makefile:12@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  @grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'
  ~~~

- **make install** (makefile_target) (`Makefile:15@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(UV) sync --frozen
  $(PNPM) --dir frontend install --frozen-lockfile
  $(PNPM) --dir e2e install --frozen-lockfile
  ~~~

- **make dev** (makefile_target) (`Makefile:20@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  scripts/dev.sh
  ~~~

- **make dev-mock** (makefile_target) (`Makefile:23@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(PNPM) --dir frontend dev:mock
  ~~~

- **make api** (makefile_target) (`Makefile:26@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  scripts/gen_api.sh
  ~~~

- **make build** (makefile_target) (`Makefile:29@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(PNPM) --dir frontend build
  ~~~

- **make check** (makefile_target) (`Makefile:32@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  check: check-py check-contract check-web ## Lint, type-check and test everything (CI)
  ~~~

- **make check-py** (makefile_target) (`Makefile:34@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(UV) run ruff check .
  $(UV) run ruff format --check .
  $(UV) run mypy --strict codeatlas/
  $(UV) run pytest
  ~~~

- **make check-contract** (makefile_target) (`Makefile:40@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  scripts/gen_api.sh --check
  ~~~

- **make check-web** (makefile_target) (`Makefile:43@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(PNPM) --dir frontend lint
  $(PNPM) --dir frontend typecheck
  $(PNPM) --dir frontend test
  $(PNPM) --dir e2e typecheck
  ~~~

- **make e2e** (makefile_target) (`Makefile:49@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  $(PNPM) --dir e2e test
  ~~~

- **make clean** (makefile_target) (`Makefile:52@1b218c07dc37bf70f9b999e0569a0f4b76b63674`)

  ~~~text
  rm -rf codeatlas/server/static .mypy_cache .ruff_cache .pytest_cache e2e/test-results e2e/playwright-report
  ~~~


### Import cycles

- 4 files: `tests/fixtures/import_cycles/python/flasklike/__init__.py`, `tests/fixtures/import_cycles/python/flasklike/helpers.py`, `tests/fixtures/import_cycles/python/flasklike/stars.py`, `tests/fixtures/import_cycles/python/flasklike/views.py`
- 3 files: `tests/fixtures/import_cycles/typescript/barrel.ts`, `tests/fixtures/import_cycles/typescript/local.ts`, `tests/fixtures/import_cycles/typescript/second.ts`
- 2 files: `codeatlas/ai/budget.py`, `codeatlas/ai/context.py`
- 2 files: `evals/fixtures/c/include/left.h`, `evals/fixtures/c/include/right.h`
- 2 files: `evals/fixtures/rust/src/leaf.rs`, `evals/fixtures/rust/src/lib.rs`

### Where to start reading

1. `codeatlas/server/app.py`: Static entry-point candidate
1. `codeatlas/server/routers/ai.py`: Static entry-point candidate
1. `codeatlas/server/routers/export.py`: Static entry-point candidate
1. `codeatlas/server/routers/graph.py`: Static entry-point candidate
1. `codeatlas/server/routers/learning.py`: Static entry-point candidate

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._
