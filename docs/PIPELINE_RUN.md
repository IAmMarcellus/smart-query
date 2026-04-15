# Pipeline Run — smart-query

- current_stage: routed-query-broader-order-and-close-scores-matched-package-green
- task_owners:
  - architecture: DenzBot
  - scaffold: DenzBot
  - retrieval: DenzBot
- last_updated_by: DenzBot
- inputs:
  - Create a Rust rewrite and replacement for QMD.
  - Name the project `smart-query`.
  - Keep smart-query standalone and useful on its own.
  - Align it with the patched OpenClaw + OpenMem memory architecture.

## Assumptions
- qmd-compatible result behavior matters for trust and migration.
- Parity claims must stay backed by live-qmd checks, fixtures, and maintained probes, not planning language.
- The broader six-doc pure-`vec:` routed `query` seam on `fixtures/corpus-vsearch-query-shaped` is now matched on both order and close scores on the checked host sample.
- The smaller routed `query vec:` three-doc `--all` tail-prune seam remains covered by both a local unit and a live-qmd side-by-side test.
- For broader persisted `vsearch` collections (`>=5` docs), smart-query still intentionally keeps default and `--all` on one shared broader helper family and one shared `DefaultVsearch` merge lane.
- The durable live-qmd contract on `fixtures/corpus-vsearch-query-shaped` for persisted `vsearch` is still the collection-scoped six-hit JSON set plus the five-hit default-window human set.
- `cleanup` follow-through stays opportunistic unless review uncovers another concrete ownership or reporting seam.

## Current focus
- Keep the newly matched broader routed pure-`vec:` slice and the already-matched broader persisted-`vsearch` slice honest, then pick the next still-open parity gap instead of reopening this now-green six-doc routed-query seam.
- Preserve the sanctioned cheap verification story: `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, shardable `make test-qmd*`, and `cargo test -p smart-query-cli --quiet`.

## Durable state
- Fresh 2026-04-15 09:06 UTC follow-through refined `crates/smart-query-cli/src/main.rs` so pure structured multi-term `vec:` routes annotate primary hits with query-quality signals and use those only for pure-vector-only ordering/display-score shaping, while mixed `vec:` + `hyde:` routes keep the broader structured score mode that already matched qmd on the checked mixed seam.
- `query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores` is now green beside the earlier broader six-hit set check, so the maintained six-doc routed `query 'vec: trustworthy retrieval'` corpus is no longer only hit-set-matched.
- The maintained `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` rerun now matches live qmd on this host sample: smart-query default and `--all` both keep `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md`, and qmd kept that same order on both paths while still announcing one structured vector query when it emitted a routed prelude.
- The broader persisted-`vsearch` slice remains honest too: `make test-vsearch-broader` is still the deterministic rerun path, and the maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3` rerun matched live qmd on the checked host sample.
- The last fully rerun workspace baseline remains green at **333 tests** (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).
- The latest cheap edited-tree package rerun is green at **212 tests** inside `smart-query-cli`.

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The full live-qmd workspace gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the full pass.
- The earlier broader routed pure-vector order/score seam is no longer the active blocker; the next open parity choice now needs to come from the remaining routed/vector breadth or `cleanup` safety surface.

## Next command
`cargo test -p smart-query-cli cleanup_ -- --nocapture`

## Open questions
- Which still-open qmd-facing gap should be the next builder lane, now that the broader six-doc pure-`vec:` routed-query seam is matched: another routed/vector breadth decision or the next `cleanup` safety edge?
- How much same-host prelude variability should block stronger broader `vsearch` parity claims now that the maintained probe is green again on the current sample?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the current green routed-`query` and broader persisted-`vsearch` baseline honest while shifting the next narrow parity review away from the now-closed six-doc pure-`vec:` order/score seam. The immediate next step is to start from the next still-open safety/parity slice, with `cleanup` edge-case coverage as the current likely entry point.

## Next actor
DenzBot

## Deadline
None yet
