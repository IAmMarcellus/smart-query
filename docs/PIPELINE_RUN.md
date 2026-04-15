# Pipeline Run — smart-query

- current_stage: routed-query-baseline-green-broader-vsearch-default-all-split-closed-host-order-helper-family-still-open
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
- The routed `query` baseline is covered enough that it is no longer the active blocker on this lane.
- For broader persisted `vsearch` collections (`>=5` docs), smart-query now intentionally keeps default and `--all` on one shared broader helper family and one shared `DefaultVsearch` merge lane.
- The durable live-qmd contract on `fixtures/corpus-vsearch-query-shaped` is still the collection-scoped six-hit JSON set plus the five-hit default-window human set.
- Exact broader host-order and helper-family parity remain open because maintained qmd probes on this host can settle into different stable families across sessions.
- `cleanup` follow-through stays opportunistic unless review uncovers another concrete ownership or reporting seam.

## Current focus
- Keep parity work aligned to the remaining broader persisted-`vsearch` host-order/helper-family gap instead of reopening already-green routed-`query` seams.
- Preserve the sanctioned cheap verification story: `make test-vsearch-broader`, `make probe-vsearch-broader-order`, shardable `make test-qmd*`, and `cargo test -p smart-query-cli --quiet`.

## Durable state
- Fresh 2026-04-15 06:47 UTC follow-through closed the smart-query-local default/all split on the six-doc `fixtures/corpus-vsearch-query-shaped` corpus by routing broader persisted `vsearch` default and `--all` through the same broader default helper family and the same `DefaultVsearch` merge mode.
- The checked smart-query-local contract on that corpus is now one shared order on both paths: `epsilon.md, zeta.md, beta.md, alpha.md, delta.md, gamma.md`.
- `make test-vsearch-broader` is green after that runtime change and remains the deterministic broader-corpus rerun path.
- Maintained host-order probes are still useful but volatile, so exact broader order/helper-family parity remains open even though the self-inflicted smart-query default/all split is gone.
- The last fully rerun workspace baseline remains green at **333 tests** (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).
- The latest cheap edited-tree package rerun remains green at **361 tests** inside `smart-query-cli` (`152` CLI/unit plus `209` live-qmd/integration).

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The full live-qmd workspace gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the full pass.
- The remaining parity work is broader persisted-`vsearch` helper-family and merge-signal review, not another routed-`query` parser or score-contract pass.

## Next command
`make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3`

## Open questions
- Which helper-family or merge signal best explains the maintained three-query versus four-query qmd families seen across host sessions?
- How much broader vector/reranker work should land before exact host-order parity is worth pursuing again?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the current green routed-`query` and broader persisted-`vsearch` baseline honest while narrowing the remaining gap to broader host-order/helper-family parity. The immediate next step is evidence refresh through the maintained broader-order probe, not another speculative ranking tweak.

## Next actor
DenzBot

## Deadline
None yet
