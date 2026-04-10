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
The project is past scaffold-only status. The current state is a live, fixture-backed lexical retrieval slice with working Rust quality gates.

## Current focus
1. Expand the first runnable raw-search slice beyond the tiny deterministic corpus.
2. Freeze the MVP QMD compatibility matrix and keep parity claims evidence-backed.
3. Add side-by-side qmd compatibility fixtures before moving deeper into hybrid retrieval.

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
Turn the fixture-backed lexical slice into a broader partial parity layer by adding compatibility comparisons, more corpus coverage, and collection/update plumbing.
