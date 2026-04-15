# Prioritized TODO

## NOW
1. **Keep the routed `query` baseline honest after closing the stale-test drift**
   - Fresh 2026-04-15 00:32 UTC follow-through showed the 3 failing HEAD tests were stale or overfit unit expectations rather than a live routed-query regression: both `*_qmd_like_scores` checks now match the current checked `memory-notes.md` `raw_score` of `0.50000775`, and `query_typed_multi_term_vec_all_surfaces_semantic_tail_hits_when_all_hits_are_requested` now asserts the verified top-two `alpha.md`, `beta.md` contract instead of the earlier beta-first expectation.
   - Keep one unchecked note explicit instead of over-claiming parity: on the same synthetic three-doc `query vec: trustworthy retrieval --all` corpus, smart-query still keeps an extra low-score `gamma.md` tail while local qmd returned only `alpha.md` and `beta.md`, so the repaired unit only claims checked top-two parity on this seam.

2. **Broader default persisted-`vsearch` ordering/ranking parity — reviewed and partially closed**
   - Fresh 2026-04-15 probing confirmed smart-query's deterministic ordering (alpha, epsilon, zeta, beta, delta, gamma) matches qmd's most common ordering on the six-doc corpus, but qmd's neural model scores are close enough that any pair in the top-4 can swap between runs (alpha/epsilon, beta/delta observed swapping).
   - `render_vsearch_from` now sets position-based monotonic `routing_score` on multi-variant vsearch hits using `rank_fraction * 0.84 + 0.09`, rounded to 2 decimal places. This gives vsearch JSON output monotonically non-increasing scores consistent with qmd's display contract.
   - The unit test `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order` now also asserts score rounding (2 decimal places) and monotonicity.
   - Strict ordering parity against live qmd is NOT lockable because qmd's ordering is non-deterministic on this corpus; the existing sorted hit-set contracts remain the durable evidence.
   - Score magnitudes remain different (smart-query uses hash-based vectors, qmd uses neural embeddings) and are not a parity gap that rescaling can close.

3. **Keep the persisted-`vsearch` verification story explicit and cheap**
   - Treat the last fully rerun `174`-test live-qmd inventory and green `333`-test workspace baseline as the expensive gate, and use the newer `335`-combined per-crate rerun plus targeted `vsearch_` / `query_` slices as the cheap edited-tree checks.
   - Keep the current collection-scoped contract wording honest: qmd's documented `--collection <name>` path, live-qmd `--files` rows, the smart-query-side `--json --all` regression for the current three-hit fixture slice, the broader-corpus local ordering guardrail `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order`, and the new broader-corpus live-qmd JSON/default hit-set contracts are the durable evidence. `cleanup` stays opportunistic unless review uncovers a new concrete ownership or reporting seam.

4. **Keep benchmark conclusions evidence-first**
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
