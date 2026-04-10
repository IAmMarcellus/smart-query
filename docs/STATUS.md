# Status - smart-query

## Done
- Chose the project direction: standalone Rust retrieval engine and QMD replacement
- Defined the product goal, motivation, and ideal final product
- Defined the role split between smart-query, OpenMem, and patched OpenClaw `memory-core`
- Wrote the initial PRD
- Wrote the architecture plan, including repo shape, indexing design, interfaces, and integration role
- Wrote the integration strategy for the smart-query + OpenMem + patched-OpenClaw stack
- Created a phased roadmap and prioritized task list
- Documented major risks and mitigations
- Created a dedicated project-memory system for smart-query modeled after the HubSpot project memory loop
- Added canonical memory docs, append-only logs, machine-readable state, and a feature-parity tracker
- Ran evidence-based testing/review passes and captured live QMD baseline behavior plus the current parity gaps
- Scaffolded the initial Rust workspace with `smart-query-core` and `smart-query-cli`
- Pinned the initial Rust baseline with `rust-toolchain.toml`, cargo aliases, and `Makefile` quality-gate commands
- Added the first retrieval/result contract types, line-mapping primitives, CLI command-surface skeleton, and deterministic smoke fixtures
- Restored a working Rust 1.85.0 toolchain on this host via mise shims
- Implemented the first fixture-backed raw-search slice:
  - recursive text document loading with repo-relative path preservation
  - deterministic lexical search over line-mapped documents
  - qmd-style `path:start_line` resolution for `get` / `multi-get`
  - runnable CLI handlers for `search`, `get`, `multi-get`, `ls`, and `status`
  - regression tests driven by `fixtures/queries/smoke-queries.json`
- Verified the current smart-query CLI live with `cargo run -q -p smart-query-cli -- search/get/status/ls/multi-get`
- Re-ran `make check` successfully during the earlier review pass
- Ran fresh side-by-side qmd smoke checks against the same fixture corpus using a temporary named index
- Added a small contained parity improvement: `multi-get` now accepts comma-separated bare-path target lists and has a dedicated CLI unit test
- Added collection-aware path plumbing for the runnable subset:
  - the corpus loader now preserves both repo-relative and collection-relative paths
  - `get` and `multi-get` now resolve `qmd://<collection>/<file>` targets against the current corpus
  - `ls`, `search`, `get`, `multi-get`, and `status` can emit qmd-style URIs when `--collection <name>` is supplied
- Re-ran `make check` successfully after the qmd-URI compatibility pass
- Live-verified qmd-style `ls`, `search`, `get`, `multi-get`, and `status` behavior on the fixture corpus with `--collection sq-fixtures`
- Replaced the temporary collection shim with a real on-disk collection registry in `state/collections.json`
- Implemented runnable `collection add/list/remove/show/rename` commands
- Registered the fixture corpus as `sq-fixtures` and verified lifecycle-backed addressing live:
  - `get qmd://sq-fixtures/...` now resolves through the stored collection registry even without `--collection`
  - `ls` and `status` now resolve collection root/display-root from stored metadata rather than an output-only CLI flag
  - `make check` remains green after the collection-registry pass
- Flipped `get` to qmd-like plain-text default output and added an explicit `--json` flag for structured output parity/testing
- Re-ran `make check` and live-verified both default `get` output and `get --json` against the registered `sq-fixtures` collection
- Added glob-style `multi-get` target expansion on the runnable subset, including `qmd://sq-fixtures/*.md` coverage and explicit no-match errors for unmatched glob patterns
- Flipped `ls` to qmd-like plain-text default output with size and mtime rows, and added `--json` as the explicit structured-output escape hatch
- Flipped `status` to human-readable default output, added `--json` as the explicit structured-output escape hatch, and enriched it with registry-backed collection file/line/update metadata
- Re-ran `make check` successfully after the `status` parity pass; the workspace now has 25 passing tests
- Live-verified current qmd baseline behavior again for `ls`, `status`, `multi-get --md`, and `search --json` on the same fixture corpus, then live-verified smart-query `status` and `status --json` on `sq-fixtures`
- Narrowed the `multi-get --md` parity gap again: registered-collection Markdown output now uses bare file headings, extracted title blocks, fenced snippets, and qmd-like truncation notices instead of URI-and-range headings
- Deepened `status` with explicit index, models, and device sections plus collection health/index-state placeholders in both human and `--json` output
- Added a live side-by-side qmd harness in `crates/smart-query-cli/tests/qmd_side_by_side.rs` that now compares fixture-corpus contracts for `search`, `get`, `ls`, `multi-get --md`, and `status`
- Implemented registry-backed scan summaries in `state/collections.json` so registered collections now persist document-count, line-count, latest-modified, and last-scanned metadata
- Implemented a runnable `update` command that rescans one or all registered collections and writes those scan summaries back to the registry
- Reworked `status` to use the new scan summaries for collection lifecycle/index metadata, with a live-scan fallback when a selected collection has not been updated yet
- Fixed a small qmd parity drift in `ls` by removing the extra human-output size padding, so fixture-corpus `ls` rows now match live qmd exactly
- Fixed `status` command reporting so `update` is listed in the implemented command set instead of being omitted from the human status summary
- Serialized the live qmd integration tests so they do not race on qmd's shared global collection/index state during `cargo test --workspace`
- Re-ran `cargo fmt --all`, `make check`, the expanded live qmd-backed side-by-side tests, live `smart-query update sq-fixtures`, live `smart-query status --collection sq-fixtures`, live `smart-query search trust --collection sq-fixtures`, live `smart-query get qmd://sq-fixtures/memory-notes.md:1 -l 4`, and live `smart-query ls --collection sq-fixtures`; all passed and the workspace now has 32 passing tests
- Deepened the registry-backed lifecycle path again: `update` now persists per-file metadata snapshots (path, bytes, line count, modified time, extracted title) alongside the collection scan summary
- Reworked `ls` to use persisted registry file metadata when a selected collection has an updated snapshot, so runnable lifecycle behavior is moving closer to indexed-tool semantics instead of live filesystem-only metadata reads
- Reworked `status` to surface the richer per-file snapshot in `--json` output and to report collection byte totals plus last-scanned metadata in the human summary
- Re-ran `cargo fmt --all`, `make check`, live qmd side-by-side tests, live `smart-query update sq-fixtures`, live `smart-query status --collection sq-fixtures --json`, and live `smart-query ls --collection sq-fixtures --json`; all passed and the workspace now has 33 passing tests
- Tightened `search` JSON toward qmd compatibility without dropping raw retrieval detail:
  - `search` now emits qmd-style `docid`, `file`, `title`, and contextual `snippet` fields
  - the output still preserves `source`, raw `score`, `hit_source`, and `raw_snippet` for trust/debuggability
  - `search --json` is now the explicit structured-output path on the runnable subset
- Tightened `search` snippet fidelity again: the runnable search renderer now follows qmd's current snippet window/header behavior much more closely, including exact diff-style header/body output on the fixture-backed trust case
- Tightened live search parity coverage again: the qmd side-by-side search test now locks top-hit `docid`, URI path, title, and exact snippet text instead of only normalized snippet lines
- Expanded live search parity evidence beyond the single trust query: the qmd side-by-side harness now also locks both fixture hits for the `line mapping` query by `docid`, URI path, title, and exact snippet text
- Tightened the current tied-hit ordering drift on the fixture corpus by simplifying the coarse lexical scorer so equal-coverage hits now bucket together and fall back to deterministic path/line ordering, which matches live qmd on `line mapping`
- Corrected the fixture smoke expectation for `line mapping` so the deterministic corpus now treats the qmd-ordered `memory-notes.md` hit as the top result instead of preserving stale pre-parity ordering
- Added live qmd-backed ordering coverage for the `line mapping` query and a core regression test that locks equal-score path/line tie-breaking in `smart-query-core`
- Flipped `search` to qmd-like human-default result blocks and made `--json` the explicit structured-output path instead of a no-op compatibility flag
- Re-ran `cargo fmt --all`, targeted live qmd search side-by-side coverage for both hit-contract and ordering checks, manual live qmd-vs-smart-query default-search comparison on the registered `sq-fixtures` collection, and full `make check`; all passed and the workspace now has 39 passing tests
- Tightened the remaining human `search` score-display drift again: the default output now prints qmd-like percent scores while still surfacing the raw lexical score in parentheses for trust/debuggability
- Added a heuristic `score_percent` field to structured `search` output so the human-display normalization is visible to tests and automation without overwriting raw `score`
- Added focused regression coverage for the current fixture queries plus a live qmd side-by-side test that keeps default-output search score percents within a one-point tolerance on the fixture corpus
- Hardened the live qmd harness against poisoned mutex state so one failed side-by-side run does not cascade into false failures in later runs
- Re-ran `cargo fmt --all`, `cargo test --workspace`, `cargo test -p smart-query-cli --test qmd_side_by_side search_default_output_matches_live_qmd_score_percents -- --nocapture`, and `make check`; all passed and the workspace now has 41 passing tests

## Next
- Tighten the remaining `search` drift beyond the new qmd-style `docid` / `file` / `title` / exact snippet contract, especially around exact structured-score semantics now that the human-default path carries qmd-like percent display plus preserved raw score evidence
- Decide the next metadata increment beyond the per-file snapshot layer, likely collection pattern/update-command/index-health state rather than more placeholder text
- Keep the new search contract and persisted file-metadata path covered while widening lifecycle metadata on top of the collection registry
- Expand the deterministic corpus and regression coverage so parity claims are not trapped in a two-file fixture world
- Broaden lexical retrieval beyond one-line fixture hits before layering vector retrieval and reranking

## Blocked
- No immediate blocker
- Open design work remains for vector indexing, reranking, and persistent collection/index storage
- The current partial implementation is still not drop-in compatible with qmd workflows that rely on real persistent-index / embedding metadata, broader-corpus evidence, or the remaining `search` parity gaps around exact score semantics on the structured path

## ETA
ETA: the next useful milestone is “fixture-backed raw retrieval with runnable registered-collection lifecycle, persisted per-file scan metadata behind `update`, registry-backed qmd addressing, qmd-like human-default `get` / `ls` / `status` / `search`, qmd-like `multi-get --md` headings/titles/truncation, qmd-style `search` `docid` / `file` / `title` / exact snippet JSON fields, preserved raw line-mapping and raw-score detail, qmd-like default score-percent display with structured `score_percent`, live qmd-backed ordering plus score-percent coverage on the current fixture queries, and the next tightening pass on exact structured-score semantics plus richer non-placeholder lifecycle/index metadata.”
