# Status - smart-query

## Current state
- The verified baseline is now **83 passing tests overall** (`39` CLI/unit, `19` live qmd side-by-side, `25` core).
- The production CLI file is no longer the main maintainability hotspot:
  - `crates/smart-query-cli/src/main.rs` is now **145 lines**
  - the extracted CLI unit-test surface lives in `crates/smart-query-cli/src/tests.rs` at **1661 lines**
  - the separate live-qmd integration harness remains in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **1375 lines**
- Live qmd parity evidence currently covers:
  - `search`, `get`, `ls`, `multi-get --md`, and `status`
  - **19** live qmd side-by-side tests
  - **29** expanded-corpus `search` hit-contract queries
  - **29** expanded-corpus score probes
  - **5** nested-path `search` hit-contract queries
  - expanded-corpus explicit-list / explicit-line-target / recursive-glob `multi-get --md` key contracts
  - nested-corpus single explicit-qmd-target `multi-get --md` heading parity
  - nested-corpus mixed root-plus-nested explicit-qmd-list `multi-get --md` URI-heading and caller-order parity
- Registry-backed lifecycle behavior remains live on the runnable subset:
  - `collection add/list/remove/show/rename/update`
  - persisted collection scan summaries and per-file metadata snapshots in `state/collections.json`
  - freshness-aware `status --collection <name>` and `ls --json`
  - whole-registry per-collection freshness/error rendering and top-level aggregate registry-health summary
- The current `search` parity slice now includes:
  - best-hit-per-document collapse
  - strongest-query-coverage filtering
  - earlier-line-before-path tie-breaking
  - shallower-path-before-lexical-path tie-breaking when score and line ties remain
  - exact-form-over-canonical-only line selection inside a document
  - simple plural canonicalization with non-plural `-us` preservation
  - canonical-only document-start fallback snippets
  - filler-connector-aware body-start fallback when no line covers the full original phrase
  - explicit host-local score-variance tolerances for `qmd evidence` (`0.01`), `path and line mapping` (`0.01`), and `memory` (`0.02`)

## Current focus
1. Broaden `search` parity evidence beyond the currently locked original, expanded-corpus, and nested-path corpora.
2. Broaden non-search parity evidence, especially additional `multi-get --md` path-formatting and target-shape cases beyond the currently locked expanded, single-explicit-target, nested-explicit-list, and recursive-glob cases.
3. Keep the verified 83-test baseline and the registry/lifecycle contracts green while parity coverage expands.
4. Keep `main.rs` thin and only split `crates/smart-query-cli/src/tests.rs` further if future CLI unit growth makes review materially worse.

## Blocked / watch
- No immediate toolchain blocker remains.
- The runnable implementation is still fixture/direct-scan based and does not yet have a persistent postings/vector index or real embedding/model backing.
- `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
- Live qmd still exposes `bench`, but smart-query still has no project-native benchmark harness or `benches/` tree.
- `SearchMode` no longer silently falls through on the lexical path, but the enum still advertises future `query` and `vsearch` modes that do not have runnable retrieval implementations yet.
- The remaining score-only watch cases are smaller probes like `health` and `matter`, plus the explicitly documented host-local variance cases on `qmd evidence`, `path and line mapping`, and `memory`.
- The newly closed non-search parity gaps were single explicit `qmd://...` `multi-get --md` heading behavior, where qmd uses a bare collection-relative heading instead of echoing the full qmd URI, and mixed root-plus-nested explicit qmd target-list behavior, where qmd keeps full URI headings and the caller-supplied target order.

## Next useful milestone
Turn the current verified parity slice into broader evidence-backed coverage for `search` and `multi-get --md` on trickier corpora and target shapes without regressing the 83-test baseline, the live-qmd harness, or the registry/lifecycle contracts.
