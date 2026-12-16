# CodeAtlas independent review

Reviewed `442ee86` on `review/step-6` against `SPEC.md`. The review includes the Step 5 fixes, the manual issues and the recorded test validation.

**76 findings · 0 Critical · 20 High · 44 Medium · 12 Low**

## What I would fix first

1. **Stop the unbounded impact walk (G01).** Selecting a symbol in an ordinary two-file import cycle can hang the request and exhaust the server. I reproduced the repeating path with a bounded trace.
2. **Publish a consistent index (I01–I02, I09–I10).** A failed refresh followed by a successful one can still disagree with a fresh build. Readers and cached vectors need a reliable way to identify the data they refer to.
3. **Enforce consent and redaction at the point of transmission (A01–A05, A09, L01).** A chat grant can enable bulk code transfer. A revoked grant can remain usable by an active job. Interview prompts can reintroduce a secret removed from a source excerpt.
4. **Protect source and test directories (F01–F02, T01).** Pin the approved import root, open files relative to that root and restrict recursive cleanup to directories the test run created.
5. **Bound work before allocating memory (I03–I06, F03, G03, G07).** Limits on input file sizes and displayed results do little to control duplicated chunk text, search matrices and history buffers on a 16 GB laptop.

High findings cover material disclosure, potential data loss, incorrect confirmed results in common cases, persistent index corruption or loss of availability. Medium findings have narrower triggers or recoverable impact. Low findings cover bounded edge cases and evidence gaps. I found no verified Critical issue.

The sections below distinguish observed results from consequences inferred by following the code. Reproductions used synthetic inputs. Resource exhaustion, live data disclosure and deletion scenarios were assessed without forcing those outcomes.

| Findings | High | Medium | Low |
| --- | ---: | ---: | ---: |
| [Index integrity, jobs and resource limits](#index-integrity-jobs-and-resource-limits) | 6 | 4 | 1 |
| [Consent, secrets and grounding](#consent-secrets-and-grounding) | 5 | 7 | 2 |
| [Filesystem, Git and HTTP boundaries](#filesystem-git-and-http-boundaries) | 3 | 8 | 4 |
| [Resolution and file isolation](#resolution-and-file-isolation) | 3 | 8 | 1 |
| [Impact, call paths and retrieval](#impact-call-paths-and-retrieval) | 1 | 7 | 2 |
| [Learning, overview and exports](#learning-overview-and-exports) | 1 | 6 | 0 |
| [Tests, measurement and reproducibility](#tests-measurement-and-reproducibility) | 1 | 4 | 2 |

[Checks that held up](#what-i-checked-and-found-sound) · [Scope, commands and exclusions](#scope-and-verification)

## Status after Steps 7 and 8

Added after the review; the findings below are unchanged and describe `442ee86`. **All 76 are fixed**: 73 in Step 8, of which 29 in lane A (core), 35 in lane B (AI, server, frontend) and 9 in lane C (resolvers), and the 3 about the evaluation runners in Step 7.

The last column names the regression tests. Python tests are in `tests/`. What the fixes still do not cover is in [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md#known-limitations-after-review). File and line references in the findings belong to `442ee86`; `docs/DESIGN_DECISIONS.md` was rewritten since, and this file and `ISSUES.md` were then in the repository root.

| Finding | Severity | Status | Lane | Test |
| --- | --- | --- | --- | --- |
| I01 | High | FIXED | A | `test_an_interrupted_refresh_changes_nothing` (`test_incremental.py`) |
| I02 | High | FIXED | A | `test_a_reimported_repository_never_gets_old_vectors` (`test_embeddings.py`)<br>`test_a_reimported_repository_never_gets_the_old_graph` (`test_embeddings.py`) |
| I03 | High | FIXED | A | `test_a_stuck_parser_ends_and_the_next_job_runs` (`test_jobs.py`)<br>`test_a_stuck_or_crashing_parser_costs_one_file` (`test_parsing.py`) |
| I04 | High | FIXED | A | `test_a_job_that_cannot_start_does_not_strand_the_queue` (`test_jobs.py`)<br>`test_a_claim_is_released_even_if_its_file_cannot_be_removed` (`test_jobs.py`) |
| I05 | High | FIXED | A | `test_a_large_matrix_is_never_complete_in_memory` (`test_embeddings.py`)<br>`test_vector_cache_loads_once_and_is_bounded` (`test_embeddings.py`) |
| I06 | High | FIXED | A | `test_functions_on_one_line_do_not_multiply_it` (`test_chunking.py`) |
| I07 | Medium | FIXED | A | `test_delete_is_serialized_with_refresh` (`test_api.py`)<br>`test_delete_reports_data_it_could_not_remove` (`test_api.py`) |
| I08 | Medium | FIXED | A | `test_content_over_a_limit_is_not_read` (`test_ingest.py`)<br>`test_ignore_files_are_read_up_to_a_limit` (`test_ingest.py`)<br>`test_facts_are_refused_for_content_discovery_did_not_see` (`test_parsing.py`) |
| I09 | Medium | FIXED | A | `test_failed_embedding_refresh_reports_partial_coverage` (`test_embeddings.py`) |
| I10 | Medium | FIXED | A | `test_a_changed_file_is_shown_without_old_metadata` (`test_source_service.py`) |
| I11 | Low | FIXED | A | `test_peak_memory_is_measured_per_job` (`test_jobs.py`)<br>Note: Linux only; macOS keeps the lifetime peak. |
| A01 | High | FIXED | B | `test_chat_grant_does_not_authorize_embeddings` (`test_embedding_consent.py`)<br>`test_external_vectors_stop_after_settings_change` (`test_embedding_consent.py`) |
| A02 | High | FIXED | B | `test_retry_checks_live_consent` (`test_ai_client.py`)<br>`test_external_vectors_stop_after_settings_change` (`test_embedding_consent.py`) |
| A03 | High | FIXED | B | `test_environment_config_has_only_one_secret_exemption` (`test_ai_source_privacy.py`)<br>`test_private_source_stays_out_of_indexed_provider_payloads` (`test_ai_source_privacy.py`) |
| A04 | High | FIXED | B | `test_overlapping_windows_use_whole_file_redaction` (`test_ai_source_privacy.py`)<br>`test_redaction_preserves_lines_and_masks_quoted_spaces` (`test_ai_source_privacy.py`) |
| A05 | High | FIXED | B | `test_outgoing_prompt_bounds_metadata_and_masks_user_text` (`test_ai_source_privacy.py`) |
| A06 | Medium | FIXED | B | `test_mixed_valid_and_unknown_ids_keep_the_valid_one` (`test_citations.py`) |
| A07 | Medium | FIXED | B | `test_lexical_support_uses_the_final_range_and_whole_identifiers` (`test_citations.py`) |
| A08 | Medium | FIXED | B | `test_repair_fits_the_serialized_input_budget` (`test_ai_client.py`)<br>`test_least_relevant_excerpts_are_dropped_until_the_request_fits` (`test_ai_providers.py`)<br>Note: token counts stay estimates. |
| A09 | Medium | FIXED | B | `frontend/src/step5.test.tsx`: `keeps a submitted local search in keyword mode after the repository default changes` |
| A10 | Medium | FIXED | B | `test_unreasonably_large_citation_is_rejected_without_integer_conversion` (`test_citations.py`)<br>`test_citation_limits_are_checked_here_and_not_sent` (`test_ai_providers.py`)<br>Note: removal of already cached bad entries has no test of its own. |
| A11 | Medium | FIXED | B | `test_gemini_embedding_request_and_usage_metadata` (`test_ai_providers.py`) |
| A12 | Medium | FIXED | B | `frontend/src/features/lane-b.test.tsx`: `shows which claim lacks evidence alongside cited claims` |
| A13 | Low | FIXED | B | `frontend/src/step5.test.tsx`: `F6 lists free-tier options first and persists dropdown and custom selections`<br>Note: selector removed; the API field stays. |
| A14 | Low | FIXED | B | `test_saved_answers_crud` (`test_ask.py`) |
| F01 | High | FIXED | A | `test_refresh_refuses_a_replaced_import_root` (`test_jobs.py`)<br>`test_a_replaced_root_is_not_served` (`test_source_service.py`)<br>Note: a different real directory at the same path is accepted. |
| F02 | High | FIXED | A | `test_a_directory_replaced_during_a_read_cannot_redirect_it` (`test_ingest.py`)<br>`test_a_fifo_does_not_block_a_read` (`test_ingest.py`) |
| F03 | High | FIXED | A | `test_output_over_the_limit_stops_git` (`test_git.py`)<br>`test_history_is_parsed_in_bounded_memory` (`test_git.py`)<br>`test_too_much_history_is_cut_to_the_newest_commits_and_reported` (`test_git.py`) |
| F04 | Medium | FIXED | A | `test_an_update_over_the_size_limit_is_undone` (`test_git.py`) |
| F05 | Medium | FIXED | A | `test_the_history_window_moves_with_each_refresh` (`test_git.py`) |
| F06 | Medium | FIXED | A | `test_parse_url_normalizes` (`test_ingest.py`) |
| F07 | Medium | FIXED | B | `test_token_exchange_sets_cookie_and_redirects` (`test_api.py`) |
| F08 | Medium | FIXED | B | `test_dev_script_prints_the_sign_in_url_after_both_servers` (`test_api.py`) |
| F09 | Medium | FIXED | A | `test_the_clone_follows_every_move_of_the_branch` (`test_git.py`) |
| F10 | Medium | FIXED | A | `test_nested_ignore_rules_override_their_parents` (`test_ingest.py`) |
| F11 | Medium | FIXED | A | `test_a_failed_history_update_is_not_shown_as_current` (`test_git.py`)<br>`test_stale_git_history_has_a_reason` (`test_api.py`)<br>Note: notice in the UI by lane B. |
| F12 | Low | FIXED | B | `test_schema_requires_session` (`test_api_contract.py`) |
| F13 | Low | FIXED | B | `test_foreign_host_rejected` (`test_api_contract.py`)<br>`test_duplicate_host_is_rejected` (`test_api_contract.py`) |
| F14 | Low | FIXED | A | `test_invalid_sources_are_422_problems` (`test_api.py`) |
| F15 | Low | FIXED | A | `test_line_counts_of_names_with_tabs` (`test_git.py`) |
| R01 | High | FIXED | C | `test_python_imports_belong_to_the_function_that_contains_them` (`test_resolve_regressions.py`)<br>`test_python_parameters_and_assignments_shadow_imports` (`test_resolve_regressions.py`)<br>`test_python_global_imports_and_conflicting_imports` (`test_resolve_regressions.py`) |
| R02 | High | FIXED | C | `test_commonjs_exports_are_called_through_the_require_binding` (`test_resolve_regressions.py`)<br>`test_commonjs_bindings_follow_scopes` (`test_resolve_regressions.py`) |
| R03 | High | FIXED | A | `test_invalid_unicode_costs_one_file_at_most` (`test_incremental.py`)<br>`test_facts_sqlite_rejects_cost_one_file` (`test_incremental.py`)<br>`test_lone_surrogates_are_replaced_and_reported` (`test_parsing.py`) |
| R04 | Medium | FIXED | C | `test_python_diamond_follows_the_c3_order` (`test_resolve_regressions.py`) |
| R05 | Medium | FIXED | C | `test_conflicting_star_exports_are_unresolved` (`test_resolve_regressions.py`) |
| R06 | Medium | FIXED | C | `test_go_imports_use_the_declared_package_name` (`test_resolve_regressions.py`) |
| R07 | Medium | FIXED | C | `test_java_overloads_are_chosen_among_applicable_methods` (`test_resolve_regressions.py`)<br>`test_kotlin_defaults_varargs_and_trailing_lambdas` (`test_resolve_regressions.py`) |
| R08 | Medium | FIXED | C | `test_rust_binary_and_library_are_different_crates` (`test_resolve_regressions.py`)<br>`test_rust_packages_with_one_name_stay_apart` (`test_resolve_regressions.py`) |
| R09 | Medium | FIXED | C | `test_c_system_includes_are_external` (`test_resolve_regressions.py`) |
| R10 | Medium | FIXED | C | `test_http_clients_are_not_endpoints` (`test_resolve_regressions.py`)<br>`test_endpoint_handlers_are_the_registered_function` (`test_resolve_regressions.py`) |
| R11 | Medium | FIXED | A | `test_a_transient_parse_failure_is_retried` (`test_incremental.py`) |
| R12 | Low | FIXED | B | `frontend/src/features/lane-b.test.tsx`: `counts non-BMP characters once in source navigation columns`<br>`e2e/tests/real-backend.spec.ts`: `renders repository HTML as inert text and preserves local files after removal` |
| G01 | High | FIXED | A | `test_symbol_impact_ends_on_an_import_cycle` (`test_graph.py`) |
| G02 | Medium | FIXED | A | `test_call_graph_is_a_tree_of_the_requested_depth` (`test_graph.py`) |
| G03 | Medium | FIXED | A | `test_focused_graph_builds_its_node_set_once` (`test_graph.py`)<br>`test_graph_cache_loads_once_and_stays_within_its_budget` (`test_graph.py`) |
| G04 | Medium | FIXED | B | `test_all_search_modes_apply_secret_exclusion` (`test_hybrid.py`) |
| G05 | Medium | FIXED | B | `test_symbol_retrieval_calls_only_symbol_search` (`test_hybrid.py`) |
| G06 | Medium | FIXED | B | `test_ask_fingerprint_changes_when_only_a_caller_is_added` (`test_hybrid.py`) |
| G07 | Medium | FIXED | B | `test_keyword_builds_only_the_page_snippets` (`test_search.py`)<br>Note: the neighbour cap of graph expansion has no test of its own. |
| G08 | Medium | FIXED | B | `test_keyword_path_terms_are_literal_and_use_shell_globs` (`test_search.py`) |
| G09 | Low | FIXED | B | `test_symbol_fuzzy_total_does_not_depend_on_page_size` (`test_search.py`) |
| G10 | Low | FIXED | B | `test_keyword_path_terms_are_literal_and_use_shell_globs` (`test_search.py`) |
| L01 | High | FIXED | B | `test_interview_facts_stay_in_delimited_evidence` (`test_ai_source_privacy.py`) |
| L02 | Medium | FIXED | B | `test_exercises_checked_against_the_graph` (`test_learning_path.py`)<br>Note: the 50-answer limit has no test of its own. |
| L03 | Medium | FIXED | B | `test_ai_quiz_and_walkthrough` (`test_learning_path.py`) |
| L04 | Medium | FIXED | B | `test_overview_uses_indexed_evidence_and_labels_declarations` (`test_overview.py`) |
| L05 | Medium | FIXED | B | `test_overview_uses_indexed_evidence_and_labels_declarations` (`test_overview.py`) |
| L06 | Medium | FIXED | B | `test_markdown_export_keeps_inline_values_and_multiline_blocks_inert` (`test_export.py`) |
| L07 | Medium | FIXED | B | `test_insufficient_interpretation_status_and_learning_evidence_match_api` (`test_export.py`) |
| T01 | High | FIXED | B | `e2e/tests/teardown.spec.ts`: `teardown preserves the caller-owned scratch directory` |
| T02 | Medium | FIXED | Step 7 | `test_a_failed_query_embedding_is_rejected_although_the_index_is_available` (`evals/test_evals.py`)<br>`test_degraded_pages_are_rejected` (`evals/test_evals.py`)<br>`test_each_query_records_its_signals_and_model` (`evals/test_evals.py`) |
| T03 | Medium | FIXED | Step 7 | `test_static_confidence_mismatch_is_a_target_match_but_not_a_full_match` (`evals/test_evals.py`)<br>`test_static_wrong_target_fails_both_metrics` (`evals/test_evals.py`) |
| T04 | Medium | FIXED | A | `test_search_terms_follow_an_edit_that_keeps_every_count` (`test_incremental.py`)<br>`test_go_package_and_manifest_changes_match_a_full_rebuild` (`test_incremental.py`) |
| T05 | Medium | FIXED | A | `test_a_sampler_that_fails_fails_the_test` (`test_memory_budget.py`)<br>`test_a_job_that_takes_too_long_is_stopped_with_its_children` (`test_memory_budget.py`) |
| T06 | Low | FIXED | B | `test_serve_hands_an_already_bound_ephemeral_socket_to_uvicorn` (`test_cli.py`) |
| T07 | Low | FIXED | Step 7 | `test_reports_need_a_command_inputs_and_an_environment` (`evals/test_evals.py`)<br>Note: the older figures were not measured again. They are marked as unverified in DESIGN_DECISIONS. |

## Index integrity, jobs and resource limits

### I01 · High · A failed refresh can permanently lose symbols and retain confirmed edges

`codeatlas/indexing/pipeline.py:127-133,238-241,298-327,359-363,390-400,457-462`

The pipeline commits invalidation and new hashes before storing facts, edges or chunks. I interrupted an in-memory refresh at the first parse progress callback after changing `a.old` to `a.new`, with `b.use` importing and calling `old`. The next incremental run reported `a.py` as `ok`, omitted `a.new` and kept the call confirmed. A fresh build contained `a.new` and an unresolved call. Readers can see partially updated tables under the old revision between commits. A full rebuild also commits its initial wipe separately. Publish the structural changes as one transaction or use a durable in-progress marker that forces recovery before reads or the next incremental run. Test interruption at every commit boundary.

### I02 · High · Reimport can search the previous repository’s vectors

`codeatlas/server/routers/repos.py:185-190` · `codeatlas/search/vectors.py:66-68,103-127` · `codeatlas/ingest/sources.py:207-215`

Deletion evicts only the graph. After semantic search, delete a local import, change its files and reimport the same path. The database path, model and initial revisions repeat, so `VECTORS.get` can return the old matrix with old chunk IDs. Reused IDs receive unrelated scores. Invalidate vectors on deletion and include a non-repeating database generation in both cache keys and on-disk names, including across CLI and server processes.

### I03 · High · A parser timeout disappears on common UI refreshes

`codeatlas/parsing/worker.py:103-111,169-177,226-231` · `codeatlas/indexing/pipeline.py:258-263` · `codeatlas/indexing/jobs.py:361-377`

Small batches, single-worker configurations and all manifest batches run inline. The server runs them on a thread where the alarm is disabled. A pathological parse can monopolize the home-wide slot indefinitely. The pool also waits without a parent deadline if a worker stops responding. Run untrusted parsing in supervised workers even for a one-file refresh. Terminate and replace an overdue worker and verify the next job starts.

### I04 · High · An exception outside the job handler strands the queue

`codeatlas/indexing/jobs.py:173-184,199-230,370-378` · `codeatlas/indexing/locks.py:63-78`

The worker calls `run_job` in a `try/finally` with no exception handler. For instance a database lock timeout while marking a run running occurs before the inner handler. The thread exits, later queued jobs retain their live claims, and recovery skips them until a new submission restarts the worker or the process exits. Catch ordinary exceptions per item, record failure where possible, release claims and continue. Close the claim descriptor even if removing its lock file raises. Inject a first-job setup error with a second job already queued.

### I05 · High · Large vector indexes are materialized several times before memory mapping

`codeatlas/search/vectors.py:71-100,103-122` · `codeatlas/search/embeddings.py:77-90,161-189`

A first search fetches every vector BLOB, copies each into NumPy, stacks and normalizes the whole matrix, and only then tests the mmap threshold. This also happens for an existing map. Concurrent misses can duplicate work or load a partially written file. The model and matrix dictionaries have no eviction policy. Searching large repositories in multiple tabs can exhaust a 16 GB machine even with small indexing batches. Stream rows into a temporary memory map, publish atomically, coalesce loads and bound the caches.

### I06 · High · Many symbols on a single line multiply stored text

`codeatlas/indexing/chunking.py:87-107,119-136` · `codeatlas/ingest/classify.py:220-226` · `codeatlas/indexing/pipeline.py:698-725`

The chunker slices whole lines per function. Ten adjacent `function f0(){}` through `function f9(){}` declarations in one 150-character line produced ten complete copies of the line, 1,500 characters of chunk text in SQLite. A much longer line can pass the average-length check with short lines elsewhere. Derived text and FTS storage grow with line length times declaration count, well beyond the source budget. Use byte or column spans, share identical ranges and cap derived bytes per file. Test total stored text on dense input.

### I07 · Medium · Deletion races admission of a refresh

`codeatlas/server/routers/repos.py:178-190,202-210` · `codeatlas/store/app_store.py:211-213,232-244`

The active-run check and deletion are separate transactions. A concurrent refresh can claim a run in the gap, then lose its row to the cascade while its data directory is removed. An immediate reimport can also reuse the directory before cleanup. Serialize admission and deletion, atomically retire the data directory, and surface cleanup errors instead of always returning 204.

### I08 · Medium · Discovery reads beyond its advertised resource limits

`codeatlas/ingest/discovery.py:80-85,135-150,198-200,227-246` · `codeatlas/parsing/worker.py:110` · `codeatlas/indexing/pipeline.py:705`

A non-Git directory’s `.gitignore` is read and split in full before limits. Oversized regular files are hashed to EOF, including files after the count limit. Parse and chunk reopen accepted files with no byte ceiling, so growth after discovery can also bypass the cap. Bound ignore-file parsing, skip hashing excluded content, limit reads on every open and reject changed snapshots. The oversized-file test at `tests/test_security.py:562-591` instruments the source-serving path after indexing.

### I09 · Medium · Failed embedding refreshes can look complete

`codeatlas/indexing/pipeline.py:488-521` · `codeatlas/search/semantic.py:71-82` · `codeatlas/indexing/jobs.py:81-84` · `frontend/src/features/semantic-state.ts:27-36`

Keep one unchanged vector, change another file and let the embedder fail. An old model with any vector still returns `available=True` with no reason. The progress notice disappears when the job ends. Stats count matches for any model and failed batches do not advance the vector revision. Report coverage and the error for the active model, invalidate partial results on failure and persist a partial state until all eligible chunks are covered.

### I10 · Medium · Source text and citation metadata can refer to different revisions

`codeatlas/server/services.py:53-78` · `codeatlas/indexing/pipeline.py:298-327,403-420` · `codeatlas/server/source_service.py:148-181`

Source reads use the current disk text with stored hashes, outlines and commit. Insert lines in a local file after indexing and an old citation now highlights different code under the previous hash. During a refresh the API can additionally read separately committed phases. Check the current digest and mark changed files or serve a pinned snapshot. Pin graph and source reads to the same published generation.

### I11 · Low · A job’s peak RSS is the server’s lifetime peak

`codeatlas/indexing/jobs.py:53-56,299-305,341-347` · `codeatlas/server/services.py:164`

`RUSAGE_SELF.ru_maxrss` retains the maximum across all preceding jobs and excludes parse workers. A small refresh following a large import inherits the larger peak even if it used little memory. Document the scope of the existing field and expose separately sampled per-run main and process-tree peaks. Verify consecutive jobs and a worker-heavy run.

## Consent, secrets and grounding

### A01 · High · Chat consent also enables bulk embedding, which can continue with AI set to None

`frontend/src/features/ai.tsx:55-62,221-241` · `codeatlas/ai/embedding.py:82-97` · `codeatlas/search/embeddings.py:199-206,255-256` · `codeatlas/search/semantic.py:45-51,93-100` · `README.md:17`

The dialog promises selected excerpts on request and names the answer model. With Gemini embeddings selected, the next refresh sends every eligible chunk to Google in batches under the same grant. Turning off the answer provider keeps that grant and external embeddings. Even switching the embedding setting to local still sends queries to Gemini until a successful reindex if the stored index is external. Require explicit informed bulk-embedding consent, identify the model and query transmission, and disable external calls immediately on opting out.

### A02 · High · An in-progress job can keep calling a provider after revocation

`codeatlas/indexing/jobs.py:188-201,284` · `codeatlas/ai/embedding.py:44-51,88-97` · `codeatlas/ai/client.py:159-161,203-220,336-337`

The job passes the repository snapshot from startup to the lazy embedder. Revoke while parsing or after the first batch and later batches still leave the machine. Generation retries and repairs likewise use a previous grant. Recheck the live repository/provider grant before each outbound request, including retries. Test revoking between two recorded calls.

### A03 · High · Several `.env` files bypass the secret-file filter

`codeatlas/ingest/classify.py:158,189-194` · `codeatlas/ai/context.py:88-92` · `codeatlas/search/embeddings.py:203`

I confirmed `.env.sample`, `.env.template` and `.env.dist` all classify as non-secret. §5.3 exempts only `.env.example`. An unquoted password in a locally populated sample can be embedded or sent as context. Keep config classification separate, restrict the exemption and cover all variants with payload canaries. Reclassify existing rows on upgrade.

### A04 · High · Redacting each window independently exposes key material and shifts citations

`codeatlas/indexing/chunking.py:119-136` · `codeatlas/ai/redaction.py:17-23,41-46` · `codeatlas/ai/context.py:91-116` · `codeatlas/ai/embedding.py:47`

In a synthetic Markdown file a private-key header on line 50 masked the first window, but the window starting at 51 still contained the canary. Replacing a multiline block with one mask also renumbers following lines. The assignment pattern left a quoted password containing spaces intact. Detect spans over the full file before splitting or truncating provider input, preserve newlines, and test overlapping windows and quoted literals with spaces.

### A05 · High · Prompt metadata and user text bypass the excerpt protections

`codeatlas/ai/context.py:199-232,311-321` · `codeatlas/ai/qa.py:81-88,243,270` · `codeatlas/ai/prompts.py:76-104`

The builder redacts `row.text` but puts unredacted paths, symbol names, the question and a graph summary into messages. The summary can include names from `secrets.py` through a caller or explicit focus. A filename carrying a token or instruction can also land in the task outside any untrusted block. Filter secret nodes, redact all outgoing fields, and delimit derived metadata separately from the task. I found no model tool or executable action.

### A06 · Medium · Mixed invented and real citation IDs still earn support

`codeatlas/ai/citations.py:121-150,162-175` · `tests/test_citations.py:88-97`

I passed `C1` and unknown `C99` for a matching repository claim. The validator dropped `C99` but returned `supported`. The test expressly expects this contrary to §11.5. Retain valid links but mark the claim `unsupported` if any ID was removed, and update the status, statistics and insufficient-evidence assertions.

### A07 · Medium · The cited line need not contain the asserted identifier

`codeatlas/ai/citations.py:88-112,167-175`

With `other()` on line 1 and `helper()` on line 2, a claim about `helper` citing `C1:1` returned `supported` and linked to line 1. Even `help` matched `helper` by substring. Check whole identifiers against the final cited ranges, correct the range to the actual evidence when permitted or mark weak support. Retain explicit path matching.

### A08 · Medium · The advertised input ceiling does not apply to the actual request

`frontend/src/features/ai.tsx:231` · `codeatlas/ai/budget.py:32-35,71-81` · `codeatlas/ai/providers/groq.py:76-80,105-108` · `codeatlas/ai/client.py:325-337` · `codeatlas/ai/prompts.py:107-116`

Settings promises an upper bound but fitting divides characters by four and omits part of Groq’s instruction. A nearly full prompt followed by invalid JSON gets up to 4,000 more response characters plus instructions on repair without another fit. Label the estimate honestly, count the final serialized messages with the model tokenizer where available, and fit repairs with the same excerpt tracking and retry rules.

### A09 · Medium · Changing the default search mode can transmit an earlier local query

`frontend/src/features/ai.tsx:209-217` · `frontend/src/App.tsx:334-339` · `frontend/src/features/search.tsx:30-41` · `codeatlas/server/routers/search.py:48-60`

Leave a Search tab open after submitting a keyword query under the default mode. With Gemini vectors and a grant already present, change the default to hybrid in Settings. The hidden component still observes the query. Invalidation refetches the previous text with an unspecified mode, so the server now embeds it externally. Capture the effective mode at submit time and require a new search to switch an existing request to an external service. Test settings changes against a recording adapter.

### A10 · Medium · A malformed citation can break live and cached answers

`codeatlas/ai/schemas.py:16-29` · `codeatlas/ai/citations.py:28,121-139` · `codeatlas/ai/qa.py:122-136,175-182,196-198`

A citation containing `C1:` followed by 5,000 digits passed `ClaimOut` and raised `ValueError` in `validate_claim` under the project Python. Ask stores the parsed response before citation validation and only catches AI errors here. The stream can end without a final event and later cache hits repeat the failure. Bound citation count and length, handle invalid integers as rejected references, and validate before caching. Evict unusable entries.

### A11 · Medium · Gemini embeds queries as documents and reports zero input tokens

`codeatlas/ai/embedding.py:44-79` · `codeatlas/ai/providers/gemini.py:170-182` · `codeatlas/server/routers/meta.py:138-153` · `frontend/src/features/ai.tsx:265-267`

Both document and question paths set `RETRIEVAL_DOCUMENT`. A nonempty refresh and subsequent search add usage records with zero tokens each. The usage display cannot account for that external input. Pass the query task for models supporting asymmetric retrieval, capture usage when supplied and display unknown totals when it is unavailable. Assert the two request shapes and accounting in adapter tests. No ranking or cost difference was measured.

### A12 · Medium · Unverified prose is displayed alongside unrelated valid citations

`codeatlas/ai/citations.py:191-222` · `frontend/src/features/ui.tsx:115-125` · `SPEC.md:250-251`

A model can include a cited claim about a file and a separate uncited repository claim in its summary. The first keeps the answer sufficient. The UI renders the combined prose with a single citation list, and the second claim’s warning is inside collapsed details. Readers have no visible indication which statement lacks support. Show the individual validation states with the claims by default and identify any separate model summary as unchecked. Test a mixed answer with the details closed.

### A13 · Low · The fast-model selector has no effect

`frontend/src/features/ai.tsx:225-226` · `codeatlas/server/models/settings.py:24` · `codeatlas/ai/client.py:103-110,167-169,227-233,335-338` · `docs/DESIGN_DECISIONS.md:292`

Choosing a cheaper model for repair changes the stored value but the client always uses the answer model. Classification is rule based. Wire the selection through the intended requests with its own budget and usage accounting, or hide the control and describe the actual behavior.

### A14 · Low · Stored answers accept the client’s validation verdict

`codeatlas/server/routers/ai.py:141-161` · `codeatlas/server/models/ai.py:105-114` · `codeatlas/server/models/common.py:172-188`

An authenticated client can save an answer from repository A in B, including a supported badge, unrelated commit and nonexistent path. The handler stores the supplied evidence verbatim, and exports can reuse it. This is an integrity issue for consumers of shared reports. Save by server-issued answer ID tied to the repository and context, or mark unmatched client-supplied answers as unverified.

## Filesystem, Git and HTTP boundaries

### F01 · High · Refresh silently follows a replaced import root

`codeatlas/indexing/jobs.py:231-250` · `codeatlas/indexing/pipeline.py:182,228` · `codeatlas/ingest/safety.py:41-68`

The import stores a resolved path, but a subsequent refresh accepts `is_dir()` and resolves it again. If a local checkout is moved and the original pathname becomes a symlink to a different directory, the replacement is indexed under the old repository and its existing consent. The containment check then treats the replacement as trusted. Reject a changed root or require a new import. Bind reads to a verified directory descriptor.

### F02 · High · Parent directory changes can redirect an approved read

`codeatlas/ingest/safety.py:45-74` · `codeatlas/ingest/discovery.py:135-143,186-198` · `codeatlas/server/source_service.py:43-50`

The component checks finish before opening by pathname. If a directory is exchanged for a symlink in between, `O_NOFOLLOW` protects only the last component. Discovery’s real-parent comparison also accepts intermediate links that stay inside the root. A live local updater could redirect a file read outside the import. Walk from the pinned root with descriptor-relative no-follow opens for every component and use this same reader during discovery. Open nonblocking before checking file type so a replacement FIFO cannot block the worker.

### F03 · High · Git output has no byte or row bound

`codeatlas/gitinfo/runner.py:127-135,163-176` · `codeatlas/gitinfo/repo.py:67-69` · `codeatlas/gitinfo/history.py:58-64,128-133,145-159`

`communicate()` buffers stdout and stderr. History then decodes and splits it, retains the complete object graph and builds another list for insertion. A repository with repeated large tree changes can have far more change records than the current file count or commit cap. This can exhaust memory before the timeout. Stream NUL-delimited records into bounded batches, cap diagnostics and set an explicit partial-history limit.

### F04 · Medium · Refresh can exceed the configured clone size limit

`codeatlas/gitinfo/repo.py:124-133,192-209` · `codeatlas/indexing/jobs.py:235-246`

Initial clone watches the object directory and checks pack size. Fetch on an existing URL import receives no size budget and performs neither check. A large upstream update can fill the disk even with a small configured limit. Apply the budget and watcher to fetch and check the resulting size before updating the checkout.

### F05 · Medium · The history cap resets on each refresh

`codeatlas/gitinfo/history.py:125-129,203-219`

With `max_commits=2`, index two commits then add one. Refresh reads the new one and retains three, while a fresh index reads two. A larger gap can silently skip intervening commits and still advance the watermark. Retain the configured latest window, rebuild on gaps or changed limits, and recompute co-change after pruning.

### F06 · Medium · GitLab branch links produce the wrong clone URL

`codeatlas/ingest/sources.py:158-171`

`parse_url` returned `https://gitlab.com/a/b/-` and name `-` for `https://gitlab.com/a/b/-/tree/main`. Generic `tree` handling runs before GitLab’s `-/tree` branch. Parse the GitLab marker first, preserve subgroups and test branches containing slashes.

### F07 · Medium · The bearer cookie crosses loopback ports

`codeatlas/server/app.py:136-149` · `codeatlas/server/security.py:23,87-92`

After a synthetic token exchange on 127.0.0.1 port 8765, HTTPX attached the session cookie to a constructed, unsent request on port 9999. Cookies have host and path scope. A second CodeAtlas instance can overwrite the first session, and an unrelated same-host service receiving a same-site request can obtain the entire credential. Require an additional instance-specific proof held by the app origin, or isolate hosts. Use distinct cookie names for parallel instances. Strict SameSite and HttpOnly alone do not isolate ports.

### F08 · Medium · Development access logs include session tokens and query text

`scripts/dev.sh:10-16` · `codeatlas/server/app.py:136-149` · `codeatlas/server/routers/search.py:27-49` · `frontend/vite.config.ts:21-25`

The development Uvicorn invocation leaves access logging enabled. The installed HTTP implementation passes `get_path_with_query_string` to its access logger at `uvicorn/protocols/http/h11_impl.py:483-488`. The proxied sign-in GET and searches therefore put the bearer token and search terms in routine request logs in addition to the intentional sign-in prompt. Disable access logs in dev or log only sanitized paths. Exercise the proxy with a marker and check captured logs.

### F09 · Medium · A branch rewind can leave the private checkout on a removed commit

`codeatlas/gitinfo/repo.py:192-212`

If the remote moves from B back to its ancestor A, merging A into B with fast-forward only succeeds as already up to date. The fallback runs only on a nonzero exit. Refresh then reports B and preserves removed symbols even though a new import would see A. Verify that the private checkout HEAD equals the fetched commit on every update and reconcile the private clone on mismatch. Test both divergence and rewind.

### F10 · Medium · Nested ignore exceptions are lost during directory discovery

`codeatlas/ingest/discovery.py:73-100`

I simulated a non-Git tree with a root `*.py` rule and `pkg/.gitignore` containing `!keep.py`. The walker dropped `pkg/keep.py`. It returns on the first parent match before consulting a nested exception. Apply the last applicable rule along the directory ancestry, taking account of excluded parents. Keep only ancestor rules active to avoid scanning unrelated directories’ patterns.

### F11 · Medium · An unsuccessful Git refresh leaves old insights looking current

`codeatlas/indexing/pipeline.py:424-446,457-462` · `codeatlas/server/git_service.py:44-58` · `codeatlas/gitinfo/history.py:203-220`

After a successful history import at A, advance to B and let both log attempts fail. Stored history remains at A. The job records a warning, but `git_available` remains true, `git_reason` can be empty and the index commit advances to B. Hotspots and co-change then silently use the old data. Report the last successful history commit, mark history stale and propagate a warning to all consumers until recovery.

### F12 · Low · The OpenAPI document bypasses the session requirement

`codeatlas/server/app.py:86,95-97` · `tests/test_api_contract.py:231-238`

In a local ASGI test `/api/openapi.json` returned 200 without a cookie while `/api/repos` returned 401. The auto-generated schema route bypasses the router dependency. This exposed the schema only. Disable the built-in route and register a protected equivalent or enforce the session across the prefix. Test the schema URL explicitly.

### F13 · Low · Host parsing accepts invalid suffixes

`codeatlas/server/security.py:38-43,55-61`

I verified `_host_without_port('[::1].invalid')` yields `::1`. The code also discards arbitrary single-colon suffixes. These malformed authorities pass the middleware allowlist. This alone does not demonstrate a browser rebinding bypass. Validate the complete authority including the optional numeric port, reject duplicates and add negative tests.

### F14 · Low · Invalid import inputs escape the 422 handler

`codeatlas/ingest/sources.py:132-155,187-197` · `codeatlas/server/routers/repos.py:56-75`

I got a plain `ValueError` for `https://github.com:abc/org/repo` and a `RuntimeError` for a tilde path naming a nonexistent account. Port access and home expansion are outside the source-error conversion. These reach the generic server error path. Convert both to sanitized `SourceRejectedError` instances and test the HTTP problem shape.

### F15 · Low · Filenames containing tabs lose line counts

`codeatlas/gitinfo/history.py:96-109,211-214,239-248` · `codeatlas/server/git_service.py:154-162` · `tests/test_git.py:361-382`

I fed synthetic NUL-delimited log records to `parse_log`. A normal path retained three additions and two deletions. The same record with a tab in its path returned two null counts. Splitting on every tab discards the record, and totals coalesce to zero while line counts can still be labeled complete. Split the first two tabs only. The existing tab case asserts rename metadata. Add a later modification of that same file and check the counts.

## Resolution and file isolation

### R01 · High · Function-local Python imports overwrite each other

`codeatlas/resolve/python.py:144-168,349-369` · `codeatlas/parsing/python_ast.py:252-275`

Two functions in one module locally import `work` from `a` and `b` respectively and then call it. Both calls resolved to `b.work` as confirmed. The resolver merges bindings by name despite the captured scopes. Index imports by enclosing scope, walk lexical parents, and respect parameter and assignment shadowing.

### R02 · High · CommonJS calls lose their imported target

`codeatlas/parsing/lang_ts.py:209-232` · `codeatlas/resolve/typescript.py:417-442,498-513,597-606`

With `const lib = require('./lib')` and `module.exports = {run}`, calling `lib.run()` inside a function produced an import and no call. With `module.exports = run`, calling `start()` via `const start = require('./lib')` instead confirmed the local variable `use.start`. Resolve require bindings through module exports before treating a local variable as callable. Preserve an unresolved site when binding fails.

### R03 · High · Invalid Unicode in one manifest or filename can abort the index

`codeatlas/parsing/configs.py:172` · `codeatlas/parsing/facts.py:170-171` · `codeatlas/store/index_store.py:188-194` · `codeatlas/indexing/pipeline.py:359-367` · `codeatlas/gitinfo/repo.py:67-69` · `codeatlas/ingest/safety.py:21-38` · `codeatlas/store/index_store.py:110-116`

A `package.json` containing `{"name":"\ud800"}` alongside valid Python caused an uncaught `UnicodeEncodeError`. JSON decoding preserves the lone surrogate, then SQLite storage of the facts fails outside the parser’s exception handling. A filename with a non-UTF-8 byte decoded with `surrogateescape` also passed path validation and failed during file insertion. Reject invalid Unicode in extracted data and persist a bounded file-level diagnostic under a savepoint. Verify the unaffected files finish indexing.

### R04 · Medium · Python multiple inheritance follows the wrong order

`codeatlas/resolve/common.py:189-221` · `codeatlas/resolve/python.py:281-292,489-498`

In a diamond with `D(B,C)`, `B(A)` and `C(A)`, only C overrides `A.f`. Both `self.f()` and `super().f()` in D were confirmed against A because the lookup descends through B first. Use C3 linearization for resolved bases and lower confidence where the order is indeterminate.

### R05 · Medium · Conflicting star exports yield an arbitrary confirmed call

`codeatlas/resolve/typescript.py:405-415`

A barrel re-exported `*` from two modules defining distinct `run` functions. Importing and calling `run` through the barrel confirmed the first module’s function. Collect distinct reachable targets, prefer explicit exports, and mark conflicting star bindings unresolved.

### R06 · Medium · Go imports can lose the package’s actual name

`codeatlas/resolve/golang.py:80-90,194-225` · `codeatlas/parsing/lang_std.py:163-166`

An unaliased import of `example.org/test/v2` whose source declares `package widget` produced the file import but no call to the unique `widget.Run()`. Use the declared package name for local imports unless explicitly aliased. Cover versioned paths and preserve blank and dot import handling.

### R07 · Medium · JVM overload selection confirms an incompatible method

`codeatlas/resolve/jvm.py:185-207,273-280`

I indexed Java `B extends A` with `B.go()` and `A.go(int)`. The unqualified call `go(7)` in B was confirmed as `B.go`. The shared lookup only filters arity when several candidates already exist in the same class. Collect applicable inherited overloads before deciding uniqueness. Account for defaults and varargs or return an unresolved result.

### R08 · Medium · Rust binary and library crates share a namespace

`codeatlas/parsing/modules.py:65-74` · `codeatlas/parsing/worker.py:286-297` · `codeatlas/resolve/rustlang.py:80-100,283-292`

With `work` defined in both `src/lib.rs` and `src/main.rs` of package `kit`, `crate::work()` in main pointed to `src/lib.rs`. I checked the destination file ID because both names were `kit::work`. The edge was confirmed despite §6.4 requiring inferred Rust calls. Key module lookup by crate target, retain ambiguity and apply the language confidence cap.

### R09 · Medium · C system headers can become local dependencies

`codeatlas/resolve/cfamily.py:96-104,211-227`

With a local `include/stdio.h` declaring `hello`, `#include <stdio.h>` and `hello()` produced local import and call edges. §6.4 treats angle brackets as external. Keep the delimiter in resolution, route system headers to externals and limit inferred callees to eligible included files.

### R10 · Medium · Ordinary HTTP clients become endpoints with confirmed handlers

`codeatlas/parsing/lang_ts.py:371-410` · `codeatlas/indexing/pipeline.py:626-649`

`function load(){return fetcher.get('/accounts')}` yielded a route to `load`. An inline callback inside `init` registering `app.get('/real', ...)` yielded a route to `init`. Impact and quiz results can attribute handling to unrelated code. Require framework or router evidence and resolve the actual handler argument, leaving anonymous or ambiguous handlers unbound when necessary.

### R11 · Medium · An unchanged file stays in error after a transient parse failure

`codeatlas/parsing/worker.py:111-133` · `codeatlas/indexing/pipeline.py:123-133,363-364`

I simulated one timeout on a valid `a.py` and restored the real parser. Refresh still returned no `a.foo` while a fresh index returned it. Retry classification recognizes selected partial results only. Distinguish transient errors from deterministic ones, retry the former and compare the recovered dump to a fresh run.

### R12 · Low · Editor navigation counts columns in different units

`frontend/src/features/code-editor.tsx:65-69,87-91` · `frontend/src/features/source.tsx:19-24,32-37` · `codeatlas/server/source_service.py:186-204`

CodeMirror sends UTF-16 offsets directly to a Python code-point comparison. With two emoji before a one-letter call on the same line, F12 on the identifier reports a column two places too far right and misses the token. I checked `_token_at` with both column values. Define one column unit at the API boundary and convert keyboard, mouse and toolbar positions consistently. Add a non-BMP case.

## Impact, call paths and retrieval

### G01 · High · Symbol impact loops forever on a two-file import cycle

`codeatlas/graph/impact.py:135-151,155-158,181-195` · `codeatlas/server/routers/graph.py:184-215` · `tests/test_graph.py:199-211`

I indexed `a.py` importing `b` and defining `foo`, and `b.py` importing `a`. Impact on `a.foo` at depth 2 gives B a predecessor A via `extra_first`, then A a predecessor B because the containing file is absent from the seeds. I stopped `chain()` with a trace hook after it appended seven alternating edges. Neither depth nor the node cap bounds this loop, so one request can exhaust server memory. Treat the file as a terminal root for this branch, require each step to decrease depth and guard reconstruction with a visited set. The existing cycle test targets a file. Add a symbol test with a timeout.

### G02 · Medium · The call tree includes edges beyond its depth

`codeatlas/graph/impact.py:378-418` · `codeatlas/server/routers/graph.py:139-158`

The BFS collects nodes, then returns every edge among them. At depth 1, if A calls B and C and B calls C and A, the result also contains B→C and B→A. The advertised BFS tree now has a cycle and calls from a level that was never expanded. Retain discovery edges and their confidence counts. Expose the induced subgraph separately if desired.

### G03 · Medium · A focused graph request repeats a full set construction per edge

`codeatlas/graph/views.py:175-195` · `codeatlas/graph/model.py:242-249,333-353`

Focusing a central node with many reachable files rebuilds `set(ordered)` up to twice per edge to count totals. A small display cap leaves this work unchanged. Independently, graph instances and their derived NetworkX views remain cached for every opened database and concurrent misses can duplicate builds. Construct the membership set once, coalesce loads and evict graphs by a memory budget.

### G04 · Medium · Symbol mode ignores the local secret exclusion

`frontend/src/features/ai.tsx:244` · `codeatlas/server/routers/search.py:60-69` · `codeatlas/search/service.py:447-448,503-524` · `codeatlas/store/fts.py:224-243`

With `exclude_secrets=True`, symbol search returned `secrets.py` and its function signature including a synthetic password default. This is a local disclosure. Apply the file predicate inside all symbol queries before ranking, counting and limiting. Check all modes with the same canary.

### G05 · Medium · Ask silently substitutes hybrid retrieval for symbol search

`codeatlas/ai/context.py:267-275,333-335` · `codeatlas/search/service.py:347-365` · `docs/DESIGN_DECISIONS.md:221`

Selecting `symbol` on an Ask request sends the question through keyword, embedding and symbol rankings but reports “symbol search”. This can also incur an external query embedding. Implement a symbol-only branch and test that the keyword and semantic functions are never called. Report the actual signals and fallback when embeddings fail.

### G06 · Medium · Answers survive changes to the graph evidence

`codeatlas/ai/qa.py:81-93,122-136` · `codeatlas/ai/context.py:118,199-232` · `codeatlas/ai/cache.py:18-24`

Focus on a stable function and ask who calls it with keyword retrieval that matches no other files. Adding a caller changes the summary but leaves the question, focus and selected chunk hashes unchanged. The cached answer can describe the old callers beside the new summary. Citation revalidation cannot detect the missing relationship. Include the effective graph evidence and excerpt locations in the request fingerprint and cover a caller-only edit.

### G07 · Medium · Small search pages can load large amounts of discarded text

`codeatlas/store/fts.py:136-157,268-280,302-305` · `codeatlas/search/service.py:284-310`

A common term selects up to 1,000 complete chunk bodies and constructs every snippet before slicing. Graph expansion issues per-neighbour queries and then fetches all their bodies together, even for metadata. A sparse fuzzy query also fetches all symbol rows with signatures. Concurrent searches over large functions or a popular utility multiply peak memory. Stream scoring, batch metadata lookups, bound expansion and fetch text only for the page or a bounded rerank set.

### G08 · Medium · Path filters change meaning during graph expansion

`codeatlas/search/service.py:107-131,284-295` · `codeatlas/store/fts.py:77-79,232-234`

In an index with `a.py` and `b.py`, `[!a]*.py` admitted only `a.py` through the SQLite semantic filter and only `b.py` through the graph predicate. SQLite GLOB and Python fnmatch use different character-class negation. Hybrid results can include a file rejected by the base search. Apply a single documented glob implementation to keyword, symbol, semantic and graph candidates.

### G09 · Low · Symbol totals depend on the requested page

`codeatlas/store/fts.py:302-308`

With symbols `abc` and `axbyc`, query `abc` and page size 1, page 1 returned total 1. Page 2 returned the fuzzy match and total 2. Pagination using the first total hides the second result. Determine fuzzy inclusion independently of the page and return a stable count.

### G10 · Low · Underscores in keywords act as wildcards in path results

`codeatlas/store/fts.py:119-131,173-178`

A query for `a_b` returned `axb.txt` whose text did not match. Path `LIKE` treats `_` as any character, and these hits precede all chunks in keyword and fusion inputs. Escape literal underscores with an explicit SQL escape clause or use substring matching.

## Learning, overview and exports

### L01 · High · Interview prompts restore secrets that were masked in excerpts

`codeatlas/overview/facts.py:64-101,538-550` · `codeatlas/learning/interview.py:208-212,696-711,780-783` · `codeatlas/ai/prompts.py:88-104`

I put `password = "CANARY"` in the first README paragraph. `redact` masked it in the excerpt, but `_question_lines` copied it verbatim into the user message as a detected fact. Repository instructions also enter the task here. Grading repeats the fact in `extra`. Derive facts from sanitized values and submit them only as delimited evidence. Inspect the complete mock payload in tests, including repair requests.

### L02 · Medium · Impact exercises give full credit for invented files and can be impossible to finish

`codeatlas/learning/exercises.py:76-90,105-107,157-174` · `codeatlas/learning/progress.py:99-105`

On a file imported only by `a.py`, I submitted `a.py` and `bogus.py` and received `correct=True`, score 1. Unknown names vanish before comparison. Conversely, a shared module with 51 direct importers cannot score 1 because only 50 answers are kept. Count invalid inputs as mistakes and either support the entire expected set or generate explicitly bounded exercises.

### L03 · Medium · A new AI quiz inherits an old quiz’s score

`codeatlas/learning/path.py:682-700,724-751` · `codeatlas/learning/progress.py:57-64,105-122` · `codeatlas/server/routers/learning.py:49-60`

AI question IDs contain only the level and array index. After a provider switch or content change, the next first question at the same level gets the old result. Submitting from a stale tab can grade it against a different answer key. Include a digest of the question, choices and cache generation in the ID. Reject obsolete submissions and match progress only to current questions.

### L04 · Medium · Overview presents evidence files as runtime entry points

`codeatlas/graph/model.py:222-228` · `codeatlas/overview/facts.py:382-412,504-522` · `codeatlas/parsing/configs.py:146-154`

With `package.json` declaring a missing `index.js`, the overview said “execution starts here” about `package.json`. It also said much of the code depended on an unreferenced README and counted two imports of B by A as “imported by 2 files”. Separate the declaration from its verified target, label static starting suggestions, count distinct importers and avoid dependency claims for isolated files.

### L05 · Medium · A development dependency is taught as established data access

`codeatlas/parsing/configs.py:136-138` · `codeatlas/overview/facts.py:309-344` · `codeatlas/learning/interview.py:265-273,539-555`

A package with `pg` only in `devDependencies` and no imports produced the established answer “Data access uses `pg`.” A missing evidence line is turned into line 1. Preserve dependency scope and distinguish declaration, import and observed call. Do not assert runtime use from a manifest or substitute the first line for unknown evidence.

### L06 · Medium · Markdown export can break out of inline code

`codeatlas/export/markdown.py:37-39,142-167,257-273` · `tests/test_export.py:55-63` · `codeatlas/parsing/configs.py:150-154` · `docs/DESIGN_DECISIONS.md:273`

`code()` replaces backticks and pipes but preserves blank lines and raw markup. A valid JSON string in an entry command containing two line breaks then Markdown image syntax starts a separate paragraph in a CommonMark viewer. I rendered this string structure with the installed `react-markdown` in memory and got an actual image element. The app’s own image suppression is specific to its viewer. This can cause a remote resource request when an exported file is opened. Normalize inline values to a single line and render multiline text in safely fenced blocks. Test rendered output including table cells and multiline values.

### L07 · Medium · Export loses evidence and changes insufficient answers to ready

`codeatlas/export/builders.py:69-84,98-116` · `codeatlas/export/markdown.py:156-167,298-315` · `codeatlas/overview/interpret.py:127-138`

A cached interpretation whose validated answer has insufficient evidence is exported with `ai_status=ready`. A pattern with only invalid IDs is still shown as “possible” without a citation. Learning Markdown drops quiz evidence and path edge locations. Derive status from the validated answer, distinguish unsupported items explicitly and carry the existing path, line and commit through each renderer. Compare the API and both export formats on the same fixture.

## Tests, measurement and reproducibility

### T01 · High · Playwright teardown can delete a preexisting directory

`e2e/support/env.ts:10-14` · `e2e/support/global-teardown.ts:5-8` · `e2e/playwright.config.ts:19-20`

The environment variable `CODEATLAS_E2E_ROOT` bypasses `mkdtempSync`. Teardown unconditionally recursively removes that path. A CI worker that sets the variable to a shared scratch directory loses unrelated jobs’ files. Always allocate an owned per-run child, pass its identity to workers, and verify the location and an ownership marker before cleanup. I reviewed this path statically and did not invoke teardown.

### T02 · Medium · The retrieval runner can score a degraded search as a normal measurement

`evals/run_retrieval.py:81-92,112-128` · `codeatlas/search/service.py:334-359,452-466`

When stored vectors exist but query embedding fails, `semantic_available` still reports the index state. Semantic search can return an empty result and hybrid can fall back to keyword plus symbol. The runner checks the requested mode and index flag, then discards the notice. A temporary model failure can distort even a held-out comparison. Return and record effective signals and model, reject degraded pages and simulate an available index with a failed query adapter.

### T03 · Medium · Static scores combine two distinct failure types

`evals/run_static.py:33-57,77-93` · `evals/test_evals.py:106-124` · `SPEC.md:134,305`

A correct destination with the wrong confidence produces a false positive and a false negative in the only score. The test locks in this full-match result. The required target-only result is missing. Literal string comparison also penalizes equivalent Rust or C++ qualified-name separators. Normalize symbol components while preserving file names, and emit and test both measures in JSON and Markdown.

### T04 · Medium · The incremental comparison misses stale search contents

`tests/test_incremental.py:18-74,252-307,356-385` · `docs/DESIGN_DECISIONS.md:116`

The extra FTS comparison reads the hash from `chunks` and only the path from `chunks_fts`. Symbol FTS is checked by count. Old terms surviving a same-path edit with unchanged row counts pass this part of the test. Compare the actual indexed text, identifiers and symbol fields by stable keys and run positive and negative `MATCH` queries. Extend the seeded cases to include Standard-language package and manifest changes. The core §9.4 symbol and edge comparison is real.

### T05 · Medium · The memory test can miss the entire process tree and leave it running

`tests/test_memory_budget.py:115-140,154-177`

A monitoring error can end the sampler before its first reading. Both sampled peaks start at zero and only have upper-bound assertions, so the total budget can pass without a sample. A separate main-process measurement does not cover child memory. A `communicate` timeout skips `sampler.stop()` and never kills or reaps the job. Require successful samples and propagate monitoring failures. Stop the sampler and terminate and reap the whole test process group in cleanup.

### T06 · Low · Releasing test ports before server startup creates a race

`tests/test_api.py:512-553` · `evals/common.py:254-265`

The test releases each ephemeral port before the next allocation, and the stand-ins wait 0.3 seconds before binding. Under concurrent CI the ports can coincide or another process can claim one. The evaluation server has a similar gap. Keep listeners open for handoff, bind to port zero in the child and read the effective port, or retry address conflicts with fresh ports. I observed no flake in the selected run.

### T07 · Low · Several published measurements lack traceable raw runs

`docs/DESIGN_DECISIONS.md:313-331,338,345` · `scripts/measure_index_rss.py:84-147` · `benchmarks/run_indexing.py:35-40,248-295` · `SPEC.md:15,303` · `ISSUES.md:5-9`

The manual issue list summarizes memory results. The design notes give precise Flask clone, worker, ONNX thread and batch comparisons. A sampling script exists, but the tracked results directory contains only `.gitkeep`. The checkout has no corresponding raw series or complete run inputs to verify those comparisons. A reader cannot reproduce which code and environment yielded each figure. Preserve the commands, pinned inputs, environment and raw outputs with each comparison, or mark the figures as unverified historical observations. I found no evidence that the values were invented.

## What I checked and found sound

| Area | Evidence and boundaries |
| --- | --- |
| Parsing and repository execution | Python uses AST extraction with a syntax-error fallback. Tree-sitter queries and manifest readers extract facts from data. I found no analyzed-project install, build, package script execution or model tool invocation. The application’s Git subprocess is centralized in `codeatlas/gitinfo/runner.py:99-182`. |
| Git process controls | The wrapper uses a fixed argument vector, disables the shell, limits inherited environment variables, overrides hooks, fsmonitor, external diffs and signature tools, and disallows network protocols on reads. It starts a process group and kills helpers on timeout. The selected sandbox and fake-process tests exercised these controls. Real hostile-repository tests were read only. |
| Path and HTTP checks | The ordinary file reader rejects traversal, drive and absolute paths, NUL, backslashes and existing symlink components. The SPA checks resolved containment. Credential-bearing import URLs are rejected. Ordinary foreign Hosts fail. Tested API operations require the cookie, compare the token in constant time and use a 303 exchange with HttpOnly and Strict SameSite. The CLI requires explicit acknowledgement for non-loopback binding. See F01–F02 and F07–F13 for the limits. |
| Rendering and injection | React renders names as text and the source editor is read-only. `frontend/src/features/ui.tsx:89-108` skips raw HTML, sanitizes Markdown, omits images and restricts external links with opener and referrer protection. The excerpt builder escapes attributes and defuses the closing tag. I found no privileged action dispatched from model output. The browser test at `e2e/tests/real-backend.spec.ts:300` was inspected only. |
| Resolvers | The language fixtures check ordinary imports, aliases, inheritance and calls across Python, TS/JS, Go, Java, Kotlin, Rust, C and C++. Cycle cases exercise Python and TS re-exports. Lookup memoization replays recorded dependency keys. The unresolved-edge test checks the reason and absence of a resolved destination. The exceptions in R01–R12 narrow these conclusions. |
| Incremental indexing | Normal refreshes classify hash changes, preserve file identity on matching renames, invalidate old and new dependency keys, re-resolve inbound references and recompute tests and endpoints. The 50 seeded sequences with four refreshes each actually compare the normalized §9.4 symbols and edges to fresh builds. Added, modified, deleted, moved and renamed files are covered. There are separate stale-embedding and revision-cache tests. |
| Jobs and locks | The usual FIFO path, shared per-home indexing slot, per-run ownership claims, crash recovery and atomic updates of job and repository status have substantive coverage in `tests/test_jobs.py:59-128,206-402`. Structural publication precedes optional embedding. Process death recovery and an exception on a live queue thread have different consequences. |
| Graph analysis | The ordinary reverse traversal applies type and confidence filters, depth decay and weakest-edge confidence. Co-change is reported separately. Call paths use shortest simple paths over call edges, apply depth and count bounds, and show per-edge confidence and unresolved counts. The UI labels them as static. I checked cycle, architecture, truncation and revision-cache tests in `tests/test_graph.py`. |
| Ranking and embeddings | The one-based reciprocal rank sum uses 60. The graph variant expands imports and calls from five seeds with half-weight decay and a small PageRank prior. Tests check cosine ordering, fusion, graph neighbours, disabled embeddings and loading during an embed phase. The normal writer batches by chunk ID, skips secret-flagged files and reuses existing content-hash/model pairs. Retrieval quality against held-out data remains unmeasured here. |
| AI and citations | Keys are looked up from the environment or keyring. Provider metadata exposes configuration status and source. Initial repository/provider consent checks, provider switch isolation, error translation, 413 shrinking and structured response validation have tests. All-invented IDs are rejected, out-of-range lines are bounded and uncited repository claims receive an unverified state. The mixed and malformed cases are described above. |
| Honesty and contracts | API contract drift and type checks passed. MSW is gated by development mode and an explicit flag in `frontend/src/main.tsx:9-13`. The backend mock also requires explicit enablement. The deferred `eval` and `bench` CLI commands explicitly fail as Phase 3 work at `codeatlas/cli.py:67-69,304-320`. I found no successful placeholder implementation there. The evaluation modules are separate entry points. |

## Scope and verification

I read `SPEC.md`, `AGENTS.md`, `ISSUES.md`, `docs/DESIGN_DECISIONS.md` and `docs/TEST_VALIDATION.md` first. I scanned all 449 tracked files, enumerated with `git --no-optional-locks ls-files -z`, and manually traced the implementation, tests, documentation, scripts, CI, evaluation and benchmark paths. I used Python AST and text scans to check execution and rendering sites and tests whose assertions are delegated to helpers. Fixtures and labels were treated as data. Generated API artifacts were checked for drift. Lockfiles and generated files received structural checks. The historical validation report was used to identify fixes and regression tests. I did not rerun its mutation experiments.

### Commands and results

The filtered `make check` completed with exit code 0. Ruff lint and format, strict mypy, API drift, frontend lint and type checks, Vitest and E2E type checking passed. Pytest reported **552 passed and 87 deselected**. Vitest reported **91 passed in 6 files**. The separate evaluation test command returned **10 passed**.

I excluded tests that run state-changing Git operations, including setup in temporary repositories. I filtered whole fixture groups where needed. The count also includes the default slow-test exclusions. An initial sandboxed attempt stalled in the local TestClient setup. The filtered rerun completed with local socket access and offline dependency settings. This leaves the unfiltered suite unverified.

```bash
UV_NO_SYNC=1 UV_OFFLINE=1 \
  UV_CACHE_DIR=/tmp/codeatlas-review-uv PYTHONDONTWRITEBYTECODE=1 \
  RUFF_NO_CACHE=true MYPY_CACHE_DIR=/dev/null \
  PYTEST_ADDOPTS="-p no:cacheprovider -k 'not (test_ask.py or test_learning_path.py or (test_export.py and not test_helpers_make_text_inert) or (test_overview.py and (test_extracted_overview or test_ai_interpretation)) or (test_security.py and not (test_repository_totals_are_limited or test_credentials_in_an_import_url)) or (test_api.py and not (test_non_git_repo or test_interrupted_runs or test_a_crash or test_401 or test_dev_ or test_token_exchange or test_spa or test_file_route_bounds)) or test_local_git_repo_reports or test_default_semantic_mode_falls_back or (test_git.py and (test_hostile_repo or test_parse_log or test_history or test_url_clone or test_blobless_clone or test_unreadable_history)))'" \
  timeout 300 make -k check
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m pytest -p no:cacheprovider -q evals/test_evals.py
```

I also ran focused read-only checks via `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -` with inline test snippets. For index comparisons I used migrated in-memory SQLite databases, synthetic discovery and file reads, real parsing, resolution and chunking, and Git disabled. I compared normalized dumps, inspected stored edge destinations and stopped the cyclic impact trace after repeated edges. Other checks used in-process ASGI requests, synthetic Git log bytes, provider message construction, direct citation validation and a server-side Markdown render with `node --input-type=module`. These checks establish the stated small examples. They do not measure production memory, provider behavior or benchmark performance.

I did not run Playwright because `e2e/support/global-setup.ts:41-49` initializes and commits a fixture repository. I did not contact external providers, install or execute analyzed projects, clone repositories, download models, run the slow RSS test, or run the benchmark or held-out evaluation suites. No state-changing Git command was run. The only workspace change is this review. No implementation or SPEC change was made.
