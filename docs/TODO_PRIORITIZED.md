# Prioritized TODO

## NOW
1. **Run and harden the scaffolded Rust workspace**
   - Restore a working Rust toolchain on the host so `cargo` and `rustc` are on PATH.
   - Run `make fmt-check`, `make clippy`, and `make test`.
   - Fix any compile, lint, or test issues in the initial scaffold before layering more functionality on top.

2. **Freeze the QMD compatibility matrix from live baseline evidence**
   - Decide which QMD commands are MVP-critical: `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup`.
   - Decide whether `mcp` and `bench` are MVP items or clearly documented follow-up phases.
   - Lock the result contract for path, line range, snippet, score, and output modes now that the CLI surface and raw-hit types exist in code.

3. **Build compatibility fixtures and a benchmark corpus**
   - Expand the new tiny deterministic corpus into fixture coverage for `search`, `get`, and `multi-get`.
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
- Live verification is blocked on this host until a Rust toolchain is available on PATH.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
