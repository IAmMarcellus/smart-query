# Status - smart-query

## Current state
- Fresh 2026-04-15 15:45 UTC builder follow-through widened the `multi-get` parity evidence from the earlier path-block slice to the whole currently tracked shard: `cargo fmt --all && cargo test -p smart-query-cli multi_get_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture` completed green on the edited tree, and a follow-up `cargo clippy -p smart-query-cli --tests -- -D warnings` rerun also passed.
- The same pass closed one more real qmd target-shape seam instead of only widening confidence: qmd only honors the first positional `multi-get` target and ignores extra positional spillover, so `crates/smart-query-cli/src/cli.rs` now models one documented `target` plus hidden `_extra_targets`, `crates/smart-query-cli/src/main.rs` now expands only that first slot, and the new `multi_get_keeps_only_the_first_positional_target_in_the_documented_slot` plus `multi_get_repeated_positional_targets_follow_live_qmd_first_target_behavior` checks lock both parser and live-qmd behavior.
- The earlier 2026-04-15 path-block follow-through remains important and green inside that broader shard: skipped `multi-get --md --max-bytes` sections now keep qmd-like conditional `**Title:** <basename>` lines for path-shaped headings, and truncated Markdown blocks now preserve qmd's extra blank separator before the `[...] truncated ...` marker only when the skipped remainder continues with later non-blank content.
- The path-block and broader whole-shard evidence are now both durable instead of implied: `crates/smart-query-cli/src/tests.rs` strengthens skipped-section, first-positional-target, and truncation behavior, while `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks the repeated-positional contract alongside the existing recursive-glob, explicit-qmd-list, and raw-Markdown path-block contracts.
- The earlier 2026-04-15 cleanup-help, embed chunk-strategy, shared batch-limit, broader routed-query, and broader persisted-`vsearch` slices remain green, so the active lane should stay on whichever `multi-get --md` target-shape or whole-block seam is still uncovered beyond this now-green shard instead of reopening those already-matched slices.

## Current focus
1. Keep moving on broader `multi-get --md` target-shape and whole-block parity now that the repeated-positional first-target seam and the earlier path-block skip/truncation seams are closed on the checked shard.
2. Keep the new path-block Markdown skip/truncation contracts durable together with the cleanup-help route, embed chunk-strategy shim, shared batch-limit shim, scoped cleanup ownership rule, and broader routed-query / persisted-`vsearch` guardrails.
3. Preserve parity-first sequencing: do not let benchmark noise, polish-only hardening, or backend shaping outrank still-open qmd-facing command/runtime gaps.

## Blocked / watch
- No hard toolchain blocker is active.
- The current `smart-query-cli` package inventory is still `162` CLI/unit/help tests plus `213` live-qmd side-by-side tests; the latest package-wide `cargo test -p smart-query-cli --quiet` rerun remains green at `375 passed; 0 failed`.
- Cleanup help parity is no longer the open watch item, and the checked `multi-get` path-block plus repeated-positional seams are no longer open either. The next meaningful gap should still come from broader `multi-get --md` target-shape or whole-block evidence that is not yet explicitly covered by the now-green broad shard.
- The runnable implementation is still narrower than qmd: no persistent postings index, no broad vector backend/model parity, no reranker-backed hybrid retrieval, and no qmd-like CLI `bench` surface even though the in-repo Criterion harness exists.
- `embed`, `vsearch`, `query`, and `cleanup` are real on the current fixture and persisted-state slice and should stay described that way. The remaining gap is breadth, parity evidence, and backend sophistication, not missing top-level command wiring.
- Benchmark watch items remain noisy rather than confirmed regressions. Use `make bench-watch` before treating them as tuning priorities.

## Next useful milestone
Land the next still-open qmd-facing parity slice in broader `multi-get --md` coverage without regressing the newly closed repeated-positional first-target contract, the path-block skip/truncation contracts, the cleanup-help route, the shared help shims, the scoped cleanup guardrails, or the broader routed-query and persisted-`vsearch` probes.
