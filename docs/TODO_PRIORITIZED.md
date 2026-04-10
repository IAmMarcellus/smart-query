# Prioritized TODO

## NOW
1. **Build out the side-by-side compatibility harness beyond the two-file corpus**
   - Live qmd side-by-side tests now cover `search`, `get`, `ls`, `multi-get --md`, and `status` on the deterministic fixture corpus.
   - Tighten `search` parity from top-hit path / first-evidence-line coverage into full title-and-snippet-output parity, or document the divergence as intentional if smart-query keeps a different JSON contract.
   - Add broader regression snapshots for snippets, path formatting, line mapping, output formats, and glob-style `multi-get` behavior across a less toy corpus.

2. **Deepen lifecycle and metadata parity on top of the new collection registry + update path**
   - `update` now rescans one or all registered collections and persists scan summaries into `state/collections.json`.
   - `status` now uses registry-backed scan summaries for collection file/line/update metadata, with a live-scan fallback when a selected collection has not been updated yet.
   - `update` now also persists per-file metadata snapshots including collection-relative path, byte size, line count, modified time, and extracted title.
   - `ls` and `status --json` now consume that persisted per-file metadata when a selected collection has an updated registry snapshot.
   - Extend the new per-file metadata from scan snapshots into richer index/health state that can support stronger `ls` and `status` parity.
   - Keep the new lifecycle path covered with regression tests so `collection add/list/remove/show/rename/update` stays green as metadata grows.

3. **Close the remaining output and lifecycle-metadata parity gaps on the runnable command subset**
   - `get`, `ls`, and `status` now default to human-first output, with `--json` kept as the explicit structured-output escape hatch where implemented.
   - `multi-get --md` now emits qmd-like bare file headings, title blocks, fenced snippets, and truncation notices on the runnable subset.
   - A live qmd side-by-side harness now locks fixture-corpus contracts for `search`, `get`, `ls`, `multi-get --md`, and `status`.
   - Narrow the remaining drift in `search` JSON/title/snippet shape and in `status`, especially around persistent index semantics and the still-honest model/device placeholders.
   - Keep `collection add/list/remove/show/rename/update` covered with regression tests as the registry grows.
   - Define the next ingestion/index boundary, then add broader corpus-scanning, snippet/line, and result-ordering regression fixtures.
   - Decide whether the next chunking step stays one-line-per-hit or groups adjacent lines for wider corpora while keeping path and line mapping trustworthy.

## NEXT
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin/non-qmd backend.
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
- The current runnable implementation is still fixture-corpus only. The new collection registry plus `update` scan summaries now include persisted per-file metadata, but there is still no persistent index or richer health/model backing.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- qmd-style URI behavior is now metadata-backed for registered collections, `get`, `ls`, and `status` now default to human-readable output more like qmd, `multi-get --md` is now much closer to qmd's bare-file-heading/title/truncation contract, `update` now persists registry-backed scan summaries plus per-file metadata, `ls`/`status` can read that persisted file metadata, glob-style `multi-get` target selection now works on the runnable subset, and live qmd side-by-side tests now cover `multi-get --md` plus `status` section contracts, but broader comparison coverage plus richer persistent index/model metadata remain open blockers.
