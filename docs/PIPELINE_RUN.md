# Pipeline Run — smart-query

- current_stage: workspace-scaffolded-awaiting-toolchain-verification
- task_owners:
  - architecture: DenzBot
  - scaffold: DenzBot
  - retrieval: DenzBot
- last_updated_by: DenzBot
- inputs:
  - Create a Rust rewrite and replacement for QMD.
  - Name the project `smart-query`.
  - Keep smart-query standalone and useful on its own.
  - Align it with the patched OpenClaw + OpenMem memory architecture.
- assumptions:
  - The best first version is local-first.
  - smart-query is the retrieval engine replacing QMD.
  - smart-query should stay focused on retrieval and not absorb OpenMem's modeling responsibilities.
  - qmd-compatible result behavior matters for trust and migration.
  - CLI and library interfaces are first-class in the MVP.
  - parity claims must be backed by live QMD comparisons and fixtures, not planning language.
  - The initial codebase should prove path/line/snippet trust before hybrid retrieval complexity lands.
- decisions:
  - Project name is `smart-query`.
  - smart-query is implemented in Rust.
  - smart-query remains a standalone retrieval product.
  - OpenMem imports smart-query directly.
  - patched OpenClaw `memory-core` stays active above OpenMem, preserving dreaming.
  - smart-query must preserve the raw retrieval behaviors users and agents rely on.
  - smart-query now uses a dedicated project-memory system with canonical markdown memory files, append-only logs, and `state/project_state.json`.
  - The initial workspace baseline is Rust edition 2024 with a pinned 1.85.0 toolchain target.
- artifacts_written:
  - Cargo.toml
  - rust-toolchain.toml
  - .cargo/config.toml
  - .gitignore
  - Makefile
  - crates/smart-query-core/Cargo.toml
  - crates/smart-query-core/src/lib.rs
  - crates/smart-query-core/src/error.rs
  - crates/smart-query-core/src/corpus.rs
  - crates/smart-query-core/src/query.rs
  - crates/smart-query-core/src/result.rs
  - crates/smart-query-cli/Cargo.toml
  - crates/smart-query-cli/src/main.rs
  - fixtures/corpus/memory-notes.md
  - fixtures/corpus/release-checklist.md
  - fixtures/queries/smoke-queries.json
  - README.md
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - docs/INTEGRATIONS.md
  - docs/TASKS.md
  - docs/RISKS.md
  - docs/STATUS.md
  - docs/PIPELINE_RUN.md
  - docs/FEATURE_PARITY.md
  - docs/BUILD_QUALITY_NOTES.md
  - docs/BUGS_AND_ISSUES.md
  - docs/PROJECT_MEMORY.md
  - docs/DECISIONS.md
  - docs/TODO_PRIORITIZED.md
  - logs/TESTING_LOG.md
  - logs/WORKLOG.md
  - state/project_state.json
- blockers:
  - `rustc` and `cargo` are not available on PATH on this host, so the new scaffold could not be verified with live Cargo commands this run
- next_command: "Restore a Rust toolchain on PATH, run `make check`, then implement the first fixture-backed lexical search path and side-by-side qmd compatibility harness."
- bus_last_seq: none
- bus_last_event_type: none

## Deliverable
Initial smart-query planning package plus the first Rust workspace scaffold, line-mapping/result contracts, and deterministic smoke fixtures.

## Open questions
- exact vector and reranking implementation choices for MVP
- exact compatibility surface required for the target OpenMem workflows
- whether daemon mode should land before or after OpenMem integration hardening
- whether Rust should be installed directly on this host or exposed through an existing toolchain manager path

## Decision needed
- none right now, unless restoring Rust on the host requires choosing between direct install and an existing toolchain-manager path

## Next actor
DenzBot

## Deadline
None yet
