# Prioritized TODO

## NOW
1. **Choose the next still-open qmd-facing parity gap after the fresh query front-door batch-limit shim**
   - `smart-query query` now accepts qmd's `--max-docs-per-batch` and `--max-batch-mb` flags as explicit compatibility shims, so the next narrow seam is likely either the same batch-limit help/parser surface on `search` / `vsearch` / `embed` or the next concrete `cleanup` safety/reporting edge.
   - Prefer that remaining help-surface breadth or another concrete cleanup/reporting edge before backend or library shaping.
   - Do not reopen the now-green broader six-doc routed pure-`vec:` order/close-score seam or the newly green scoped noncanonical-owned-state cleanup guardrail unless a new regression appears.

2. **Keep the new scoped `cleanup` ownership slice durable**
   - Maintain `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference`, its apply twin, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture` as the cheap ownership reruns.
   - The scoped rule is now: block only files that are the canonical state path for another collection, not every file another collection merely references.

3. **Keep the newly matched broader routed pure-`vec:` slice durable**
   - Keep the broader six-hit set check, `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, the three-doc `query 'vec: trustworthy retrieval' --all` tail-prune contract, and `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` in the maintained parity story.
   - Treat that six-doc routed-query seam as closed on the checked host sample, not as an open backlog item.

4. **Keep the broader persisted-`vsearch` slice honest without letting it crowd out higher-value parity work**
   - Preserve `make test-vsearch-broader` and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` as the maintained rerun paths.
   - Treat the checked six-doc broader order/helper-family seam as green on the maintained host sample unless a new rerun reopens it.
   - Only make `vsearch` the next lane if it is the clearest still-open qmd-facing gap.

5. **Keep the edited-tree verification story explicit and cheap**
   - Use focused reruns, shardable `make test-qmd*`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, targeted query/help checks, and `cargo test -p smart-query-cli --quiet` as the default edited-tree checks.
   - Treat the last fully rerun `333`-test workspace baseline as the expensive gate; the current cheap package-level check is `212` passing tests inside `smart-query-cli`.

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
