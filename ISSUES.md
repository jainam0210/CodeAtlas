# Manual test issues (Step 4, 14–15 Dec 2026)

Tested on: pallets/flask (URL), a local Rust/TS/Kotlin project, a public repo of mine.
Indexing speed after fixes: imports complete quickly.

## Fixed
- [fixed] I1 Importing pallets/flask failed at 0/236 with RecursionError (resolver cycle); one resolver error failed the whole index. Fixed on fix/py-resolver-recursion.
- [fixed] I2 Backend server reached ~5.9 GB RSS and was OOM-killed indexing two repos concurrently. Flask now peaks ~1.3 GB.

## Backend
- [bug] B1 Git insights empty for every URL import (flask shows "git history does not exist"): `git log --numstat -M` on the blobless clone (--filter=blob:none) fetches old blobs from GitHub until the 120 s timeout.
- [bug] B2 Python: `import typing as t` inside flask resolves to flask's own typing.py instead of the stdlib (36 wrong t.TypeVar edges). Absolute imports must not resolve to sibling submodules.
- [bug] B3 CLI `codeatlas import` runs outside the server's job queue, so CLI + UI imports can run concurrently and double memory.
- [bug] B4 Ask never works with Groq: 413 "request too large". Ask context (~12k tokens) exceeds Groq free-tier per-request/TPM limits (e.g. 8K TPM for gpt-oss-120b). Needs per-provider/per-model context budgets, trimming, and a clear message.
- [bug] B5 Gemini rejects all requests with 400 using a new free-tier key (project codeatlas-free). Check the model ID and request parameters the app sends; surface the provider's actual error message.
- [ux] B6 Provider errors (400/401/402/403/413/429) show as generic errors. Map each to a clear, actionable message (e.g. 402 = project on paid billing with no credits, use a free-tier key or switch provider).
- [feat] B7 Model choice: the providers endpoint should return available models per provider (from the provider's models API, filtered by a curated free-tier allowlist in config, with a static fallback) for a dropdown. Additive API.
- [bug] B8 Consent after switching provider: verify consent is scoped per repository + provider and the API exposes consent status for the active provider.
- [perf] B9 Embedding: verify structural features are usable before embedding finishes; if not, embed in the background with progress. Embedding model choice is decided by the retrieval eval in Step 7.
- [ux] B10 `make dev`: the sign-in URL with ?token= scrolls out of view behind Vite output; print it last and repeat it. The 401 message should mention `make dev`.
- [privacy] B11 Consent text must state that Gemini free-tier requests may be used by Google to improve its products.

## Frontend
- [ux] F1 No way to delete an imported repository in the UI (DELETE /repos/{id} exists). Add delete with confirmation; it must never touch a local source directory.
- [ux] F2 Overview: the endpoints list should be a collapsible section (collapsed when long, with count and filter).
- [ui] F3 Overview: move the AI interpretation section to the top, above the extracted facts, still clearly labelled.
- [ui] F4 Scrollbars: style consistently with the theme; avoid double scrollbars in nested panels.
- [bug] F5 Consent UI does not update after switching provider (Gemini <-> Groq): it still shows consent granted although re-consent is required.
- [feat] F6 Model selection dropdown fed by B7 (free models first), with a fallback text entry.
- [ux] F7 When the backend is unreachable, show a "server unreachable" banner instead of stale state.
- [ux] F8 Show provider error messages from B6 clearly in Ask, Overview AI, Architecture AI and Settings.