# Pipeline Run — smart-query

- current_stage: multi-get-md-broad-shard-verified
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
- Skipped `multi-get --md --max-bytes` sections should now keep qmd-like basename titles whenever the rendered heading is path-shaped or URI-shaped, while bare-basename headings should still omit the redundant title line.
- Truncated `multi-get --md` sections should preserve qmd's visible blank-line separator before the `[...] truncated ...` marker only when the slice ends on or right before a blank source line that is followed by later non-blank content.
- qmd-style `multi-get` should honor only the first positional target; extra positional spillover may parse for compatibility but should not change execution.

## Current focus
- Keep the active parity lane on broader `multi-get --md` target-shape and whole-block evidence now that the checked repeated-positional first-target seam, the dedicated pathy recursive-glob / explicit-list / `nested/*.md` / `*/*.md` raw-Markdown seams, the dedicated path-block recursive-glob / explicit-list / `nested/*.md` / `*/*.md` raw-Markdown seams, the dedicated path-block root-plus-nested explicit-list raw-Markdown seam, and the earlier path-block skip-title/truncation seams are closed.
- Preserve the newly landed pathy/path-block recursive-glob, explicit-list, wildcard, and path-block root-plus-nested explicit-list raw-Markdown contracts together with the already green path-block Markdown contracts, cleanup-help route, shared batch-limit and embed chunk-strategy help shims, the scoped cleanup ownership guardrail, the broader routed pure-`vec:` guardrails, and the broader persisted-`vsearch` probe-matched slice.
- Preserve the sanctioned verification story: `cargo test -p smart-query-cli multi_get_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture`, targeted multi-get/query/help checks including `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture` and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --quiet` when it is worth the cost, `make test-vsearch-broader`, `make probe-vsearch-broader-order`, `make probe-query-broader-order`, and shardable `make test-qmd*`.

## Durable state
- Fresh 2026-04-15 17:45 UTC builder follow-through narrowed one more broader raw-Markdown whole-block seam without changing runtime behavior: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_pathy_recursive_glob_raw_markdown_matches_live_qmd_contracts`, `multi_get_pathy_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, `multi_get_path_blocky_recursive_glob_raw_markdown_matches_live_qmd_contracts`, and `multi_get_path_blocky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, and `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture` stayed green on the edited tree.
- Fresh 2026-04-15 17:15 UTC builder follow-through narrowed one more dedicated path-block raw-Markdown seam without changing runtime behavior: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_path_blocky_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts`, and `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture` stayed green on the edited tree.
- Fresh 2026-04-15 16:45 UTC builder follow-through narrowed one more dedicated path-block raw-Markdown seam without changing runtime behavior: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_path_blocky_segment_glob_raw_markdown_matches_live_qmd_contracts` plus `multi_get_path_blocky_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts`, and `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture` stayed green on the edited tree.
- The earlier 2026-04-15 16:20 UTC builder follow-through still stands too: `crates/smart-query-cli/tests/qmd_side_by_side.rs` already added `multi_get_pathy_segment_glob_raw_markdown_matches_live_qmd_contracts`, and `cargo fmt --all && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_segment_glob_raw_markdown_matches_live_qmd_contracts -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture` stayed green on the edited tree.
- The earlier 2026-04-15 15:45 UTC builder follow-through still anchors the broader lane: `cargo fmt --all && cargo test -p smart-query-cli multi_get_ -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture` finished green on the edited tree, and a same-pass `cargo clippy -p smart-query-cli --tests -- -D warnings` rerun also passed.
- The same 15:45 UTC pass closed one more concrete qmd target-shape seam instead of only expanding evidence: `crates/smart-query-cli/src/cli.rs` now models `multi-get` with one documented positional `target` plus hidden `_extra_targets`, `crates/smart-query-cli/src/main.rs` now executes only that first slot through `expand_multi_get_targets(&args.target)`, `crates/smart-query-cli/src/tests.rs` now adds `multi_get_keeps_only_the_first_positional_target_in_the_documented_slot`, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `multi_get_repeated_positional_targets_follow_live_qmd_first_target_behavior`.
- Fresh 2026-04-15 14:45 UTC builder follow-through closed two concrete broader `multi-get --md` parity seams on the path-block corpus: `crates/smart-query-cli/src/multi_get.rs` now renders qmd-like conditional `**Title:** <basename>` blocks for skipped `--max-bytes` Markdown sections when the heading is path-shaped or URI-shaped instead of a bare basename, and it now preserves qmd's extra blank separator before the `[...] truncated ...` marker when a truncated slice ends on or right before a blank source line.
- The same pass widened durable evidence instead of leaving the fixes as one-off diffs: `crates/smart-query-cli/src/tests.rs` now strengthens both skipped-section and truncation behavior, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds the live-qmd contracts `multi_get_path_blocky_recursive_glob_markdown_max_bytes_matches_live_qmd_skip_contracts`, `multi_get_path_blocky_explicit_qmd_list_markdown_max_bytes_matches_live_qmd_skip_contracts`, `multi_get_path_blocky_recursive_glob_raw_markdown_truncation_matches_live_qmd_contracts`, and `multi_get_path_blocky_explicit_qmd_list_raw_markdown_truncation_matches_live_qmd_contracts` on `fixtures/corpus-multi-get-path-blocks/`.
- Fresh verification for that path-block Markdown slice is green: `cargo fmt --all`, `cargo test -p smart-query-cli multi_get_markdown_preserves_blank_line_before_truncation_marker_when_next_line_is_blank -- --nocapture`, `cargo test -p smart-query-cli multi_get_json_entries_preserve_blank_line_before_truncation_marker_when_next_line_is_blank -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
- Fresh 2026-04-15 12:59 UTC builder follow-through had already closed the `cleanup --help` parity gap without widening cleanup runtime semantics: `crates/smart-query-cli/src/main.rs` now intercepts `cleanup --help` / `cleanup -h` before clap parsing and uses `cleanup_help_routes_to_root_help(...)` plus `render_root_help()` from `crates/smart-query-cli/src/cli.rs` to print root help like local qmd.
- A fresh whole-package `cargo test -p smart-query-cli --quiet` rerun remains green at `375 passed; 0 failed` (`162` CLI/unit/help plus `213` live-qmd side-by-side), so the current package verification story still has one recent full-tree checkpoint behind it.
- Fresh 2026-04-15 12:22 UTC follow-through added qmd's shared `--chunk-strategy <auto|regex>` parser/help surface to `EmbedArgs` in `crates/smart-query-cli/src/cli.rs`, keeping it as an explicit compatibility shim without widening the current deterministic embed runtime.
- Fresh 2026-04-15 11:30 UTC follow-through moved the qmd batch-limit compatibility flags fully onto the shared command surfaces in `crates/smart-query-cli/src/cli.rs`: `SearchArgs` now carries `--max-docs-per-batch` and `--max-batch-mb`, `QueryArgs` inherits them by flattening `SearchArgs`, and `VsearchArgs` plus `EmbedArgs` now accept the same two flags as explicit compatibility shims.
- Fresh 2026-04-15 10:20 UTC follow-through refined `crates/smart-query-cli/src/cleanup.rs` so collection-scoped cleanup now treats only canonical state paths for other collections as out of scope, instead of blocking any state file another collection merely references through a broken summary.
- The maintained `make probe-query-broader-order QUERY_BROADER_PROBE_RUNS=2` rerun still matches live qmd on this host sample: smart-query default and `--all` both keep `alpha.md, epsilon.md, beta.md, zeta.md, delta.md, gamma.md`, and qmd kept that same order on both paths while still announcing one structured vector query when it emitted a routed prelude.
- The broader persisted-`vsearch` slice remains honest too: `make test-vsearch-broader` is still the deterministic rerun path, and the maintained `make probe-vsearch-broader-order VSEARCH_BROADER_PROBE_RUNS=5` rerun matched live qmd on the checked host sample.

## Blockers / watch
- No hard toolchain blocker is active on this lane.
- The live-qmd `smart-query-cli` package gate is still expensive, so focused reruns remain the preferred iteration path unless a wider change forces the broader pass.
- Cleanup help parity is no longer the active blocker. The checked repeated-positional, dedicated pathy recursive-glob / explicit-list / wildcard raw-Markdown, dedicated path-block recursive-glob / explicit-list / wildcard raw-Markdown, path-block root-plus-nested explicit-list raw-Markdown, and path-block Markdown seams are no longer open either. The next watch item should come from broader `multi-get --md` target-shape or whole-block evidence on a different corpus beyond what the now-green pathy/path-block shards already cover.
- The broader pure-vector routed-query seam, the scoped cleanup ownership seam, the shared batch-limit help surface, the embed chunk-strategy help surface, and the checked broader persisted-`vsearch` sample are no longer active blockers unless a rerun reopens them.

## Next command
`grep -n "fn multi_get_.*\(outputs_match_live_qmd_contracts\|raw_markdown_matches_live_qmd_contracts\)" crates/smart-query-cli/tests/qmd_side_by_side.rs | grep -v "pathy\|path_blocky"`

## Open questions
- Which broader `multi-get --md` target-shape or whole-block/path-format seam is the highest-value next parity slice after the newly closed repeated-positional first-target, path-block wildcard raw-Markdown, root-plus-nested explicit-list raw-Markdown, skip-title, and truncation-blank-line gaps?
- If broader `multi-get --md` evidence stays green on the existing covered shapes, is the next best qmd-facing gap still in `multi-get`, or should the lane switch to another open command/runtime seam from `docs/BUGS_AND_ISSUES.md`?
- What is the minimal backend contract `open-mem` will need once work shifts from parity-first CLI coverage to pluggable retrieval backends?

## Deliverable
Keep the new repeated-positional first-target contract, the pathy/path-block recursive-glob and explicit-list raw-Markdown contracts, the pathy/path-block wildcard raw-Markdown contracts, the path-block root-plus-nested explicit-list raw-Markdown contract, the path-block Markdown skip/truncation contracts, the cleanup-help route, the embed chunk-strategy shim, the shared batch-limit shim, the scoped cleanup ownership guardrail, and the current green routed-`query` plus broader persisted-`vsearch` baseline honest while shifting the next narrow parity review to still-uncovered `multi-get --md` evidence on another corpus.

## Next actor
DenzBot

## Deadline
None yet
