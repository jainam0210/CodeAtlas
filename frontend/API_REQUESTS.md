# API change requests

The API contract is frozen at tag `contracts-v1`; changes are additive only (see
`CLAUDE.md` §2). Frontend work that needs a backend change records it here instead of
editing backend code. The backend owner implements it, regenerates the types with
`make api`, updates the MSW handlers, and marks the entry done.

Format: one section per request with the date, the endpoint or model, what is needed and why.

## 2026-12-14 · Stable file IDs for impact targets

**Status: done (2026-12-14, integrate/round-1).** `TreeNode.file_id` (number, `null` for
directories and symlinks) is the index file id, so `file:<file_id>` is the graph and impact
node id. The Impact page now sends it directly and no longer looks the path up in the
file graph. Tests: `tests/test_api.py::test_tree_file_ids_are_impact_targets`, MSW
`handlers.test.ts`, `App.test.tsx`.

Add an optional numeric `file_id` to file entries in `TreeNode`. The file
picker currently gets paths from `GET /repos/{id}/tree`, while
`GET /repos/{id}/impact` requires a Phase 0 `file:<id>` target. The UI
resolves the path through the existing file graph as a fallback and explains
when the graph cannot supply a node. The fallback cannot resolve a file omitted
from the capped graph. Keep the existing path and graph ID formats.

## 2026-12-14 · Stage progress for individual quizzes and exercises

**Status: done in the contract (2026-12-14, integrate/round-1).**
`LearningResponse.item_progress` maps a quiz or exercise id to
`ItemProgress {kind, status, score, updated_at}`. Items with no recorded outcome are
absent. `codeatlas.learning.progress.item_progress` reads it from `learning_progress`
(tested in `tests/test_learning.py`). `GET /learning` itself still returns 501 until
Phase 2, which fills this field from that function. The MSW handler fills it from
in-memory progress, and the Learn page shows "Last result" for each item.

Add optional progress to each quiz and exercise in `LearningResponse`, keyed by
item ID. The frozen response restores stage status and overall completion, while
the UI can show a quiz or exercise's last outcome only immediately after the
progress POST. The backend can supply status and score from its existing
`learning_progress` rows without changing the check endpoint.

## Mock-to-backend integration

- The browser starts MSW only in mock mode. Imports return a job ID and reuse the
  synthetic Taskboard source. A local-path import simulates an accessible
  nongit directory. Real ingestion, indexing, and repository validation are
  backend responsibilities.
- On terminal job events, the client refetches repository detail, index-backed
  data and the registry. The backend must commit status, statistics, and
  `active_job_id` before publishing `done` or `failed`. Job and Ask streams
  use the documented named JSON SSE events. For Ask, `delta` is provisional
  and only `final` supplies validated citations.
- Graph responses use the Phase 0 `kind:id` IDs. Return compound parents
  alongside children in package and architecture views. Visual confidence comes
  from the edge field, and unresolved sites without a resolved destination use
  the node's unresolved counts and the call graph's unresolved list. Impact
  highlights the supplied path edges without inferring extra relationships.
- Search mocks apply language and path filters and paginate fixture matches.
  Semantic and hybrid results simulate ranking over fixture text; backend
  ranking, embeddings, and timings come from the real implementations.
- The Git chart plots weekly commits and files changed from `/git/activity`.
  Added and deleted lines are shown in file history where the contract provides
  them. Nongit repositories show the backend capability reason.
- Consent, active model, saved answers, progress, and ratings must remain scoped
  according to the contract. Mock changes live in memory, and mock AI answers
  and examples are deterministic fixture data. Settings reads key configuration
  status only. Configuration comes from the environment or the OS keyring.
- Export uses the endpoint's Markdown or JSON body. The mock response is sample
  data. The backend is responsible for actual exported facts, repository
  metadata, and retained citation locations.

## 2026-12-14 · Deterministic repository overview

The complete `GET /repos/{id}/overview` operation currently returns 501, even
when `ai` is omitted or false. The frontend shows real stats and language
support from the repository detail and languages endpoints in the meantime.
The overview facts and optional interpretation use the existing typed
endpoint. When the backend implements it, return deterministic facts without
requiring a provider or consent.

## 2026-12-14 · Disable a configured AI provider

`Settings.ai.provider` is nullable and the UI serializes “None” as
`{"ai":{"provider":null}}`. The current Settings write path drops explicit nulls.
Once provider management is enabled, preserve explicit null for this field
so that it disables the provider. An omitted field should preserve the current
provider. Settings saves only search preferences while `GET /providers`
returns 501, as agreed in integration round 1.

## 2026-12-14 · Architecture graph focus and grouping (Step 3A)

The current architecture graph request sends the documented `focus` when a
subsystem is selected. The server currently renders the repository-wide
graph and returns `focus: null`. The grouping control sends `group_depth`
to `/architecture` only. The frontend constructs the `/graph` scope as one
typed request object and can pass the new optional grouping field there
when the backend contract is regenerated.
