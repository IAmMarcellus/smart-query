# Prioritized TODO

## NOW
1. **Advance the next still-open `multi-get --md` broader target-shape or path-format slice**
   - The dedicated pathy/path-block raw-Markdown target-shape seams, explicit-target missing/line-suffixed/mixed-missing behavior, richer `blocky` / `listy` / `sectiony` / `footnotey` / `tabley` / `linky` / `inliney` explicit qmd URI list whole-block seams, the path-block bare collection-relative explicit-list seam, and now the broader generic `corpus-multi-get-paths` segment-glob / single-wildcard-directory / bare collection-relative explicit-list raw-Markdown seams are all closed and should not be reopened as “next” work.
   - Fresh 2026-04-15 21:15 UTC builder follow-through added `multi_get_segment_glob_raw_markdown_matches_live_qmd_contracts` plus `multi_get_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts`, locking `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md` against live qmd on `fixtures/corpus-multi-get-paths`, and `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_segment_glob_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_single_wildcard_directory_glob_ -- --nocapture` stayed green.
   - The earlier 2026-04-15 20:59 UTC broader generic bare-relative follow-through and the 20:51 UTC dedicated-family inventory still stand: no remaining target-shape asymmetry is left between `multi_get_pathy_*` and `multi_get_path_blocky_*` beyond the intentional path-block-only truncation and `--max-bytes` contracts, and the broader generic path-format shard now has named exact raw-Markdown coverage for segment-glob, single-wildcard-directory, and bare collection-relative explicit lists, so the next best parity-first move is another broader generic seam such as `multi_get_recursive_glob_*` or a still-uncovered explicit qmd target/list shape.

2. **Keep the newly closed `multi-get --md` contracts durable**
   - Treat the repeated-positional first-target contract, the dedicated pathy/path-block raw-Markdown target-shape contracts including bare collection-relative explicit lists, the broader generic segment-glob / single-wildcard-directory / bare collection-relative explicit-list raw-Markdown contracts on `fixtures/corpus-multi-get-paths`, the dedicated explicit-target missing/line-suffixed/mixed-missing behavior, the path-block skip/truncation contracts, and the richer `blocky` / `listy` / `sectiony` / `footnotey` / `tabley` / `linky` / `inliney` explicit-list contracts as maintained guardrails, not as new backlog heads.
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
   - The richer-corpus explicit-list family keeps growing, so prefer focused shards and fresh inventory greps unless another wider runtime change justifies paying for a new full `multi_get_` or whole-package pass.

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
