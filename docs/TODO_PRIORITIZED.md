# Prioritized TODO

## NOW
1. **Expand the first runnable raw-search slice beyond the tiny deterministic corpus**
   - Keep the new fixture-backed `search` / `get` / `multi-get` / `ls` / `status` path green.
   - Add broader corpus-scanning cases, snippet/line regression fixtures, and result-ordering tests.
   - Decide whether the next chunking step stays one-line-per-hit or groups adjacent lines for wider corpora.

2. **Freeze the MVP QMD compatibility matrix from live baseline evidence**
   - Lock MVP-critical commands: `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup`.
   - Explicitly defer `mcp` and `bench` to follow-up phases.
   - Document the current partial implementation clearly: `search`, `get`, `multi-get`, `ls`, and `status` now run on fixture corpora; the rest are still scaffold stubs.

3. **Build a side-by-side compatibility harness**
   - Expand the deterministic corpus into fixture coverage for `search`, `get`, `multi-get`, `ls`, and `status`.
   - Compare smart-query outputs against local `qmd` for target workflows.
   - Add regression snapshots for snippets, path formatting, and line mapping.

4. **Implement corpus lifecycle plumbing on top of the new loader**
   - Add collection metadata and `collection add/list/remove/show/rename` behavior.
   - Add `update` semantics for rescans.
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
- The current runnable implementation is fixture-corpus only. There is still no persistent index or collection metadata layer.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
