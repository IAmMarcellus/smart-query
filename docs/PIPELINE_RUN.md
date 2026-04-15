# Pipeline Run — smart-query

- current_stage: cleanup-scoped-owned-noncanonical-state-guardrail-green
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
- The broader six-doc pure-`vec:` routed `query` seam on `fixtures/corpus-vsearch-query-shaped` is still matched on both order and close scores on the checked host sample.
- The smaller routed `query vec:` three-doc `--all` tail-prune seam remains covered by both a local unit and a live-qmd side-by-side test.
- For broader persisted `vsearch` collections (`>=5` docs), smart-query still intentionally keeps default and `--all` on one shared broader helper family and one shared `DefaultVsearch` merge lane.
- The durable live-qmd contract on `fixtures/corpus-vsearch-query-shaped` for persisted `vsearch` is still the collection-scoped six-hit JSON set plus the five-hit default-window human set.
- Scoped `cleanup` should now block only files that are the canonical state path for another collection; a broken cross-collection summary must not shield a noncanonical state file still owned by the scoped collection.

## Current focus
- Keep the fresh scoped cleanup ownership slice honest, then pick the next still-open qmd-facing gap instead of reopening the now-green routed pure-`vec:` six-doc seam.
- Preserve the sanctioned cheap verification story: `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --quiet`, `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, and shardable `make test-qmd*`.

## Durable state
- Fresh 2026-04-15 10:20 UTC follow-through refined `crates/smart-query-cli/src/cleanup.rs` so collection-scoped cleanup now treats only canonical state paths for other collections as out of scope, instead of blocking any state file another collection merely references through a broken summary.
- `classify_unreferenced_state(...)` now accepts the scoped collection plus canonical-other-collection context, so collection-scoped cleanup can remove a noncanonical state file owned by the scoped collection even when another collection has a broken reference to that file.
- `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` and `cleanup_apply_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` are green beside the earlier canonical-state scoped cleanup guardrails.
- The maintained `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` rerun still matches live qmd on this host sample: smart-query default and `--all` both keep `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md`, and qmd kept that same order on both paths while still announcing one structured vector query when it emitted a routed prelude.
- The broader persisted-`vsearch` slice remains honest too: `make test-vsearch-broader` is still the deterministic rerun path, and the maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3` rerun matched live qmd on the checked host sample.
- The latest edited-tree verification run stayed green across focused cleanup tests, cleanup live-qmd checks, fmt, clippy, and the cheap package rerun at **212 tests** inside `smart-query-cli`.
- The last fully rerun workspace baseline remains green at **333 tests** (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The full live-qmd workspace gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the full pass.
- The broader pure-vector routed-query seam and the scoped cleanup ownership seam are no longer the active blockers; the next open parity choice now needs to come from the remaining routed/vector breadth or cleanup/reporting surface.

## Next command
`cargo test -p smart-query-cli --test qmd_side_by_side query_ -- --nocapture`

## Open questions
- Which still-open qmd-facing gap should be the next builder lane now that the broader six-doc pure-`vec:` routed-query seam and the scoped noncanonical-owned-state cleanup seam are both matched?
- Is the next highest-value follow-through another cleanup/reporting contract, or should the lane move back to routed/vector breadth evidence first?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the new scoped cleanup ownership guardrail and the current green routed-`query` plus broader persisted-`vsearch` baseline honest while shifting the next narrow parity review away from already closed seams.

## Next actor
DenzBot

## Deadline
None yet
