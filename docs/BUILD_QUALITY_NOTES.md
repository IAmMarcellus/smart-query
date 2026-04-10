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
- The CLI compatibility surface is now frozen in code for the MVP commands, but every handler is still a scaffold stub.
- Parity claims remain untestable end to end because there is still no retrieval engine, no side-by-side qmd harness, and no benchmark harness.
- Live cargo verification is currently blocked because the host does not have `rustc` or `cargo` on PATH.

## Standards to add before implementation lands
- Add a side-by-side qmd comparison harness on top of the new fixture corpus.
- Decide early whether to use `cargo-nextest` and `criterion`, or document the chosen alternatives, so test and benchmark commands stabilize quickly.
- Add regression fixtures for snippet formatting, path mapping, and line-range mapping before implementing hybrid retrieval.
- Use structured logging/tracing and typed error boundaries from the start so CLI and library integration remain debuggable.
- Consider property-based tests for chunk and line mapping, because those invariants are easy to get subtly wrong.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, and repeatable gates.
