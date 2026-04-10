# Memory System

This folder uses a hybrid project-memory system modeled after the HubSpot project memory loop.

## Core rule

- **Markdown files are canonical**
- `state/project_state.json` is a machine-friendly mirror and quick scan summary
- Cron jobs must update both the markdown memory files and the JSON state when work materially changes the project state

## Files and their roles

### Canonical memory files
- `docs/PROJECT_MEMORY.md` — durable summary of what the project is, what matters, and what success looks like
- `docs/DECISIONS.md` — architecture and scope decisions already made
- `docs/OPEN_QUESTIONS.md` — unresolved questions that should influence future work
- `docs/TODO_PRIORITIZED.md` — operational backlog for autonomous lanes
- `docs/BUGS_AND_ISSUES.md` — known defects, regressions, or compatibility gaps
- `docs/BUILD_QUALITY_NOTES.md` — implementation standards, review findings, and modern Rust guidance
- `docs/FEATURE_PARITY.md` — parity tracker versus the current QMD feature surface
- `docs/STATUS.md` — concise current state for humans
- `docs/PIPELINE_RUN.md` — compact execution handoff for the next run

### Append-only logs
- `logs/WORKLOG.md` — append concise implementation progress notes
- `logs/TESTING_LOG.md` — append test, benchmark, compatibility, and review summaries

### Machine-readable state
- `state/project_state.json` — current phase, focus, lane state, and compatibility summary

### Execution manifest
- `RUN_MANIFEST.json` — stable automation contract and lane responsibilities

## Required read order for cron lanes

Every cron run should start by reading, in order:
1. `docs/MEMORY_SYSTEM.md`
2. `docs/PROJECT_MEMORY.md`
3. `docs/TODO_PRIORITIZED.md`
4. `docs/STATUS.md`
5. `docs/PIPELINE_RUN.md`
6. `state/project_state.json`

Then read whichever of these are relevant to the lane:
- builder lane → `docs/DECISIONS.md`, `docs/BUGS_AND_ISSUES.md`, `docs/FEATURE_PARITY.md`, `docs/BUILD_QUALITY_NOTES.md`
- memory-management lane → all canonical memory files plus logs
- testing-review lane → `docs/FEATURE_PARITY.md`, `docs/BUILD_QUALITY_NOTES.md`, `docs/BUGS_AND_ISSUES.md`, `logs/TESTING_LOG.md`

## Lane responsibilities

### Builder lane
Responsible for:
- implementing the highest-priority work
- updating `docs/TODO_PRIORITIZED.md`
- updating `docs/STATUS.md`
- appending to `logs/WORKLOG.md`
- updating `docs/PIPELINE_RUN.md` when the next command, stage, or blockers change
- updating `state/project_state.json`

### Memory-management lane
Responsible for:
- consolidating worklog and testing findings into durable memory files
- updating `docs/PROJECT_MEMORY.md`, `docs/DECISIONS.md`, `docs/OPEN_QUESTIONS.md`, `docs/BUILD_QUALITY_NOTES.md`, `docs/BUGS_AND_ISSUES.md`, and `docs/FEATURE_PARITY.md`
- cleaning up stale or duplicated backlog items
- keeping `state/project_state.json` aligned with markdown reality

### Testing and review lane
Responsible for:
- running tests, benchmarks, and compatibility checks
- reviewing code for modern Rust standards and best practices
- checking feature parity against the current QMD project and CLI surface
- updating `docs/FEATURE_PARITY.md`, `docs/BUILD_QUALITY_NOTES.md`, `docs/BUGS_AND_ISSUES.md`, `docs/STATUS.md`, `docs/TODO_PRIORITIZED.md`, `logs/TESTING_LOG.md`, and `state/project_state.json`

## Update rules

- Keep durable facts in canonical markdown files, not only in logs.
- Keep logs concise and append-only.
- If a run changes project direction, update `docs/DECISIONS.md`.
- If a run discovers uncertainty, update `docs/OPEN_QUESTIONS.md`.
- If a run finds a regression, parity gap, or risky implementation detail, update `docs/BUGS_AND_ISSUES.md` and/or `docs/FEATURE_PARITY.md`.
- If a run changes the most important next step, update `docs/TODO_PRIORITIZED.md`, `docs/STATUS.md`, `docs/PIPELINE_RUN.md`, and `state/project_state.json`.

## Quality bar for autonomous work

- Preserve raw retrieval trust.
- Prefer evidence-backed claims over vibes.
- Keep qmd-compatibility visible, tracked, and testable.
- Follow modern Rust development standards.
- Make small, verifiable increments.
- Commit focused changes if any files changed.
