# Pipeline Run — smart-query

- current_stage: cleanup-help-divergence-verified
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
- `smart-query query`, `search`, `vsearch`, and `embed` now all accept qmd's `--max-docs-per-batch` and `--max-batch-mb` flags as explicit compatibility shims, but those flags remain parser/help shims only and do not yet change runtime batching behavior.
- `smart-query embed` now also accepts qmd's shared `--chunk-strategy <auto|regex>` surface as a parser/help compatibility shim, but the deterministic embed path still does not change runtime behavior from that flag.

## Current focus
- Keep the now-explicit `cleanup --help` divergence honest, then decide whether smart-query should emulate qmd's current root-help behavior there or keep the narrower command-specific help as a deliberate non-parity.
- Preserve the already green shared batch-limit and embed chunk-strategy help shims, the scoped cleanup ownership guardrail, the broader routed pure-`vec:` guardrails, and the broader persisted-`vsearch` probe-matched slice instead of reopening them.
- Preserve the sanctioned cheap verification story: `cargo test -p smart-query-cli cleanup_help_describes_safe_contract -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_records_live_qmd_root_help_divergence -- --nocapture`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, targeted query/help checks, `cargo test -p smart-query-cli --quiet` when it is worth the cost, `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, and shardable `make test-qmd*`.

## Durable state
- Fresh 2026-04-15 12:30 UTC testing/review kept the lane narrow on the next still-open qmd-facing cleanup help seam instead of reopening already-green query/embed help shims or broader routed/vector behavior.
- Live help capture now makes that gap explicit: `smart-query cleanup --help` stays command-specific with `Repair or remove untrusted persisted embedding state`, `--collection`, `--apply`, and `--json`, while local `qmd cleanup --help` still prints the root help shell (`qmd — Quick Markdown Search`, `qmd <command> [options]`) and only lists cleanup there as `qmd cleanup                   - Clear caches, vacuum DB`.
- One small contained evidence fix landed in the same pass: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now records this reality with `cleanup_help_surface_records_live_qmd_root_help_divergence` instead of naming the check as if cleanup-help parity were already achieved.
- Fresh focused verification for that cleanup-help slice is green: `cargo test -p smart-query-cli cleanup_help_describes_safe_contract -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_records_live_qmd_root_help_divergence -- --nocapture`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, `cargo fmt --all --check`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- Fresh 2026-04-15 12:22 UTC follow-through added qmd's shared `--chunk-strategy <auto|regex>` parser/help surface to `EmbedArgs` in `crates/smart-query-cli/src/cli.rs`, keeping it as an explicit compatibility shim without widening the current deterministic embed runtime.
- `crates/smart-query-cli/src/tests.rs` now strengthens `embed_help_requires_registered_collection_and_omits_corpus_root`, replaces the older batch-only parser check with `embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags`, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now widens `embed_help_surface_matches_live_qmd_contracts` to require qmd's shared chunk-strategy surface beside the earlier batch-limit flags.
- Fresh focused verification for that embed-help slice is green: `cargo fmt --all --check`, `cargo test -p smart-query-cli embed_help_requires_registered_collection_and_omits_corpus_root -- --nocapture`, `cargo test -p smart-query-cli embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side embed_help_surface_matches_live_qmd_contracts -- --nocapture`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- Fresh 2026-04-15 11:30 UTC follow-through moved the qmd batch-limit compatibility flags fully onto the shared command surfaces in `crates/smart-query-cli/src/cli.rs`: `SearchArgs` now carries `--max-docs-per-batch` and `--max-batch-mb`, `QueryArgs` inherits them by flattening `SearchArgs`, and `VsearchArgs` plus `EmbedArgs` now accept the same two flags as explicit compatibility shims.
- `crates/smart-query-cli/src/tests.rs` now adds parser/help coverage for `search`, `vsearch`, and `embed`, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks the same help-surface flags against live qmd for those sibling command surfaces.
- Fresh focused verification for that shared batch-limit slice is green: `cargo fmt --all --check`, the six focused CLI/unit help-parser reruns, the three focused live-qmd help-surface reruns, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- A same-pass `cargo test -p smart-query-cli --quiet` rerun was killed externally after the `160`-test CLI/unit slice finished and while the `213`-test `qmd_side_by_side` slice was still running, so do not treat that broader package rerun as freshly green.
- Fresh 2026-04-15 10:20 UTC follow-through refined `crates/smart-query-cli/src/cleanup.rs` so collection-scoped cleanup now treats only canonical state paths for other collections as out of scope, instead of blocking any state file another collection merely references through a broken summary.
- `classify_unreferenced_state(...)` now accepts the scoped collection plus canonical-other-collection context, so collection-scoped cleanup can remove a noncanonical state file owned by the scoped collection even when another collection has a broken reference to that file.
- `cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` and `cleanup_apply_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference` are green beside the earlier canonical-state scoped cleanup guardrails.
- The maintained `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` rerun still matches live qmd on this host sample: smart-query default and `--all` both keep `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md`, and qmd kept that same order on both paths while still announcing one structured vector query when it emitted a routed prelude.
- The broader persisted-`vsearch` slice remains honest too: `make test-vsearch-broader` is still the deterministic rerun path, and the maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` rerun matched live qmd on the checked host sample.
- The latest edited-tree verification run stayed green across focused cleanup tests, cleanup live-qmd checks, fmt, and clippy, but the latest attempted broader `cargo test -p smart-query-cli --quiet` rerun was killed externally after the `160`-test CLI/unit slice and before the `213`-test live-qmd slice finished.
- The older fully rerun workspace checkpoint remains the historical **333-test** baseline (`116` CLI/unit, `174` live-qmd side-by-side, `43` core), but it predates the latest help-surface additions and should not be treated as a fresh whole-tree rerun.

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The full live-qmd workspace gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the full pass.
- Cleanup help parity is now the explicit open watch item: local qmd still serves root help on `cleanup --help`, while smart-query serves narrower command-specific help for the real embedding-state cleanup slice.
- The broader pure-vector routed-query seam, the scoped cleanup ownership seam, the shared batch-limit help surface, the embed chunk-strategy help surface, and the checked broader persisted-`vsearch` sample are no longer the active blockers unless a rerun reopens them.

## Next command
`cargo test -p smart-query-cli cleanup_help_describes_safe_contract -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_records_live_qmd_root_help_divergence -- --nocapture`

## Open questions
- Should smart-query emulate qmd's current root-help behavior for `cleanup --help`, or keep the narrower command-specific cleanup help as a deliberate non-parity?
- If cleanup help stays a deliberate non-parity, what is the cleanest durable way to record that choice across parity docs without implying the command itself is missing?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the explicit cleanup-help divergence, the embed chunk-strategy shim, the shared batch-limit shim, the scoped cleanup ownership guardrail, and the current green routed-`query` plus broader persisted-`vsearch` baseline honest while shifting the next narrow parity review away from already closed seams.

## Next actor
DenzBot

## Deadline
None yet
