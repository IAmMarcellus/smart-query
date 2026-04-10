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

## Next
- Scaffold the Rust workspace and baseline quality gates
- Freeze the MVP QMD compatibility matrix from live baseline evidence
- Add deterministic corpus fixtures and a side-by-side compatibility harness
- Implement corpus scanning, chunking, and lexical retrieval
- Add vector retrieval and reranking after the raw-search base works

## Blocked
- Meaningful smart-query testing and parity validation are blocked until a Cargo workspace and runnable CLI/library exist

## ETA
ETA: planning complete, still pre-implementation. The next useful milestone is “workspace scaffold + first smoke tests”.
