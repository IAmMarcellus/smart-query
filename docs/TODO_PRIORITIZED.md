# Prioritized TODO

## NOW
1. **Advance the next still-open `multi-get --md` parity slice**
   - Fresh 2026-04-15 18:22 UTC follow-through stayed narrow on one richer-corpus whole-block seam rather than changing runtime behavior: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_footnotey_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, locking exact live-qmd raw Markdown output for `qmd://<collection>/supporting-notes.md,qmd://<collection>/citation-journal.md,qmd://<collection>/backreference-notes.md` on `fixtures/corpus-search-footnotes`; `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture` stayed green.
   - Fresh 2026-04-15 18:15 UTC follow-through stayed narrow on one still-open explicit-target failure-behavior slice rather than changing runtime behavior: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_path_blocky_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior`, `multi_get_path_blocky_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior`, and `multi_get_path_blocky_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior`, and all three re-ran green against live qmd.
   - Fresh 2026-04-15 18:05 UTC follow-through stayed narrow on one under-documented explicit-target slice rather than changing runtime behavior: `multi_get_pathy_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts`, and `multi_get_path_blocky_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts` all re-ran green against live qmd.
   - Fresh 2026-04-15 17:45 UTC follow-through had already narrowed the broader whole-block backlog again without changing runtime behavior: `multi_get_pathy_recursive_glob_raw_markdown_matches_live_qmd_contracts` plus `multi_get_pathy_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts` now lock exact raw Markdown output for `qmd://<collection>/**/*.md` and the three-item explicit qmd URI list on `fixtures/corpus-search-paths`.
   - The same 17:45 UTC pass also added `multi_get_path_blocky_recursive_glob_raw_markdown_matches_live_qmd_contracts` plus `multi_get_path_blocky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, so `qmd://<collection>/**/*.md` and the same three-item explicit qmd URI list are now exact raw-Markdown locked on `fixtures/corpus-multi-get-path-blocks` too.
   - Fresh 2026-04-15 16:45 UTC and 17:15 UTC follow-throughs had already locked the dedicated wildcard plus root-and-nested explicit-list whole-block shapes on the path-block corpus, and the current 18:05 UTC rerun makes the single explicit target and the equivalent root-and-nested explicit-list shape equally explicit on both dedicated corpora.
   - Focused verification stayed green with the four direct reruns `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts -- --nocapture`.
   - That means the next best still-open qmd-facing candidate is now another broader `multi-get --md` whole-block seam on a different richer corpus, most likely another named explicit qmd URI list or single-explicit whole-block contract beyond the now-green repeated-positional, dedicated pathy recursive-glob / explicit-list / wildcard / single-explicit / root-plus-nested explicit-list plus explicit-target missing/line-suffixed/mixed-missing shapes, dedicated path-block recursive-glob / explicit-list / wildcard / single-explicit / root-plus-nested explicit-list plus explicit-target missing/line-suffixed/mixed-missing and skip/truncation contracts, and the newly checked footnotey explicit qmd URI list whole-block contract.

2. **Keep the newly closed `multi-get --md` contracts durable**
   - Maintain `multi_get_keeps_only_the_first_positional_target_in_the_documented_slot`, `multi_get_repeated_positional_targets_follow_live_qmd_first_target_behavior`, `multi_get_pathy_recursive_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_segment_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior`, `multi_get_pathy_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior`, `multi_get_pathy_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior`, `multi_get_markdown_entries_render_qmd_like_skipped_sections`, `multi_get_markdown_preserves_blank_line_before_truncation_marker_when_next_line_is_blank`, `multi_get_json_entries_preserve_blank_line_before_truncation_marker_when_next_line_is_blank`, `multi_get_path_blocky_recursive_glob_markdown_max_bytes_matches_live_qmd_skip_contracts`, `multi_get_path_blocky_explicit_qmd_list_markdown_max_bytes_matches_live_qmd_skip_contracts`, `multi_get_path_blocky_recursive_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_recursive_glob_raw_markdown_truncation_matches_live_qmd_contracts`, `multi_get_path_blocky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_explicit_qmd_list_raw_markdown_truncation_matches_live_qmd_contracts`, `multi_get_path_blocky_segment_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior`, `multi_get_path_blocky_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior`, `multi_get_path_blocky_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior`, and `multi_get_footnotey_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts` as the cheap reruns for the newly matched `multi-get` seams.
   - Treat these as guardrails for already-matched first-target, dedicated pathy/path-block recursive-glob and explicit-list raw-Markdown, dedicated pathy/path-block wildcard raw-Markdown, dedicated pathy/path-block single-explicit and root-plus-nested explicit-list raw-Markdown, dedicated explicit-target missing/line-suffixed/mixed-missing behavior, the richer footnotey explicit qmd URI list whole-block seam, and Markdown skip/truncation behavior, not as the next feature lane.

3. **Keep the already matched help and scoped-cleanup shims green without promoting them above open parity work**
   - Maintain the cleanup-help route, scoped cleanup ownership rule, shared batch-limit parser/help shims, and embed chunk-strategy shim through their focused guardrails, including `cleanup_help_request_routes_to_root_help`, `rendered_root_help_still_lists_cleanup_surface`, `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and the sibling `search` / `vsearch` help-surface checks.
   - Treat these as durability work on already-green help/cleanup slices only: direct cleanup semantics stay scoped and dry-run-first, and the parser/help shims still do not widen runtime batching or chunking behavior.

4. **Keep the matched broader routed-query and persisted-`vsearch` samples honest, not leading**
   - Preserve `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc routed `vec:` tail-prune contract, `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2`, `make test-vsearch-broader`, and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as maintained rerun paths.
   - Treat both six-doc samples as green on the checked host unless a new rerun reopens them, and do not let them crowd out the still-open `multi-get --md` backlog.

5. **Keep the edited-tree verification story explicit and cheap**
   - Use focused reruns, shardable `make test-qmd*`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` when a broader package rerun is worth the cost.
   - The latest broad `multi-get` shard checkpoint is green on the edited tree: `cargo fmt --all && cargo test -p smart-query-cli multi_get_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture`, plus `cargo clippy -p smart-query-cli --tests -- -D warnings`.
   - The current `smart-query-cli` package inventory is `162` CLI/unit/help tests plus `213` live-qmd side-by-side tests, and the latest `cargo test -p smart-query-cli --quiet` rerun is freshly green at `375 passed; 0 failed`.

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
- The live-qmd `smart-query-cli` package gate is expensive (`213` tests; the fresh whole-package rerun spent about `703.52s` in the live-qmd half), so prefer shardable reruns until a wider change justifies the broader pass.
- The benchmark watchlist remains noisy. Use `make bench-watch` before treating any slowdown as real tuning work.
- Need to decide whether smart-query should grow a qmd-like CLI `bench` surface or keep `cargo bench` / `make bench` as the sanctioned benchmark entry points.
