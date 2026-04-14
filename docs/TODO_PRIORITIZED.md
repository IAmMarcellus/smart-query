# Prioritized TODO

## NOW
1. **Review broader default persisted-`vsearch` ordering/ranking parity on the six-doc query-shaped corpus**
   - Fresh 2026-04-14 22:16 UTC follow-through closed the broader-corpus oracle-coverage gap without widening routed `query`: `fixtures/corpus-vsearch-query-shaped/` now carries the six-doc corpus, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks both `vsearch_json_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_hit_set` and `vsearch_default_output_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_hit_set`.
   - The host story is intentionally narrow where it needs to be: sparse fixture corpora still keep only the leading-prefix JSON contract, the leading-prefix explicit-window human-default contract, and the explicit low-score instability note, while the broader six-doc corpus now carries the durable live-qmd hit-set oracle for default `vsearch`.
   - The active unchecked item is no longer missing broader-corpus oracle coverage. It is broader default persisted-`vsearch` ordering/ranking parity, so the next review should stay inside `run_vector_query_variants`, `run_vector_query_variants_with_metadata`, and `normalize_routed_vector_hits_to_document_start` without reopening routed `query vec:` breadth or the already-covered parser/rerank seams.

2. **Keep the persisted-`vsearch` verification story explicit and cheap**
   - Treat the last fully rerun `174`-test live-qmd inventory and green `333`-test workspace baseline as the expensive gate, and use the newer `335`-combined per-crate rerun plus targeted `vsearch_` / `query_` slices as the cheap edited-tree checks.
   - Keep the current collection-scoped contract wording honest: qmd's documented `--collection <name>` path, live-qmd `--files` rows, the smart-query-side `--json --all` regression for the current three-hit fixture slice, the broader-corpus local ordering guardrail `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order`, and the new broader-corpus live-qmd JSON/default hit-set contracts are the durable evidence. `cleanup` stays opportunistic unless review uncovers a new concrete ownership or reporting seam.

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
