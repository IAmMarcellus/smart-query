# Pipeline Run — smart-query

- current_stage: routed-query-baseline-green-broader-vsearch-probe-matched-query-tail-closed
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
- The smaller routed `query vec:` three-doc `--all` tail-prune seam is now covered by both a local unit and a live-qmd side-by-side test.
- For broader persisted `vsearch` collections (`>=5` docs), smart-query now intentionally keeps default and `--all` on one shared broader helper family and one shared `DefaultVsearch` merge lane.
- The durable live-qmd contract on `fixtures/corpus-vsearch-query-shaped` is still the collection-scoped six-hit JSON set plus the five-hit default-window human set.
- The latest maintained broader-order probe on this host now matches smart-query's repaired broader persisted-`vsearch` order and qmd's observed four-query prelude on the checked six-doc corpus.
- The new routed-query probe on that same six-doc corpus now shows a narrower remaining seam: smart-query and qmd agree on one structured `vec:` query plus six-hit breadth, but still disagree on the `beta.md` versus `zeta.md` middle ordering and on the secondary score curve.
- Earlier same-day host probes showed different stable broader families, so broader exact-order claims should still stay probe-backed instead of being treated as permanently settled from one rerun.
- `cleanup` follow-through stays opportunistic unless review uncovers another concrete ownership or reporting seam.

## Current focus
- Keep the newly matched broader persisted-`vsearch` probe-backed slice and the newly closed three-doc routed-query tail slice honest, then shift the next parity review to the remaining broader routed `query vec:` middle-order/score seam instead of reopening already-green narrower slices.
- Preserve the sanctioned cheap verification story: `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, shardable `make test-qmd*`, and `cargo test -p smart-query-cli --quiet`.

## Durable state
- Fresh 2026-04-15 07:50 UTC follow-through added one dedicated live-qmd routed-query guardrail on a synthetic three-doc fixture: `fixtures/corpus-query-vec-tail/` plus `query_typed_multi_term_vec_all_prunes_weaker_secondary_only_tail_hits_against_live_qmd` now keep `query 'vec: trustworthy retrieval' --all` from regressing back to the weaker `gamma.md` tail.
- The same 07:50 UTC follow-through added maintained broader routed-query probe tooling too: `scripts/probe_query_vec_broader_order.sh` plus `make probe-query-broader-order` now summarize smart-query and qmd default/`--all` order, scores, and structured-query prelude counts on `fixtures/corpus-vsearch-query-shaped`.
- The current broader routed-query probe result is explicit: smart-query default and `--all` both keep `alpha.md, epsilon.md, zeta.md, beta.md, delta.md, gamma.md`, while the maintained current qmd sample keeps `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md` on both paths with `Structured search: 1 queries (vec)`.
- Fresh 2026-04-15 07:35 UTC follow-through refined broader persisted `vsearch` ordering in `crates/smart-query-cli/src/main.rs` so `DefaultVsearch` now prefers primary literal rank and primary raw score ahead of corroborating breadth when multi-variant hits compete.
- The checked smart-query-local contract on `fixtures/corpus-vsearch-query-shaped` is now one shared order on both paths: `alpha.md, epsilon.md, zeta.md, beta.md, delta.md, gamma.md`.
- `make test-vsearch-broader` is green after that runtime change and remains the deterministic broader-corpus rerun path.
- The maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=3` rerun now matches live qmd exactly on this host sample, including `Searching 4 vector queries...` on both default and `--all`.
- The last fully rerun workspace baseline remains green at **333 tests** (`116` CLI/unit, `174` live-qmd side-by-side, `43` core).
- The latest cheap edited-tree package rerun remains green at **361 tests** inside `smart-query-cli` (`152` CLI/unit plus `209` live-qmd/integration).

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The full live-qmd workspace gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the full pass.
- The remaining parity work is now more likely on broader pure vector-led routed `query` ordering/score behavior than on the checked broader persisted-`vsearch` host-order slice or the newly closed three-doc tail fixture.

## Next command
`make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2`

## Open questions
- Does the remaining pure vector-led drift now primarily live on broader routed `query vec:` middle ordering and score shaping rather than on the already-green three-doc tail fixture or the matched persisted `vsearch` order slice?
- How much same-host prelude variability should block stronger broader `vsearch` parity claims once the maintained probe is green again?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the current green routed-`query` and broader persisted-`vsearch` baseline honest while shifting the next narrow parity review to broader pure vector-led routed `query` ordering and score behavior. The immediate next step is to use the new maintained routed-query probe on `fixtures/corpus-vsearch-query-shaped`, then inspect why qmd still keeps `beta.md` ahead of `zeta.md` where smart-query does not.

## Next actor
DenzBot

## Deadline
None yet
