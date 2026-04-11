# Prioritized TODO

## NOW
1. **Broaden `search` parity evidence beyond the locked baseline**
   - Keep the live qmd side-by-side harness green across the fifteen expanded-corpus hit-contract queries, the twenty-nine score probes, and the five-query nested-path hit-contract corpus.
   - Add broader ordering, snippet-selection, and path-formatting cases beyond the current locked original, expanded, and nested-path corpora.
   - The previously named score-watch queries `aggregate registry health`, `snapshot drift`, and `path and line mapping` are now exact on the expanded corpus, while `qmd evidence` currently needs an explicit `0.01` tolerance on this host because live qmd flips between `0.88` and `0.89` across harness contexts; decide whether the remaining smaller score-only drifts such as `health` and `matter` need more calibration or only documentation, while keeping `memory` at its explicit `0.02` host-local tolerance until fresh qmd evidence stabilizes.
   - Keep the new process-wide qmd-suite lock in place, and do not re-tighten the expanded-corpus `memory` probe below `0.02` unless fresh local qmd evidence shows the current `0.81`/`0.83` host wobble is gone.
   - Preserve the current search guardrails while coverage widens: best-hit-per-document collapse, strongest-query-coverage filtering, earlier-line-before-path tie-breaking, shallower-path-before-lexical-path tie-breaking when score and line ties hold, exact-form-over-canonical-only line selection within a document, plural canonicalization, canonical-only fallback snippets, filler-connector-aware body-start fallback when no line covers the full original phrase, and the tightened score heuristic.

2. **Broaden non-search parity evidence on the expanded corpora**
   - Keep the current verification baseline honest at 78 passing tests overall (`37 + 17 + 24`) while broadening non-search parity evidence, so future review lanes do not drift back to stale 77-test continuity notes.
   - Keep the current `multi-get --md` parity cases green for globbed targets, explicit qmd URI lists, explicit line-suffixed qmd URI lists, and recursive `qmd://<collection>/**/*.md` targets.
   - Keep the new shared `ParsedTargetReference` path green so core `get` and CLI `multi-get` no longer drift on qmd target parsing or line-suffixed target semantics.
   - Add broader target-shape and path-formatting coverage beyond the original fixture, four-file expanded corpus, and nested recursive-glob corpus.
   - Keep the mixed-corpus collection-loading regression green so registered `*.md` collections still skip ignored binary files safely.
   - Decide the next ingestion and chunking boundary before widening the corpus much further.

3. **Keep registry-health and lifecycle metadata honest**
   - Keep the aggregate `registry` summary and `status` / `ls --json` lifecycle contracts covered as richer snapshot states appear.
   - Extend coverage carefully when incomplete snapshots, empty snapshots, or more mixed collection states show up.
   - Keep `collection add/list/remove/show/rename/update`, `ls`, and `status` green as the registry surface grows.

4. **Keep shrinking the remaining CLI hotspot**
   - Five safe maintainability splits are now landed: `cli.rs`, `formatting.rs`, `search.rs`, `multi_get.rs`, `ls.rs`, `collection.rs`, `get.rs`, `status.rs`, and the new `corpus.rs` now hold argument, compatibility, listing, collection/update, `get`, `status`, and corpus-loading helpers.
   - Shared qmd target parsing now lives in `smart-query-core::ParsedTargetReference`, and shared corpus loading now lives in `smart-query-cli::corpus`, so the remaining concentrated hotspot is mostly command orchestration plus a very large in-file CLI test module.
   - `crates/smart-query-cli/src/main.rs` is currently at 1719 lines after the corpus-loader extraction, and the still in-file CLI unit-test surface is now the clearest next extraction target.
   - `crates/smart-query-cli/tests/qmd_side_by_side.rs` is also large at 1308 lines, but that cost is isolated test-harness code and is a lower-risk follow-up than keeping more tests inside `main.rs`.
   - Prefer moving the oversized in-file CLI test surface out of `main.rs` before broader CLI surface work lands there, then reassess whether command orchestration helpers still need the next split.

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
