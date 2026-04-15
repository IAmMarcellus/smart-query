# Prioritized TODO

## NOW
1. **Shift the next parity lane to broader `multi-get --md` evidence now that `cleanup --help` is matched on the checked path**
   - Fresh 2026-04-15 12:59 UTC builder follow-through closed the `cleanup --help` gap by routing `smart-query cleanup --help` / `-h` to root help before clap parsing, matching local qmd's root-help behavior more closely while keeping the direct cleanup help contract and runtime semantics intact.
   - The best still-open qmd-facing candidate in the tracked backlog is broader `multi-get --md` target-shape, whole-block, and path-format evidence, not already-green help shims or the matched broader routed/vector probes.
   - Do not reopen the now-green cleanup-help route, shared batch-limit help surface, embed chunk-strategy help surface, broader routed pure-`vec:` seam, or broader persisted-`vsearch` sample unless a new rerun reopens them.

2. **Keep the newly landed cleanup-help route durable**
   - Maintain `cleanup_help_request_routes_to_root_help`, `rendered_root_help_still_lists_cleanup_surface`, `cleanup_help_describes_safe_contract`, `cleanup_help_surface_routes_to_root_help_like_live_qmd`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture` as the cheap reruns for the current cleanup surface.
   - Treat this as a help-surface parity shim only: direct cleanup semantics still stay scoped, dry-run-first, and explicitly documented through the command-specific help contract.

3. **Keep the new scoped `cleanup` ownership slice durable**
   - Maintain `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, its apply twin, `cleanup_help_describes_safe_contract`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture` as the cheap reruns for the current cleanup surface.
   - The scoped rule is still: block only files that are the canonical state path for another collection, not every file another collection merely references.

4. **Keep the new embed chunk-strategy help slice durable**
   - Maintain `embed_help_requires_registered_collection_and_omits_corpus_root`, `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and `cargo test -p smart-query-cli --test qmd_side_by_side embed_help_surface_matches_live_qmd_contracts -- --nocapture` as the cheap reruns for the newly closed qmd-facing `embed --chunk-strategy` seam.
   - Treat this as a parser/help compatibility shim only: the current deterministic embed path still does not change behavior from `--chunk-strategy` yet.

5. **Keep the newly matched broader routed pure-`vec:` slice durable**
   - Keep the broader six-hit set check, `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc `query 'vec: trustworthy retrieval' --all` tail-prune contract, and `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` in the maintained parity story.
   - Treat that six-doc routed-query seam as closed on the checked host sample, not as an open backlog item.

6. **Keep the broader persisted-`vsearch` slice honest without letting it crowd out higher-value parity work**
   - Preserve `make test-vsearch-broader` and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as the maintained rerun paths.
   - Treat the checked six-doc broader order/helper-family seam as green on the maintained host sample unless a new rerun reopens it.
   - Only make `vsearch` the next lane if it is the clearest still-open qmd-facing gap.

7. **Keep the edited-tree verification story explicit and cheap**
   - Use focused reruns, shardable `make test-qmd*`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` when a broader package rerun is worth the cost.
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
