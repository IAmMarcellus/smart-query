# PRD — smart-query

## Problem

Agents need a raw retrieval engine that can find relevant evidence quickly and reliably across memory files, transcripts, and related corpora.

The current QMD concept is strong, but the implementation path has friction around runtime behavior, environment coupling, and long-term control. If retrieval becomes brittle, every higher-level memory layer becomes brittle too.

This creates four recurring problems:
- raw retrieval quality becomes a bottleneck for the rest of the memory stack
- runtime and packaging issues can break memory unexpectedly
- integrations have to work around environment-specific behavior
- attempts to add modeled memory become risky if the retrieval foundation is unstable

## Product decision

smart-query is being built as:
- a standalone local-first Rust retrieval engine
- a QMD replacement
- a retrieval substrate for downstream tools and systems
- a system that preserves qmd-style result behavior where needed for migration and compatibility

smart-query is not being built as:
- a user-model or relationship-model memory product
- a replacement for host orchestration layers
- a product that tries to absorb higher-order profile and context synthesis logic

## Relationship to the wider architecture

The broader stack can include:
- host/orchestration layers with pluggable backends
- downstream memory or agent systems
- smart-query as the retrieval engine used underneath them

smart-query should remain useful on its own even outside any one stack.

## Target User

Primary users:
- developers building local-first agent memory systems
- people who need a strong search and retrieval engine for Markdown and transcript corpora
- builders who want a Rust-native successor to QMD

Secondary users:
- downstream integrators building memory or agent systems
- researchers experimenting with retrieval-backed long-term memory systems
- teams that want a reusable retrieval engine independent of any one agent host

## Main goal and product motivation

smart-query should become a reliable, high-quality local retrieval engine that can serve both as:
- a direct standalone tool for search and evidence retrieval
- the raw retrieval substrate underneath downstream systems

The goal is not to invent modeled memory here. The goal is to make raw retrieval strong enough that higher-order memory systems can safely depend on it.

## Ideal final product

A multi-interface retrieval platform that:
- indexes local files and transcripts efficiently
- supports lexical and vector search in one engine
- reranks and returns strong raw evidence snippets
- exposes CLI, library, and optional daemon/API interfaces
- can act as a qmd-compatible migration target where needed
- remains useful as a standalone retrieval product even without any higher-level memory system

## MVP Goal

Ship a standalone Rust retrieval engine that can ingest local corpora, perform lexical and vector retrieval, rerank results, return qmd-compatible raw search results, and integrate cleanly into downstream systems.

## Success Criteria

- Index one real memory corpus locally and query it successfully.
- Support lexical and vector search in the same engine.
- Return high-quality ranked raw snippets with file and line references.
- Expose a clean Rust API for downstream integration.
- Provide CLI behavior good enough to act as a QMD replacement for the target workflows.
- Preserve or exceed the perceived quality of current QMD retrieval on key memory queries.

## Scope

### In
- standalone Rust repo and retrieval engine
- local-first indexing and search
- chunking, lexical search, vector search, and reranking
- CLI interface
- library interface for embedding in downstream systems
- qmd-style compatibility fixtures where helpful
- indexing for Markdown and transcript-like corpora in MVP

### Out
- user, agent, or relationship modeling
- profile storage and observation materialization
- dreaming logic
- replacing OpenClaw `memory-core`
- full hosted SaaS control plane
- broad multi-tenant management in v1

## Assumptions

- retrieval and modeled memory are separate concerns
- Rust is the right implementation language for the retrieval layer
- smart-query should be usable independently of any one downstream system
- downstream systems should import smart-query rather than duplicate retrieval logic
- qmd-compatible behavior matters for migration and trust

## MVP user stories

1. As an operator, I want to index local memory files and search them quickly.
2. As an agent system, I want ranked raw evidence snippets with path and line references.
3. As a downstream system, I want a clean library or process interface for retrieval.
4. As a migrator, I want smart-query to feel close enough to QMD that I do not lose confidence in raw search.
5. As a builder, I want a retrieval engine that is useful on its own, even outside any one downstream system.

## Non-goals for MVP

- replacing higher-order memory products
- profile or relationship modeling
- building a full generic knowledge graph platform
- reproducing every QMD feature before the core engine works well
- hosted-first productization

## Initial release thesis

If smart-query can deliver strong local lexical/vector retrieval, qmd-compatible raw result quality, and a clean integration story for downstream systems, it will already be valuable on its own and foundational for a broader memory stack.
