# Prioritized TODO

## NOW
1. **Broaden `search` parity evidence beyond the locked baseline**
   - Keep the live qmd side-by-side harness green across the thirty-four expanded-corpus hit-contract queries, the twenty-nine score probes, and the six-query nested-path hit-contract corpus.
   - Add broader ordering, snippet-selection, and path-formatting cases beyond the current locked original, expanded, and nested-path corpora.
   - The previously named score-watch queries `aggregate registry health` and `snapshot drift` are now exact on the expanded corpus, while `qmd evidence` and `path and line mapping` both currently need explicit `0.01` host-local tolerances because live qmd can still wobble by a hundredth across harness contexts on this host; decide whether the remaining smaller score-only drifts such as `health` and `matter` need more calibration or only documentation, while keeping `memory` at its explicit `0.02` host-local tolerance until fresh qmd evidence stabilizes.
   - Keep the new process-wide qmd-suite lock in place, and do not re-tighten the expanded-corpus `memory` probe below `0.02` unless fresh local qmd evidence shows the current `0.81`/`0.83` host wobble is gone.
   - Preserve the current search guardrails while coverage widens: best-hit-per-document collapse, strongest-query-coverage filtering, document-level full-query coverage for multi-term searches, cross-line document coverage accumulation when one document really contains all terms, earlier-line-before-path tie-breaking, shallower-path-before-lexical-path tie-breaking when score and line ties hold, exact-form-over-canonical-only line selection within a document, document-level exact-query-occurrence tie-breaking when equal-score exact-form documents still tie, plural canonicalization, canonical-only fallback snippets, filler-connector-aware body-start fallback when no line covers the full original phrase, and the tightened score heuristic.

2. **Broaden non-search parity evidence on the expanded corpora**
   - Keep the current verification baseline honest at 96 passing tests overall (`44 + 23 + 29`) while broadening non-search parity evidence, so future review lanes do not drift back to stale 83-test continuity notes.
   - Keep the current `multi-get --md` parity cases green for globbed targets, single-segment directory globs like `qmd://<collection>/nested/*.md`, single-wildcard directory globs like `qmd://<collection>/*/*.md`, mixed glob-plus-explicit comma patterns like `qmd://<collection>/*.md,qmd://<collection>/search-playbook.md`, single explicit qmd URI targets, single explicit line-suffixed qmd URI targets, explicit qmd URI lists, nested explicit qmd URI lists that mix root and nested paths, explicit line-suffixed qmd URI lists, and recursive `qmd://<collection>/**/*.md` targets.
   - Keep the new shared `ParsedTargetReference` path green so core `get` and CLI `multi-get` no longer drift on qmd target parsing or line-suffixed target semantics.
   - Keep the new shared qmd-like glob matcher green so registered collection globs and `multi-get` target expansion both treat single `*` as segment-local instead of crossing directory separators.
   - Treat repeated positional `multi-get` args as extra smart-query behavior until or unless the CLI is narrowed to qmd's documented single-`<pattern>` contract.
   - Add broader target-shape and path-formatting coverage beyond the original fixture, four-file expanded corpus, dedicated multi-get path-shape corpus, nested single-explicit-target coverage, and nested recursive-glob corpus.
   - Keep the mixed-corpus collection-loading regression green so registered `*.md` collections still skip ignored binary files safely.
   - Decide the next ingestion and chunking boundary before widening the corpus much further.

3. **Keep registry-health and lifecycle metadata honest**
   - Keep the aggregate `registry` summary and `status` / `ls --json` lifecycle contracts covered as richer snapshot states appear.
   - Extend coverage carefully when incomplete snapshots, empty snapshots, or more mixed collection states show up.
   - Keep `collection add/list/remove/show/rename/update`, `ls`, and `status` green as the registry surface grows.

4. **Keep the CLI maintainability gains honest**
   - The oversized in-file CLI unit-test surface is now extracted into `crates/smart-query-cli/src/tests.rs`, and `crates/smart-query-cli/src/main.rs` is down to 145 lines.
   - The remaining production `main.rs` surface is mostly thin command dispatch and orchestration, so it is no longer the primary structural risk.
   - The extracted CLI unit-test surface is now isolated at 1799 lines in `crates/smart-query-cli/src/tests.rs`, while `crates/smart-query-cli/tests/qmd_side_by_side.rs` remains a separate 1490-line integration harness.
   - Keep the new `UnsupportedSearchMode` guard in place so future `query` / `vsearch` work cannot silently reuse the lexical `search` path.
   - Prefer spending the next safe builder cycles on broader `search` and `multi-get --md` parity evidence unless future CLI unit-test growth makes a command-area split inside `src/tests.rs` worthwhile.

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
- No immediate toolchain blocker remains. Rust 1.85.0 is installed via mise shims and `make check` is green on this host.
- The current runnable implementation is still fixture-corpus only. The parity evidence is broader now, but there is still no persistent index or real embedding/model backing.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- Need a project-native benchmark harness before making speed or retrieval-throughput claims against qmd's live `bench` surface.
