# Architecture summary: zod

- Commit: `e30870369d5b8f31ff4d0130d4439fd997deb523`
- Generated: 2026-12-16T17:56:50.534401Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Subsystems (grouping depth 2)

| Subsystem | Layer hint | Files | LOC | PageRank | Depends on |
|---|---|---|---|---|---|
| `deno/lib` | tests (71% of its files are tests) | 83 | 16248 | 0.4359 | none |
| `src` | other (no layer hint in the directory names) | 7 | 5545 | 0.2275 | `src/helpers` |
| `src/__tests__` | tests (100% of its files are tests) | 62 | 7478 | 0.1089 | `src`, `src/helpers` |
| `src/helpers` | shared (directory name 'helpers') | 6 | 466 | 0.0944 | `src` |
| `.` | other (no layer hint in the directory names) | 35 | 8277 | 0.0591 | `src` |
| `static` | other (no layer hint in the directory names) | 16 | 160 | 0.0270 | none |
| `configs` | other (no layer hint in the directory names) | 12 | 150 | 0.0203 | none |
| `src/benchmarks` | other (no layer hint in the directory names) | 9 | 618 | 0.0166 | `src`, `src/__tests__` |
| `.github/workflows` | other (no layer hint in the directory names) | 3 | 218 | 0.0051 | none |
| `.husky` | other (no layer hint in the directory names) | 3 | 9 | 0.0051 | none |

## Layers

1. **other**: `.`, `.github/workflows`, `.husky`, `configs`, `src`, `src/benchmarks`, `static`
2. **shared**: `src/helpers`
3. **tests**: `deno/lib`, `src/__tests__`

## Layer observations (not errors)

- none

## Integrations

- none detected

## Import cycles

- 8 files: `deno/lib/ZodError.ts`, `deno/lib/errors.ts`, `deno/lib/external.ts`, `deno/lib/helpers/parseUtil.ts`, `deno/lib/helpers/partialUtil.ts`, `deno/lib/index.ts`, `deno/lib/locales/en.ts`, `deno/lib/types.ts`
- 8 files: `src/ZodError.ts`, `src/errors.ts`, `src/external.ts`, `src/helpers/parseUtil.ts`, `src/helpers/partialUtil.ts`, `src/index.ts`, `src/locales/en.ts`, `src/types.ts`

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._
