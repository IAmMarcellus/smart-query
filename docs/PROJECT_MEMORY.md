# Project Memory

## Project
smart-query

## One-line thesis
smart-query is a standalone Rust retrieval engine that replaces QMD and serves as the raw retrieval substrate underneath OpenMem.

## Core mission
Deliver a trustworthy local-first retrieval engine with strong lexical and vector search, good reranking, reliable path and line-range snippet mapping, and qmd-compatible raw-result behavior where it matters.

## Role in the broader stack
- patched OpenClaw `memory-core` stays active and keeps dreaming/orchestration
- OpenMem becomes the selected backend under patched `memory-core`
- smart-query powers OpenMem raw retrieval

## What success looks like
- raw retrieval quality matches or beats current QMD on real memory workloads
- path and line-range output are trustworthy
- OpenMem can depend on smart-query without shell-level brittleness
- the feature surface is at least on par with the original QMD project for the targeted workflows

## Current stage
The project is past scaffold-only status. The current state is a live, fixture-backed lexical retrieval slice with working Rust quality gates, a real on-disk collection registry, registry-backed qmd-style addressing on the runnable command subset, persisted per-file metadata snapshots behind `update`, real collection-glob filtering, freshness-aware lifecycle/index-health metadata in `status --collection <name>` and `ls --json`, and whole-registry `status` rendering that can now surface per-collection drift or live-check failures for non-selected registered collections too.

## Current focus
1. Turn the new per-collection whole-registry freshness/error rendering into a stronger aggregate registry/index-health summary and JSON contract.
2. Expand side-by-side qmd compatibility evidence beyond the current trust-query plus two-hit `line mapping` coverage on the tiny deterministic corpus.
3. Broaden the deterministic corpus so parity claims are not trapped in a two-file fixture world.

## Initial implementation priorities
- corpus scanning
- chunking with reliable line mapping
- lexical retrieval
- vector retrieval
- reranking
- qmd-compatible raw result formatting
- library interface for OpenMem

## Important constraints
- smart-query must remain a retrieval engine, not a modeled-memory system
- smart-query must be useful on its own, outside OpenMem
- raw retrieval must stay clearly visible and trustworthy
- feature parity with current QMD must be tracked explicitly, not assumed

## Quality bar
- modern Rust standards and idioms
- clear module boundaries
- strong tests around chunk-to-source mapping
- explicit parity tracking
- no silent regressions in result formatting or query quality

## Current next milestone
Turn the fixture-backed lexical slice with registered collection lifecycle/addressing, persisted per-file metadata, glob-aware collection loading, freshness-aware `status` / `ls --json` lifecycle metadata, whole-registry per-collection freshness/error reporting, and the newer qmd-style `search` score/docid/snippet contract into a broader partial parity layer by adding an aggregate registry-health summary plus broader side-by-side comparison evidence on a less tiny corpus.
