# Prioritized TODO

## NOW
1. **Keep the newly matched broader pure vector-led routed-`query` slice durable and shift the next parity pass to the next still-open seam**
   - Fresh 2026-04-15 09:06 UTC follow-through landed one contained routed-query refinement in `crates/smart-query-cli/src/main.rs`: pure structured multi-term `vec:` routes now annotate primary hits with query-compactness/position quality, use that signal for pure-vector-only ordering and display-score shaping, and keep the broader structured score mode for mixed `vec:` + `hyde:` routes.
   - The broader six-doc routed-query seam is now green end to end on `fixtures/corpus-vsearch-query-shaped`: `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores` passes, and `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` now keeps smart-query default and `--all` at `alpha, epsilon, beta, zeta, delta, gamma`, matching live qmd on both paths.
   - The adjacent guardrails stayed green too: the broader six-hit set contract, the dedicated three-doc `--all` tail contract, the mixed `vec:` + `hyde:` routed behavior, and the full `cargo test -p smart-query-cli --quiet` package rerun all held after the change.
   - That closes the earlier top NOW item. The next parity choice should move to the next still-open routed/vector or `cleanup` breadth gap instead of reopening this now-green six-doc pure-`vec:` order/score slice.

2. **Keep the edited-tree verification story explicit and cheap**
   - Treat the last fully rerun `174`-test live-qmd inventory and green `333`-test workspace baseline as the expensive gate, and use focused routed/vector reruns plus the current package-level `cargo test -p smart-query-cli --quiet` pass as the edited-tree check.
   - Fresh 2026-04-15 09:06 UTC verification is green on the current tree: `cargo test -p smart-query-cli --test qmd_side_by_side query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores -- --nocapture`, `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2`, `cargo test -p smart-query-cli --quiet` (**212 passing tests**), and `cargo fmt --all --check && cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
   - Keep the maintained broader-corpus probe paths in the loop: `make probe-vsearch-broader-order` and `make probe-query-broader-order` are still the sanctioned host-sample sanity checks before claiming broader parity shifts.

3. **Choose the next highest-value parity gap before broadening architecture work**
   - First preference after this follow-through: the next still-open qmd-facing routed/vector semantics gap or the next safety-critical `cleanup` edge case.
   - Only move back to `memory-core` backend work or library shaping once the current qmd-facing CLI surface stops having a higher-priority parity gap.

3. **Keep benchmark conclusions evidence-first**
   - Use `make bench`, `make bench-watch`, and shardable `make test-qmd*` reruns as the sanctioned guardrails.
   - Treat lexical `trust` and the current watchlist as noisy until repeated isolated reruns stay red.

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
- No immediate toolchain blocker remains. Rust 1.85.0 is installed via mise shims and `make check` is green on this host after the fresh search rebaseline.
- The current runnable implementation is still fixture-corpus only. The parity evidence is broader now, and a first real persisted embedding/model slice exists, but there is still no persistent retrieval index, no broad vector backend/model parity, and no reranker-backed hybrid retrieval.
- `vsearch`, `embed`, and `cleanup` are real on the current narrow persisted-state slice and should no longer be described as missing; the remaining gap is breadth, side-by-side parity evidence, and backend/lifecycle sophistication.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a broader benchmark corpus than the current fixture-backed Criterion harness before making strong speed or retrieval-throughput claims.
- Need to decide whether smart-query should grow a qmd-like CLI `bench` surface or keep the new `cargo bench` / `make bench` path as the sanctioned benchmark entry point.
- The current full live-qmd verification slice now takes about `462.43s` wall-clock for `174` tests, with `459.47s` spent inside the live-qmd slice itself, but the new `make test-qmd*` shard targets now provide a sanctioned lighter rerun path while broader coverage keeps growing.
- The current benchmark watchlist is real but not yet a confirmed slowdown story: the 05:35 UTC broadened run named `blocky-full-output`, `inliney-full-output`, and lexical `trust`, while the immediate 06:28 UTC isolated reruns for those same cases all improved. Keep using `make bench-watch` as the cheap noise-check before treating them as tuning work.
