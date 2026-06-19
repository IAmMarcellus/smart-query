# Open Questions

## Guiding stance
- Prefer **better but different** over mimicry when qmd behavior is noisy, host-local, under-specified, or ergonomically worse.
- Preserve compatibility where migration, trust, or OpenClaw integration truly depend on it.
- Treat exact qmd matching as a tool, not the product goal.
- Do **not** require parity under the hood if the user-visible result is the same or better and performance is equal or better.
- Do **not** require parity down to decimal-level score output or exact ranking order when those details are not part of the migration-critical contract.
- Expect smart-query to improve on qmd over time; meaningful improvements will naturally create some behavioral differences.

## Migration contract

### Migration-critical
- Core search workflows should stay trustworthy during migration:
  - query execution that finds the right material
  - path / line mapping
  - snippet / excerpt grounding
  - stable result identity for downstream tooling
- The CLI / output contract should remain compatible where existing OpenMem / OpenClaw workflows actually depend on it.
- Collection/index lifecycle behavior should remain predictable enough that users can safely move from qmd without losing trust.
- Compatibility should be judged primarily on **same-or-better end results**, not on matching qmd internals.

### Explicitly allowed to diverge
- Internal retrieval mechanics:
  - lexical engine
  - vector index
  - reranker design
  - chunking / search-unit model
- Exact ranking order when qmd itself is unstable, noisy, or not clearly better.
- Decimal-level score parity, score normalization quirks, and other low-value numeric imitation.
- Legacy CLI or maintenance behavior that exists mostly because qmd happened to work that way rather than because users actually need it.

## Retrieval implementation
- Which lexical engine gives the best long-term smart-query shape after the direct-scan correctness slice: SQLite FTS, Tantivy, or another Rust-native layer?
- Which vector path should ship first if the bias is toward robust local behavior rather than maximum qmd similarity: brute-force first, HNSW, or another ANN implementation?
- What reranker default best fits a “better but different” posture: simple local default first, remote optional, or pluggable from day one?
- Should line-based hits remain the default search unit, or is it time to move toward larger grouped chunks as the more useful long-term behavior?

## Compatibility and migration
- Which parts of the qmd CLI and result contract are actually migration-critical, and which should smart-query intentionally improve rather than preserve?
- Which currently-tested parity seams are truly user-visible contract seams, and which are just evidence/debug seams that should not block replacement claims by themselves?
- Where should smart-query stop chasing qmd `search` behavior exactly and instead expose clearer semantics around `score`, `score_percent`, `raw_score`, and richer trace data?
- What persistent collection/index metadata layout best supports qmd-style workflows while still feeling like a native smart-query design rather than a qmd clone?
- How far should smart-query keep matching qmd's broader glob-target and `multi-get --md` behavior before “cleaner and more consistent” becomes the better choice?
- How broad should `cleanup` become beyond embedding-state repair/remove if the goal is a better maintenance model than qmd, not just a compatibility echo?
- How much broader side-by-side evidence is enough before claiming the project is a trustworthy replacement even when some behavior is intentionally different?

## Integration shape
- Should OpenMem start with smart-query primarily as a Rust library and treat CLI/process integration as a compatibility bridge rather than the center of the design?
- When, if ever, does daemon mode become a genuinely better product boundary instead of premature infrastructure?

## Quality and benchmarking
- What benchmark corpora and fixture mixes should define “good enough to replace qmd” if the target is better real behavior, not perfect qmd imitation?
- What exact modern Rust quality checklist should the testing/review lane enforce beyond tests, clippy, formatting, and docs so the project can justify divergence with confidence?
