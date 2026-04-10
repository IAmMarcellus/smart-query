# Prioritized TODO

## NOW
1. **Close the remaining output and lifecycle-metadata parity gaps on the runnable command subset**
   - `get`, `ls`, and `status` now default to human-first output, with `--json` kept as the explicit structured-output escape hatch where implemented.
   - `multi-get --md` now emits qmd-like bare file headings, title blocks, fenced snippets, and truncation notices on the runnable subset.
   - A live qmd side-by-side harness now locks key fixture-corpus contracts for `multi-get --md` and `status`.
   - Narrow the remaining metadata drift in `status`, especially moving from placeholder collection health / index / model / device fields toward real lifecycle-backed values.
   - Keep qmd URI resolution, qmd-like `ls`, human-readable `status`, qmd-like `multi-get --md`, glob-style `multi-get` target expansion, and the new live qmd comparison coverage green with explicit regression tests.

2. **Build out the side-by-side compatibility harness**
   - Expand the deterministic corpus into fixture coverage for `search`, `get`, `multi-get`, `ls`, and `status`.
   - Extend the new live qmd comparison tests beyond `multi-get --md` and `status` into `search`, `get`, and `ls` target workflows.
   - Add regression snapshots for snippets, path formatting, line mapping, output formats, and glob-style `multi-get` behavior.

3. **Implement corpus lifecycle plumbing on top of the new collection registry**
   - Add `update` semantics for rescans.
   - Extend collection metadata with file/index state that can support richer `ls` and `status` output.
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
- The current runnable implementation is still fixture-corpus only. The new collection registry is real, but there is still no persistent index or richer file metadata layer.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- qmd-style URI behavior is now metadata-backed for registered collections, `get`, `ls`, and `status` now default to human-readable output more like qmd, `multi-get --md` is now much closer to qmd's bare-file-heading/title/truncation contract, glob-style `multi-get` target selection now works on the runnable subset, and live qmd side-by-side tests now cover `multi-get --md` plus `status` section contracts, but deeper `status` lifecycle/index metadata and broader comparison coverage remain open blockers.
