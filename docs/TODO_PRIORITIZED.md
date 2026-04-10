# Prioritized TODO

## NOW
1. **Close the remaining output and lifecycle-metadata parity gaps on the runnable command subset**
   - `get`, `ls`, and `status` now default to human-first output, with `--json` kept as the explicit structured-output escape hatch where implemented.
   - Narrow the remaining human-output drift for `multi-get --md` and the remaining metadata drift in `status`, especially collection health, persistent-index state, and future model/device placeholders.
   - Keep qmd URI resolution, qmd-like `ls`, human-readable `status`, and glob-style `multi-get` target expansion green with explicit regression coverage.
   - Decide how closely `multi-get` should mirror qmd's bare-file-heading Markdown output for glob targets versus keeping qmd URIs visible in smart-query output.

2. **Build a side-by-side compatibility harness**
   - Expand the deterministic corpus into fixture coverage for `search`, `get`, `multi-get`, `ls`, and `status`.
   - Compare smart-query outputs against local `qmd` for target workflows.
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
- qmd-style URI behavior is now metadata-backed for registered collections, `get`, `ls`, and `status` now default to human-readable output more like qmd, and glob-style `multi-get` target selection now works on the runnable subset, but richer `multi-get` Markdown parity plus deeper `status` lifecycle/index metadata remain open compatibility blockers.
