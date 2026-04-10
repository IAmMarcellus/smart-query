# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

## Evidence gathered on 2026-04-10
- smart-query now has a real Cargo workspace with `smart-query-core` and `smart-query-cli` plus deterministic smoke fixtures.
- Live `qmd` CLI/help confirms the current surface includes `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`.
- Live smoke checks against a temporary named index verified `collection add`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, and `status`.
- `qmd query` was not fully exercised because first use on this host attempted to download the 1.28 GB generation model. That behavior matters for operational parity, but smart-query currently has no implementation to compare against.
- The smart-query CLI now freezes the MVP command surface for `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `ls`, `status`, `update`, `embed`, and `cleanup`, but the handlers are scaffold stubs only.
- The smart-query core crate now includes first-pass path/line/snippet contract types plus deterministic line-mapping tests, but there is still no retrieval engine.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run model download observed.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned JSON hits from a temporary corpus.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested line slice.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `multi-get` batch fetch
  - QMD baseline: live smoke test returned Markdown-formatted batch output.
  - smart-query status: command surface scaffolded, no functional implementation.

## Index and maintenance
- [ ] collection add/list/remove/rename/show
  - QMD baseline: add/remove verified live, full family exposed in CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `ls` indexed file inspection
  - QMD baseline: live smoke test listed indexed files with URI-like paths.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [ ] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `update`
  - QMD baseline: live smoke test re-indexed the temporary collection.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `embed`
  - QMD baseline: exposed in live CLI help and status output.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `cleanup`
  - QMD baseline: exposed in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.

## AI and integration surface
- [ ] clean library interface for OpenMem
  - smart-query status: no code or public API exists yet.
- [ ] `mcp` or equivalent agent-facing surface if required later
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [ ] `bench` or equivalent benchmark harness
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.

## Result-quality expectations
- [ ] trustworthy path output
  - QMD baseline: live smoke test returned stable `qmd://collection/file` paths.
  - smart-query status: raw-hit contract now carries path output, but retrieval/index formatting is still unimplemented.
- [ ] trustworthy line ranges
  - QMD baseline: partially evidenced via `get file:line -l N` and diff-style snippet output.
  - smart-query status: first-pass line-mapping helpers and tests exist, but no full retrieval/index path exercises them yet.
- [ ] trustworthy snippets
  - QMD baseline: live smoke test returned focused snippets in JSON and Markdown modes.
  - smart-query status: raw-hit snippet extraction exists for direct document slices, but no search pipeline produces hits yet.
- [ ] competitive ranking quality on representative memory queries
  - Status: untestable until smart-query has fixtures, corpus samples, and a runnable engine.
- [ ] no obvious regression versus QMD on target workflows
  - Status: untestable until smart-query has a runnable CLI/library.

## Review notes
- Current parity is still effectively 0 user-usable search features, but the project is no longer docs-only.
- The biggest immediate parity gap is now functional implementation and live verification, not workspace absence.
- The compatibility-first command matrix and first result-contract primitives now exist in code, which gives the next runs a concrete base for fixture-driven work.
