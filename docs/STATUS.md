# Status - smart-query

## Current state
- Fresh 2026-04-12 testing/review verification at 20:59 UTC finished the full stack cleanly again: `cargo fmt --all --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace --quiet && cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture && make check`; the workspace still verifies at **214 passing tests overall** (`68` CLI/unit, `113` live qmd side-by-side, `33` core).
- Fresh 20:59 UTC repo review re-measured the live maintainability counts at `main.rs` **241**, `cli.rs` **280**, `search.rs` **894**, `status.rs` **818**, `tests.rs` **2578**, and `qmd_side_by_side.rs` **4466**, and again found no project-native benchmark harness or `benches/` tree.
- Focused code review in this rerun did not uncover a smaller contained runtime fix safer than keeping the current green baseline, so the next useful step is still broader parity evidence plus benchmark-harness work rather than churn inside the already-green `search.rs` and `status.rs` paths.
- Fresh 2026-04-12 builder/testing verification at 19:54 UTC widened `multi-get` target-shape parity in `crates/smart-query-cli/tests/qmd_side_by_side.rs`, then re-ran a focused side-by-side pass plus the broader workspace checks.
- The new live-qmd target-shape/output-format coverage comes from `multi_get_single_explicit_qmd_target_outputs_match_live_qmd_contracts`, `multi_get_expanded_corpus_explicit_qmd_list_outputs_match_live_qmd_contracts`, `multi_get_segment_glob_outputs_match_live_qmd_contracts`, and `multi_get_single_wildcard_directory_glob_outputs_match_live_qmd_contracts`, which lock Markdown, JSON, CSV, XML, and files output across single explicit qmd targets, expanded-corpus explicit qmd URI lists, `qmd://<collection>/nested/*.md`, and `qmd://<collection>/*/*.md`.
- Focused verification stayed green: `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture` finished at `31 passed; 0 failed`.
- Broader verification stayed green too after the widening: the current verified live tree is now **214 passing tests overall** (`68` CLI/unit, `113` live qmd side-by-side, `33` core), and the covered-subset gap is still semantic breadth plus the missing benchmark harness rather than a new covered-surface regression.
- Fresh 19:54 UTC repo inspection still found no project-native benchmark harness or `benches/` tree, and maintainability counts now sit at `main.rs` **241**, `cli.rs` **280**, `search.rs` **894**, `status.rs` **818**, `tests.rs` **2578**, and `qmd_side_by_side.rs` **4466**.
- The current working tree also carries a small retrieval follow-through in `crates/smart-query-core/src/retrieval.rs`: `exact_multi_term_rank_bonus(...)` now adds a document-start boost for exact 3+ term phrases near the top of a document, and `lexical_search_prefers_earlier_exact_phrase_over_later_duplicate_term_row` keeps the earlier exact-row behavior locked.
- Fresh 2026-04-12 testing/review verification at 11:39 UTC also caught and fixed a real working-tree Clippy regression in `crates/smart-query-cli/tests/qmd_side_by_side.rs`: `cargo clippy --workspace --all-targets -- -D warnings` failed on `clippy::needless_borrow`, the harness call was corrected from `run_qmd_harness(&harness, ...)` to `run_qmd_harness(harness, ...)`, and the full chain then passed again.
- The same 11:39 UTC rerun also refreshed live CLI-surface evidence directly against local qmd with `qmd --help`, `qmd search --help`, `qmd multi-get --help`, `cargo run -q -p smart-query-cli -- search --help`, and `cargo run -q -p smart-query-cli -- multi-get --help`; the remaining runnable boundary is still semantic breadth plus the missing benchmark harness, not a new flag-surface regression on the covered subset.
- Fresh 2026-04-12 memory-management verification at 11:17 UTC re-ran `cargo test -p smart-query-cli --bin smart-query --quiet`, `cargo test -p smart-query-core --lib --quiet`, and `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` on the then-current working tree; all passed again before the nested-path full-output widening landed.
- Fresh 2026-04-12 testing/review work at 08:55 UTC finished the full verification stack for this lane after the shared corpus-help fix: `cargo fmt --all --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace --quiet && cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture && make check`; the full chain exited `0`.
- Fresh 2026-04-12 CLI-surface follow-through also made the shared flattened corpus flags explicit on `smart-query search --help`: `--corpus-root` and `-c/--collection` are now documented directly, with the collection help text staying honest about the current runnable subset by saying `one registered collection`.
- Fresh 2026-04-12 builder work widened the dedicated richer-full-output parity slice again: the new `fixtures/corpus-search-full/` corpus now locks human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, structured `search --full --json` / `--csv` / `--md` / `--xml`, and dedicated score-watch coverage across `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries`.
- Fresh 2026-04-12 targeted and broader verification stayed green on this host after that widening pass:
  - `cargo test -p smart-query-cli --test qmd_side_by_side richer_full_output -- --nocapture`
  - `cargo test -p smart-query-cli --bin smart-query --quiet`
  - `cargo test -p smart-query-core --lib --quiet`
  - `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`
- The earlier 06:36 UTC testing/review rerun still stands too: `cargo clippy --workspace --all-targets -- -D warnings`, the wider serial verification stack, and the contained `search --help` honesty fix all stayed green.
- The verified workspace baseline is now **214 passing tests overall** (`68` CLI/unit, `113` live qmd side-by-side, `33` core), and a fresh repo scan still found no project-native benchmark harness or `benches/` tree even though live qmd still exposes `bench`.
- The earlier richer-full-output widening was evidence-first, but the current working tree now also carries a small exact-phrase score follow-through and still keeps the same verified baseline green.
  - smart-query `search` already exposes qmd-like `--full` handling on the covered subset, with JSON returning `body` instead of `snippet` where live qmd does and CSV/Markdown/XML rendering the full document body instead of the shorter snippet path
  - the current human renderer path now deliberately preserves qmd's observed snippet-style `--full` block contract on this lexical slice instead of inventing a smart-query-only full-body human block, and the new dedicated richer-full-output corpus now locks that split across both human and structured renderers instead of leaving it inferred from the older fixtures alone
  - smart-query `search` now also accepts qmd-like `--explain`, and on the current lexical subset it preserves the same human-default plus `--json` output contracts that live qmd currently emits on this host instead of inventing smart-query-only trace payloads
  - the live qmd harness now locks those contracts directly with `search_full_json_matches_live_qmd_output_contracts`, `search_full_csv_matches_live_qmd_output_contracts`, `search_full_markdown_matches_live_qmd_output_contracts`, `search_full_xml_matches_live_qmd_output_contracts`, `search_explain_matches_live_qmd_observed_output_contracts`, `search_expanded_corpus_full_output_matches_live_qmd_contracts`, `search_expanded_corpus_full_line_numbers_match_live_qmd_contracts`, `search_expanded_corpus_explain_output_matches_live_qmd_contracts`, and the new `search_richer_full_output_corpus_*` coverage family
  - the contained follow-up also preserved qmd's observed human-vs-JSON `--line-numbers` quirks while the richer-corpus human `--full` / `--explain` evidence widened
  - the current score follow-through stays inside that same qmd-facing boundary: it nudges short exact/common two-term phrases and broader exact multi-term phrases on the qmd-like score path without changing the locked human-versus-structured `--full` renderer split or the hit-contract surface
- The production CLI surface is still small enough to review directly:
  - `crates/smart-query-cli/src/main.rs` is **241 lines**
  - `crates/smart-query-cli/src/cli.rs` is **280 lines**
  - the extracted CLI unit-test surface in `crates/smart-query-cli/src/tests.rs` is **2578 lines**
  - the separate live-qmd integration harness in `crates/smart-query-cli/tests/qmd_side_by_side.rs` is **4466 lines**
  - the next runtime maintainability watch is `crates/smart-query-cli/src/search.rs` at **894 lines** and `crates/smart-query-cli/src/status.rs` at **818 lines**
- Live qmd parity evidence currently covers:
  - `search`, `search --files`, `search --full --json`, `search --full --csv`, `search --full --md`, `search --full --xml`, `get`, `ls`, `multi-get --md`, `multi-get --csv`, `multi-get --xml`, `multi-get --files`, and `status`
  - **113** live qmd side-by-side tests
  - **58** expanded-corpus `search` hit-contract queries
  - **33** expanded-corpus score probes
  - **31** nested-path `search` hit-contract queries
  - original-fixture `search --csv`, `search --md`, and `search --xml` output contracts
  - expanded-corpus richer human `search --full`, `search --full --line-numbers`, and `search --explain` parity across `trustworthy retrieval`, `aggregate registry summaries`, `cargo workspace freeze`, and `broader query coverage`
  - dedicated richer-full-output corpus parity across `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries` for human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, structured `search --full --json` / `--csv` / `--md` / `--xml`, and the dedicated richer-corpus score-watch
  - nested-path full-output parity across `path formatting survive`, `nested path formatting visible`, `snippet anchors remain stable`, and `deeper matches path order` for human `search --full` / `--full --line-numbers` / `--explain` plus structured `search --full --json` / `--csv` / `--md` / `--xml`
  - blocky-full-output parity across `rendered bodies`, `code fence visibility`, `blockquote detail`, `appendix body visibility`, and `release notes` for human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml`
  - listy-full-output parity across `checklist items`, `ordered rollout`, `nested bullets visible`, `release readiness`, and `mapping substeps` for human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml`
  - tabley-full-output parity across `table headers visible`, `owner column stays visible`, `readiness status rows`, `mapping confidence cells`, and `release table notes` for human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml`
  - expanded-corpus and nested-path `search --files` docid/path-order parity across the full **58-query** and **31-query** search sets
  - expanded-corpus and nested-path human-default `search` block-contract parity, including qmd's `No results found.` no-hit message and the document-start location-header case where qmd omits `:1`
  - dedicated default-result-count parity for human `search`, no-`-n` `search --json`, and no-`-n` `search --files` on the six-document default-limit corpus
  - broader `multi-get` target-shape/output-format contracts for single explicit qmd targets, explicit qmd URI lists, explicit line targets, segment globs, single-wildcard directory globs, and recursive globs
  - original-fixture human-default and `--json` `search --line-numbers` parity against live qmd
  - explicit `multi-get --json`, `--csv`, `--xml`, and `--files` output-format coverage on the runnable subset
  - richer blocky/listy/tabley `multi-get` output-format coverage across `--md`, `--json`, `--csv`, `--xml`, and `--files`
  - explicit `multi-get --max-bytes` coverage across Markdown, CSV, XML, files-row, and JSON skipped-entry contracts on the original fixture corpus
  - dedicated multi-get path-shape parity for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md`
  - broader expanded-corpus inflection and phrasing coverage for `queries`, `query coverages`, `status outputs`, `status output drift`, `status output release`, `glossy demo`, `snapshot drifts`, `snapshot visible`, `aggregate registry summaries`, `trustworthy line mapping`, `cargo workspace freeze`, `memory synthesis`, `release surface`, `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`
  - broader nested-path phrasing coverage for `path format`, `path formatting survive`, `qmd style migration`, `snippet anchor`, `snippet anchors remain stable`, `nested path`, `direct hit`, `direct hits`, `direct hits remain stable`, `stable direct hits`, `deeper match`, `deeper matches`, `deeper matches remain stable`, `deeper matches path order`, `stable deeper matches`, `nested collection uri`, `qmd collection uris`, `visible in qmd collection uris`, `earlier matching line`, `earlier matching lines`, `earlier matching lines path order`, `earlier line`, `earlier lines`, and `nested path formatting visible`
  - mixed glob-plus-explicit comma-pattern `multi-get --md` no-match parity
  - nested-corpus single explicit-qmd-target `multi-get --md` heading parity
  - nested-corpus single explicit missing qmd-target `multi-get --md` no-match parity
  - nested-corpus single explicit line-suffixed qmd-target `multi-get --md` no-match parity
  - nested-corpus mixed root-plus-nested explicit-qmd-list `multi-get --md` URI-heading and caller-order parity
  - nested-corpus mixed existing-plus-missing explicit-qmd-list `multi-get --md` partial-output parity
  - shared qmd-like literal-separator glob semantics across collection-backed loads, collection scans, and `multi-get` target expansion
- Registry-backed lifecycle behavior remains live on the runnable subset:
  - `collection add/list/remove/show/rename`
  - top-level `update`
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
- The earlier expanded-corpus human slice is now joined by a dedicated richer-full-output corpus:
  - the live-qmd harness now locks expanded-corpus human `search --full`, `search --full --line-numbers`, and `search --explain` behavior across four queries plus the dedicated richer-full-output corpus across five focused queries, nine renderer/contract combinations, and a dedicated score-watch slice
  - the visible human-output difference on those probes remains the already-documented smart-query extra raw-score display in parentheses, not a snippet/body or line-numbering drift
  - the remaining gap is breadth onto additional corpora, not uncertainty about whether the richer-full-output contract is automated on this corpus
- Fresh help-surface evidence keeps the remaining parity boundary narrower and more explicit:
  - fresh serial reruns on this host compared `qmd --help`, `qmd search --help`, `qmd multi-get --help`, `cargo run -q -p smart-query-cli -- search --help`, and `cargo run -q -p smart-query-cli -- multi-get --help`
  - smart-query `search` now matches qmd on `-n`, `-c`, `--all`, `--min-score`, `-C/--candidate-limit`, `--no-rerank`, `--line-numbers`, `--json`, `--files`, `--csv`, `--md`, `--xml`, `--full`, `--explain`, the human default limit of `5`, and the observed no-`-n` `--json` / `--files` default of `20` on this host
  - the `--full` help text now also matches the verified renderer contract instead of overstating the human path: structured outputs render full-document bodies on the covered subset, while the current human renderer keeps qmd's observed snippet-style blocks
  - the current lexical path is still honest about scope: `--explain` now matches qmd's currently observed output contract on this host, but richer retrieval-trace rendering is still future work, and `-C/--candidate-limit` plus `--no-rerank` remain compatibility shims until reranking exists
  - qmd `multi-get` still exposes `--json/--csv/--md/--xml/--files`, while smart-query `multi-get` now exposes default JSON plus explicit `--json`, `--csv`, `--md`, `--xml`, `--files`, and qmd-like `--max-bytes`

## Current focus
1. Broaden `search` parity evidence from the refreshed host baseline while keeping the newly landed `search --csv`, `search --md`, `search --xml`, structured-output `search --full`, and observed-output `search --explain` contracts green.
2. Broaden the new expanded-corpus human `--full` / `--full --line-numbers` / `--explain` automated evidence, the dedicated richer-full-output corpus, the nested-path full-output slice, the blocky-full-output slice, the listy-full-output slice, and the new tabley-full-output slice onto more corpora where full-document output is more visibly distinct from snippet mode, while keeping the current richer, nested-path, block-heavy, list-heavy, and table-heavy corpora green across human-default `search`, `search --files`, and the full-output renderer family.
3. Broaden non-search parity evidence beyond the already locked `search --files`, human-default `search`, explicit `multi-get --json`, `--csv`, `--xml`, `--files`, `--max-bytes`, the new richer blocky/listy/tabley `multi-get` output-format slice, and current `multi-get --md` target-shape cases, especially on broader target-shape and stricter whole-block/path-formatting comparisons.
4. Keep the qmd-like literal-separator glob behavior, refreshed score tolerances, and registry/lifecycle contracts honest while parity coverage expands.
5. Keep `main.rs` thin and only split `crates/smart-query-cli/src/tests.rs` further if future CLI unit growth makes review materially worse.
6. Watch `search.rs` and `status.rs` for the next real runtime maintainability split, but keep parity-evidence expansion ahead of structural churn until those files become meaningfully harder to review.

## Blocked / watch
- No immediate toolchain blocker remains.
- The full live-qmd side-by-side suite is green again on this host, but several score probes still require explicit host-local tolerances instead of pretending exact second-decimal parity, and the next fuller-output evidence step is now broader non-search path-formatting or target-shape coverage rather than tighter score claims on the now-locked richer-full-output, nested-path full-output, blocky-full-output, listy-full-output, or tabley-full-output corpora.
- The current working tree is no longer evidence-only: a small exact multi-term document-start score follow-through landed alongside the table-heavy widening, but the broader live-qmd suite is still green and the next real gap is still breadth beyond the now-covered corpora rather than more blind heuristic churn on the already-covered ones.
- The runnable implementation is still fixture/direct-scan based and does not yet have a persistent postings/vector index or real embedding/model backing.
- `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
- Live qmd still exposes `bench`, but smart-query still has no project-native benchmark harness or `benches/` tree.
- Help-surface parity is still materially incomplete on the runnable subset in the broader product sense because qmd still exposes `bench` and richer retrieval-oriented semantics that smart-query does not, but the explicit runnable `search` flag gap on the covered subset is no longer `--explain` after this pass.
- Repeated positional `multi-get` args remain extra smart-query behavior, not a parity-backed qmd CLI contract.
- `SearchMode` no longer silently falls through on the lexical path, but the enum still advertises future `query` and `vsearch` modes that do not have runnable retrieval implementations yet.
- The remaining score-only watch cases are smaller probes like `health` and `matter`, plus the explicitly documented host-local variance cases on `qmd evidence`, `aggregate registry health`, `path and line mapping`, `memory`, `ship cargo workspace`, `cargo workspace scaffold`, and original-fixture `line mapping`.
- The newly closed non-search parity gaps were single explicit `qmd://...` `multi-get --md` heading behavior, single explicit missing `qmd://...` target no-match behavior, mixed existing-plus-missing explicit qmd target-list behavior, single explicit line-suffixed `qmd://...:line` no-match behavior, mixed root-plus-nested explicit qmd target-list behavior, and the old segment-glob overmatch where `nested/*.md` or `*/*.md` incorrectly pulled deeper descendants instead of treating single `*` as segment-local like live qmd.

## Next useful milestone
Turn the refreshed live-qmd baseline into broader evidence-backed coverage for `search`, `search --csv`, `search --md`, `search --xml`, `search --full`, `search --explain`, human-default `search`, `search --files`, and the remaining `multi-get` target-shape and whole-block parity paths on trickier corpora without regressing the newly widened 58-query expanded-corpus lockset, the 31-query nested-path lockset, the dedicated richer-full-output corpus locks, the nested-path full-output locks, the blocky-full-output locks, the listy-full-output locks, the new tabley-full-output locks, the no-hit/document-start human-output contracts, the shared qmd-like glob semantics, the new missing-explicit-target behavior, the new mixed-glob-plus-explicit comma-pattern behavior, the refreshed host-local score tolerances, the new document-level multi-term full-query coverage rule, the new document-level exact-query-occurrence tie-break, the new early-document exact multi-term phrase bonus, or the registry/lifecycle contracts.
