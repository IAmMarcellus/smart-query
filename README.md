# smart-query

smart-query is a standalone, local-first Rust retrieval engine.

## Build decision

smart-query is being built as:
- a Rust rewrite and replacement for QMD
- a standalone retrieval product with its own CLI, library, and optional daemon/API modes
- a reusable retrieval engine for local-first search and memory workflows
- a system designed to preserve qmd-style retrieval behavior while improving reliability, portability, and long-term maintainability

In the broader memory architecture:
- smart-query is the retrieval layer
- higher-level systems can import or call it for raw retrieval
- orchestration, modeling, and agent-specific memory behavior stay outside the retrieval engine

## Main goal

Build a fast, local-first retrieval engine that can replace QMD without regressing the raw search experience agents already depend on.

smart-query should provide:
- indexing
- chunking
- lexical search
- vector search
- reranking
- raw retrieval results
- qmd-compatible search semantics where needed for migration

## Motivation

QMD is strong conceptually, but a Rust rewrite opens up better control over:
- runtime reliability
- packaging and deployment
- process startup and daemon behavior
- cross-platform support
- performance tuning
- long-term maintainability

smart-query exists to be a retrieval foundation that downstream tools and memory systems can trust.

## Ideal final product

The ideal final product is an agent-agnostic retrieval engine that can:
- index Markdown, transcripts, and other text corpora locally
- support lexical and vector retrieval in one engine
- rerank and return high-quality raw evidence snippets
- expose CLI, library, daemon, MCP, or HTTP interfaces as needed
- act as a drop-in successor to QMD-style retrieval flows
- remain useful on its own even when no higher-level memory system is present

## Product boundary

### smart-query owns
- corpus ingestion and indexing
- chunking and document mapping
- lexical search
- vector search
- reranking
- result ranking and snippet extraction
- qmd-compatible retrieval behavior and migration fixtures

### smart-query does not own
- user, agent, or relationship modeling
- cross-session profile materialization
- confidence and contradiction handling for modeled memory
- context packet generation beyond retrieval-oriented output

Those higher-order functions belong to downstream systems built on top of retrieval.

## MVP scope

The MVP will prove that:
1. smart-query can replace QMD as a local retrieval engine
2. smart-query can match or exceed QMD-style raw retrieval behavior on core memory workloads
3. smart-query can be embedded or called cleanly by downstream tools and services
4. smart-query can support higher-level memory and agent architectures without degrading the agent-facing raw search experience

## Workspace scaffold status

The repository now includes an initial Rust workspace scaffold with:
- `crates/smart-query-core` for retrieval contracts, result types, and line-mapping primitives
- `crates/smart-query-cli` for a compatibility-first CLI surface that mirrors the MVP qmd command matrix
- `fixtures/` for deterministic corpus and smoke-query fixtures
- `rust-toolchain.toml`, `.cargo/config.toml`, and `Makefile` for repeatable local quality gates

Baseline commands once Rust is available on the host:
- `make fmt-check`
- `make clippy`
- `make test`
- `make test-qmd`
- `make test-qmd-search`
- `make test-qmd-full-output`
- `make test-qmd-multi-get`
- `make bench`
- `make check`

Live-qmd sharding helpers:
- `make test-qmd` runs the full `qmd_side_by_side` integration suite
- `make test-qmd-search` runs the search-focused live-qmd slice
- `make test-qmd-full-output` runs the fuller-output live-qmd slice
- `make test-qmd-multi-get` runs the non-search `multi-get` live-qmd slice
- `make test-qmd QMD_TEST_FILTER=footnotey` runs any ad hoc filtered live-qmd slice through the same wrapper

Benchmark harness:
- `make bench`
- runs the fixture-backed Criterion harness at `crates/smart-query-core/benches/fixture_retrieval.rs`
- currently benchmarks deterministic corpus loads plus representative lexical-search queries on the fixture, expanded, nested-path, richer-full-output, and footnote corpora

## npm wrapper scaffold

The repo now also includes an initial npm wrapper scaffold under `npm/`.

Current status:
- npm wrapper now includes a postinstall downloader for release binaries
- supports local linking against a built Rust binary
- expects GitHub Release assets to exist for fully automatic `npm install -g` style distribution

Quick local usage:
- `cargo build --release -p smart-query-cli`
- `npm --prefix npm link`
- `smart-query --help`

Release/publish details:
- `docs/RELEASES.md` — GitHub Release asset contract, npm publish flow, and required automation/secrets

## Document map

- `docs/PRD.md` — product definition and locked MVP scope
- `docs/ARCHITECTURE.md` — chosen architecture, storage and indexing design, interfaces, and roadmap
- `docs/INTEGRATIONS.md` — chosen role in the broader retrieval + orchestration stack
- `docs/TASKS.md` — phased roadmap and prioritized implementation work
- `docs/RISKS.md` — major risks, failure modes, and mitigations
- `docs/STATUS.md` — current project state
- `docs/PIPELINE_RUN.md` — execution guidance for future implementation runs
- `docs/RELEASES.md` — release automation and npm distribution contract
