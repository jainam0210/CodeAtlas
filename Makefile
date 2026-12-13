# CodeAtlas developer commands. Requires uv, pnpm (see package.json packageManager) and
# Node >= 22.12. `make check` is what CI runs and must be green before reporting done.
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

UV ?= uv
PNPM ?= pnpm

.PHONY: help install dev dev-mock api build check check-py check-contract check-web e2e clean

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

install: ## Install Python and Node dependencies (frozen lockfiles)
	$(UV) sync --frozen
	$(PNPM) --dir frontend install --frozen-lockfile
	$(PNPM) --dir e2e install --frozen-lockfile

dev: ## Run the FastAPI backend (reload) and the Vite dev server together
	scripts/dev.sh

dev-mock: ## Run only the frontend, answered by MSW fixtures (no backend needed)
	$(PNPM) --dir frontend dev:mock

api: ## Regenerate frontend/src/api/openapi.json and schema.d.ts from the backend
	scripts/gen_api.sh

build: ## Build the SPA into codeatlas/server/static
	$(PNPM) --dir frontend build

check: check-py check-contract check-web ## Lint, type-check and test everything (CI)

check-py:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy --strict codeatlas/
	$(UV) run pytest

check-contract:
	scripts/gen_api.sh --check

check-web:
	$(PNPM) --dir frontend lint
	$(PNPM) --dir frontend typecheck
	$(PNPM) --dir frontend test
	$(PNPM) --dir e2e typecheck

e2e: ## Run Playwright end-to-end tests (install browsers: pnpm --dir e2e exec playwright install chromium)
	$(PNPM) --dir e2e test

clean: ## Remove build outputs and caches
	rm -rf codeatlas/server/static .mypy_cache .ruff_cache .pytest_cache e2e/test-results e2e/playwright-report
