# Open Questions

## Retrieval implementation
- Which lexical engine should back the MVP: SQLite FTS, Tantivy, or another Rust-native search layer?
- Which vector index path is best for the MVP: brute-force first, HNSW, or another ANN implementation?
- What reranker approach should ship first: local model, remote model, or pluggable interface with a minimal default?

## Compatibility and migration
- Which parts of the QMD CLI and result contract are required for the first usable migration target?
- How much structured query support should the MVP include immediately versus later?
- How much of collections/context/update/embed behavior must exist for OpenMem integration to be credible?
- Should `get` switch to qmd-like plain-text default output immediately, or should human-output changes stay behind an explicit formatting flag until the wider parity layer settles?
- How closely should the default CLI output mimic qmd before introducing optional smart-query-native formats?
- What persistent collection/index metadata layout best preserves qmd-style workflows without copying qmd internals blindly?

## Integration shape
- Should OpenMem use smart-query only as a Rust library at first, or should there also be an early CLI/process adapter?
- When, if ever, should smart-query add daemon mode?

## Quality and benchmarking
- What benchmark corpora and fixtures should define “at least on par with QMD” for smart-query?
- What exact modern Rust quality checklist should the testing/review lane enforce beyond tests, clippy, formatting, and documentation quality?
- Should line-based hits remain the first search unit as the corpus grows, or should adjacent lines be grouped into larger chunks?
