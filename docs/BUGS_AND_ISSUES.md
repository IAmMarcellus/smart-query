# Bugs and Issues

## Tracked issues

- **Issue**: No runnable Rust project exists in `smart-query/` yet.
  - **Impact**: This is no longer the main blocker. The repo now has a Cargo workspace scaffold, but the quality gates still cannot be exercised on this host.
  - **Evidence**: Resolved by the 2026-04-10 scaffold run that added `Cargo.toml`, `crates/smart-query-core`, `crates/smart-query-cli`, fixtures, and baseline quality-gate commands.
  - **Status**: resolved
  - **Next action**: keep this issue closed and track live verification separately.

- **Issue**: The host currently has no working Rust toolchain on PATH.
  - **Impact**: The project now has a scaffolded Cargo workspace, but `cargo fmt`, `cargo clippy`, `cargo test`, and compile-time validation could not run this turn.
  - **Evidence**: `rustc --version` and `cargo --version` both returned command-not-found on 2026-04-10.
  - **Status**: open
  - **Next action**: restore/install Rust on the host, then run `make check` immediately.

- **Issue**: The required QMD-compatible CLI surface is now documented, but still completely unimplemented.
  - **Impact**: Drop-in replacement risk remains high until the scaffolded command matrix does real work and is backed by fixtures.
  - **Evidence**: Live `qmd` help exposes `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`. smart-query now has a matching MVP command skeleton in `smart-query-cli`, but every command returns an explicit scaffold/unimplemented message.
  - **Status**: open
  - **Next action**: implement and fixture-test the compatibility-first command matrix in phases, starting with lexical search and retrieval formatting.

- **Issue**: No parity fixtures or benchmark corpus exist.
  - **Impact**: “match or beat QMD” still remains mostly an aspiration, not a testable claim.
  - **Evidence**: A tiny deterministic corpus and smoke-query fixture file now exist, but there is still no side-by-side qmd harness, no regression snapshots, and no benchmark harness.
  - **Status**: open
  - **Next action**: expand the current fixtures into comparison tests against local `qmd` behavior.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
