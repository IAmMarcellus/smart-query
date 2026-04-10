# Pipeline Run — smart-query

- current_stage: planning-complete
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
- decisions:
  - Project name is `smart-query`.
  - smart-query is implemented in Rust.
  - smart-query remains a standalone retrieval product.
  - OpenMem imports smart-query directly.
  - patched OpenClaw `memory-core` stays active above OpenMem, preserving dreaming.
  - smart-query must preserve the raw retrieval behaviors users and agents rely on.
  - smart-query now uses a dedicated project-memory system with canonical markdown memory files, append-only logs, and `state/project_state.json`.
- artifacts_written:
  - README.md
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - docs/INTEGRATIONS.md
  - docs/TASKS.md
  - docs/RISKS.md
  - docs/STATUS.md
  - docs/PIPELINE_RUN.md
- blockers:
  - none
- next_command: "Patch OpenClaw memory-core for pluggable backends, then create the Rust workspace scaffold and implement corpus scanning plus lexical retrieval with qmd-compatible raw result formatting."
- bus_last_seq: none
- bus_last_event_type: none

## Deliverable
Initial smart-query MVP documentation package aligned to the OpenMem and patched-OpenClaw architecture.

## Open questions
- exact vector and reranking implementation choices for MVP
- exact compatibility surface required for the target OpenMem workflows
- whether daemon mode should land before or after OpenMem integration hardening

## Decision needed
- none before scaffolding starts

## Next actor
DenzBot

## Deadline
None yet
