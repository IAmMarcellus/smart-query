# Prioritized TODO

## NOW
1. **Tighten `search` parity on the runnable subset**
   - `search` now defaults to qmd-like human result blocks, emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` headers/body in `--json`, and now also exposes a qmd-like `score_percent` view without hiding raw `source`, `score`, `hit_source`, and `raw_snippet` evidence.
   - The live qmd side-by-side harness now covers the trust top-hit contract, both `line mapping` hits, the current tied-hit ordering on that fixture query, and current default-output score-percent drift within a tight tolerance.
   - The next concrete `search` drift is exact score semantics on the structured path, especially how closely smart-query should mirror qmd JSON score behavior versus keeping normalized display score and raw retrieval score separate.
   - Keep the corrected line-mapping smoke fixture plus search-path, docid/title/snippet, ordering, and score-percent regressions green while this contract tightens.

2. **Deepen lifecycle and index-health metadata on top of the registry-backed `update` path**
   - `update` now persists scan summaries plus per-file metadata snapshots in `state/collections.json`.
   - Extend that snapshot layer into richer collection pattern, update-command, and index-health state for `ls` and `status`.
   - Keep `collection add/list/remove/show/rename/update`, `ls`, and `status` covered with regression tests as the registry grows.

3. **Expand parity evidence beyond the two-file fixture corpus**
   - Add broader regression fixtures for snippets, path formatting, line mapping, result ordering, and glob-style `multi-get` behavior.
   - Cover a less toy corpus before making stronger qmd-parity claims.
   - Decide the next ingestion and chunking boundary before widening the corpus much further.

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
- The current runnable implementation is still fixture-corpus only. Registry-backed lifecycle metadata is improving, but there is still no persistent index or real embedding/model backing.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
