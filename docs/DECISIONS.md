# Decisions

## 2026-04-10 — Build smart-query as a standalone Rust retrieval engine
- smart-query is the Rust rewrite and replacement for QMD.
- It remains independently useful as a retrieval product, not just an internal library.

## 2026-04-10 — Keep retrieval and modeled memory separate
- smart-query owns retrieval only.
- OpenMem owns user/agent/relationship modeling and unified response composition.

## 2026-04-10 — Patch OpenClaw memory-core first
- The first implementation step for the broader stack is to fork and patch OpenClaw so `memory-core` supports pluggable backends.
- This preserves dreaming and memory orchestration while allowing OpenMem to become a backend.

## 2026-04-10 — smart-query is the raw retrieval substrate for OpenMem
- OpenMem imports smart-query directly.
- OpenClaw agents should keep getting trustworthy raw retrieval through smart-query even when OpenMem augments results.

## 2026-04-10 — Preserve qmd-compatible result behavior where it matters
- The goal is not byte-for-byte cloning of QMD internals.
- The goal is preserving the retrieval behavior contract users and agents depend on: good hits, good snippets, path and line mapping, and hybrid search quality.

## 2026-04-10 — Pin the initial Rust baseline to edition 2024 / MSRV 1.85
- The first runnable scaffold uses Rust edition 2024.
- The initial pinned MSRV/toolchain target is Rust 1.85.0 so the CLI/library scaffold and quality gates stay deterministic.

## 2026-04-10 — Freeze the MVP compatibility matrix and defer `mcp` / `bench`
- MVP compatibility commands are `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup`.
- `mcp` and `bench` are explicitly follow-up phases, not part of the first drop-in parity target.
- Early implementation should keep making partial progress inside that MVP set rather than expanding sideways.

## 2026-04-10 — Require evidence-backed parity claims, not command-name parity
- smart-query should not claim meaningful qmd compatibility just because matching command names exist.
- Parity claims must be backed by live qmd comparisons, deterministic fixtures, and coverage for addressing and default-output behavior.
- Interface drift on already-runnable commands is important enough to prioritize before broader parity claims.

## 2026-04-10 — Registered collections are the source of truth for qmd-style addressing on the runnable subset
- smart-query stores registered collection metadata in `state/collections.json`.
- `qmd://<collection>/<file>` resolution for `get`, `multi-get`, `ls`, `search`, and `status` should use stored collection metadata, not transient CLI-only shims.
- Future lifecycle and file-state work should extend that registry-backed path instead of reintroducing formatting-only collection assumptions.

## 2026-04-10 — `get` defaults to qmd-like plain-text output, with `--json` opt-in
- The runnable `get` command should behave more like qmd by defaulting to plain-text slices instead of JSON.
- Structured JSON output remains available behind an explicit `--json` flag so tests and programmatic workflows keep a stable escape hatch.
- This change narrows compatibility drift without forcing the whole CLI to become JSON-first.
