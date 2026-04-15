# Status - smart-query

## Current state
- Fresh 2026-04-15 09:06 UTC follow-through closed the broader six-doc routed pure-`vec:` `query` order/close-score seam on `fixtures/corpus-vsearch-query-shaped`. Pure structured multi-term `vec:` hits now use query-compactness/position quality only for pure-vector ordering and display-score shaping, while mixed `vec:` + `hyde:` routes stay on the broader structured score mode that already matched qmd on the checked mixed seam.
- The maintained routed-query guardrails are green together: the broader six-hit set check, `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, and the smaller three-doc `query 'vec: trustworthy retrieval' --all` tail-prune contract.
- The maintained routed-query probe now matches live qmd on the broader pure-`vec:` slice: `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` keeps both default and `--all` at `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md` on the checked host sample.
- The adjacent broader persisted-`vsearch` slice remains separately probe-matched on this host: `make test-vsearch-broader` is the deterministic rerun path, and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3` matched qmd on the checked sample.
- Verification remains green on the current edited tree: `cargo test -p smart-query-cli --quiet` passed at `212` tests, and the last full-workspace baseline remains `333` passing tests (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).

## Current focus
1. Choose the next still-open qmd-facing gap after the now-closed broader pure-`vec:` routed-query seam, preferring another routed/vector breadth decision or the next concrete `cleanup` safety edge before backend architecture work.
2. Keep the matched broader routed-query and broader persisted-`vsearch` slices honest with the maintained probe and test paths: `make probe-query-broader-order`, `make test-vsearch-broader`, `make probe-vsearch-broader-order`, shardable `make test-qmd*`, and `cargo test -p smart-query-cli --quiet`.
3. Preserve parity-first sequencing: do not let benchmark noise, polish-only hardening, or backend shaping outrank still-open qmd CLI parity gaps.

## Blocked / watch
- No hard toolchain blocker is active.
- The full live-qmd workspace gate is still expensive (`174` live-qmd tests, about `462.43s` wall clock on the last timed rerun), so focused reruns remain the default iteration path.
- The runnable implementation is still narrower than qmd: no persistent postings index, no broad vector backend/model parity, no reranker-backed hybrid retrieval, and no qmd-like CLI `bench` surface even though the in-repo Criterion harness exists.
- `embed`, `vsearch`, `query`, and `cleanup` are real on the current fixture and persisted-state slice and should stay described that way. The remaining gap is breadth, parity evidence, and backend sophistication, not missing top-level command wiring.
- Benchmark watch items remain noisy rather than confirmed regressions. Use `make bench-watch` before treating them as tuning priorities.

## Next useful milestone
Land one more narrow qmd-facing parity slice, most likely the next `cleanup` safety edge or another routed/vector breadth seam, without regressing the now-green broader routed-query and broader persisted-`vsearch` guardrails or the current `333`-test workspace baseline.
