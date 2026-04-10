# Bugs and Issues

## Tracked issues

- **Issue**: No runnable Rust project exists in `smart-query/` yet.
  - **Impact**: This is no longer the main blocker. The repo now has a Cargo workspace scaffold and a first runnable retrieval slice.
  - **Evidence**: Resolved by the 2026-04-10 scaffold and follow-up implementation work that added working `search`, `get`, `multi-get`, `ls`, and `status` handlers on top of the fixture corpus.
  - **Status**: resolved
  - **Next action**: keep this issue closed and track remaining parity gaps separately.

- **Issue**: The host currently has no working Rust toolchain on PATH.
  - **Impact**: Previously blocked live `cargo fmt`, `cargo clippy`, and `cargo test` verification.
  - **Evidence**: Resolved on 2026-04-10 by installing Rust 1.85.0 through mise shims and then running `make check` successfully.
  - **Status**: resolved
  - **Next action**: keep the pinned toolchain and continue using `make check` as the baseline gate.

- **Issue**: The required QMD-compatible CLI surface is only partially implemented.
  - **Impact**: Drop-in replacement risk is still high because `query`, `vsearch`, collection lifecycle, `update`, `embed`, and `cleanup` remain scaffold stubs.
  - **Evidence**: `search`, `get`, `multi-get`, `ls`, and `status` now run against the deterministic fixture corpus, but the remaining MVP commands still return the scaffold/unimplemented message.
  - **Status**: open
  - **Next action**: implement collection/update plumbing next, then keep shrinking the remaining MVP stub surface.

- **Issue**: The current runnable retrieval slice is fixture-only and line-based.
  - **Impact**: Retrieval trust is improving, but parity claims are still narrow because there is no persistent index, no collection metadata, and no broader-corpus behavior yet.
  - **Evidence**: The current lexical engine scans files directly and scores individual lines from `fixtures/corpus`, with smoke fixtures in `fixtures/queries/smoke-queries.json`.
  - **Status**: open
  - **Next action**: expand corpus coverage, add broader scanning cases, and decide the next chunking step before hybrid retrieval lands.

- **Issue**: No side-by-side qmd compatibility harness or benchmark corpus exists.
  - **Impact**: “match or beat QMD” still remains mostly an aspiration, not a testable claim.
  - **Evidence**: There are deterministic smoke fixtures and a runnable lexical slice now, but still no automated comparison against local `qmd` behavior and no benchmark harness.
  - **Status**: open
  - **Next action**: expand the current fixtures into comparison tests against local `qmd` behavior.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
