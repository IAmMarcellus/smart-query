# Prioritized TODO

## NOW
1. **Broaden `search` parity evidence from the freshly re-baselined live-qmd baseline**
   - Fresh 2026-04-12 13:23 UTC testing/review verification completed the full lane cleanly, refreshed `qmd --help` / `qmd search --help` / `qmd multi-get --help` / `qmd bench --help` against `smart-query` help output, and kept the verified baseline at **174 passing tests overall** (`68` CLI/unit, `74` live qmd side-by-side, `32` core). The immediate parity gap is still broader semantic coverage plus the still-missing benchmark harness, not a new covered-subset help regression.
   - The live qmd side-by-side `search` suite is still green on this host after the fresh 2026-04-12 12:17 UTC builder widening pass. This run added seven nested-path full-output side-by-side tests in `crates/smart-query-cli/tests/qmd_side_by_side.rs`, then re-passed `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace --quiet`, `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`, and `make check`.
   - The locked evidence is broader again: **58** expanded-corpus hit-contract queries, **33** expanded-corpus score probes, **31** nested-path hit-contract queries, the earlier four-query expanded-corpus human `search --full` / `--full --line-numbers` / `--explain` slice, the dedicated richer-full-output corpus covering human `search --full` / `--full --line-numbers` / `--explain` plus structured `search --full --json` / `--csv` / `--md` / `--xml` across five focused queries, and now a nested-path full-output slice that locks human `search --full` / `--full --line-numbers` / `--explain` plus structured `search --full --json` / `--csv` / `--md` / `--xml` across `path formatting survive`, `nested path formatting visible`, `snippet anchors remain stable`, and `deeper matches path order`. Full `search --files` docid/path-order parity remains locked across the expanded and nested query sets, and live-qmd human-default `search` block-contract coverage on the expanded and nested corpora still includes qmd's literal `No results found.` message and the document-start header case where qmd omits a synthetic `:1` suffix.
   - Keep the newly landed original-fixture `search --csv`, `search --md`, and `search --xml` parity slice green too. Those modes now exist on the runnable subset and have direct live-qmd side-by-side coverage, so future search work should treat them as locked behavior rather than fresh gaps.
   - Keep the structured `search --full` slice green too. The original-fixture `search --full --json`, `search --full --csv`, `search --full --md`, and `search --full --xml` contracts stay locked on the covered subset, with structured outputs returning full-document `body` content where live qmd does while the human path stays aligned with qmd's observed snippet-style block contract instead of inventing a smart-query-only full-body block. The dedicated richer-full-output corpus is broader now: `search_richer_full_output_corpus_default_output_matches_live_qmd_contracts`, `search_richer_full_output_corpus_files_match_live_qmd_output_contracts`, `search_richer_full_output_corpus_full_output_matches_live_qmd_contracts`, `search_richer_full_output_corpus_full_line_numbers_match_live_qmd_contracts`, `search_richer_full_output_corpus_explain_output_matches_live_qmd_contracts`, `search_richer_full_output_corpus_full_json_matches_live_qmd_contracts`, `search_richer_full_output_corpus_full_csv_matches_live_qmd_contracts`, `search_richer_full_output_corpus_full_markdown_matches_live_qmd_contracts`, `search_richer_full_output_corpus_full_xml_matches_live_qmd_contracts`, and `search_richer_full_output_corpus_scores_stay_within_live_qmd_tolerance` now lock `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries` against live qmd across human-default output, `search --files`, the full-output renderer family, and dedicated score-watch. The next safe move is now another visibly distinct fuller-output corpus or a broader non-search path-formatting slice, not more heuristic churn on the already-locked richer or nested-path full-output corpora.
   - The newest widened hit-contract phrases are intentionally hit-focused rather than score-locked: expanded-corpus additions now include `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`, while nested-path additions now include `path formatting survive`, `qmd style migration`, `snippet anchors remain stable`, `nested path formatting visible`, `direct hits remain stable`, `deeper matches remain stable`, `deeper matches path order`, `visible in qmd collection uris`, and `earlier matching lines path order`.
   - Keep the current host-local score-watch tolerances honest while widening evidence: expanded-corpus `qmd evidence` at `0.01`, `aggregate registry health` at `0.01`, `memory` at `0.04`, `path and line mapping` at `0.03`, `ship cargo workspace` at `0.02`, `cargo workspace scaffold` at `0.02`, `queries` at `0.02`, `status outputs` at `0.02`, `glossy demo` at `0.02`, and original-fixture `line mapping` at `0.02` / `2` score-percent points.
   - Keep broadening ordering, snippet-selection, inflection, and path-formatting evidence beyond the current original, expanded, and nested-path corpora instead of pretending the present score envelope is exact qmd parity everywhere; the new phrase additions were probed live and still belong in hit-contract coverage rather than freshly tightened score locks.
   - Keep the new process-wide qmd-suite lock in place, and do not re-tighten the named tolerance probes unless fresh isolated local qmd evidence shows the current host spread has actually narrowed.
   - Preserve the current search guardrails while coverage widens: best-hit-per-document collapse, strongest-query-coverage filtering, document-level full-query coverage for multi-term searches, cross-line document coverage accumulation when one document really contains all terms, earlier-line-before-path tie-breaking, shallower-path-before-lexical-path tie-breaking when score and line ties hold, exact-form-over-canonical-only line selection within a document, document-level exact-query-occurrence tie-breaking when equal-score exact-form documents still tie, plural canonicalization, canonical-only fallback snippets, filler-connector-aware body-start fallback when no line covers the full original phrase, the refreshed score heuristic, and the new shared query-normalization helper boundary so retrieval and CLI score/display logic cannot drift.

2. **Broaden non-search parity evidence on the expanded corpora**
   - Keep the new 174-test verified baseline marked as current, and do not let new non-search parity slices quietly regress the freshly widened live-qmd `search` suite on this host after the nested-path full-output widening rerun plus the clean broader verification stack (`cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace --quiet`, `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`, and `make check`).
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
   - The extracted CLI unit-test surface is now isolated at 2578 lines in `crates/smart-query-cli/src/tests.rs`, while `crates/smart-query-cli/tests/qmd_side_by_side.rs` remains a separate 3563-line integration harness.
   - The next runtime maintainability watch is `crates/smart-query-cli/src/search.rs` at 897 lines and `crates/smart-query-cli/src/status.rs` at 818 lines, so future structural cleanup should target those modules before `main.rs`.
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
