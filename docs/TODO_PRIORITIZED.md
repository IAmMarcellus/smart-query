# Prioritized TODO

## NOW
1. **Re-check the remaining broader pure vector-led routed-`query` ordering/score seam now that the smaller `--all` tail gap and the broader six-hit set are durably checked**
   - Fresh 2026-04-15 07:50 UTC follow-through widened one more live-qmd guardrail instead of changing runtime behavior: `fixtures/corpus-query-vec-tail/` now locks the earlier synthetic three-doc `vec: trustworthy retrieval --all` slice, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `query_typed_multi_term_vec_all_prunes_weaker_secondary_only_tail_hits_against_live_qmd` beside the existing local unit `query_typed_multi_term_vec_all_prunes_weaker_secondary_only_tail_hits`.
   - That dedicated three-doc routed-query seam is now green against live qmd too: both tools keep only `alpha.md` then `beta.md` under `--all`, and neither returns the old weaker `gamma.md` tail on the checked fixture.
   - Fresh 2026-04-15 08:05 UTC follow-through widened the broader routed-query guardrail too: `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_hit_set` now locks the six-doc `query 'vec: trustworthy retrieval' --json` hit set against local qmd on `fixtures/corpus-vsearch-query-shaped`.
   - Fresh same-pass broader probing shows the remaining routed pure-vector gap is now narrower and more specific than hit-set parity too: `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=5` kept smart-query default and `--all` at `alpha, epsilon, zeta, beta, delta, gamma`, while live qmd kept `alpha, epsilon, beta, zeta, delta, gamma` on both paths across all five reruns with `Structured search: 1 queries (vec)`.
   - The durable broader-corpus live-qmd contract for persisted `vsearch` is still the **collection-scoped six-hit JSON set** plus the **default-window five-hit human set**, and routed `query` now has both the dedicated three-doc tail contract and the broader six-hit set contract.
   - That shifts the next narrow parity question from routed `query` tail-pruning and broader hit-set parity to broader routed `query vec:` middle-order and score-shaping behavior on the six-doc query-shaped corpus, without reopening the now-green persisted-`vsearch` or three-doc tail slices.

2. **Keep the persisted-`vsearch` verification story explicit and cheap**
   - Treat the last fully rerun `174`-test live-qmd inventory and green `333`-test workspace baseline as the expensive gate, and use the fresh 2026-04-15 01:45 UTC `cargo test -p smart-query-cli --quiet` rerun as the current package-level edited-tree check: **361 passing tests** (`152` CLI/unit plus `209` live-qmd/integration). Targeted `vsearch_` / `query_` slices remain the cheaper iteration path when the touched surface is narrower.
   - Fresh 2026-04-15 07:35 UTC follow-through kept the sanctioned broader-corpus rerun path honest after the ranking change: `make test-vsearch-broader` is green again, still covering the helper-expansion regression, the broader local-order guardrails, the two broader-corpus live-qmd contracts, and both focused clippy passes.
   - The same pass also confirmed the maintained host-order review tool is worth keeping: `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3` now builds a temporary harness, reruns smart-query and live qmd on `fixtures/corpus-vsearch-query-shaped`, and on the latest sample showed exact order plus prelude-count agreement without reopening a broad manual shell workflow.
   - Fresh 2026-04-15 07:50 UTC follow-through added the routed-query companion path too: `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` now builds the same six-doc harness for `query 'vec: trustworthy retrieval'`, reports smart-query default/`--all` order plus scores, and summarizes live-qmd default/`--all` order stability and structured-query prelude counts.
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
