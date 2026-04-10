# Prioritized TODO

## NOW
1. **Scaffold the Rust workspace and quality gates**
   - Add the root Cargo workspace and initial crate layout.
   - Add `src/` or `crates/` plus `tests/` so the project is actually runnable.
   - Pin the toolchain/MSRV and baseline `fmt`/`clippy`/`test` commands.

2. **Freeze the QMD compatibility matrix from live baseline evidence**
   - Decide which QMD commands are MVP-critical: `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup`.
   - Decide whether `mcp` and `bench` are MVP items or clearly documented follow-up phases.
   - Lock the result contract for path, line range, snippet, score, and output modes.

3. **Build compatibility fixtures and a benchmark corpus**
   - Create a tiny deterministic corpus for smoke tests.
   - Add side-by-side checks against local `qmd` for target workflows.
   - Add regression snapshots for snippets and line mapping.

4. **Implement the raw-search foundation**
   - Corpus scanning
   - Chunking
   - Reliable path and line-range mapping
   - Lexical retrieval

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
- Meaningful testing-lane progress is blocked until smart-query has a Cargo workspace and runnable commands.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
