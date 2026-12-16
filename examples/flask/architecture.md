# Architecture summary: flask

- Commit: `2c1b30d0503cfb064f1cb252e6614a06915a362a`
- Generated: 2026-12-16T17:56:18.304011Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Subsystems (grouping depth 2)

| Subsystem | Layer hint | Files | LOC | PageRank | Depends on |
|---|---|---|---|---|---|
| `src/flask` | other (no layer hint in the directory names) | 26 | 7357 | 0.5908 | none |
| `docs` | other (no layer hint in the directory names) | 30 | 5303 | 0.0561 | none |
| `examples/tutorial` | other (no layer hint in the directory names) | 22 | 805 | 0.0504 | `src/flask` |
| `docs/patterns` | other (no layer hint in the directory names) | 25 | 2036 | 0.0468 | none |
| `tests/test_apps` | tests (100% of its files are tests) | 23 | 71 | 0.0457 | `src/flask` |
| `tests` | tests (100% of its files are tests) | 23 | 5579 | 0.0430 | `src/flask` |
| `docs/tutorial` | other (no layer hint in the directory names) | 15 | 1680 | 0.0281 | none |
| `examples/javascript` | other (no layer hint in the directory names) | 12 | 250 | 0.0280 | `src/flask` |
| `.` | other (no layer hint in the directory names) | 12 | 1762 | 0.0224 | none |
| `docs/deploying` | other (no layer hint in the directory names) | 11 | 624 | 0.0206 | none |
| `examples/celery` | other (no layer hint in the directory names) | 8 | 207 | 0.0176 | `src/flask` |
| `tests/templates` | tests (100% of its files are tests) | 9 | 23 | 0.0168 | none |
| `docs/_static` | other (no layer hint in the directory names) | 5 | 55 | 0.0094 | none |
| `.github/workflows` | other (no layer hint in the directory names) | 4 | 158 | 0.0075 | none |
| `.github/ISSUE_TEMPLATE` | other (no layer hint in the directory names) | 3 | 44 | 0.0056 | none |
| `tests/static` | tests (100% of its files are tests) | 3 | 7 | 0.0056 | none |
| `tests/type_check` | tests (100% of its files are tests) | 3 | 110 | 0.0056 | `src/flask` |

## Layers

1. **other**: `.`, `.github/ISSUE_TEMPLATE`, `.github/workflows`, `docs`, `docs/_static`, `docs/deploying`, `docs/patterns`, `docs/tutorial`, `examples/celery`, `examples/javascript`, `examples/tutorial`, `src/flask`
2. **tests**: `tests`, `tests/static`, `tests/templates`, `tests/test_apps`, `tests/type_check`

## Layer observations (not errors)

- none

## Integrations

- db-driver: `sqlite3`
- http-client: `urllib`
- queue: `celery`

## Import cycles

- 19 files: `src/flask/__init__.py`, `src/flask/app.py`, `src/flask/blueprints.py`, `src/flask/cli.py`, `src/flask/config.py`, `src/flask/ctx.py`, `src/flask/globals.py`, `src/flask/helpers.py`
- 2 files: `examples/javascript/js_example/__init__.py`, `examples/javascript/js_example/views.py`

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._
