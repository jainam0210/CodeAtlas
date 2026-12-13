# CodeAtlas

CodeAtlas is a local-first, read-only tool for understanding codebases. You import a Git repository, by URL or local path, and browse it through these features:

- source browser and symbol index
- dependency, call and architecture graphs
- keyword, symbol, semantic and hybrid search
- source-grounded AI Q&A with clickable citations
- change-impact analysis and Git history insights
- learning path and interview preparation
- Markdown/JSON export

CodeAtlas never executes the code it analyzes.

## Status

**Phase 0 (contracts) only. Not functional yet.** These pieces are in place:

- the SQLite schema and migrations
- the API contract (Pydantic models and OpenAPI with generated TypeScript types)
- stubbed routes that return `501`
- a mock frontend layer, the CLI skeleton and CI

The features themselves land in later phases (see [SPEC.md](SPEC.md) §21).

## Development

You need [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) and Node.js 22.12 or newer.

```bash
make install    # Python (uv) and Node (pnpm) dependencies
make dev-mock   # UI on fixture data at http://127.0.0.1:5173
make check      # everything CI runs
make e2e        # Playwright (first run: pnpm --dir e2e exec playwright install chromium)
```

Contributors and coding agents should read [SPEC.md](SPEC.md) and [CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) first.

## License

License: not yet chosen.
