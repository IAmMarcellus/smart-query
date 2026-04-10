# Pipeline Run — smart-query

- current_stage: fixture-backed-lexical-slice-with-registered-collection-lifecycle-live-qmd-side-by-side-harness-persisted-per-file-registry-metadata-and-human-default-search-blocks-plus-score-percent-display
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
  - Runnable collection lifecycle now exists, glob-style `multi-get` target selection now works on the runnable subset, `ls` now emits qmd-like size/mtime/path rows by default, `multi-get --md` now emits qmd-like bare file headings plus title/truncation blocks, `status` now emits a human-readable summary with explicit index/model/device sections, and live qmd-backed side-by-side tests now cover `search`, `get`, `ls`, `multi-get --md`, and `status` on the fixture corpus.
  - `update` now persists registry-backed scan summaries for registered collections, `status` can use those summaries or fall back to a live scan when the selected collection has not been updated yet, and the `status` command summary now reports `update` in the implemented-command list.
  - The registry snapshot now includes per-file metadata (collection-relative path, byte size, line count, modified time, extracted title), `ls` can read that snapshot for selected collections, and `status --json` now exposes it directly.
  - `search` now defaults to human-readable hit blocks, accepts `--json` as the explicit structured-output path on the runnable subset, and emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` fields while preserving raw `source`, `score`, `hit_source`, and `raw_snippet` details.
  - Live qmd side-by-side coverage now includes both the trust-query top-hit contract and a two-hit `line mapping` contract.
  - The coarse lexical scorer now intentionally buckets equal-coverage fixture hits together and relies on deterministic path/line tie-breaking, which fixes the current `line mapping` ordering drift versus live qmd.
  - `search` now also exposes a heuristic `score_percent` view, uses it in the default human output as `Score:  NN% (<raw> raw)`, and current live qmd side-by-side tests keep fixture-corpus score-percent drift within a one-point tolerance while exact structured-score semantics remain open.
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
  - `multi-get --md` should prefer qmd-like bare file headings, extracted titles, fenced snippets, and truncation notices over URI-and-range headings on the runnable subset.
  - The collection registry should now own persisted scan-summary lifecycle metadata too, with `update` as the write path and `status` as the main read path.
  - The collection registry should also own persisted per-file metadata snapshots so lifecycle-aware commands can move toward indexed semantics without pretending a full persistent index already exists.
  - Live qmd integration tests must serialize qmd access because qmd mutates shared global collection/index state and parallel test execution otherwise causes false failures.
  - `search` should keep both a qmd-like human-default path and a qmd-style `--json` structured path without hiding raw retrieval evidence; `score_percent` is now the normalized display field while raw `score` remains intact, and the remaining parity work is now narrower drift in exact structured score semantics plus broader query coverage.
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
- next_command: "qmd search \"qmd evidence\" sq-fixtures && cargo run -q -p smart-query-cli -- search \"qmd evidence\" --collection sq-fixtures && qmd search \"qmd evidence\" sq-fixtures --json && cargo run -q -p smart-query-cli -- search \"qmd evidence\" --collection sq-fixtures --json && cargo test -p smart-query-cli --test qmd_side_by_side search_default_output_matches_live_qmd_score_percents -- --nocapture"
- bus_last_seq: none
- bus_last_event_type: none

## Deliverable
Rust quality gates remain green, the fixture-backed retrieval slice now has runnable registered-collection lifecycle plus registry-backed qmd-style URI resolution, qmd-like human-default `search`, qmd-like human-default `get`, qmd-like `ls` with size/mtime rows, qmd-like `multi-get --md` headings/title/truncation output, a human-readable default `status` summary with registry-backed collection scan summaries, a runnable `update` command that now persists both collection scan summaries and per-file metadata into `state/collections.json`, `ls`/`status --json` that can consume that persisted file metadata for a registered `sq-fixtures` collection, glob-style `multi-get` target selection, qmd-style `search` JSON `docid` / `file` / `title` / exact snippet fields with preserved raw line-mapping metadata, structured `score_percent` alongside raw `score`, and a live qmd side-by-side harness for `search`, `get`, `ls`, `multi-get --md`, and `status` on the deterministic fixture corpus, with search coverage now widened to both the trust query and the multi-hit `line mapping` query plus current tied-hit ordering and score-percent drift checks.

## Open questions
- exact vector and reranking implementation choices for MVP
- whether line-based hits remain the right first chunking strategy once the corpus grows
- exact compatibility surface required for the target OpenMem workflows beyond the frozen MVP matrix
- what richer collection/index metadata layout should extend the new scan summaries without copying qmd internals blindly
- which metadata should land next after the per-file snapshot layer, especially collection pattern/update-command/index-health state
- how closely smart-query should keep matching qmd's `multi-get --md` block formatting beyond the new live key-contract comparison test
- how much qmd-style health/model/device language `status` should mirror before smart-query has a persistent index or embedding layer behind the new placeholders
- whether smart-query should keep its extra line-suffixed glob behavior for `multi-get` or align more strictly with qmd's current glob semantics
- how closely smart-query should keep matching qmd's `search` behavior now that qmd-style `docid` / `file` / `title` / exact snippet fields exist, especially around exact structured score semantics, broader query coverage, and the boundary between raw `score` evidence and normalized `score_percent` display

## Decision needed
- none right now

## Next actor
DenzBot

## Deadline
None yet
