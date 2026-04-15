# Status - smart-query

## Current state
- Fresh 2026-04-15 12:59 UTC builder follow-through closed the `cleanup --help` parity gap without widening cleanup runtime semantics: `crates/smart-query-cli/src/main.rs` now intercepts `cleanup --help` / `cleanup -h` before clap parsing and uses `cleanup_help_routes_to_root_help(...)` plus `render_root_help()` from `crates/smart-query-cli/src/cli.rs` to print root help like local qmd.
- The cleanup-help evidence is now durable instead of implied: `crates/smart-query-cli/src/tests.rs` adds `cleanup_help_request_routes_to_root_help` plus `rendered_root_help_still_lists_cleanup_surface`, keeps `cleanup_help_describes_safe_contract` as the direct command-help contract, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks the checked host path with `cleanup_help_surface_routes_to_root_help_like_live_qmd`.
- Fresh verification for this cleanup-help slice is fully green on the edited tree: `cargo fmt --all --check`, `cargo test -p smart-query-cli cleanup_help_ -- --nocapture`, `cargo test -p smart-query-cli rendered_root_help_still_lists_cleanup_surface -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_help_surface_routes_to_root_help_like_live_qmd -- --nocapture`, `cargo test -p smart-query-cli cleanup_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side cleanup_ -- --nocapture`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- A fresh whole-package `cargo test -p smart-query-cli --quiet` rerun is now green too at `375 passed; 0 failed` (`162` CLI/unit/help plus `213` live-qmd side-by-side), so this slice no longer depends on a killed/stale package rerun.
- Fresh 2026-04-15 12:22 UTC follow-through had already closed the sibling qmd-facing `embed --chunk-strategy` help/parser seam, and the earlier 11:30 UTC shared batch-limit follow-through kept `query`, `search`, `vsearch`, and `embed` aligned on qmd's shared batch-limit help surface.
- The maintained routed-query and broader persisted-`vsearch` probes remain green on the checked host sample, so the lane should move away from those already-matched seams instead of reopening them.

## Current focus
1. Move the next parity lane to a still-open `multi-get --md` target-shape, whole-block, and path-format contract now that `cleanup --help` is no longer the active gap.
2. Keep the newly landed cleanup-help route durable together with the embed chunk-strategy shim, the shared batch-limit shim, the scoped cleanup ownership rule, and the broader routed-query / persisted-`vsearch` guardrails.
3. Preserve parity-first sequencing: do not let benchmark noise, polish-only hardening, or backend shaping outrank still-open qmd-facing command/runtime gaps.

## Blocked / watch
- No hard toolchain blocker is active.
- The current `smart-query-cli` package inventory is `162` CLI/unit/help tests plus `213` live-qmd side-by-side tests; the latest package-wide `cargo test -p smart-query-cli --quiet` rerun is freshly green at `375 passed; 0 failed`.
- Cleanup help parity is no longer the open watch item. The next meaningful open gap should come from another qmd-facing command/runtime seam, with broader `multi-get --md` evidence now the best tracked candidate.
- The runnable implementation is still narrower than qmd: no persistent postings index, no broad vector backend/model parity, no reranker-backed hybrid retrieval, and no qmd-like CLI `bench` surface even though the in-repo Criterion harness exists.
- `embed`, `vsearch`, `query`, and `cleanup` are real on the current fixture and persisted-state slice and should stay described that way. The remaining gap is breadth, parity evidence, and backend sophistication, not missing top-level command wiring.
- Benchmark watch items remain noisy rather than confirmed regressions. Use `make bench-watch` before treating them as tuning priorities.

## Next useful milestone
Land the next still-open qmd-facing parity slice, starting with broader `multi-get --md` evidence, without regressing the now-green cleanup-help route, the shared help shims, the scoped cleanup guardrails, or the broader routed-query and persisted-`vsearch` probes.
