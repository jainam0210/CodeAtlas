# Manual test issues (Step 4, 14–15 Dec 2026)

Tested on: pallets/flask (URL), a local Rust/TS/Kotlin project, a public repo of mine.
Indexing speed after fixes: imports complete quickly.

## Fixed
- [fixed] I1 Importing pallets/flask failed at 0/236 with RecursionError (resolver cycle); one resolver error failed the whole index. Fixed on fix/py-resolver-recursion.
- [fixed] I2 Backend server reached ~5.9 GB RSS and was OOM-killed indexing two repos concurrently. Flask now peaks ~1.3 GB.

## Backend
- [fixed] B1 Git insights empty for every URL import (flask shows "git history does not exist"): `git log --numstat -M` on the blobless clone (--filter=blob:none) fetches old blobs from GitHub until the 120 s timeout.
  Fixed: Full clone first, with blobless as the fallback; history reads never use the network.
- [fixed] B2 Python: `import typing as t` inside flask resolves to flask's own typing.py instead of the stdlib (36 wrong t.TypeVar edges). Absolute imports must not resolve to sibling submodules.
  Fixed: An absolute import resolves to the stdlib unless the repository has that package at an import root.
- [fixed] B3 CLI `codeatlas import` runs outside the server's job queue, so CLI + UI imports can run concurrently and double memory.
  Fixed: One file lock per CodeAtlas home, shared by the server and the CLI; the second job waits as `queued`.
- [fixed] B4 Ask never works with Groq: 413 "request too large". Ask context (~12k tokens) exceeds Groq free-tier per-request/TPM limits (e.g. 8K TPM for gpt-oss-120b). Needs per-provider/per-model context budgets, trimming, and a clear message.
  Fixed: Context budgets per provider and model, trimming, up to two retries with fewer excerpts, then a clear 413.
- [fixed] B5 Gemini rejects all requests with 400 using a new free-tier key (project codeatlas-free). Check the model ID and request parameters the app sends; surface the provider's actual error message.
  Fixed: The sent schema had lost its `title` property. Gemini's own message is now shown. Not retested with a live key in Step 5M.
- [fixed] B6 Provider errors (400/401/402/403/413/429) show as generic errors. Map each to a clear, actionable message (e.g. 402 = project on paid billing with no credits, use a free-tier key or switch provider).
  Fixed: Each status has its own problem type and advice, plus the provider's message without secrets.
- [fixed] B7 Model choice: the providers endpoint should return available models per provider (from the provider's models API, filtered by a curated free-tier allowlist in config, with a static fallback) for a dropdown. Additive API.
  Fixed: `available_models` is the curated free-tier list checked against the provider, with a static fallback.
- [fixed] B8 Consent after switching provider: verify consent is scoped per repository + provider and the API exposes consent status for the active provider.
  Fixed: Consent is stored per repository and provider; `ai_consent_status` describes the active provider.
- [fixed] B9 Embedding: verify structural features are usable before embedding finishes; if not, embed in the background with progress. Embedding model choice is decided by the retrieval eval in Step 7.
  Fixed: The repository is `ready` before embedding starts, and the UI shows that semantic search is still indexing. Model choice stays in Step 7.
- [fixed] B10 `make dev`: the sign-in URL with ?token= scrolls out of view behind Vite output; print it last and repeat it. The 401 message should mention `make dev`.
  Fixed: The URL is printed last and again on every backend reload; the 401 message names `make dev`.
- [fixed] B11 Consent text must state that Gemini free-tier requests may be used by Google to improve its products.
  Fixed: The consent dialog shows the provider's data notice, and consent cannot be given before it has loaded.

## Frontend
- [fixed] F1 No way to delete an imported repository in the UI (DELETE /repos/{id} exists). Add delete with confirmation; it must never touch a local source directory.
  Fixed: Removal with confirmation; local source files are never touched.
- [fixed] F2 Overview: the endpoints list should be a collapsible section (collapsed when long, with count and filter).
  Fixed: Collapsible endpoint list with count and filter, collapsed when long.
- [fixed] F3 Overview: move the AI interpretation section to the top, above the extracted facts, still clearly labelled.
  Fixed: The labelled AI interpretation is above the extracted facts.
- [fixed] F4 Scrollbars: style consistently with the theme; avoid double scrollbars in nested panels.
  Fixed: Themed scrollbars, and one scrolling pane at a time.
- [fixed] F5 Consent UI does not update after switching provider (Gemini <-> Groq): it still shows consent granted although re-consent is required.
  Fixed: The UI follows `ai_consent_status` and says why consent is needed again.
- [fixed] F6 Model selection dropdown fed by B7 (free models first), with a fallback text entry.
  Fixed: Model dropdown with free models first, and custom entry.
- [fixed] F7 When the backend is unreachable, show a "server unreachable" banner instead of stale state.
  Fixed: "Server unreachable" banner that clears on reconnect.
- [fixed] F8 Show provider error messages from B6 clearly in Ask, Overview AI, Architecture AI and Settings.
  Fixed: Ask, Overview, Architecture and Settings show the advice and the provider's own message separately.