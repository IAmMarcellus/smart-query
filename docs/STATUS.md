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

## Next
- Fork OpenClaw and patch `memory-core` for pluggable backends
- Freeze the retrieval and result contract needed by OpenMem and patched `memory-core`
- Scaffold the Rust workspace and crate layout
- Implement corpus scanning and chunking
- Implement lexical retrieval and path/line-aware raw results
- Add vector retrieval and reranking after the raw-search base works

## Blocked
- none

## ETA
ETA: planning complete, ready for scaffold/build phase
