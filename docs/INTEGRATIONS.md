# Integration Strategy — smart-query

## Chosen implementation strategy

smart-query will be built as:
- a standalone Rust retrieval engine
- a reusable dependency for downstream search, memory, and agent systems
- a tool that remains independently useful outside any one host or product

In the larger stack:
- orchestration and modeled-memory layers stay outside smart-query
- downstream systems import or call smart-query for raw retrieval
- smart-query remains focused on retrieval rather than host-specific memory behavior

## Why this is the chosen path

This gives us the combination we want:
- a clean Rust replacement for QMD
- strong separation between retrieval and higher-order memory behavior
- a reusable retrieval engine that can stand on its own
- a clean foundation for many downstream integrations

## Role split in the stack

### smart-query owns
- indexing
- chunking
- lexical retrieval
- vector retrieval
- reranking
- raw result formatting

### Downstream memory / agent layers own
- user, agent, and relationship modeling
- observation storage
- confidence and contradiction handling
- unified response composition

### Orchestration / host layers own
- orchestration
- backend dispatch
- dreaming
- host memory integration

## How the chosen integration works

### In a downstream memory system
1. A higher-level memory system receives a query.
2. It calls smart-query for raw retrieval hits.
3. smart-query returns raw results.
4. The downstream system adds any higher-order memory or synthesis it owns.

### In a host/orchestrator
1. An agent or tool calls into a memory/search surface.
2. The host routes the request to its selected backend or service.
3. That backend/service calls smart-query for raw retrieval.
4. The host/backend returns raw results and any additional higher-level output it owns.

## Why smart-query is not being built as a host-only component

That would make the retrieval engine too narrow.

smart-query should be usable:
- as a standalone CLI
- as a Rust library
- underneath higher-level memory systems
- in multiple hosts or products over time

## Why smart-query is not being built as a modeled-memory product

Retrieval and modeled memory are different product concerns.

If smart-query absorbed higher-order memory responsibilities, the result would likely be:
- bigger scope
- blurrier boundaries
- slower delivery
- harder reuse

The chosen design keeps smart-query focused.

## Why smart-query is not being built as a wrapper around legacy QMD internals

The point of smart-query is to replace QMD with a Rust-native implementation.

So smart-query should preserve the useful behavior contract, not depend on the old runtime internals.

## Deferred alternatives

### Separate process-only integration with downstream systems
Deferred. A process boundary may exist later, but the default development path is direct Rust dependency plus clean interfaces.

### Host using smart-query directly as the backend
Deferred for now. Some stacks may route through a higher-order memory layer so modeled memory and raw retrieval stay unified.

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
- imported directly by downstream systems
- useful outside any one downstream system
- designed to preserve qmd-style raw retrieval trust

### Explicitly not the MVP path
- host-only implementation
- modeled memory inside smart-query
- dependency on legacy QMD internals
- hosted-first architecture
