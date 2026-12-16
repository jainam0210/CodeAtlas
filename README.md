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

Phase 2 is integrated. The web app uses the local FastAPI backend for repository analysis, search, learning, interview practice, and exports. To use AI, configure a provider key, select the provider in Settings, and grant consent for the repository. Gemini embeddings require separate repository consent for bulk indexing and semantic search queries. Select **None** in Settings to stop sending repository data to AI providers.

## Development

You need [uv](https://docs.astral.sh/uv/), [pnpm](https://pnpm.io/) and Node.js 22.12 or newer.

```bash
make install    # Python (uv) and Node (pnpm) dependencies
make dev        # React UI and local FastAPI backend
make dev-mock   # UI on fixture data at http://127.0.0.1:5173
make check      # everything CI runs
make e2e        # Playwright (first run: pnpm --dir e2e exec playwright install chromium)
```

Contributors and coding agents should read [SPEC.md](SPEC.md) and [CLAUDE.md](CLAUDE.md) / [AGENTS.md](AGENTS.md) first.

## License

License: not yet chosen.
