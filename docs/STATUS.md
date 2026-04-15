# Status - smart-query

## Current state
- Fresh 2026-04-15 10:20 UTC follow-through closed another scoped `cleanup` ownership seam in `crates/smart-query-cli/src/cleanup.rs`: collection-scoped cleanup now blocks only files that are the canonical state path for another collection, while scoped cleanup can still classify and remove a noncanonical state file owned by the scoped collection even when another collection has a broken summary pointing at that file.
- The new dry-run and apply guardrails are green together: `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` and `cleanup_apply_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` now lock the `state/embeddings/alpha-owned-alt.json` ownership case beside the earlier canonical-state cleanup protections.
- The maintained routed-query guardrails are still green together: the broader six-hit set check, `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores`, and the smaller three-doc `query 'vec: trustworthy retrieval' --all` tail-prune contract.
- The maintained routed-query probe still matches live qmd on the broader pure-`vec:` slice: `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` keeps both default and `--all` at `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md` on the checked host sample.
- Fresh 2026-04-15 10:23 UTC verification kept the adjacent broader persisted-`vsearch` slice separately probe-matched on this host: `make test-vsearch-broader` stayed green, and `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` kept smart-query and qmd aligned on `alpha.md, epsilon.md, zeta.md, beta.md, delta.md, gamma.md` for both default and `--all`, with qmd announcing `Searching 3 vector queries...` on every rerun.
- Verification remains green on the current edited tree: `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, `cargo fmt --all --check`, `cargo clippy -p smart-query-cli --tests -- -D warnings`, and `cargo test -p smart-query-cli --quiet` all passed. The cheap package rerun stays at `212` passing tests, and the last full-workspace baseline remains `333` passing tests (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).

## Current focus
1. Choose the next still-open qmd-facing gap after the now-closed scoped noncanonical-owned-state cleanup seam, preferring another routed/vector breadth decision or the next concrete cleanup/reporting edge before backend architecture work.
2. Keep the new scoped cleanup ownership rule durable together with the already matched broader routed-query and broader persisted-`vsearch` slices via the maintained focused reruns and probes, with the persisted-`vsearch` probe now rechecked at `VSEARCH_BROADER_PROBE_RUNS=5`.
3. Preserve parity-first sequencing: do not let benchmark noise, polish-only hardening, or backend shaping outrank still-open qmd CLI parity gaps.

## Blocked / watch
- No hard toolchain blocker is active.
- The full live-qmd workspace gate is still expensive (`174` live-qmd tests, about `462.43s` wall clock on the last timed rerun), so focused reruns remain the default iteration path.
- The runnable implementation is still narrower than qmd: no persistent postings index, no broad vector backend/model parity, no reranker-backed hybrid retrieval, and no qmd-like CLI `bench` surface even though the in-repo Criterion harness exists.
- `embed`, `vsearch`, `query`, and `cleanup` are real on the current fixture and persisted-state slice and should stay described that way. The remaining gap is breadth, parity evidence, and backend sophistication, not missing top-level command wiring.
- Benchmark watch items remain noisy rather than confirmed regressions. Use `make bench-watch` before treating them as tuning priorities.

## Next useful milestone
Land one more narrow qmd-facing parity slice, most likely another cleanup/reporting edge or another routed/vector breadth seam, without regressing the new scoped cleanup ownership guardrail, the broader routed-query guardrails, the broader persisted-`vsearch` probes, or the current `333`-test workspace baseline.
