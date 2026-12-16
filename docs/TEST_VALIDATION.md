# Step 5 test validation

Validated committed HEAD `76dae9f` from branch `step/5-backend`. Read `ISSUES.md`, SPEC §17.6, Step 5 commits `090d0b3`, `4fe4834`, `726c886`, `76dae9f`, and earlier fixes `d5bb187` and `467fd20`.

The real repository stayed untouched. Tests ran against Git archives under `/tmp/ca-verify`, using frozen dependencies, a credential-free environment, a null keyring, and a read-only Git allowlist. All mutation rows use selected pytest node IDs and restored source. **†** marks a supplementary run with setup-only Python substitutes that create the fixture Git objects and index directly. For B1 clone integration, the substitute also provisions the full or missing-blob artifact. Real Git read commands, application code, and committed assertions run in those cases. The wrapper independently blocks Git network access. **—** means there is no interpretable fault or restored result for that row. A survivor is a passing test with the stated fault still present.

## Mutation results

Every column except **After** is the original audit of `76dae9f`. **After** was added on 2026-12-16 on `integrate/round-3`; see [After the fixes](#after-the-fixes).

| Item | Fault injected | Tests | Fails with fault (Y/N) | Passes without (Y/N) | Verdict | After (fails with fault / passes without) |
|---|---|---|---|---|---|---|
| B1 full-clone policy | Start with the blobless clone | `test_git.py::test_clone_arguments_and_blobless_fallback` | Y | Y | Detects wrong clone order at the command boundary. | **Y / Y.** New `test_clone_processes_get_the_sandbox_and_only_https` checks the argv, directory and environment each child process gets. |
| B1 full history † | Start with a missing-blob checkout | `test_git.py::test_url_clone_has_full_history` | Y | Y | Detects missing line counts. Clone transport was substituted. | Unchanged, not re-run (the audit already found it detected). |
| B1 missing blobs † | Propagate the numstat failure instead of falling back to tree history | `test_git.py::test_blobless_clone_still_has_history_without_network` | Y | Y | Detects loss of history while old blobs are absent. Clone transport was substituted. | Unchanged, not re-run (the audit already found it detected). |
| B1 history error † | Publish unavailable history as usable | `test_git.py::test_unreadable_history_is_reported_not_shown_as_empty` | Y | Y | Detects incorrect capability state. | Unchanged, not re-run (the audit already found it detected). |
| B2 | Remove the package-root exclusion, then separately remove the stdlib exclusion | `test_resolve.py::test_python_absolute_imports_skip_sibling_submodules` | Y | Y | Detects both faults. | Unchanged, not re-run (the audit already found it detected). |
| B3 cross-process | Remove the shared indexing-slot acquisition | `test_jobs.py::test_cli_import_waits_for_the_server_job`, `test_killed_cli_import_is_recovered_without_a_restart` | Y | Y | Both detect loss of CLI waiting. | **Y / Y.** Same fault. Output is now read with a deadline and the child is always reaped. |
| B3 server queue | Remove the same indexing-slot acquisition | `test_jobs.py::test_job_manager_runs_one_job_at_a_time` | N | Y | The single queue worker still serializes this test. | **Y / Y.** New `test_two_workers_of_one_home_never_index_at_the_same_time`. The single-queue test is kept as it was. |
| B3 stale job | Treat a stale per-run lock as live | `test_jobs.py::test_killed_cli_import_is_recovered_without_a_restart` | Y | Y | Detects failed dead-process recovery independently. | Unchanged, not re-run (the audit already found it detected). |
| B4 budget lookup | Always use the general budget | `test_ai_providers.py::test_budget_is_looked_up_per_model_then_provider_then_general`, `test_ask_trims_context_to_the_provider_budget`, `test_a_question_that_can_never_fit_is_a_clear_413` | Y | Y | All three detect lost provider/model budgets. | Unchanged, not re-run (the audit already found it detected). |
| B4 final fitting | Accept the assembled prompt without checking its cost | `test_ai_providers.py::test_least_relevant_excerpts_are_dropped_until_the_request_fits`, `test_a_question_that_can_never_fit_is_a_clear_413` | Y | Y | Detects skipped final fitting. | Unchanged, not re-run (the audit already found it detected). |
| B4 final fitting survivor | Same cost-check fault | `test_ai_providers.py::test_ask_trims_context_to_the_provider_budget` | N | Y | Retrieval trims this fixture enough on its own. | **Y / Y.** Generated repository where retrieval picks 8 excerpts and the final fit must drop some. |
| B4 retry | Propagate the first provider 413 | `test_ai_providers.py::test_shrinking_uses_the_limit_the_provider_reported`, `test_ask_retries_with_fewer_excerpts_after_a_413`, `test_explain_also_shrinks_after_a_413` | Y | Y | Detects lost shrinking and retry. | Unchanged, not re-run (the audit already found it detected). |
| B4 retry survivor | Same first-413 fault | `test_ai_providers.py::test_ask_reports_a_413_that_shrinking_cannot_fix` | N | Y | The final error matches even when there is no retry. | **Y / Y.** Asserts three attempts with strictly fewer excerpts. Also detects `MAX_SHRINKS = 1`. |
| B4 limit parsing | Ignore the numbers from the provider's 413 | `test_ai_providers.py::test_413_limits_are_read_from_the_message` | Y | Y | Detects the loss of reported limits. | Unchanged, not re-run (the audit already found it detected). |
| B5 schema | Strip the property named `title` with schema metadata | `test_ai_providers.py::test_sent_schemas_declare_every_required_property[InterpretationOut]`, `test_a_field_named_title_survives_while_schema_titles_are_dropped` | Y | Y | Detects the historical schema defect. | **Y / Y.** Now checked on what the adapter gives the SDK, for `generate` and `stream`. |
| B5 other schema cases | Same property fault | `test_ai_providers.py::test_sent_schemas_declare_every_required_property[AnswerOut, QuizOut, GradeOut]` (three cases) | N | Y | These schemas lack the triggering property. | These schemas still have no `title` property, so this fault cannot affect them. They are now compared with the models' own field names, and `InterviewOut` is included. |
| B5 adapter boundary | Drop the title property only when building Gemini SDK configuration | Schema tests above and `test_ai_client.py::test_gemini_adapter_structured_output_and_errors` | N | Y | Helper coverage plus the existing adapter fixture misses an adapter-only regression. | **Y / Y.** `test_the_exact_gemini_request` asserts the SDK arguments and the HTTP body the real SDK builds. Also detects a missing response MIME type. |
| B5 provider detail | Omit provider-generated diagnostic text | `test_ai_providers.py::test_adapters_pass_the_providers_own_message_on` | Y | Y | Detects loss of the Gemini diagnostic. | Unchanged, not re-run (the audit already found it detected). |
| B5 provider detail survivor | Same diagnostic fault | `test_ai_providers.py::test_rejected_requests_are_not_retried_and_reach_the_user` | N | Y | Checks mapped advice and status. The provider's own text can disappear. | **Y / Y.** Asserts the exact sanitized `provider_message` and its quote in `detail`. |
| B6 | Replace statuses 400/401/402/403/413/429 with one generic error | `test_ai_providers.py::test_each_provider_status_has_its_own_actionable_message` (nine affected cases), `test_rejected_requests_are_not_retried_and_reach_the_user` | Y | Y | All affected cases detect generic errors. The unaffected 404/503 controls pass. | **Y / Y.** New `test_raw_sdk_failures_reach_the_user_through_the_adapter` (14 cases, raw SDK exceptions, retry counts). |
| B7 allowlist and fallback | Use all live IDs, then separately omit curated fallback IDs | `test_ai_providers.py::test_models_are_the_free_tier_list_checked_against_the_provider`, `test_model_list_falls_back_when_the_provider_does_not_answer` | Y | Y | The respective tests detect both faults. | **Y / Y.** Allowlist fault re-run. The fallback fault was not re-run. |
| B7 availability survivor | Offer every curated ID even if absent from the live list | `test_ai_providers.py::test_models_are_the_free_tier_list_checked_against_the_provider` | N | Y | The fixture's missing model is selected already and should appear either way. | **Y / Y.** Uses an unavailable, unselected curated model and asserts the exact list. The code was already correct. |
| B8 | Expose any provider grant as active consent, then separately omit the legacy grant during migration | `test_ai_providers.py::test_consent_is_kept_per_provider_across_a_switch`, `test_existing_consent_is_migrated_to_its_provider` | Y | Y | Detects the two faults. The fixed-code switch test also checks that the provider receives zero calls without consent. | **Y / Y.** New `test_consent_covers_one_repository_and_one_provider` (two repositories, two providers). Also detects a grant leaking to another repository. The migration fault was not re-run. |
| B9 readiness † | Publish structure after embeddings finish | `test_api.py::test_structure_is_usable_before_embedding_finishes`, `test_a_crash_while_embedding_keeps_the_repository_usable` | Y | Y | Both detect the regression. The crash test also detects it using the committed setup. | Unchanged, not re-run (the audit already found it detected). |
| B9 cache | Drop the embedding revision from the vector cache key | `test_embeddings.py::test_vectors_loaded_while_embedding_are_not_kept` | Y | Y | Detects stale partial vectors. | Unchanged, not re-run (the audit already found it detected). |
| B10 | Remove the `make dev` hint on each 401 path, suppress startup repeats, and print the script URL early | `test_api.py::test_401_names_both_ways_to_get_the_sign_in_url`, `test_dev_app_repeats_the_sign_in_url_on_every_start`, `test_dev_script_prints_the_sign_in_url_after_both_servers` | Y | Y | All four mutations detected with the backend factory and shell stand-ins. | **Y / Y.** Early-URL fault re-run. The script output is now read with a deadline. The other three faults were not re-run. |
| B11 | Delete the Gemini free-tier data-use clause | `test_ai_providers.py::test_data_notices_are_exposed_for_the_consent_dialog`, `test_consent_is_kept_per_provider_across_a_switch` | Y | Y | Both detect the missing API notice. | **Y / Y** in the browser: a new Playwright test fails when the dialog omits the notice. The API faults were not re-run. |
| §17.6 execution † | — | `test_security.py::test_nothing_from_the_repository_is_ever_executed` | — | Y | Fixed-code marker and actual commit-read checks pass. Execution safeguards were kept in place. | **Y / Y.** One canary per mechanism, and `test_only_sandboxed_read_commands_are_started` lists every program started. Faults: an extra harmless program, and one inert sandbox flag dropped. The safeguards that stop repository code stayed on. |
| §17.6 provider payloads † | — | `test_security.py::test_secrets_never_reach_a_provider` | — | Y | Fixed-code Mock payload checks pass. Exclusion and redaction were kept in place. | **Y / Y.** Each AI feature is checked separately. Faults: redaction off, `.env` sent by explain, one feature never calling the AI. |
| §17.6 embeddings † | — | `test_security.py::test_secret_files_are_never_embedded` | — | Y | Fixed-code recording embedder checks pass. Secret exclusion was kept in place. | **Y / Y.** Asserts which files were embedded. Fault: secret-like files not excluded. |
| §17.6 symlink listing † | Discard symlink metadata while keeping content inaccessible | `test_security.py::test_symlinks_are_listed_but_never_followed` | N | Y | The security test misses lost listing metadata. The same fault fails `test_ingest.py::test_discovery_records_symlinks_without_following`. | **Y / Y.** Asserts the tree entries and their targets. |
| §17.6 traversal † | Make Git history and co-change return empty 200 responses for rejected inputs, independently | `test_security.py::test_path_traversal_is_rejected_on_every_route` (nine cases) | N | Y | All nine passed for both faults. The tests check rejection status only on file and explain. | **Y / Y.** Every route must answer 400 or 404 with a problem body, for raw encoded paths, with valid paths as controls. Both faults fail all 15 cases. |
| §17.6 Git index traversal † | — | `test_security.py::test_a_traversal_path_in_the_git_index_is_not_indexed` | — | Y | Read-only Git listed the traversal fixture and the database omitted it. Path safeguards were kept in place. | **Y / Y.** Asserts the path is in the real Git listing and is recorded as rejected. Fault: rejection not recorded. |
| §17.6 oversized file † | Silently omit the oversized file's metadata | `test_security.py::test_the_50_mb_file_is_listed_but_never_parsed` | Y | Y | Detects a missing row. The content read cap and parser skip were kept in place. | **Y / Y.** Asserts the exact reason and that the file is never opened. Also detects opening it on request. |
| §17.6 repository limits † | Ignore the configured file-count or total-text limit, independently | `test_security.py::test_repository_totals_are_limited` | Y | Y | Both faults detected. | **Y / Y.** Asserts exactly which files are kept at the limit and one byte below. Also detects both limits off by one. |
| §17.6 markup and prompts † | — | `test_security.py::test_markup_and_injection_stay_data` | — | Y | API and prompt checks pass. Browser rendering is outside this test. | **Y / Y.** Fault: the excerpt end tag is not defused. |
| §17.6 local remote credentials † | — | `test_security.py::test_credentials_in_the_repository_remote_are_never_kept` | — | Y | Fixed-code negative assertions pass without showing whether the configured remote was consulted. | **Y / Y.** Shows that Git would return the password, and that no command asks for it. Fault: the remote URL is read. |
| §17.6 import URL credentials | Drop the sanitized clone failure diagnostic | `test_security.py::test_credentials_in_an_import_url_are_never_logged_or_stored` | Y | Y | Detects loss of diagnostic. URL admission and redaction were kept in place. | Unchanged, not re-run (the audit already found it detected). |
| Earlier import cycles | Remove the resolver's visited-member check in Python and TS/JS, independently | `test_resolve.py::test_python_package_import_cycles`, `test_typescript_and_javascript_export_cycles` | Y | Y | Both detect lost cycle classification. | Unchanged, not re-run (the audit already found it detected). |
| Earlier memo cycle | Bypass the pending-lookup fallback | `test_resolve.py::test_memo_recursion_and_exception_cleanup` | Y | Y | Detects re-entrant lookup regression. | Unchanged, not re-run (the audit already found it detected). |
| Earlier per-file containment | Re-raise resolve and chunk exceptions. For parse, re-raise at both in-process exception boundaries. | `test_jobs.py::test_file_exception_leaves_rest_indexed[resolve, parse, chunk]` (three cases) | Y | Y | Each phase detects broken containment. Removing only parse's inner handler survives because the caller catches it. | **Y / Y.** New `test_one_failing_file_leaves_the_rest_parsed`, in-process and in the worker pool. The resolve and chunk faults were not re-run. |
| Earlier parse worker cap | Restore CPU count minus one without the default cap | `test_jobs.py::test_default_parse_workers_are_capped` | Y | Y | Detects the uncapped worker count. | Unchanged, not re-run (the audit already found it detected). |
| Earlier tokenizer cap | Keep the tokenizer's original maximum | `test_embeddings.py::test_cap_tokens_lowers_but_never_raises_the_model_limit` | Y | Y | Detects loss of actual tokenizer truncation. | Unchanged, not re-run (the audit already found it detected). |
| Earlier local loader runtime | Keep the original tokenizer maximum, then separately enable the ONNX CPU arena | `test_embeddings.py::test_local_loader_applies_configured_limits` | N | Y | Both faults survive because the test replaces the loader that would apply the settings. | **Y / Y.** The real loader runs and only `TextEmbedding` is replaced. Detects four faults: arena, tokenizer cap, threads and batch size. |
| Earlier SQLite batching | Read and embed pending chunks as one page | `test_embeddings.py::test_embed_missing_streams_small_batches` | Y | Y | Detects the unbounded page size. | Unchanged, not re-run (the audit already found it detected). |
| Earlier vector memory mapping | Keep large matrices in memory | `test_embeddings.py::test_large_matrices_are_memory_mapped` | Y | Y | Detects bypassed memory mapping. | Unchanged, not re-run (the audit already found it detected). |
| Earlier real-model cap | Skip tokenizer cap in the real model loader | `test_embeddings.py::test_real_local_model_embeds_fixture` | Y | Y | The offline, cached-model smoke test detects the missing cap. | Not re-run (slow test). |
| Earlier real-model RSS | Restore the historical 16-input ONNX batch | `test_memory_budget.py::test_indexing_a_2000_file_repo_stays_within_the_rss_budget` | Y* | Y | Mutant crossed the 1,536 MiB process limit. A watchdog stopped it after recording the breach. The restored test ran to completion. | Not re-run (slow test). |
| Earlier RSS exploratory run | Use eight inputs per ONNX batch | Same RSS test | — | Y | Inconclusive. The audit harness timed out after 900 s before the test returned. | Not re-run (slow test). |

## Weak tests and ways to strengthen them

- **B1 clone and Git execution coverage.** `test_clone_arguments_and_blobless_fallback` mocks the process boundary, so it tests flags and fallback policy. `test_only_clones_may_use_the_network` tests the environment builder. Give a recording subprocess double to the real runner and assert the argv, destination, network policy and environment actually passed to each child. Keep the local full/missing-object integration test with independently provisioned objects and assert that history leaves the missing-object set unchanged.
- **B3 queue and recovery.** `test_job_manager_runs_one_job_at_a_time` is valid coverage of the single-worker queue. Add a test with two independent executors sharing a home and positive entry/exit signals from the work, so removing the lock proves overlap. `test_cli_import_waits_for_the_server_job` and `test_killed_cli_import_is_recovered_without_a_restart` currently wait on a blocking stderr iterator before reaching their cleanup timeouts. Use a bounded readiness pipe and terminate/reap the child in `finally`. Assert the queued state before work starts and use a second phase signal to verify release and recovery.
- **B4 end-to-end final fit and retries.** Give `test_ask_trims_context_to_the_provider_budget` a long question or large assembled prompt whose retrieval fits but whose final prompt exceeds the model budget. Assert the exact SSE excerpt IDs and exact payload budget after fitting. For `test_ask_reports_a_413_that_shrinking_cannot_fix`, assert three provider attempts and strictly decreasing excerpt counts before the final error.
- **B5 schema and diagnostics.** `test_sent_schemas_declare_every_required_property` and `test_a_field_named_title_survives_while_schema_titles_are_dropped` call the helper directly. Keep all schemas as general shape coverage and pass `InterpretationOut` through both Gemini generate methods with a fake transport that checks the actual SDK payload, including every required property, removal of metadata, model ID and response MIME type. Assert the exact sanitized provider detail and separate problem extension in `test_rejected_requests_are_not_retried_and_reach_the_user`.
- **B6 adapter-to-user behavior.** Parameterize the API problem test across the B6 statuses and feed raw SDK failures through the adapter instead of scripting pretranslated exceptions. Check the problem type, status, human-readable action, sanitized provider detail, and retry count. The current status map cases cover the translation helper.
- **B7 live catalog and fallback.** Use three actively distinguishable models in `test_models_are_the_free_tier_list_checked_against_the_provider`: one available curated ID, one unavailable **unselected** curated ID, and one live ID outside the curated list. Assert the exact ordered result, including the unavailable selected model. Use SDK transport doubles for both providers to exercise model enumeration and a fake clock for both success and failure TTLs.
- **B8 provider and repository isolation.** `test_consent_is_kept_per_provider_across_a_switch` tests one repository. Add a second repo and providers with recording transports. Verify denied calls send nothing before consent for that exact pair, switching back restores the original grant, and revoking one pair leaves other grants usable.
- **B10 timing.** `test_dev_script_prints_the_sign_in_url_after_both_servers` releases ephemeral ports before the stand-ins bind, uses elapsed sleeps, and reads output without a deadline. Use a deterministic port-probe double with explicit readiness signals for the ordering test, bounded output reads and process cleanup. Keep a separately timeout-bounded smoke test for real Vite and backend reload output.
- **B11/UI.** Backend tests pin the API notice. Add a Playwright consent dialog check that switches providers and asserts the Gemini notice is visible before consent and absent from the Groq dialog.
- **§17.6 execution.** `test_nothing_from_the_repository_is_ever_executed` uses one marker for many mechanisms and the local import path leaves several build/hook mechanisms dormant. Give each mechanism a separate canary. Give the real app a recording process-launch boundary with a strictly read-only allowlist and assert exactly which subprocesses ran during import and refresh. Keep the positive assertion that a repository with signed history was actually read.
- **§17.6 AI and embedding exclusions.** `test_secrets_never_reach_a_provider` combines every captured request, so successful calls to one feature can satisfy the positive controls for another. Assert a call and the exact approved excerpt IDs per AI feature, and check separate inert canaries for files that must be excluded and fields that must be redacted. In `test_secret_files_are_never_embedded`, assert excluded file provenance along with canary absence, plus a normal document reaching the same recording boundary.
- **§17.6 symlinks.** `test_symlinks_are_listed_but_never_followed` saves `/tree` without asserting on it. Assert file and directory links appear as `kind: symlink`, have the expected metadata, and have no traversed children. Test the file API separately and assert that a known-good source path returns content. The direct discovery test already detects lost symlink metadata.
- **§17.6 route rejection.** `test_path_traversal_is_rejected_on_every_route` accepted 200s on both Git routes. Assert the documented 4xx status and structured problem on each applicable route. Send encoded query cases as raw request targets to distinguish one decode from double encoding. Include valid paths that prove each route can succeed.
- **§17.6 index traversal.** `test_a_traversal_path_in_the_git_index_is_not_indexed` only proves the malformed name is present in the index bytes before running the app. Assert it is present in the actual Git candidate stream, then assert the exact rejection and demonstrate a neighboring valid candidate is indexed. The raw listing in the supplementary fixture did contain the traversal candidate.
- **§17.6 size checks.** `test_the_50_mb_file_is_listed_but_never_parsed` checks the DB row and a loose response-length bound. Assert a size-specific status or problem and record whether the parser and content reader were called for that path. `test_repository_totals_are_limited` accepts under-filling. Use a small ordered fixture and assert exactly which files survive, with sizes at and one byte above the aggregate limit.
- **§17.6 HTML and prompt behavior.** `test_markup_and_injection_stay_data` covers JSON content type, `nosniff`, message roles and delimiter balance. The checked-in Playwright specs contain no hostile-markup assertion despite the test module's reference to one. Add a real browser test against the hostile fixture with a positive visible text check and a negative script/active-element check. For prompt behavior, assert per-excerpt boundaries and exercise output schema and citation validation with a scripted adverse model response. `frontend/src/features/ui.test.tsx` has component-level HTML neutralization coverage.
- **§17.6 remote credentials.** `test_credentials_in_the_repository_remote_are_never_kept` shows the synthetic userinfo exists in config but has no positive control tying the configured remote to a runtime operation. Assert local analysis never consults remotes using a read-command trace, or exercise a documented remote-reading path and assert its sanitized result. `test_credentials_in_an_import_url_are_never_logged_or_stored` has a positive fake-process diagnostic. Parameterize the two channels with different synthetic userinfo and inspect the structured job error and storage explicitly.
- **Earlier parser containment.** `test_file_exception_leaves_rest_indexed[parse]` exercises a two-file, in-process run. Keep that coverage and add a worker-pool case with a test-owned parser double that fails on one source. Assert a partial file, successful peers, and run completion for each execution path.
- **Earlier memory controls.** `test_local_loader_applies_configured_limits` passes even if ONNX arena or actual tokenizer truncation regresses. Keep the real loader and replace only the `TextEmbedding` constructor and tokenizer. Assert CPU arena, thread count, truncation and the batch-size argument at the actual calls. `test_embed_missing_streams_small_batches` covers the database batch boundary separately.
- **Earlier real RSS.** The marked-slow test may download a large model and is sensitive to CPU, memory pressure, allocator and model build. Provision a pinned, checksummed model before the test, run offline, and sample main-process high-water RSS and worker RSS on a controlled worker. Use explicit subprocess/sampler cleanup on timeout. Keep fast boundary tests for every memory control. The 2,000-file test is deselected by ordinary `make check`.

## Two clean-code check runs

Ran `UV_NO_SYNC=1 MAKEFLAGS=-k PYTEST_ADDOPTS=--tb=no make check` twice on a separate archive with the read-only Git wrapper. `-k` let contract and frontend checks finish independently of the Python test outcome.

| Run | Pytest | Contract and web | Exit |
|---|---|---|---|
| 1 | 518 passed, 5 failed, 69 errors, 2 slow cases deselected | Contract, lint and type checks passed. Vitest 72 passed. | 2 |
| 2 | 518 passed, 5 failed, 69 errors, 2 slow cases deselected | Contract, lint and type checks passed. Vitest 72 passed. | 2 |

Ruff and mypy passed on both runs. The same 74 node IDs were blocked both times by the no-Git-writes rule, all with wrapper status 97. The runnable cases showed no pass/fail flakiness across these runs. The blocked cases and the deselected slow cases give no flakiness evidence. Two preliminary check attempts found scratch validation files under Ruff's recursive scan. Both runs reported above used an independent archive clear of validation scripts.

The 19 security cases passed in the supplementary clean run, including the nine traversal parameters. Eighteen used the Git fixture substitute. The import-URL test ran with its existing stand-in executable. The full check logs and the targeted status evidence are under `.validation/results/` in the scratch copy. No API credentials were taken from the environment or OS keyring.

## Real-model RSS result

Ran `HF_HUB_OFFLINE=1 .venv/bin/python -m pytest -m slow tests/test_memory_budget.py::test_indexing_a_2000_file_repo_stays_within_the_rss_budget` in scratch with the local cached model redirected to a scratch cache. The restored test completed in **701.94 s** and passed. Its application database recorded **1,067.1 MiB** for the indexing process and **9,310** embedded chunks.

**Y\*** denotes a measured budget breach followed by an early stop. With the historical batch size of **16**, the committed sampler recorded **1,547.49 MiB** for the process and **1,561.97 MiB** for the process tree. The watchdog stopped the child as soon as a sample exceeded the default **1,536 MiB** process cap. Pytest then failed at the subprocess exit check, before reaching its end-of-run RSS assertion. Evidence is in `.validation/results/I2-rss-legacy-witness.json` and the corresponding JUnit result. The eight-input exploratory run reached the audit harness deadline without a verdict.

## Completion and SPEC

The mutation table distinguishes primary regressions, test survivors and fixed-code security checks. Security execution, access and disclosure safeguards remained active. The Git-requiring results marked † used the fixture substitutions described above. Coverage of browser HTML rendering required by SPEC §17.6 is missing in the checked-in Playwright specs. No source, test, documentation or Git-state changes were made in the real repository. No new SPEC deviations were introduced.

## After the fixes

Added 2026-12-16 on `integrate/round-3`. The sections above are the original audit and were not changed, apart from the **After** column.

**Method.** A scratch copy was made with `git archive HEAD` (`55a49e2`) plus the uncommitted Step 5M changes. Each fault was injected there alone, the named tests were run, the file was restored, and the same tests were run again. Real Git built the fixtures, so no substitutes (†) were needed. The sandbox settings that stop repository code from running were never removed.

**Result.** All 47 faults were detected, and all tests passed after each restore: the 44 below, plus three run separately:

- `log.showSignature=false` removed from `evals/common.py`: `test_repo_rules.py::test_evaluation_runners_use_the_same_git_sandbox` fails.
- The data notice not shown in the consent dialog, and a wrong notice shown: `e2e/tests/step5.spec.ts` "B11 shows how the provider may use the data before consent can be given" fails for both.

| Fault | Tests with the fault | Tests without it |
|---|---|---|
| B3 lock removed: two workers | 1 failed, 0 passed | 1 passed |
| B3 lock removed: CLI | 2 failed, 0 passed | 2 passed |
| B4 final fit skipped | 1 failed, 0 passed | 1 passed |
| B4 first 413 propagated | 1 failed, 0 passed | 1 passed |
| B4 only one shrink | 1 failed, 0 passed | 1 passed |
| B5 helper strips title property | 5 failed, 8 passed | 13 passed |
| B5 adapter drops title property | 4 failed, 8 passed | 12 passed |
| B5 adapter omits response MIME type | 2 failed, 0 passed | 2 passed |
| B5 provider text omitted | 15 failed, 0 passed | 15 passed |
| B6 generic error for all | 14 failed, 0 passed | 14 passed |
| B6 outages not retried | 2 failed, 12 passed | 14 passed |
| B7 every curated id offered | 1 failed, 0 passed | 1 passed |
| B7 live ids not curated offered | 1 failed, 0 passed | 1 passed |
| B7 Gemini lists non-text models | 1 failed, 0 passed | 1 passed |
| B7 Groq lists inactive models | 1 failed, 0 passed | 1 passed |
| B7 failures cached as long as lists | 1 failed, 0 passed | 1 passed |
| B8 grant leaks to other repositories | 1 failed, 0 passed | 1 passed |
| B8 any provider grant counts | 1 failed, 0 passed | 1 passed |
| B10 URL printed early | 1 failed, 0 passed | 1 passed |
| B1 blobless clone first | 1 failed, 0 passed | 1 passed |
| B1 clone environment keeps all protocols | 1 failed, 0 passed | 1 passed |
| §17.6 execution: an extra program is started | 1 failed, 0 passed | 1 passed |
| §17.6 execution: one (inert) sandbox flag dropped | 1 failed, 0 passed | 1 passed |
| §17.6 secrets: redaction off | 1 failed, 0 passed | 1 passed |
| §17.6 secrets: .env sent by explain | 1 failed, 0 passed | 1 passed |
| §17.6 secrets: one feature never calls the AI | 1 failed, 0 passed | 1 passed |
| §17.6 embeddings: secret files embedded | 1 failed, 0 passed | 1 passed |
| §17.6 symlink metadata discarded | 1 failed, 0 passed | 1 passed |
| §17.6 traversal: history answers an empty 200 | 15 failed, 0 passed | 15 passed |
| §17.6 traversal: co-change answers an empty 200 | 15 failed, 0 passed | 15 passed |
| §17.6 path decoded twice | 2 failed, 2 passed | 4 passed |
| §17.6 index traversal: rejection not recorded | 1 failed, 0 passed | 1 passed |
| §17.6 oversized file omitted | 1 failed, 0 passed | 1 passed |
| §17.6 oversized file opened on request | 1 failed, 0 passed | 1 passed |
| §17.6 file count limit off by one | 2 failed, 2 passed | 4 passed |
| §17.6 text limit off by one | 1 failed, 3 passed | 4 passed |
| §17.6 limits ignored | 3 failed, 1 passed | 4 passed |
| §17.6 prompt: excerpt end tag not defused | 1 failed, 0 passed | 1 passed |
| §17.6 remote: the remote URL is read | 1 failed, 0 passed | 1 passed |
| Loader: ONNX arena enabled | 1 failed, 0 passed | 1 passed |
| Loader: tokenizer not capped | 1 failed, 0 passed | 1 passed |
| Loader: thread limit dropped | 1 failed, 0 passed | 1 passed |
| Loader: ONNX batch of 16 | 1 failed, 0 passed | 1 passed |
| Parser: failures not contained (pool and in-process) | 2 failed, 0 passed | 2 passed |

**Product change.** `/git/history` and `/git/cochange` already answered 400 for a traversal path. For a path that is in neither the index nor the history they answered an empty 200, and now answer 404. No other product code had to change for these tests.

**Correction to the audit.** Browser rendering of hostile markup is covered after the merge by `e2e/tests/real-backend.spec.ts` ("renders repository HTML as inert text and preserves local files after removal"). An adverse model reply is covered by `tests/test_ask.py::test_injection_in_a_docstring_is_fenced_and_its_output_is_neutralised`.

**Still open.**

- The two slow tests (real embedding model, 2,000-file memory budget) were not run in this round, and the proposal to pin and checksum the model is not done.
- `test_dev_script_prints_the_sign_in_url_after_both_servers` still picks free ports before its stand-ins bind them, so another process could take one.
- `test_credentials_in_an_import_url_are_never_logged_or_stored` was not split by channel as proposed.
