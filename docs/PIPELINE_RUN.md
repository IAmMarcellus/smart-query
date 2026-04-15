# Pipeline Run — smart-query

- current_stage: cleanup-help-root-route-verified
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
- `smart-query cleanup --help` and `smart-query cleanup -h` should keep routing to rendered root help like the checked local qmd path, while direct cleanup help rendering remains the explicit safety/documentation contract.
- The broader six-doc pure-`vec:` routed `query` seam on `fixtures/corpus-vsearch-query-shaped` is still matched on both order and close scores on the checked host sample.
- The smaller routed `query vec:` three-doc `--all` tail-prune seam remains covered by both a local unit and a live-qmd side-by-side test.
- For broader persisted `vsearch` collections (`>=5` docs), smart-query still intentionally keeps default and `--all` on one shared broader helper family and one shared `DefaultVsearch` merge lane.
- The durable live-qmd contract on `fixtures/corpus-vsearch-query-shaped` for persisted `vsearch` is still the collection-scoped six-hit JSON set plus the five-hit default-window human set.
- Scoped `cleanup` should now block only files that are the canonical state path for another collection; a broken cross-collection summary must not shield a noncanonical state file still owned by the scoped collection.
- `smart-query query`, `search`, `vsearch`, and `embed` now all accept qmd's `--max-docs-per-batch` and `--max-batch-mb` flags as explicit compatibility shims, but those flags remain parser/help shims only and do not yet change runtime batching behavior.
- `smart-query embed` now also accepts qmd's shared `--chunk-strategy <auto|regex>` surface as a parser/help compatibility shim, but the deterministic embed path still does not change runtime behavior from that flag.

## Current focus
- Move the next parity lane to a still-open `multi-get --md` target-shape, whole-block, and path-format seam instead of reopening the now-green cleanup-help route.
- Preserve the newly landed cleanup-help route, the already green shared batch-limit and embed chunk-strategy help shims, the scoped cleanup ownership guardrail, the broader routed pure-`vec:` guardrails, and the broader persisted-`vsearch` probe-matched slice.
- Preserve the sanctioned verification story: `cargo test -p smart-query-cli cleanup_help_ -- --nocapture`, `cargo test -p smart-query-cli rendered_root_help_still_lists_cleanup_surface -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_routes_to_root_help_like_live_qmd -- --nocapture`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, targeted multi-get/query/help checks, `cargo test -p smart-query-cli --quiet` when it is worth the cost, `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, and shardable `make test-qmd*`.

## Durable state
- Fresh 2026-04-15 12:59 UTC builder follow-through closed the `cleanup --help` parity gap without widening cleanup runtime semantics: `crates/smart-query-cli/src/main.rs` now intercepts `cleanup --help` / `cleanup -h` before clap parsing and uses `cleanup_help_routes_to_root_help(...)` plus `render_root_help()` from `crates/smart-query-cli/src/cli.rs` to print root help like local qmd.
- `crates/smart-query-cli/src/tests.rs` now adds `cleanup_help_request_routes_to_root_help` plus `rendered_root_help_still_lists_cleanup_surface`, keeps `cleanup_help_describes_safe_contract` as the direct command-help guardrail, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks the checked host path with `cleanup_help_surface_routes_to_root_help_like_live_qmd`.
- Fresh verification for that cleanup-help slice is fully green: `cargo fmt --all --check`, `cargo test -p smart-query-cli cleanup_help_ -- --nocapture`, `cargo test -p smart-query-cli rendered_root_help_still_lists_cleanup_surface -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_routes_to_root_help_like_live_qmd -- --nocapture`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- A fresh whole-package `cargo test -p smart-query-cli --quiet` rerun is now green too at `375 passed; 0 failed` (`162` CLI/unit/help plus `213` live-qmd side-by-side), so the current package verification story no longer depends on the older externally killed rerun.
- Fresh 2026-04-15 12:22 UTC follow-through added qmd's shared `--chunk-strategy <auto|regex>` parser/help surface to `EmbedArgs` in `crates/smart-query-cli/src/cli.rs`, keeping it as an explicit compatibility shim without widening the current deterministic embed runtime.
- Fresh 2026-04-15 11:30 UTC follow-through moved the qmd batch-limit compatibility flags fully onto the shared command surfaces in `crates/smart-query-cli/src/cli.rs`: `SearchArgs` now carries `--max-docs-per-batch` and `--max-batch-mb`, `QueryArgs` inherits them by flattening `SearchArgs`, and `VsearchArgs` plus `EmbedArgs` now accept the same two flags as explicit compatibility shims.
- Fresh 2026-04-15 10:20 UTC follow-through refined `crates/smart-query-cli/src/cleanup.rs` so collection-scoped cleanup now treats only canonical state paths for other collections as out of scope, instead of blocking any state file another collection merely references through a broken summary.
- The maintained `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` rerun still matches live qmd on this host sample: smart-query default and `--all` both keep `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md`, and qmd kept that same order on both paths while still announcing one structured vector query when it emitted a routed prelude.
- The broader persisted-`vsearch` slice remains honest too: `make test-vsearch-broader` is still the deterministic rerun path, and the maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` rerun matched live qmd on the checked host sample.

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The live-qmd `smart-query-cli` package gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the broader pass.
- Cleanup help parity is no longer the active blocker. The next watch item should come from another still-open qmd-facing command/runtime seam, with broader `multi-get --md` evidence now the best tracked candidate.
- The broader pure-vector routed-query seam, the scoped cleanup ownership seam, the shared batch-limit help surface, the embed chunk-strategy help surface, and the checked broader persisted-`vsearch` sample are no longer active blockers unless a rerun reopens them.

## Next command
`cargo test -p smart-query-cli multi_get_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture`

## Open questions
- Which broader `multi-get --md` target-shape or whole-block/path-format seam is the highest-value next parity slice after the newly closed cleanup-help route?
- If broader `multi-get --md` evidence stays green on the existing covered shapes, is the next best qmd-facing gap still in `multi-get`, or should the lane switch to another open command/runtime seam from `docs/BUGS_AND_ISSUES.md`?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the new cleanup-help route, the embed chunk-strategy shim, the shared batch-limit shim, the scoped cleanup ownership guardrail, and the current green routed-`query` plus broader persisted-`vsearch` baseline honest while shifting the next narrow parity review to broader `multi-get --md` evidence.

## Next actor
DenzBot

## Deadline
None yet
