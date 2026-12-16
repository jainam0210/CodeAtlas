# Architecture summary: httpx

- Commit: `26d48e0634e6ee9cdc0533996db289ce4b430177`
- Generated: 2026-12-16T17:56:32.348144Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Subsystems (grouping depth 2)

| Subsystem | Layer hint | Files | LOC | PageRank | Depends on |
|---|---|---|---|---|---|
| `httpx` | other (no layer hint in the directory names) | 18 | 6727 | 0.6901 | `httpx/_transports` |
| `tests` | tests (100% of its files are tests) | 20 | 2485 | 0.0566 | `httpx` |
| `docs` | other (no layer hint in the directory names) | 16 | 1521 | 0.0435 | none |
| `httpx/_transports` | other (no layer hint in the directory names) | 6 | 722 | 0.0332 | `httpx` |
| `tests/client` | tests (100% of its files are tests) | 11 | 2419 | 0.0299 | `httpx`, `tests` |
| `docs/advanced` | other (no layer hint in the directory names) | 10 | 1208 | 0.0272 | none |
| `docs/img` | other (no layer hint in the directory names) | 10 | 0 | 0.0272 | none |
| `scripts` | other (no layer hint in the directory names) | 10 | 114 | 0.0272 | none |
| `tests/models` | tests (100% of its files are tests) | 9 | 11772 | 0.0244 | `httpx` |
| `.github` | other (no layer hint in the directory names) | 8 | 264 | 0.0217 | none |
| `.` | other (no layer hint in the directory names) | 7 | 1056 | 0.0190 | none |

## Layers

1. **other**: `.`, `.github`, `docs`, `docs/advanced`, `docs/img`, `httpx`, `httpx/_transports`, `scripts`
2. **tests**: `tests`, `tests/client`, `tests/models`

## Layer observations (not errors)

- none

## Integrations

- http-client: `urllib`

## Import cycles

- 11 files: `httpx/_auth.py`, `httpx/_config.py`, `httpx/_content.py`, `httpx/_decoders.py`, `httpx/_exceptions.py`, `httpx/_models.py`, `httpx/_multipart.py`, `httpx/_types.py`
- 6 files: `httpx/__init__.py`, `httpx/_api.py`, `httpx/_client.py`, `httpx/_main.py`, `httpx/_transports/__init__.py`, `httpx/_transports/default.py`

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._
