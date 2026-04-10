# Status — smart-query

## Done
- Chose the project direction: standalone Rust retrieval engine and QMD replacement
- Defined the product goal, motivation, and ideal final product
- Defined the role split between smart-query, OpenMem, and patched OpenClaw `memory-core`
- Wrote the initial PRD
- Wrote the architecture plan, including repo shape, indexing design, interfaces, and integration role
- Wrote the integration strategy for the smart-query + OpenMem + patched-OpenClaw stack
- Created a phased roadmap and prioritized task list
- Documented major risks and mitigations
- Created a dedicated project-memory system for smart-query modeled after the HubSpot project memory loop
- Added canonical memory docs, append-only logs, machine-readable state, and a feature-parity tracker
- Ran evidence-based testing/review passes and captured live QMD baseline behavior plus the current parity gaps
- Scaffolded the initial Rust workspace with `smart-query-core` and `smart-query-cli`
- Pinned the initial Rust baseline with `rust-toolchain.toml`, cargo aliases, and `Makefile` quality-gate commands
- Added the first retrieval/result contract types, line-mapping primitives, CLI command-surface skeleton, and deterministic smoke fixtures
- Restored a working Rust 1.85.0 toolchain on this host via mise shims
- Implemented the first fixture-backed raw-search slice:
  - recursive text document loading with repo-relative path preservation
  - deterministic lexical search over line-mapped documents
  - qmd-style `path:start_line` resolution for `get` / `multi-get`
  - runnable CLI handlers for `search`, `get`, `multi-get`, `ls`, and `status`
  - regression tests driven by `fixtures/queries/smoke-queries.json`
- Verified the current smart-query CLI live with `cargo run -q -p smart-query-cli -- search/get/status/ls/multi-get`
- Re-ran `make check` successfully during the earlier review pass
- Ran fresh side-by-side qmd smoke checks against the same fixture corpus using a temporary named index
- Added a small contained parity improvement: `multi-get` now accepts comma-separated bare-path target lists and has a dedicated CLI unit test
- Added collection-aware path plumbing for the runnable subset:
  - the corpus loader now preserves both repo-relative and collection-relative paths
  - `get` and `multi-get` now resolve `qmd://<collection>/<file>` targets against the current corpus
  - `ls`, `search`, `get`, `multi-get`, and `status` can emit qmd-style URIs when `--collection <name>` is supplied
- Re-ran `make check` successfully after the qmd-URI compatibility pass
- Live-verified qmd-style `ls`, `search`, `get`, `multi-get`, and `status` behavior on the fixture corpus with `--collection sq-fixtures`

## Next
- Replace the temporary `--collection` formatting/addressing shim with real collection metadata and lifecycle-backed URI behavior
- Narrow default-output drift for the already-runnable commands, especially `get`, `multi-get`, `ls`, and `status`
- Build an automated side-by-side qmd comparison harness for `search`, `get`, `multi-get`, `ls`, and `status`
- Implement collection metadata plus `update` semantics on top of the corpus loader
- Expand the deterministic corpus and regression coverage so parity claims are not trapped in a two-file fixture world
- Broaden lexical retrieval beyond one-line fixture hits before layering vector retrieval and reranking

## Blocked
- No immediate blocker
- Open design work remains for vector indexing, reranking, and persistent collection/index storage
- The current partial implementation is still not drop-in compatible with qmd workflows that rely on persisted collection metadata, lifecycle commands, or qmd-like default human outputs

## ETA
ETA: the next useful milestone is “fixture-backed raw retrieval with metadata-backed qmd-style addressing for the implemented commands, narrower default-output drift, plus an automated comparison harness and collection/update plumbing.”
