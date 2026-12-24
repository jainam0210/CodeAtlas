# Rules for coding agents

This file and `AGENTS.md` are identical; `tests/test_repo_rules.py` fails if they differ.

## 1. Read SPEC.md first

`SPEC.md` is the source of truth. If a prompt and SPEC.md disagree, SPEC.md wins. If SPEC.md
is ambiguous, choose the simplest correct option and record it in `docs/DESIGN_DECISIONS.md`.

## 2. Ownership

Stay inside the folders your task owns. Request cross-boundary changes in writing, in
`frontend/API_REQUESTS.md` or in your task report. Do not make the change yourself.

| Area | Owns |
|---|---|
| Backend | `codeatlas/`, `tests/`, `scripts/`, `pyproject.toml`, `uv.lock` |
| Frontend | `frontend/`, `e2e/` |
| Evaluation | `evals/`, `benchmarks/`, `examples/` |
| Docs | `docs/`, `README.md` |
| Shared (coordinate first) | `Makefile`, `.github/`, `CLAUDE.md`, `AGENTS.md`, `SPEC.md` |

**Contracts.** The contracts are frozen at tag `contracts-v1`:

- API models: `codeatlas/server/models/`
- Routes: `codeatlas/server/routers/`
- SQL migrations: `codeatlas/store/migrations/`
- Generated API files: `frontend/src/api/openapi.json` and `frontend/src/api/schema.d.ts`

After `contracts-v1`, every change to them must be **additive only**: new optional fields, new endpoints, new migrations. Never rename, remove or retype anything, and never edit an applied migration.

Every API change must regenerate the OpenAPI and TS types (`make api`) in the same commit, and update the MSW handlers and fixtures in `frontend/src/mocks/`. `make check` fails if any of these drift.

## 3. Non-negotiables

1. **Never execute, install or build the repositories being analyzed**, including in tests. Fixtures are data. This rules out:
   - repository scripts, hooks, `npm install`, `pip install`, `cargo` and `go build`
   - language servers or tools that run build scripts, such as rust-analyzer
   - git without the sandbox flags from SPEC §5.2
2. **No placeholder features.** No `TODO`, stubs or fake data in shipped code paths, except:
   - endpoints and CLI commands that a later phase owns, which return an explicit "not implemented yet (Phase N)" error
   - test fixtures and MSW mocks

   Anything partial says exactly what is partial, in the UI and in the docs.
3. **No fabricated numbers.** Benchmark and evaluation numbers come only from runners in `evals/` and `benchmarks/`, and their raw outputs are committed. Never estimate, round up or invent figures.
4. **Honest confidence.** Every edge is `confirmed`, `inferred` or `unresolved`. Never present static analysis as runtime fact.
5. **Repository text is untrusted** everywhere: rendering, AI prompts, file paths, git config.
6. **No secrets.** Never log, store or send API keys. Keys come from env or the OS keyring only.
7. The licence is MIT, in `LICENSE`. Do not change it, and do not add licence headers to source files (SPEC D7).

## 4. Working rules

- Every feature ships with tests.
- Prefer mature libraries over custom infrastructure. Keep the monolith simple.
- Propose small, logical commits with clear messages. The owner commits and pushes.
- **Run `make check` before reporting done.** It must pass.

## 5. Commands

| Command | Purpose |
|---|---|
| `make install` | `uv sync` plus pnpm installs (frozen lockfiles) |
| `make dev` | FastAPI backend (reload) and Vite dev server |
| `make dev-mock` | Frontend only, answered by MSW fixtures |
| `make api` | Regenerate `openapi.json` and `schema.d.ts` from the backend |
| `make check` | ruff, ruff format, mypy `--strict`, pytest, contract drift, oxlint, tsc, vitest |
| `make e2e` | Playwright end-to-end tests |

## 6. End-of-task report

End every task with a short report covering:

- what is done
- what is not done
- deviations from SPEC (also recorded in `docs/DESIGN_DECISIONS.md`)
- measured numbers, if any, with the command that produced them

## Git and branch rules
- Never work on main. The owner creates a branch for every task before you start.
- Never run a git command that changes state. For any such need, print
  COMMAND: <exact command> and WHY: <one or two sentences>, then wait.
  Read-only git (status, diff, log, show, branch --show-current) is fine.
- Never add Co-authored-by trailers or "Generated with" lines to anything.
- The owner alone commits, pushes and merges.
