# Pipeline Run — smart-query

- current_stage: fixture-backed-lexical-slice-with-registered-collection-lifecycle-human-readable-status-qmd-like-ls-and-glob-multi-get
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
  - A tiny deterministic corpus is acceptable for the first runnable slice, but it is no longer enough evidence for parity claims.
  - qmd-style collection URI addressing and output behavior matter for target workflows, not just command names.
  - Registered collections now provide the source of truth for qmd-style URI resolution on the runnable command subset.
  - `get` should default to qmd-like plain text on the runnable subset, with explicit JSON output reserved for opt-in structured workflows.
  - `ls` should also default to qmd-like human rows, with explicit JSON output reserved for structured workflows.
  - `status` should also default to human-readable output, with explicit JSON output reserved for structured workflows.
  - Runnable collection lifecycle now exists, glob-style `multi-get` target selection now works on the runnable subset, `ls` now emits qmd-like size/mtime/path rows by default, `status` now emits a human-readable collection summary by default, and richer file/index metadata plus `update` semantics still need to land on top of that registry.
- decisions:
  - Project name is `smart-query`.
  - smart-query is implemented in Rust.
  - smart-query remains a standalone retrieval product.
  - OpenMem imports smart-query directly.
  - patched OpenClaw `memory-core` stays active above OpenMem, preserving dreaming.
  - smart-query must preserve the raw retrieval behaviors users and agents rely on.
  - smart-query now uses a dedicated project-memory system with canonical markdown memory files, append-only logs, and `state/project_state.json`.
  - The initial workspace baseline is Rust edition 2024 with a pinned 1.85.0 toolchain target.
  - `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup` are the MVP compatibility set. `mcp` and `bench` are follow-up phases.
  - `get` now follows qmd more closely by defaulting to plain-text slices, while `--json` preserves explicit structured output.
  - `ls` now follows qmd more closely by defaulting to size/mtime/path rows, while `--json` preserves explicit structured output.
  - `status` now follows qmd more closely by defaulting to a human-readable summary, while `--json` preserves explicit structured output.
  - `multi-get` now expands glob-style targets on the runnable subset, but its human-facing Markdown still diverges from qmd.
- artifacts_written:
  - Cargo.toml
  - Cargo.lock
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
  - crates/smart-query-core/src/retrieval.rs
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
  - state/collections.json
  - state/project_state.json
- blockers:
  - none immediate
- next_command: "make check && cargo run -q -p smart-query-cli -- status --collection sq-fixtures && cargo run -q -p smart-query-cli -- status --collection sq-fixtures --json && cargo run -q -p smart-query-cli -- multi-get --md 'qmd://sq-fixtures/*.md' -l 4"
- bus_last_seq: none
- bus_last_event_type: none

## Deliverable
Rust quality gates remain green, the fixture-backed retrieval slice now has runnable registered-collection lifecycle plus registry-backed qmd-style URI resolution, qmd-like human-default `get`, qmd-like `ls` with size/mtime rows, a human-readable default `status` summary with registry-backed collection metadata, and glob-style `multi-get` target selection against a registered `sq-fixtures` collection.

## Open questions
- exact vector and reranking implementation choices for MVP
- whether line-based hits remain the right first chunking strategy once the corpus grows
- exact compatibility surface required for the target OpenMem workflows beyond the frozen MVP matrix
- what richer collection/index metadata layout best preserves qmd-style workflows without copying qmd internals blindly
- how closely the remaining default CLI output for `multi-get` should mimic qmd before introducing optional smart-query-native formats
- how much qmd-style health/model/device language `status` should mirror before smart-query has a persistent index or embedding layer
- whether smart-query should keep its extra line-suffixed glob behavior for `multi-get` or align more strictly with qmd's current glob semantics

## Decision needed
- none right now

## Next actor
DenzBot

## Deadline
None yet
