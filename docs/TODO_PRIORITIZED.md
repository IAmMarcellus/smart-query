# Prioritized TODO

## NOW
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin/non-qmd backend.
   - Keep dreaming and existing orchestration behavior intact.
   - Document what `open-mem` will need to implement.

2. **Lock the smart-query retrieval contract**
   - Define query inputs, result outputs, score fields, and path/line snippet behavior.
   - Freeze the qmd-compatibility expectations that matter for the migration.

3. **Scaffold the Rust workspace**
   - Create crate layout for core, index, vector, rerank, formatting, and CLI.
   - Add baseline linting, formatting, and test configuration.

4. **Implement the raw-search foundation**
   - Corpus scanning
   - Chunking
   - Reliable path and line-range mapping
   - Lexical retrieval

## NEXT
1. **Implement hybrid retrieval**
   - Vector retrieval
   - Candidate merge
   - Reranking

2. **Build qmd-compatibility fixtures**
   - Capture representative QMD queries and expected behavior.
   - Add side-by-side comparison harnesses.

3. **Create the OpenMem library interface**
   - Expose clean Rust APIs for retrieval calls.
   - Avoid early process-boundary brittleness where possible.

## LATER
1. CLI breadth expansion
2. Daemon/service mode if justified
3. Broader corpus support
4. Performance tuning and packaging polish

## BLOCKED / WATCH
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
