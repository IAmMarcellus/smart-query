# Prioritized TODO

## NOW
1. **Broaden `search` parity evidence from the freshly re-baselined live-qmd baseline**
   - Fresh 2026-04-13 02:04 UTC builder follow-through widened the live-qmd side-by-side `search` suite again with a new footnote-heavy corpus in `fixtures/corpus-search-footnotes/`, one new `multi_get_footnotey_corpus_outputs_match_live_qmd_contracts` check, and ten new `search_footnotey_full_output_corpus_*` checks in `crates/smart-query-cli/tests/qmd_side_by_side.rs`. The new footnote-focused queries lock human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml` across `footnote labels visible`, `backreference markers`, `citation detail`, `supporting note body`, and `release footnote trail`.
   - Fresh 2026-04-13 00:39 UTC builder follow-through widened the live-qmd side-by-side `search` suite again with a new inline-formatting corpus in `fixtures/corpus-search-inline/`, one new `multi_get_inliney_corpus_outputs_match_live_qmd_contracts` check, and ten new `search_inliney_full_output_corpus_*` checks in `crates/smart-query-cli/tests/qmd_side_by_side.rs`. The new inline-focused queries lock human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml` across `bold emphasis visible`, `inline code spans`, `escaped markdown markers`, `command backticks visible`, and `strikethrough audit note`.
   - Fresh 2026-04-12 23:26 UTC builder follow-through widened the live-qmd side-by-side `search` suite again with a new headings-and-section-boundary corpus in `fixtures/corpus-search-sections/`, one new `multi_get_sectiony_corpus_outputs_match_live_qmd_contracts` check, and ten new `search_sectiony_full_output_corpus_*` checks in `crates/smart-query-cli/tests/qmd_side_by_side.rs`. The new section-focused queries lock human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, and structured `search --full --json` / `--csv` / `--md` / `--xml` across `milestone headings visible`, `decision section anchors`, `registry chapter markers`, `handoff subsection detail`, and `mapping appendix headings`.
   - Fresh verification finished cleanly on the widened tree: the focused `cargo test -p smart-query-cli --test qmd_side_by_side footnotey -- --nocapture` pass finished at `11 passed; 0 failed`, and `cargo fmt --all --check` re-passed after formatting. The last full Rust gate plus `make check` rerun is still the 01:25 UTC pre-footnotey baseline at `247` passing tests overall (`68` CLI/unit, `146` live qmd side-by-side, `33` core), while the current working tree now carries **258 tests overall** with **157** live qmd side-by-side tests pending the next full-stack rerun.
   - The newest 2026-04-13 01:25 UTC verification also made suite cost explicit: `cargo test --workspace --quiet` spent `391.30s` in the live-qmd slice and libtest emitted repeated over-60-second notices while staying green. Keep the full serial gate, but treat targeted rerun slices or sharding as a real follow-up if coverage keeps widening.
   - The locked fuller-output evidence is broader again: the earlier richer, nested-path, blocky, listy, tabley, linky, sectiony, and inliney full-output corpora now also have a footnote-heavy companion corpus. Keep that whole family green together so future `search --full` work does not silently regress emphasis markers, inline code spans, escaped punctuation, command backticks, strikethrough bodies, footnote labels, backreference markers, or supporting-note bodies while chasing other full-body cases.
   - Keep the newly landed original-fixture `search --csv`, `search --md`, and `search --xml` parity slice green too. Those modes now exist on the runnable subset and have direct live-qmd side-by-side coverage, so future search work should treat them as locked behavior rather than fresh gaps.
   - Keep the structured `search --full` slice green too. The original-fixture `search --full --json`, `search --full --csv`, `search --full --md`, and `search --full --xml` contracts stay locked on the covered subset, with structured outputs returning full-document `body` content where live qmd does while the human path stays aligned with qmd's observed snippet-style block contract instead of inventing a smart-query-only full-body block.
   - The newest sectiony and inliney hit-contract phrases are intentionally hit-focused rather than score-locked, and both corpora should stay in that same evidence-first bucket until fresh isolated local qmd evidence says score tolerances are worth tightening there.
   - Keep broadening ordering, snippet-selection, inflection, path-formatting, whole-document section-boundary evidence, inline-formatting evidence, and footnote-rendering evidence beyond the current original, expanded, nested-path, richer, blocky, listy, tabley, linky, sectiony, inliney, and footnotey corpora instead of pretending the present score envelope is exact qmd parity everywhere.
   - Keep the new process-wide qmd-suite lock in place, and do not re-tighten the named tolerance probes unless fresh isolated local qmd evidence shows the current host spread has actually narrowed.
   - Preserve the current search guardrails while coverage widens: best-hit-per-document collapse, strongest-query-coverage filtering, document-level full-query coverage for multi-term searches, cross-line document coverage accumulation when one document really contains all terms, earlier-line-before-path tie-breaking, shallower-path-before-lexical-path tie-breaking when score and line ties hold, exact-form-over-canonical-only line selection within a document, document-level exact-query-occurrence tie-breaking when equal-score exact-form documents still tie, the new early-document exact multi-term phrase bonus for 3+ term exact phrases, plural canonicalization, canonical-only fallback snippets, filler-connector-aware body-start fallback when no line covers the full original phrase, the refreshed score heuristic, and the new shared query-normalization helper boundary so retrieval and CLI score/display logic cannot drift.
2. **Broaden non-search parity evidence on the expanded corpora**
   - Fresh 2026-04-12 19:54 UTC builder work widened the non-search live-qmd surface in `crates/smart-query-cli/tests/qmd_side_by_side.rs` with four new target-shape/output-format checks: `multi_get_single_explicit_qmd_target_outputs_match_live_qmd_contracts`, `multi_get_expanded_corpus_explicit_qmd_list_outputs_match_live_qmd_contracts`, `multi_get_segment_glob_outputs_match_live_qmd_contracts`, and `multi_get_single_wildcard_directory_glob_outputs_match_live_qmd_contracts`. Those tests now lock Markdown, JSON, CSV, XML, and files parity for single explicit qmd targets, expanded-corpus explicit qmd URI lists, `qmd://<collection>/nested/*.md`, and `qmd://<collection>/*/*.md` on the covered corpora.
   - Focused and broader verification stayed green after that widening: `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_ -- --nocapture` finished at `31 passed; 0 failed`, the newer link-heavy `multi_get_linky_corpus_outputs_match_live_qmd_contracts` coverage is now part of the same live suite, and the current working tree now carries **247 tests overall** (`68 + 146 + 33`). Keep that broader baseline marked current, and do not let new non-search parity slices quietly regress the widened live-qmd `search` suite on this host.
   - Keep the new output-format parity slice green: `search --files` now matches live qmd on docid/path ordering for the original fixture corpus, the full expanded-corpus query set, and the full nested-path query set, no-`-n` `search --files` still matches the observed qmd default result count of `20` on the dedicated default-limit corpus, and `multi-get` now has explicit `--json`, `--csv`, `--xml`, plus qmd-like `--files` rows on the runnable subset.
   - Keep the new `multi-get --max-bytes` slice green: default qmd-like `10240`-byte behavior now exists on the runnable subset, oversized entries stay in-order as skipped results instead of disappearing, Markdown keeps qmd-like skip callouts without inventing extra title blocks, `--files` adds qmd-like `,[SKIPPED]` rows, `--json` keeps qmd-like skipped-entry titles/reasons, `--csv` keeps qmd-like `context`/`skipped`/`body` rows, and `--xml` keeps qmd-like `<skipped>true</skipped>` plus `<reason>` blocks.
   - Keep the current `multi-get --md` parity cases green for globbed targets, single-segment directory globs like `qmd://<collection>/nested/*.md`, single-wildcard directory globs like `qmd://<collection>/*/*.md`, mixed glob-plus-explicit comma patterns like `qmd://<collection>/*.md,qmd://<collection>/search-playbook.md`, single explicit qmd URI targets, single explicit missing qmd URI targets, single explicit line-suffixed qmd URI targets, explicit qmd URI lists, mixed existing-plus-missing explicit qmd URI lists, nested explicit qmd URI lists that mix root and nested paths, explicit line-suffixed qmd URI lists, and recursive `qmd://<collection>/**/*.md` targets.
   - Keep the new shared `ParsedTargetReference` path green so core `get` and CLI `multi-get` no longer drift on qmd target parsing or line-suffixed target semantics.
   - Keep the new shared qmd-like glob matcher green so registered collection globs and `multi-get` target expansion both treat single `*` as segment-local instead of crossing directory separators.
   - Treat repeated positional `multi-get` args as extra smart-query behavior until or unless the CLI is narrowed to qmd's documented single-`<pattern>` contract.
   - Keep the newer qmd-like `-n`, `-c`, `--all`, `--min-score`, `--line-numbers`, `--csv`, `--md`, `--xml`, `--full`, `--explain`, `-C/--candidate-limit`, and `--no-rerank` search flags plus the default-limit behavior green on the runnable subset, and keep the shim-vs-real-behavior boundary honest: `--all`, `--min-score`, `--line-numbers`, `--csv`, `--md`, `--xml`, the current structured `--full` path, the automated expanded-corpus human `--full` / `--full --line-numbers` slice, and the current observed-output `--explain` contract now have live-covered behavior on the covered subset, while `-C/--candidate-limit` and `--no-rerank` are accepted compatibility shims until reranking exists and richer retrieval-trace rendering is still future work.
   - Keep the CLI help/docs aligned with that split `--full` contract too: structured outputs are the full-body path on the covered subset, while the current human renderer intentionally preserves qmd's observed snippet-style blocks.
   - Add broader target-shape and path-formatting coverage beyond the original fixture, four-file expanded corpus, dedicated multi-get path-shape corpus, nested single-explicit-target coverage, and nested recursive-glob corpus.
   - Keep the mixed-corpus collection-loading regression green so registered `*.md` collections still skip ignored binary files safely.
   - Decide the next ingestion and chunking boundary before widening the corpus much further.

3. **Keep registry-health and lifecycle metadata honest**
   - Keep the aggregate `registry` summary and `status` / `ls --json` lifecycle contracts covered as richer snapshot states appear.
   - Extend coverage carefully when incomplete snapshots, empty snapshots, or more mixed collection states show up.
   - Keep the durable CLI-surface docs honest too: the runnable lifecycle surface is `collection add/list/remove/show/rename` plus top-level `update`, not `collection update`.
   - Keep `collection add/list/remove/show/rename`, top-level `update`, `ls`, and `status` green as the registry surface grows.

4. **Keep the CLI maintainability gains honest**
   - The oversized in-file CLI unit-test surface is now extracted into `crates/smart-query-cli/src/tests.rs`, and `crates/smart-query-cli/src/main.rs` is still only 241 lines even after the latest `search --full` follow-through.
   - The remaining production `main.rs` surface is mostly thin command dispatch and orchestration, so it is no longer the primary structural risk.
   - The extracted CLI unit-test surface is now isolated at 2578 lines in `crates/smart-query-cli/src/tests.rs`, while `crates/smart-query-cli/tests/qmd_side_by_side.rs` remains a separate 5207-line integration harness.
   - The next runtime maintainability watch is `crates/smart-query-cli/src/search.rs` at 894 lines and `crates/smart-query-cli/src/status.rs` at 818 lines, so future structural cleanup should target those modules before `main.rs`.
   - Keep the new `UnsupportedSearchMode` guard in place so future `query` / `vsearch` work cannot silently reuse the lexical `search` path.
   - Prefer spending the next safe builder cycles on broader `search` and `multi-get --md` parity evidence unless future CLI unit-test growth or those larger runtime modules make a focused command-area split clearly worthwhile.

## NEXT
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin, non-qmd backend.
   - Keep dreaming and existing orchestration behavior intact.
   - Document what `open-mem` will need to implement.

2. **Implement hybrid retrieval**
   - Vector retrieval
   - Candidate merge
   - Reranking

3. **Create the OpenMem library interface**
   - Expose clean Rust APIs for retrieval calls.
   - Avoid early process-boundary brittleness where possible.

## LATER
1. CLI breadth expansion beyond the MVP parity set
2. Daemon/service mode if justified
3. Broader corpus support
4. Performance tuning and packaging polish

## BLOCKED / WATCH
- No immediate toolchain blocker remains. Rust 1.85.0 is installed via mise shims and `make check` is green on this host after the fresh search rebaseline.
- The current runnable implementation is still fixture-corpus only. The parity evidence is broader now, but there is still no persistent index or real embedding/model backing.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- Need a project-native benchmark harness before making speed or retrieval-throughput claims against qmd's live `bench` surface.
- The current full live-qmd verification slice now takes about `391s` for `146` tests, so review cadence may need targeted rerun slices or sharding even if correctness coverage stays unchanged.
