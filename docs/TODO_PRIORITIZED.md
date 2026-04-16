# Prioritized TODO

## NOW
1. **Advance the next still-open broader generic `multi-get --md` failure-behavior slice**
   - Fresh 2026-04-16 00:09 UTC builder follow-through closed one more evidence-only broader generic failure seam without runtime churn: live qmd treats mixed glob-plus-missing-plus-surviving explicit target lists as one failed pattern, so even inputs like `qmd://<collection>/*.md,qmd://<collection>/missing.md,qmd://<collection>/search-playbook.md` and `*.md,missing.md,search-playbook.md` still fail with `No files matched pattern: ...` plus exit code `1` instead of rendering the surviving explicit target.
   - `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_mixed_glob_missing_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code` plus `multi_get_mixed_glob_missing_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code`, locking that mixed-glob spillover behavior directly against live qmd on both explicit-qmd-URI and bare collection-relative forms.
   - Focused verification stayed green with `cargo fmt --all && cargo test -q -p smart-query-cli --test qmd_side_by_side mixed_glob_missing_and_existing_`.
   - The earlier 2026-04-15 23:15 UTC mixed explicit-target and bare collection-relative evidence passes still stand: ordered missing reporting, mixed existing/missing/line-suffixed explicit qmd URI behavior, and the normalized bare-relative mixed-target comparisons remain green and should not be reopened as the next slice.
   - The checked broader generic failure inventory is greener again, but still evidence-first rather than another runtime fix: the next best parity move is now another still-uncovered mixed-glob failure seam, likely the all-no-match mixed-glob-plus-missing-only or mixed-glob-plus-missing-plus-line-suffixed shapes, or another qmd-facing command/runtime gap.
   - Fresh 2026-04-15 22:38 UTC testing/review follow-through closed another real broader generic `multi-get --md` failure-behavior drift: `crates/smart-query-cli/src/main.rs` now returns exit code `1` on top-level CLI failure instead of `2`, matching live qmd on the checked broader generic `--md` failure paths.
   - The same pass widened named live-qmd evidence in `crates/smart-query-cli/tests/qmd_side_by_side.rs` by teaching `CommandCapture` to retain exit codes and adding `assert_multi_get_failure_exit_code_matches_live_qmd(...)` plus `multi_get_single_missing_explicit_qmd_target_matches_live_qmd_failure_exit_code`, `multi_get_mixed_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code`, and `multi_get_mixed_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code`.
   - Focused verification stayed green with `cargo fmt --all && cargo test -q -p smart-query-cli --test qmd_side_by_side failure_exit_code`.
   - The dedicated pathy/path-block raw-Markdown target-shape seams, explicit-target missing/line-suffixed/mixed-missing behavior, richer `blocky` / `listy` / `sectiony` / `footnotey` / `tabley` / `linky` / `inliney` explicit qmd URI list whole-block seams, the path-block bare collection-relative explicit-list seam, the broader generic raw-Markdown target-shape seams, the broader generic bare collection-relative failure seams, and now the broader generic mixed surviving-plus-line-suffixed explicit-list seams listed below are all closed and should not be reopened as “next” work.
   - Fresh 2026-04-15 22:11 UTC testing/review follow-through fixed one more real runtime drift across mixed explicit target lists: `crates/smart-query-cli/src/main.rs` now filters preflight-missing line-suffixed explicit targets out of mixed lists before rendering, and `crates/smart-query-cli/src/multi_get.rs` now preserves qmd's multi-target heading mode for the surviving explicit target instead of collapsing to the single-target branch.
   - The same pass widened broader generic mixed-line-target failure evidence in `crates/smart-query-cli/tests/qmd_side_by_side.rs` with `multi_get_mixed_existing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_missing_file_behavior` and `multi_get_mixed_existing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_missing_file_behavior`, plus the new local regressions `multi_get_mixed_explicit_targets_filter_out_line_suffixed_entries_before_resolution`, `multi_get_mixed_bare_collection_relative_targets_filter_out_line_suffixed_entries_before_resolution`, `multi_get_filtered_single_explicit_target_keeps_multi_target_qmd_uri_rendering`, and `multi_get_filtered_single_bare_collection_relative_target_keeps_multi_target_qmd_uri_rendering` in `crates/smart-query-cli/src/tests.rs`.
   - Focused verification stayed green with `cargo fmt`, four targeted `cargo test -q -p smart-query-cli --bin smart-query ...` reruns for the new local guardrails, and two targeted `cargo test -q -p smart-query-cli --test qmd_side_by_side ...` reruns for the new live-qmd checks.
   - The earlier 2026-04-15 22:11 UTC mixed surviving-plus-line-suffixed explicit-list fix, the 22:05 UTC single bare-relative line-target fix, the 21:45 UTC broader generic target-shape follow-through, and the 20:51 UTC dedicated-family inventory still stand: no remaining target-shape asymmetry is left between `multi_get_pathy_*` and `multi_get_path_blocky_*` beyond the intentional path-block-only truncation and `--max-bytes` contracts, and the broader generic family now has named exact raw-Markdown coverage plus failure coverage for single missing targets, mixed existing-plus-missing lists, mixed glob-plus-explicit lists, single line-suffixed targets, multi-line explicit lists, mixed surviving-plus-line-suffixed explicit lists, and the newly guarded checked failure-exit-code slice. The next best parity-first move is therefore another still-uncovered broader generic failure-behavior seam after the exit-code slice or another qmd-facing command/runtime gap.

2. **Keep the newly closed `multi-get --md` contracts durable**
   - Treat the closed guardrails from item 1, including the new mixed surviving-plus-line-suffixed explicit-list behavior, the repeated-positional first-target contract, the dedicated explicit-target missing/line-suffixed/mixed-missing behavior checks, and the path-block skip/truncation contracts as maintained durability work, not as new backlog heads.
   - Prefer focused reruns like `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_listy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_sectiony_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_tabley_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_linky_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_inliney_ -- --nocapture` before paying for another full `multi_get_` or whole-package pass.

3. **Keep the already matched help and scoped-cleanup shims green without promoting them above open parity work**
   - Maintain the cleanup-help route, scoped cleanup ownership rule, shared batch-limit parser/help shims, and embed chunk-strategy shim through their focused guardrails, including `cleanup_help_request_routes_to_root_help`, `rendered_root_help_still_lists_cleanup_surface`, `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and the sibling `search` / `vsearch` help-surface checks.
   - Treat these as durability work on already-green help/cleanup slices only: direct cleanup semantics stay scoped and dry-run-first, and the parser/help shims still do not widen runtime batching or chunking behavior.

4. **Keep the matched broader routed-query and persisted-`vsearch` samples honest, not leading**
   - Preserve `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc routed `vec:` tail-prune contract, `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2`, `make test-vsearch-broader`, and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as maintained rerun paths.
   - Treat both six-doc samples as green on the checked host unless a new rerun reopens them, and do not let them crowd out the still-open `multi-get --md` backlog.

5. **Keep the edited-tree verification story explicit and cheap**
   - Use focused reruns, shardable `make test-qmd*`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` when a broader package rerun is worth the cost.
   - The latest broad `multi-get` shard checkpoint is green on the edited tree: `cargo fmt --all && cargo test -p smart-query-cli multi_get_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture`, plus `cargo clippy -p smart-query-cli --tests -- -D warnings`.
   - The `multi-get --md` contract surface keeps growing, so prefer focused shards and fresh inventory greps unless another wider runtime change justifies paying for a new full `multi_get_` or whole-package pass.

## NEXT
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin, non-qmd backend.
   - Keep dreaming and existing orchestration behavior intact.
   - Document what `open-mem` will need to implement.

2. **Implement hybrid retrieval**
   - Vector retrieval
   - Candidate merge
   - Reranking

3. **Create the OpenMem library interface**
   - Expose clean Rust APIs for retrieval calls.
   - Avoid early process-boundary brittleness where possible.

## LATER
1. CLI breadth expansion beyond the MVP parity set
2. Daemon/service mode if justified
3. Broader corpus support
4. Performance tuning and packaging polish

## BLOCKED / WATCH
- No immediate toolchain blocker remains.
- The current runnable implementation is still fixture/direct-scan plus narrow persisted embeddings. There is still no persistent retrieval index, no broad vector backend/model parity, and no reranker-backed hybrid retrieval.
- `vsearch`, `embed`, `query`, and `cleanup` are real on the current narrow slice and should not be described as missing. The remaining gap is breadth, side-by-side parity evidence, and backend/lifecycle sophistication.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- The live-qmd `smart-query-cli` package gate is expensive (`240` listed tests on the current edited tree, and earlier whole-package reruns already spent about `703.52s` in the live-qmd half), so prefer shardable reruns until a wider change justifies the broader pass.
- The benchmark watchlist remains noisy. Use `make bench-watch` before treating any slowdown as real tuning work.
- Need to decide whether smart-query should grow a qmd-like CLI `bench` surface or keep `cargo bench` / `make bench` as the sanctioned benchmark entry points.
