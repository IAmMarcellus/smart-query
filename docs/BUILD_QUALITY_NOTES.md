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
- The repository now has a real Cargo workspace scaffold with a core crate, CLI crate, deterministic fixtures, and repeatable quality-gate commands.
- The initial code establishes typed result contracts and line-mapping helpers, which is the right foundation for trusted path/line/snippet behavior.
- Rust 1.85.0 is now available on this host through mise shims, and `make check` passes.
- The codebase now has a first runnable retrieval slice: recursive document loading, deterministic lexical search, direct document slicing, and runnable CLI handlers for `search`, `get`, `multi-get`, `ls`, and `status`.
- The current lexical implementation is intentionally simple and line-based. That is acceptable for a first trust-building slice, but it is not yet enough for wider parity claims.
- Parity claims remain incomplete because there is still no side-by-side qmd harness, no broader corpus coverage, no collection metadata, and no benchmark harness.

## Standards to add before implementation lands further
- Add a side-by-side qmd comparison harness on top of the new fixture corpus.
- Expand regression fixtures for snippet formatting, path mapping, and line-range mapping before implementing hybrid retrieval.
- Add collection/update tests as soon as metadata exists so lifecycle behavior does not drift.
- Use structured logging/tracing and typed error boundaries from the start so CLI and library integration remain debuggable.
- Consider property-based tests for chunk and line mapping, because those invariants are easy to get subtly wrong.
- Decide early whether to keep one-line hits as the first searchable unit or move to grouped chunks for better ranking on broader corpora.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, and repeatable gates.
