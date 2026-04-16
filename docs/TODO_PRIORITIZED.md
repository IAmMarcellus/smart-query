# Prioritized TODO

## NOW
1. **Keep the newly fixed `query --help` shell-overview slice durable, then inventory the next routed-query/help seam**
   - Fresh 2026-04-16 17:15 UTC builder follow-through found and closed one more qmd-facing help gap without widening retrieval semantics: after the earlier detailed-syntax fix, `smart-query query --help` was still materially thinner than local qmd on the broader shell-overview/context surface.
   - `crates/smart-query-cli/src/cli.rs` now adds `QUERY_HELP_CONTEXT`, and `render_query_help()` splices it in ahead of `Query syntax`, `Examples`, and `Constraints`, so routed help now carries qmd-like `Primary commands`, `Collections & context`, `Maintenance`, `AI agents & integrations`, `Global options`, `Search options`, `Embed/query options`, and `Multi-get options` while preserving clap's rendered options.
   - Focused guards widened in both local and live-qmd suites: `crates/smart-query-cli/src/tests.rs` now requires those shell-overview headings plus the explicit note about qmd-only mcp/skill/bench surfaces, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` strengthens `query_help_surface_matches_live_qmd_key_contracts` to require the same broader headings on both smart-query and qmd output.
   - Focused verification stayed green with `cargo fmt --all && cargo test -q -p smart-query-cli query_help_describes_routed_retrieval_surface -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_help_surface_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --bin smart-query query_expand_document_prunes_secondary_only_vector_tails_with_current_embeddings -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_candidate_limit_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_no_rerank_matches_live_qmd_key_contracts -- --nocapture`.
   - The earlier 2026-04-16 06:23 UTC detailed-syntax help fix and 05:54 UTC small-corpus `query expand:` runtime fix still stand, so the next move from this lane is another still-open routed-query ordering, score-shape, or remaining help-text seam beyond both guarded `query --help` surfaces and the small-corpus expand contract.

2. **Keep the newly closed `multi-get --md` contracts durable without promoting them above fresh query parity gaps**
   - Treat the already closed broader explicit-target missing-file family, line-suffixed-glob sibling family, missing-glob sibling family, line-suffixed-glob-plus-existing-plus-missing and mixed-glob-plus-existing-plus-missing-plus-line-suffixed failure behavior, line-suffixed-glob-plus-existing-explicit and mixed-glob-plus-existing-plus-line-suffixed failure behavior, mixed surviving-plus-line-suffixed explicit-list behavior, repeated-positional first-target contract, dedicated explicit-target missing/line-suffixed/mixed-missing behavior checks, and path-block skip/truncation contracts as maintained durability work, not as new backlog heads.
   - Prefer focused reruns like `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_listy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_sectiony_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_tabley_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_linky_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_inliney_ -- --nocapture` before paying for another full `multi_get_` or whole-package pass.

3. **Keep the already matched help and scoped-cleanup shims green without promoting them above open parity work**
   - Maintain the cleanup-help route, scoped cleanup ownership rule, shared batch-limit parser/help shims, and embed chunk-strategy shim through their focused guardrails, including `cleanup_help_request_routes_to_root_help`, `rendered_root_help_still_lists_cleanup_surface`, `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and the sibling `search` / `vsearch` help-surface checks.
   - Treat these as durability work on already-green help/cleanup slices only: direct cleanup semantics stay scoped and dry-run-first, and the parser/help shims still do not widen runtime batching or chunking behavior.

4. **Keep the matched broader routed-query and persisted-`vsearch` samples honest, not leading**
   - Preserve `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc routed `vec:` tail-prune contract, `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2`, `make test-vsearch-broader`, and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as maintained rerun paths.
   - Treat both six-doc samples as green on the checked host unless a new rerun reopens them, and do not let them crowd out the still-open routed-query/help backlog.

5. **Keep the edited-tree verification story explicit and cheap**
   - Use focused routed-query/help reruns, shardable `make test-qmd*`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` only when a broader package rerun is worth the cost.
   - The latest focused checkpoint is green on the edited tree: `cargo fmt --all && cargo test -q -p smart-query-cli query_help_describes_routed_retrieval_surface -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_help_surface_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --bin smart-query query_expand_document_prunes_secondary_only_vector_tails_with_current_embeddings -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_candidate_limit_matches_live_qmd_key_contracts -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_small_corpus_no_rerank_matches_live_qmd_key_contracts -- --nocapture`.
   - The broader `multi-get --md` shard is still expensive and already green on the earlier edited-tree checkpoint, so prefer fresh routed-query/help probes or filtered inventory greps until another wider runtime change justifies a new full `multi_get_` or whole-package pass.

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
