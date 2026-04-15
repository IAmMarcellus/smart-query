# Prioritized TODO

## NOW
1. **Broader persisted-`vsearch` exact host-order parity is still open, but the smart-query-local default/all split is now closed on the checked six-doc corpus**
   - Fresh 2026-04-15 06:47 UTC follow-through landed one contained runtime change instead of another probe-only pass: for broader collections (`>=5` docs), `vsearch_query_variants_for_execution(...)` now routes both default and exhaustive persisted `vsearch` through the same broader default helper family, and `run_vsearch(...)` now keeps multi-variant default plus `--all` on the same `DefaultVsearch` merge mode.
   - The checked smart-query-local contract on `fixtures/corpus-vsearch-query-shaped` is now one shared order on both paths: default `vsearch` and exhaustive `--all` both return `epsilon, zeta, beta, alpha, delta, gamma`.
   - `crates/smart-query-cli/src/tests.rs` now keeps that new local contract explicit in `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order`, while `vsearch_default_variant_selection_stays_split_from_routed_query_breadth` still preserves the small-corpus literal-default boundary and `vsearch_all_preserves_primary_ordering_ahead_of_semantic_tail_hits` still keeps the broader-tail corpus honest.
   - Checked and still green against live qmd at the durable level: the broader-corpus side-by-side tests still lock the **collection-scoped six-hit JSON set** and the **default-window five-hit human set**. Score magnitudes remain different because smart-query uses hash-based vectors while qmd uses neural embeddings.
   - The maintained probe remains useful, but it is now explicitly volatile at the exact-order/helper-prelude level on this host: same-session five-run probes have shown qmd keeping one stable three-query family/order on one pass and one stable four-query family/order on another. The latest rerun held `alpha, epsilon, zeta, delta, beta, gamma` with `Searching 4 vector queries...` on both paths, while smart-query now keeps one shared broader default/all order. The next pass should inspect which helper-family or merge signals explain those host shifts without reintroducing a smart-query-local default/all split.

2. **Keep the persisted-`vsearch` verification story explicit and cheap**
   - Treat the last fully rerun `174`-test live-qmd inventory and green `333`-test workspace baseline as the expensive gate, and use the fresh 2026-04-15 01:45 UTC `cargo test -p smart-query-cli --quiet` rerun as the current package-level edited-tree check: **361 passing tests** (`152` CLI/unit plus `209` live-qmd/integration). Targeted `vsearch_` / `query_` slices remain the cheaper iteration path when the touched surface is narrower.
   - Fresh 2026-04-15 06:47 UTC follow-through kept the sanctioned broader-corpus rerun path honest after the runtime change: `make test-vsearch-broader` is green again, still covering the helper-expansion regression, the broader local-order guardrails, the two broader-corpus live-qmd contracts, and both focused clippy passes.
   - The same pass also confirmed the maintained host-order review tool is worth keeping: `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` builds a temporary harness, reruns smart-query and live qmd on `fixtures/corpus-vsearch-query-shaped`, and summarizes observed file-order frequencies plus qmd vector-query-prelude counts without reopening a broad manual shell workflow.
   - Keep the current collection-scoped contract wording honest: qmd's documented `--collection <name>` path, live-qmd `--files` rows, the smart-query-side `--json --all` regression for the current three-hit fixture slice, the broader-corpus local ordering guardrail `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order`, the new broader-corpus live-qmd JSON/default hit-set contracts, and the optional broader-order probe output are the durable evidence. `cleanup` stays opportunistic unless review uncovers a new concrete ownership or reporting seam.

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
