# Open Questions

## Retrieval implementation
- Which lexical engine should back the MVP after the direct-scan correctness slice: SQLite FTS, Tantivy, or another Rust-native search layer?
- Which vector index path is best for the MVP: brute-force first, HNSW, or another ANN implementation?
- What reranker approach should ship first: local model, remote model, or pluggable interface with a minimal default?
- Should line-based hits remain the first search unit as the corpus grows, or should adjacent lines be grouped into larger chunks?

## Compatibility and migration
- Which parts of the QMD CLI and result contract are required for the first usable migration target?
- How closely should smart-query keep matching qmd's `search` behavior now that qmd-style `docid` / `file` / `title` / exact snippet fields plus a qmd-like normalized `score` exist, especially around the still-host-local second-decimal watch cases (`qmd evidence`, `aggregate registry health`, `memory`, `path and line mapping`, `ship cargo workspace`, `cargo workspace scaffold`, and original-fixture `line mapping`), the now-locked richer-full-output and nested-path full-output slices plus their remaining score-watch question, the newly landed but still narrowly evidenced exact-phrase score follow-through on the richer slice, and the long-term boundary between compatibility `score`, additive `score_percent`, preserved `raw_score` evidence, and any future richer trace semantics?
- What persistent collection/index metadata layout best preserves qmd-style workflows without copying qmd internals blindly?
- How far should smart-query keep matching qmd's broader glob-target and `multi-get --md` formatting behavior now that plain glob selection and line-suffixed glob no-match semantics are aligned?
- How broad should `cleanup` become beyond the current embedding-state repair/remove slice, especially around no-op, stale-state, reporting, and any future non-embedding maintenance semantics?
- How much broader side-by-side evidence is enough before claiming meaningful parity outside the tiny deterministic fixture corpus?

## Integration shape
- Should OpenMem use smart-query only as a Rust library at first, or should there also be an early CLI/process adapter?
- When, if ever, should smart-query add daemon mode?

## Quality and benchmarking
- What benchmark corpora and fixture mixes should define “at least on par with QMD” for smart-query now that the repo has a first in-repo Criterion harness but live qmd still exposes a broader CLI `bench` surface?
- What exact modern Rust quality checklist should the testing/review lane enforce beyond tests, clippy, formatting, and documentation quality?
