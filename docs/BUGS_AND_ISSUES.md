# Bugs and Issues

## Active issues

- **Issue**: No runnable Rust project exists in `smart-query/` yet.
  - **Impact**: The testing lane cannot run `cargo fmt`, `cargo clippy`, `cargo test`, or project benchmarks, and parity claims cannot be validated.
  - **Evidence**: 2026-04-10 repo review found no `Cargo.toml`, `src/`, `crates/`, or `tests/`.
  - **Status**: open
  - **Next action**: scaffold the Cargo workspace and baseline crates, then add smoke tests immediately.

- **Issue**: The required QMD-compatible CLI surface is now documented, but still completely unimplemented.
  - **Impact**: Drop-in replacement risk for target workflows remains high until the documented command matrix exists in code and is backed by fixtures.
  - **Evidence**: Live `qmd` help exposes `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`. smart-query has no Cargo workspace or runnable CLI yet.
  - **Status**: open
  - **Next action**: scaffold the CLI crate, then implement and fixture-test the compatibility-first command matrix in phases.

- **Issue**: No parity fixtures or benchmark corpus exist.
  - **Impact**: “match or beat QMD” remains an aspiration, not a testable claim.
  - **Evidence**: No fixture files, corpus samples, benchmark harness, or side-by-side comparison tests exist in the repo as of 2026-04-10.
  - **Status**: open
  - **Next action**: add a small deterministic corpus, query fixtures, and a comparison harness against local `qmd` behavior.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
