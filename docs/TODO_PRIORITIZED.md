# Prioritized TODO

## NOW
1. **Close the next still-open qmd-facing routed-query seam now that the broader maintained-corpus `intent+lex` single-term slice is exact and guarded too**
   - Fresh 2026-04-17 02:20 UTC testing/review follow-through closed the maintained six-doc `intent+lex` single-term seam instead of leaving structured lexical intent queries on the plain lexical fast path: `query $'intent: compare\nlex: trustworthy' --collection <tmp> --json` now matches live qmd exactly on order `zeta.md, epsilon.md, alpha.md, delta.md, gamma.md, beta.md` and scores `0.93, 0.55, 0.43, 0.39, 0.33, 0.33`.
   - The runtime change stayed narrow and parity-first in `crates/smart-query-cli/src/main.rs`: pure structured `intent+lex` single-term queries no longer early-return as unreranked lexical hits, and now use a qmd-like phrase-aware rerank plus the maintained lexical intent rank curve before rendering scores.
   - Durable evidence is wider instead of resting on one probe: `crates/smart-query-cli/src/tests.rs` now adds `query_intent_single_term_lexical_rerank_matches_maintained_qmd_like_order_and_scores`, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `query_intent_and_single_term_lex_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores`.
   - Fresh 2026-04-17 02:07 UTC testing/review follow-through had already shown the maintained six-doc `intent+vec` slice was exact, so the guarded intent-shaped lane now explicitly covers broader `intent+vec`, `intent+hyde`, `intent+lex`, and `intent+lex+vec` behavior on the maintained query-shaped corpus.
   - The next narrow parity-first pass should move to the next still-open routed-query score-shape seam, with the current best candidate remaining the broader `query $'intent: compare\nlex: trustworthy\nvec: retrieval\nhyde: cargo' --collection <tmp> --json` top-score drift (`smart-query 0.93` vs `qmd 0.92`) that surfaced during the same maintained-corpus inventory.

2. **Keep already matched routed-query parity slices durable without letting them retake backlog priority**
   - Treat the now-exact broader pure-`hyde:` / dual-`hyde:` six-doc guards, the now-exact broader pure-`vec:` and vec+hyde six-doc guards, the now-exact broader hyde-led mixed six-doc default and `--no-rerank` guards, the now-exact broader lexical-plus-vector default plus trailing-`hyde:` six-doc guards, the now-exact broader intent+vec / intent+hyde / intent+lex / intent+lex+vec six-doc guards, the maintained hyde-led mixed two-doc harness, the broader lexical-dropout `--no-rerank` slice, the parser-tolerance fixes, the `query --help` surfaces, the cleanup-help route, the scoped cleanup ownership rule, the shared batch-limit/help shims, and the embed chunk-strategy shim as green durability work, not as new backlog heads.
   - Prefer focused reruns on only the touched guardrails, for example the exact local/live-qmd shards for `query_typed_hyde_on_broader_query_shaped_corpus_*`, `query_typed_hyde_then_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_hyde_on_broader_query_shaped_corpus_*`, `query_intent_and_single_term_lex_on_broader_query_shaped_corpus_*`, `query_typed_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_*`, plus `query_help_describes_routed_retrieval_surface`, `query_help_surface_matches_live_qmd_key_contracts`, `cleanup_help_request_routes_to_root_help`, and `make test-vsearch-broader` only when the touched slice justifies the wider rerun.

3. **Keep the broader `multi-get --md` inventory durable without letting it retake priority**
   - Treat the explicit-target missing-file family, mixed-glob and line-suffixed-glob sibling families, missing-glob siblings, repeated-positional first-target contract, dedicated explicit-target failure checks, and path-block skip/truncation contracts as maintained green evidence while routed-query parity remains the live backlog head.
   - Prefer focused reruns like `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_listy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_sectiony_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_tabley_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_linky_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_inliney_ -- --nocapture` before paying for another full `multi_get_` or whole-package pass.

4. **Keep the edited-tree verification story explicit and cheap**
   - Use focused routed-query/help reruns, shardable `make test-qmd*`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` only when a broader package rerun is worth the cost.
   - The latest focused checkpoint is green on the edited tree: `cargo fmt --all && cargo test -q -p smart-query-cli query_typed_intent_and_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_typed_intent_and_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores -- --nocapture`.
   - The broader `multi-get --md` shard is still expensive and already green on the earlier edited-tree checkpoint, so prefer fresh routed-query probes or filtered inventory greps until another wider runtime change justifies a new full `multi_get_` or whole-package pass.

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
