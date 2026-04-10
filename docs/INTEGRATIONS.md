# Integration Strategy — smart-query

## Chosen implementation strategy

smart-query will be built as:
- a standalone Rust retrieval engine
- a direct dependency of OpenMem
- a tool that remains independently useful outside OpenMem and OpenClaw

In the larger stack:
- patched OpenClaw `memory-core` stays active
- OpenMem becomes the selected backend under `memory-core`
- OpenMem imports smart-query for raw retrieval

## Why this is the chosen path

This gives us the combination we want:
- a clean Rust replacement for QMD
- strong separation between retrieval and modeled memory
- preserved dreaming in OpenClaw because `memory-core` stays alive
- a reusable retrieval engine that can stand on its own

## Role split in the stack

### smart-query owns
- indexing
- chunking
- lexical retrieval
- vector retrieval
- reranking
- raw result formatting

### OpenMem owns
- user, agent, and relationship modeling
- observation storage
- confidence and contradiction handling
- unified response composition

### patched OpenClaw memory-core owns
- orchestration
- backend dispatch
- dreaming
- host memory integration

## How the chosen integration works

### In OpenMem
1. OpenMem receives a memory query.
2. OpenMem calls smart-query for raw retrieval hits.
3. smart-query returns raw results.
4. OpenMem adds modeled memory data and returns the unified response.

### In OpenClaw
1. Agent calls `memory_search`.
2. `memory-core` routes to `open-mem` as the selected backend.
3. OpenMem calls smart-query.
4. OpenMem returns raw smart-query hits plus modeled additions.
5. `memory-core` continues to handle dreaming and orchestration.

## Why smart-query is not being built as an OpenClaw-only component

That would make the retrieval engine too narrow.

smart-query should be usable:
- as a standalone CLI
- as a Rust library
- underneath OpenMem
- potentially in other hosts later

## Why smart-query is not being built as OpenMem itself

Retrieval and modeled memory are different product concerns.

If smart-query absorbed OpenMem's responsibilities, the result would likely be:
- bigger scope
- blurrier boundaries
- slower delivery
- harder reuse

The chosen design keeps smart-query focused.

## Why smart-query is not being built as a wrapper around legacy QMD internals

The point of smart-query is to replace QMD with a Rust-native implementation.

So smart-query should preserve the useful behavior contract, not depend on the old runtime internals.

## Deferred alternatives

### Separate process-only integration with OpenMem
Deferred. A process boundary may exist later, but the default development path is direct Rust dependency plus clean interfaces.

### OpenClaw using smart-query directly as the backend
Deferred for now. The current design routes OpenClaw through OpenMem so modeled memory and raw retrieval stay unified.

### Hosted-first retrieval service
Deferred. smart-query starts local-first.

## Compatibility principle

smart-query must preserve the retrieval behaviors that matter most:
- strong raw evidence snippets
- path and line references
- hybrid lexical/vector retrieval
- predictable result formatting

This matters more than strict implementation parity with every legacy QMD detail.

## Decision summary

### Locked choices
- standalone Rust retrieval engine
- imported directly by OpenMem
- useful outside OpenMem
- designed to preserve qmd-style raw retrieval trust

### Explicitly not the MVP path
- OpenClaw-only implementation
- modeled memory inside smart-query
- dependency on legacy QMD internals
- hosted-first architecture
