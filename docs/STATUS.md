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
- Ran the first evidence-based testing/review pass and captured live QMD baseline behavior plus the current parity gaps
- Scaffolded the initial Rust workspace with `smart-query-core` and `smart-query-cli`
- Pinned the initial Rust baseline with `rust-toolchain.toml`, cargo aliases, and `Makefile` quality-gate commands
- Added the first retrieval/result contract types, line-mapping primitives, CLI command-surface skeleton, and deterministic smoke fixtures
- Restored a working Rust 1.85.0 toolchain on this host via mise shims
- Ran `make check` successfully (`fmt-check`, `clippy`, and `test` all pass)
- Implemented the first fixture-backed raw-search slice:
  - recursive text document loading with repo-relative path preservation
  - deterministic lexical search over line-mapped documents
  - qmd-style `path:start_line` resolution for `get` / `multi-get`
  - runnable CLI handlers for `search`, `get`, `multi-get`, `ls`, and `status`
  - regression tests driven by `fixtures/queries/smoke-queries.json`
- Verified the new CLI slice live with `cargo run -q -p smart-query-cli -- search/get/status/ls/multi-get`

## Next
- Freeze the MVP QMD compatibility matrix in the project docs now that part of the CLI surface is actually runnable
- Expand the deterministic corpus and regression coverage so the lexical slice is not just two happy-path fixture files
- Add a side-by-side qmd comparison harness for `search`, `get`, `multi-get`, `ls`, and `status`
- Implement collection metadata plus `update` semantics on top of the new corpus loader
- Broaden lexical retrieval beyond one-line fixture hits before layering vector retrieval and reranking

## Blocked
- No immediate blocker
- Open design work remains for vector indexing, reranking, and persistent collection/index storage

## ETA
ETA: the project is past scaffold-only status. The next useful milestone is “partial QMD-compatible raw retrieval slice with fixture comparisons and collection/update plumbing.”
