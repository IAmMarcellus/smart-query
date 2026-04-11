# Status - smart-query

## Current state
- The latest run kept the recent `multi-get --md` explicit-missing-target parity fix and also re-established a fresh live-qmd `search` baseline on this host.
  - A single missing explicit qmd URI target now returns qmd-like `No files matched pattern: ...` output instead of aborting through the core document-lookup error path.
  - Mixed existing-plus-missing explicit qmd URI lists now keep the valid Markdown blocks and emit qmd-like `File not found: ...` stderr for only the missing targets instead of failing the whole command.
  - The search scorer now nudges two concrete host-local drift shapes toward live qmd: multi-document exact late-body single-term hits like `matter`, and short intro bigrams like `cell wants`.
- The current verified workspace baseline is **100 passing tests overall** (`46` CLI/unit, `25` live qmd side-by-side, `29` core) after a full `make check` rerun on this host.
- The latest review run kept that **100-test** baseline green across `cargo test --workspace --quiet`, the full standalone `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` suite, `make check`, `qmd --help`, `smart-query search --help`, and `smart-query multi-get --help`.
- One small contained CLI parity fix landed cleanly in the same green run:
  - runnable `search` now accepts qmd-like `-n` for result count
  - corpus-backed commands now accept qmd-like `-c` for collection selection
- The latest verification is green:
  - `cargo test -p smart-query-cli --bin smart-query --quiet`
  - `cargo test -p smart-query-core --quiet`
  - `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`
  - `make check`
- The production CLI file is no longer the main maintainability hotspot:
  - `crates/smart-query-cli/src/main.rs` is now **167 lines**
  - the extracted CLI unit-test surface lives in `crates/smart-query-cli/src/tests.rs` at **1884 lines**
  - the separate live-qmd integration harness remains in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **1566 lines**
- Live qmd parity evidence currently covers:
  - `search`, `get`, `ls`, `multi-get --md`, and `status`
  - **25** live qmd side-by-side tests
  - **38** expanded-corpus `search` hit-contract queries
  - **33** expanded-corpus score probes
  - **12** nested-path `search` hit-contract queries
  - expanded-corpus explicit-list / explicit-line-target / recursive-glob `multi-get --md` key contracts
  - dedicated multi-get path-shape parity for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md`
  - broader expanded-corpus inflection and phrasing coverage for `queries`, `status outputs`, `glossy demo`, and `snapshot drifts`
  - broader nested-path phrasing coverage for `direct hits`, `deeper matches`, `qmd collection uris`, `earlier matching lines`, `earlier line`, and `nested path formatting`
  - mixed glob-plus-explicit comma-pattern `multi-get --md` no-match parity
  - nested-corpus single explicit-qmd-target `multi-get --md` heading parity
  - nested-corpus single explicit missing qmd-target `multi-get --md` no-match parity
  - nested-corpus single explicit line-suffixed qmd-target `multi-get --md` no-match parity
  - nested-corpus mixed root-plus-nested explicit-qmd-list `multi-get --md` URI-heading and caller-order parity
  - nested-corpus mixed existing-plus-missing explicit-qmd-list `multi-get --md` partial-output parity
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
  - explicit host-local score-variance tolerances for expanded-corpus `qmd evidence` (`0.01`), `aggregate registry health` (`0.01`), `memory` (`0.04`), `path and line mapping` (`0.03`), `ship cargo workspace` (`0.02`), `cargo workspace scaffold` (`0.02`), `queries` (`0.02`), `status outputs` (`0.02`), and `glossy demo` (`0.02`), plus original-fixture `line mapping` (`0.02` JSON / `2` score-percent points)
- Fresh help-surface evidence makes one remaining parity gap explicit:
  - qmd `search` still exposes `--all`, `--min-score`, `--full`, `--line-numbers`, `--explain`, `--files/--json/--csv/--md/--xml`, `-C/--candidate-limit`, `--no-rerank`, and a default limit of `5`
  - smart-query `search` now matches qmd on `-n` and `-c`, but still defaults to `10` results and still only exposes `-n/--limit`, `--json`, `-c/--collection`, and `--corpus-root`
  - qmd `multi-get` still exposes `--max-bytes` plus `--json/--csv/--md/--xml/--files`, while smart-query `multi-get` still only exposes default JSON plus `--md`

## Current focus
1. Broaden `search` parity evidence from the freshly re-baselined host baseline, now that the expanded corpus also locks `queries`, `status outputs`, `glossy demo`, and `snapshot drifts` plus the nested-path corpus also locks six more phrasing and path-formatting cases.
2. Broaden non-search parity evidence beyond the newly locked segment-glob, single-wildcard-directory, single-missing-explicit-target, and mixed-existing-plus-missing explicit-target `multi-get --md` cases, and make the remaining runnable search/multi-get help-surface gaps explicit work rather than implied debt.
3. Keep the qmd-like literal-separator glob behavior, the refreshed score tolerances, and the registry/lifecycle contracts honest while parity coverage expands.
4. Keep `main.rs` thin and only split `crates/smart-query-cli/src/tests.rs` further if future CLI unit growth makes review materially worse.

## Blocked / watch
- No immediate toolchain blocker remains.
- The full live-qmd side-by-side suite is green again on this host, but several score probes still require explicit host-local tolerances instead of pretending exact second-decimal parity.
- The newest locked search-evidence expansion was evidence-only, not a retrieval-behavior rewrite: it widened live-qmd coverage on the existing corpora without changing the current lexical ranking rules.
- The runnable implementation is still fixture/direct-scan based and does not yet have a persistent postings/vector index or real embedding/model backing.
- `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
- Live qmd still exposes `bench`, but smart-query still has no project-native benchmark harness or `benches/` tree.
- Help-surface parity is still materially incomplete on the runnable subset even after the new `-n` / `-c` aliases landed.
- Repeated positional `multi-get` args remain extra smart-query behavior, not a parity-backed qmd CLI contract.
- `SearchMode` no longer silently falls through on the lexical path, but the enum still advertises future `query` and `vsearch` modes that do not have runnable retrieval implementations yet.
- The remaining score-only watch cases are smaller probes like `health` and `matter`, plus the explicitly documented host-local variance cases on `qmd evidence`, `aggregate registry health`, `path and line mapping`, `memory`, `ship cargo workspace`, `cargo workspace scaffold`, and original-fixture `line mapping`.
- The newly closed non-search parity gaps were single explicit `qmd://...` `multi-get --md` heading behavior, single explicit missing `qmd://...` target no-match behavior, mixed existing-plus-missing explicit qmd target-list behavior, single explicit line-suffixed `qmd://...:line` no-match behavior, mixed root-plus-nested explicit qmd target-list behavior, and the old segment-glob overmatch where `nested/*.md` or `*/*.md` incorrectly pulled deeper descendants instead of treating single `*` as segment-local like live qmd.

## Next useful milestone
Turn the refreshed live-qmd `search` baseline into broader evidence-backed coverage for `search` and `multi-get --md` on trickier corpora and target shapes without regressing the newly widened expanded-corpus and nested-path query locks, the shared qmd-like glob semantics, the new missing-explicit-target behavior, the new mixed-glob-plus-explicit comma-pattern behavior, the refreshed host-local score tolerances, the new document-level multi-term full-query coverage rule, the new document-level exact-query-occurrence tie-break, or the registry/lifecycle contracts.
