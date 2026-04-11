# Status - smart-query

## Current state
- The verified baseline is now **96 passing tests overall** (`44` CLI/unit, `23` live qmd side-by-side, `29` core).
- The production CLI file is no longer the main maintainability hotspot:
  - `crates/smart-query-cli/src/main.rs` is now **145 lines**
  - the extracted CLI unit-test surface lives in `crates/smart-query-cli/src/tests.rs` at **1799 lines**
  - the separate live-qmd integration harness remains in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **1485 lines**
- Live qmd parity evidence currently covers:
  - `search`, `get`, `ls`, `multi-get --md`, and `status`
  - **23** live qmd side-by-side tests
  - **34** expanded-corpus `search` hit-contract queries
  - **29** expanded-corpus score probes
  - **6** nested-path `search` hit-contract queries
  - expanded-corpus explicit-list / explicit-line-target / recursive-glob `multi-get --md` key contracts
  - dedicated multi-get path-shape parity for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md`
  - mixed glob-plus-explicit comma-pattern `multi-get --md` no-match parity
  - nested-corpus single explicit-qmd-target `multi-get --md` heading parity
  - nested-corpus single explicit line-suffixed qmd-target `multi-get --md` no-match parity
  - nested-corpus mixed root-plus-nested explicit-qmd-list `multi-get --md` URI-heading and caller-order parity
  - shared qmd-like literal-separator glob semantics across collection-backed loads, collection scans, and `multi-get` target expansion
- Registry-backed lifecycle behavior remains live on the runnable subset:
  - `collection add/list/remove/show/rename/update`
  - persisted collection scan summaries and per-file metadata snapshots in `state/collections.json`
  - freshness-aware `status --collection <name>` and `ls --json`
  - whole-registry per-collection freshness/error rendering and top-level aggregate registry-health summary
- The current `search` parity slice now includes:
  - best-hit-per-document collapse
  - strongest-query-coverage filtering
  - document-level full-query coverage for multi-term searches, with cross-line document accumulation when one document contains all terms
  - earlier-line-before-path tie-breaking
  - shallower-path-before-lexical-path tie-breaking when score and line ties remain
  - exact-form-over-canonical-only line selection inside a document
  - document-level exact-query-occurrence tie-breaking when equal-score exact-form documents still tie
  - simple plural canonicalization with non-plural `-us` preservation
  - canonical-only document-start fallback snippets
  - filler-connector-aware body-start fallback when no line covers the full original phrase
  - explicit host-local score-variance tolerances for `qmd evidence` (`0.01`), `path and line mapping` (`0.01`), and `memory` (`0.02`)

## Current focus
1. Broaden `search` parity evidence beyond the currently locked original, expanded-corpus, and nested-path corpora.
2. Broaden non-search parity evidence beyond the newly locked segment-glob and single-wildcard-directory `multi-get --md` cases, especially additional path-formatting and target-shape coverage beyond the currently locked expanded, multi-get-paths, single-explicit-target, single-explicit-line-target, nested-explicit-list, and recursive-glob corpora.
3. Keep the verified 96-test baseline, the qmd-like literal-separator glob behavior, the new mixed-glob-plus-explicit comma-pattern no-match behavior, the new document-level multi-term full-query coverage rule, the new document-level exact-query-occurrence tie-break, and the registry/lifecycle contracts green while parity coverage expands.
4. Keep `main.rs` thin and only split `crates/smart-query-cli/src/tests.rs` further if future CLI unit growth makes review materially worse.

## Blocked / watch
- No immediate toolchain blocker remains.
- The runnable implementation is still fixture/direct-scan based and does not yet have a persistent postings/vector index or real embedding/model backing.
- `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
- Live qmd still exposes `bench`, but smart-query still has no project-native benchmark harness or `benches/` tree.
- Repeated positional `multi-get` args remain extra smart-query behavior, not a parity-backed qmd CLI contract.
- `SearchMode` no longer silently falls through on the lexical path, but the enum still advertises future `query` and `vsearch` modes that do not have runnable retrieval implementations yet.
- The remaining score-only watch cases are smaller probes like `health` and `matter`, plus the explicitly documented host-local variance cases on `qmd evidence`, `path and line mapping`, and `memory`.
- The newly closed non-search parity gaps were single explicit `qmd://...` `multi-get --md` heading behavior, single explicit line-suffixed `qmd://...:line` no-match behavior, mixed root-plus-nested explicit qmd target-list behavior, and the old segment-glob overmatch where `nested/*.md` or `*/*.md` incorrectly pulled deeper descendants instead of treating single `*` as segment-local like live qmd.

## Next useful milestone
Turn the current verified parity slice into broader evidence-backed coverage for `search` and `multi-get --md` on trickier corpora and target shapes without regressing the 96-test baseline, the live-qmd harness, the shared qmd-like glob semantics, the new mixed-glob-plus-explicit comma-pattern behavior, the new document-level multi-term full-query coverage rule, the new document-level exact-query-occurrence tie-break, or the registry/lifecycle contracts.
