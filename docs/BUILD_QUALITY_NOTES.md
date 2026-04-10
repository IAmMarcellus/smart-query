# Build Quality Notes

This file stores implementation guidance, quality notes, and review findings for smart-query.

## Baseline standards
- Prefer clear Rust module boundaries over clever abstractions.
- Keep unsafe code out unless there is a very strong, benchmarked need.
- Use `cargo fmt`, `clippy`, and tests as baseline gates.
- Favor explicit types and data structures where they improve readability and debuggability.
- Keep path, offset, and line-mapping logic heavily tested.

## Modern Rust expectations
- idiomatic error handling with well-typed errors
- minimal global mutable state
- clear ownership boundaries between scanning, indexing, search, and formatting layers
- reproducible tests and fixtures
- benchmark-backed performance claims
- compatibility behavior covered by regression tests

## Review priorities
1. retrieval quality
2. snippet/path/line correctness
3. compatibility with target QMD workflows
4. maintainable crate boundaries
5. performance and startup characteristics

## 2026-04-10 review findings
- The repository has a clean small-workspace shape: `smart-query-core` owns corpus/result/retrieval logic and `smart-query-cli` stays thin.
- `make check` is green after this run.
- The test count is now 16 passing tests after adding collection-registry coverage in both core and CLI.
- The latest compatibility slice stayed well-contained: the new collection registry lives in `smart-query-core`, while the CLI resolves qmd-style addressing through stored collection metadata instead of a formatting-only shim.
- The collection registry should stay the source of truth for future lifecycle/file-state work too. Output-polish changes should not sneak collection behavior back into transient CLI-only flags.
- Typed errors and line-mapping helpers remain the strongest part of the current implementation. That is still the right trust-first foundation.
- Fresh smart-query smoke checks show the biggest remaining quality risk is no longer raw URI parsing, and it is no longer `get` default formatting. It is the remaining `multi-get` / `ls` / `status` output drift plus the still-thin lifecycle/index metadata versus qmd.
- The new `get --json` flag is a good compatibility compromise: human defaults now track qmd more closely, while explicit structured output remains available for tests and automation.
- `load_text_documents` still eagerly walks and reads every file as UTF-8 text on every command. That is acceptable for the tiny fixture corpus, but it is not a modern production retrieval architecture for mixed or larger corpora.
- The lexical engine is still a direct line-by-line scan with simple term scoring. That is fine for a first correctness slice, but not enough for wider ranking or performance claims.
- `SearchRequest.mode` exists in the public core API, but the current lexical path does not use it meaningfully yet. That is not a bug by itself, but it is a sign the public contract is ahead of the implemented behavior.
- There is still no benchmark harness, so any performance or retrieval-quality claims beyond the tiny corpus would be premature.

## Standards to add before implementation lands further
- Add CLI integration tests that lock qmd-style addressing and output behavior, not just core helper behavior.
- Add side-by-side comparison fixtures against local qmd for `search`, `get`, `multi-get`, `ls`, and `status`.
- Add collection/update tests as soon as metadata exists so lifecycle behavior does not drift.
- Introduce an indexed/metadata-backed corpus boundary before widening the corpus much further.
- Decide early whether one-line hits remain the right search unit or whether adjacent lines should be grouped into chunks for better ranking.
- Add a benchmark harness before making any “fast” or “beats qmd” claims.
- Consider property-based tests for line and snippet boundaries, because those invariants are easy to get subtly wrong.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, repeatable gates, and side-by-side evidence.
- A green `clippy` run matters, but it is not enough. For this project, interface compatibility and retrieval trust are the real quality bar.
