# Open Questions

## Retrieval implementation
- Which lexical engine should back the MVP after the direct-scan correctness slice: SQLite FTS, Tantivy, or another Rust-native search layer?
- Which vector index path is best for the MVP: brute-force first, HNSW, or another ANN implementation?
- What reranker approach should ship first: local model, remote model, or pluggable interface with a minimal default?
- Should line-based hits remain the first search unit as the corpus grows, or should adjacent lines be grouped into larger chunks?

## Compatibility and migration
- Which parts of the QMD CLI and result contract are required for the first usable migration target?
- Should smart-query move `search --json` closer to qmd's `file` / `title` / diff-style snippet contract, or should the richer current hit shape be documented as an intentional compatibility boundary?
- What persistent collection/index metadata layout best preserves qmd-style workflows without copying qmd internals blindly?
- How strictly should smart-query align its glob-target semantics with qmd, especially around the current extra line-suffixed glob behavior?
- How much broader side-by-side evidence is enough before claiming meaningful parity outside the tiny deterministic fixture corpus?

## Integration shape
- Should OpenMem use smart-query only as a Rust library at first, or should there also be an early CLI/process adapter?
- When, if ever, should smart-query add daemon mode?

## Quality and benchmarking
- What benchmark corpora and fixtures should define “at least on par with QMD” for smart-query?
- What exact modern Rust quality checklist should the testing/review lane enforce beyond tests, clippy, formatting, and documentation quality?
