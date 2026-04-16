# Prioritized TODO

## NOW
1. **Inventory a fresh broader generic `multi-get --md` failure-behavior slice beyond the now-guarded single-wildcard-directory-glob family**
   - Fresh 2026-04-16 02:30 UTC builder follow-through closed one more broader generic path-shaped-glob failure family without runtime churn: live qmd treats single-wildcard-directory-glob-plus-missing, single-wildcard-directory-glob-plus-surviving-explicit, single-wildcard-directory-glob-plus-surviving-plus-missing, and single-wildcard-directory-glob-plus-line-suffixed target lists as one failed pattern with `No files matched pattern: ...` plus exit code `1`.
   - `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_single_wildcard_directory_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code`, `multi_get_single_wildcard_directory_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code`, and `multi_get_single_wildcard_directory_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code`.
   - Focused verification stayed green with `cargo fmt --all && cargo test -q -p smart-query-cli --test qmd_side_by_side single_wildcard_directory_glob_and_ -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side single_wildcard_directory_glob_existing_and_missing_ -- --nocapture` (`8 passed; 0 failed`).
   - The next backlog move should now stay beyond the mixed-glob, line-suffixed-glob, segment-glob, recursive-glob, and single-wildcard-directory-glob sibling families, likely on another fresh broader generic failure inventory outside the now-named path-shaped-glob families or another qmd-facing command/runtime gap.
   - The earlier 2026-04-15 22:38 UTC failure-exit-code fix, 22:11 UTC mixed surviving-plus-line-suffixed runtime fix, and the already-closed broader generic raw-Markdown target-shape, bare collection-relative failure, richer explicit-list whole-block, dedicated pathy/path-block target-shape, segment-glob, recursive-glob, and line-suffixed/mixed-glob sibling seams still stand, so none of those should be reopened as “next” work.

2. **Keep the newly closed `multi-get --md` contracts durable**
   - Treat the closed guardrails from item 1, including the new line-suffixed-glob-plus-existing-plus-missing and mixed-glob-plus-existing-plus-missing-plus-line-suffixed failure behavior, the earlier line-suffixed-glob-plus-existing-explicit and mixed-glob-plus-existing-plus-line-suffixed failure behavior, the earlier mixed surviving-plus-line-suffixed explicit-list behavior, the repeated-positional first-target contract, the dedicated explicit-target missing/line-suffixed/mixed-missing behavior checks, and the path-block skip/truncation contracts as maintained durability work, not as new backlog heads.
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
