# Prioritized TODO

## NOW
1. **Close collection-backed addressing and output-parity gaps on the runnable command subset**
   - Keep the new qmd-style URI support green for `get`, `multi-get`, search results, `ls`, and `status` when `--collection` is provided.
   - Replace the temporary `--collection` path-formatting shim with real collection metadata and lifecycle-backed addressing.
   - Narrow default-output drift for `get`, `multi-get`, `ls`, and `status`.
   - Add regression coverage for qmd URI and glob-style `multi-get` inputs.

2. **Build a side-by-side compatibility harness**
   - Expand the deterministic corpus into fixture coverage for `search`, `get`, `multi-get`, `ls`, and `status`.
   - Compare smart-query outputs against local `qmd` for target workflows.
   - Add regression snapshots for snippets, path formatting, line mapping, and output formats.

3. **Implement corpus lifecycle plumbing on top of the new loader**
   - Add collection metadata and `collection add/list/remove/show/rename` behavior.
   - Add `update` semantics for rescans.
   - Add broader corpus-scanning cases, snippet/line regression fixtures, and result-ordering tests once the ingestion/index boundary is explicit.
   - Decide whether the next chunking step stays one-line-per-hit or groups adjacent lines for wider corpora.
   - Keep path and line mapping trustworthy while broadening beyond the tiny fixture corpus.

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
- The current runnable implementation is still fixture-corpus only. There is still no persistent index or collection metadata layer.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- qmd-style URI behavior is now partially implemented via `--collection`, but metadata-backed addressing and qmd-like default outputs remain open compatibility blockers.
