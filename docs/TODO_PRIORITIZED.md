# Prioritized TODO

## NOW
1. **Deepen lifecycle and index-health metadata on top of the registry-backed `update` path**
  - Registered collections now store a real `glob` scope, `update` honors it, and collection-backed command loads now honor it too so snapshot metadata and live command behavior stay aligned.
  - `status` now surfaces collection `glob`, derived `update_command`, `metadata_source`, and clearer snapshot health/state labels; `ls --json` now exposes `metadata_source`, `collection_glob`, and `last_scanned_at` for snapshot-backed rows.
  - `status --collection <name>` now compares the saved snapshot against the live filesystem, promotes index state from the old generic `metadata snapshot only` label into `metadata snapshot current` vs `metadata snapshot stale`, and exposes freshness counts plus drift-aware lifecycle text. `ls --json` now exposes per-file freshness state and snapshot-vs-live metadata when a registry snapshot exists.
  - Whole-registry `status` now also performs live freshness checks for every registered collection with saved snapshot metadata, including root-missing or unreadable-path failures on non-selected collections.
  - The next concrete metadata gap is turning those new per-collection whole-registry signals into a stronger aggregate registry/index-health summary and JSON contract instead of only repeating them inside collection blocks.
  - Keep `collection add/list/remove/show/rename/update`, `ls`, and `status` covered with regression tests as the registry grows.

2. **Tighten `search` parity on the runnable subset**
   - `search` now defaults to qmd-like human result blocks, emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` headers/body in `--json`, and now exposes a qmd-like normalized JSON `score` while preserving trust/debug fields as `raw_score`, `source`, `hit_source`, `raw_snippet`, and `score_percent`.
   - The live qmd side-by-side harness now covers the trust top-hit contract, both `line mapping` hits, the current tied-hit ordering on that fixture query, default-output score-percent drift within a tight tolerance, and JSON score drift within 0.01 on the current fixture corpus.
   - The next concrete `search` drift is broader-query coverage plus any remaining second-decimal stability drift versus live qmd.
   - Keep the corrected line-mapping smoke fixture plus search-path, docid/title/snippet, ordering, default-score-percent, and JSON-score regressions green while this contract tightens.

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
