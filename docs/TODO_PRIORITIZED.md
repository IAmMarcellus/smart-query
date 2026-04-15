# Prioritized TODO

## NOW
1. **Choose the next still-open qmd-facing parity gap after the now-closed shared batch-limit and embed chunk-strategy help/parser shims**
   - Fresh 2026-04-15 12:30 UTC live help verification says the next open gap is now specifically `cleanup --help`: `smart-query cleanup --help` stays command-specific, while local `qmd cleanup --help` still prints the root help shell and only lists cleanup there as `qmd cleanup                   - Clear caches, vacuum DB`.
   - Decide whether to emulate qmd's current root-help behavior for drop-in CLI parity or keep smart-query's narrower cleanup help and document that non-parity explicitly.
   - Do not reopen the now-green broader six-doc routed pure-`vec:` order/close-score seam, the newly green shared batch-limit help surface, the fresh embed chunk-strategy help surface, or the scoped noncanonical-owned-state cleanup guardrail unless a new regression appears.

2. **Keep the new embed chunk-strategy help slice durable**
   - Maintain `embed_help_requires_registered_collection_and_omits_corpus_root`, `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and `cargo test -p smart-query-cli --test qmd_side_by_side embed_help_surface_matches_live_qmd_contracts -- --nocapture` as the cheap reruns for the newly closed qmd-facing `embed --chunk-strategy` seam.
   - Treat this as a parser/help compatibility shim only: the current deterministic embed path still does not change behavior from `--chunk-strategy` yet.

3. **Keep the new scoped `cleanup` ownership slice durable**
   - Maintain `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, its apply twin, `cleanup_help_describes_safe_contract`, `cleanup_help_surface_records_live_qmd_root_help_divergence`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture` as the cheap reruns for the current cleanup surface.
   - The scoped rule is now: block only files that are the canonical state path for another collection, not every file another collection merely references.

4. **Keep the newly matched broader routed pure-`vec:` slice durable**
   - Keep the broader six-hit set check, `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc `query 'vec: trustworthy retrieval' --all` tail-prune contract, and `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` in the maintained parity story.
   - Treat that six-doc routed-query seam as closed on the checked host sample, not as an open backlog item.

5. **Keep the broader persisted-`vsearch` slice honest without letting it crowd out higher-value parity work**
   - Preserve `make test-vsearch-broader` and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as the maintained rerun paths.
   - Treat the checked six-doc broader order/helper-family seam as green on the maintained host sample unless a new rerun reopens it.
   - Only make `vsearch` the next lane if it is the clearest still-open qmd-facing gap.

6. **Keep the edited-tree verification story explicit and cheap**
   - Use focused reruns, shardable `make test-qmd*`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, targeted query/help checks, and `cargo test -p smart-query-cli --quiet` when a broader package rerun is worth the cost.
   - The current `smart-query-cli` test inventory is at least `160` unit/help tests plus `213` live-qmd side-by-side tests, and the latest attempted `cargo test -p smart-query-cli --quiet` rerun for this slice was killed externally after the unit slice passed, so do not treat that broader package rerun as freshly green.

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
- The full live-qmd gate is expensive (`174` tests, about `462.43s` wall clock on the last timed rerun), so prefer shardable reruns until a wider change justifies the full pass.
- The benchmark watchlist remains noisy. Use `make bench-watch` before treating any slowdown as real tuning work.
- Need to decide whether smart-query should grow a qmd-like CLI `bench` surface or keep `cargo bench` / `make bench` as the sanctioned benchmark entry points.
