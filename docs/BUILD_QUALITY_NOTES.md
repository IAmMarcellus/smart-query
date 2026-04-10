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
- The repository is still documentation only. Missing `Cargo.toml`, `src/`, `crates/`, and `tests/` means there is nothing to run through `cargo fmt`, `clippy`, tests, or benchmarks yet.
- The CLI compatibility surface needed to be expanded this run to match live QMD expectations. The docs now reflect a compatibility-first command matrix, but the entire surface is still unimplemented.
- Parity claims are currently untestable because there is no compatibility corpus, no fixture-driven comparison harness, and no benchmark harness in the repo.
- The first quality milestone should be infrastructure, not optimization: workspace scaffold, pinned toolchain/MSRV, deterministic fixtures, and repeatable quality gates.

## Standards to add before implementation lands
- Add a root Cargo workspace manifest and initial crate layout.
- Pin a Rust toolchain or MSRV explicitly so CI and local runs are deterministic.
- Add baseline commands that must stay green: `cargo fmt --check`, `cargo clippy --workspace --all-targets -- -D warnings`, and `cargo test --workspace`.
- Decide early whether to use `cargo-nextest` and `criterion`, or document the chosen alternatives, so test and benchmark commands stabilize quickly.
- Add regression fixtures for snippet formatting, path mapping, and line-range mapping before implementing hybrid retrieval.
- Use structured logging/tracing and typed error boundaries from the start so CLI and library integration remain debuggable.
- Consider property-based tests for chunk and line mapping, because those invariants are easy to get subtly wrong.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, and repeatable gates.
