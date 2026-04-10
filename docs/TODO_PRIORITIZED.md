# Prioritized TODO

## NOW
1. **Close the remaining output-parity gaps on the runnable command subset**
   - Keep the new metadata-backed qmd URI support green for `get`, `multi-get`, search results, `ls`, and `status`.
   - Narrow default-output drift for `get`, `multi-get`, `ls`, and `status`.
   - Add regression coverage for qmd URI and glob-style `multi-get` inputs.
   - Decide whether `get` should flip to qmd-like plain-text default output now or behind an explicit formatting flag.

2. **Build a side-by-side compatibility harness**
   - Expand the deterministic corpus into fixture coverage for `search`, `get`, `multi-get`, `ls`, and `status`.
   - Compare smart-query outputs against local `qmd` for target workflows.
   - Add regression snapshots for snippets, path formatting, line mapping, and output formats.

3. **Implement corpus lifecycle plumbing on top of the new collection registry**
   - Add `update` semantics for rescans.
   - Extend collection metadata with file/index state that can support richer `ls` and `status` output.
   - Keep `collection add/list/remove/show/rename` covered with regression tests as the registry grows.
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
- The current runnable implementation is still fixture-corpus only. The new collection registry is real, but there is still no persistent index or richer file metadata layer.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
- qmd-style URI behavior is now metadata-backed for registered collections, but qmd-like default outputs, glob-style `multi-get`, and richer lifecycle/status parity remain open compatibility blockers.
