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

## Next
- Restore a working Rust toolchain on the host and run the scaffold through `fmt`, `clippy`, and tests
- Freeze the MVP QMD compatibility matrix from live baseline evidence now that the CLI surface exists in code
- Expand deterministic fixtures into a side-by-side compatibility harness
- Implement corpus scanning, chunking, and lexical retrieval on top of the current line-mapping/result-contract base
- Add vector retrieval and reranking after the raw-search base works

## Blocked
- Live smart-query verification is blocked on this host because `rustc` and `cargo` are not currently available on PATH

## ETA
ETA: implementation has started with the workspace scaffold. The next useful milestone is “toolchain restored + scaffold passes quality gates + first fixture-backed lexical search”.
