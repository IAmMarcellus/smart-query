# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

## Evidence gathered on 2026-04-10
- smart-query is still a docs-only repo. There is no `Cargo.toml`, `src/`, `crates/`, `tests/`, or runnable CLI yet.
- Live `qmd` CLI/help confirms the current surface includes `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`.
- Live smoke checks against a temporary named index verified `collection add`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, and `status`.
- `qmd query` was not fully exercised because first use on this host attempted to download the 1.28 GB generation model. That behavior matters for operational parity, but smart-query currently has no implementation to compare against.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run model download observed.
  - smart-query status: no implementation.
- [ ] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned JSON hits from a temporary corpus.
  - smart-query status: no implementation.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: no implementation.
- [ ] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested line slice.
  - smart-query status: no implementation.
- [ ] `multi-get` batch fetch
  - QMD baseline: live smoke test returned Markdown-formatted batch output.
  - smart-query status: no implementation.

## Index and maintenance
- [ ] collection add/list/remove/rename/show
  - QMD baseline: add/remove verified live, full family exposed in CLI help.
  - smart-query status: no implementation.
- [ ] `ls` indexed file inspection
  - QMD baseline: live smoke test listed indexed files with URI-like paths.
  - smart-query status: no implementation.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [ ] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: no implementation.
- [ ] `update`
  - QMD baseline: live smoke test re-indexed the temporary collection.
  - smart-query status: no implementation.
- [ ] `embed`
  - QMD baseline: exposed in live CLI help and status output.
  - smart-query status: no implementation.
- [ ] `cleanup`
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.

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
  - smart-query status: no implementation.
- [ ] trustworthy line ranges
  - QMD baseline: partially evidenced via `get file:line -l N` and diff-style snippet output.
  - smart-query status: no implementation.
- [ ] trustworthy snippets
  - QMD baseline: live smoke test returned focused snippets in JSON and Markdown modes.
  - smart-query status: no implementation.
- [ ] competitive ranking quality on representative memory queries
  - Status: untestable until smart-query has fixtures, corpus samples, and a runnable engine.
- [ ] no obvious regression versus QMD on target workflows
  - Status: untestable until smart-query has a runnable CLI/library.

## Review notes
- Current parity is effectively 0 implemented features. The repo is still in pre-implementation planning.
- The biggest immediate parity gap is not retrieval quality, it is absence of any runnable Rust surface.
- The architecture doc was corrected this run to use a compatibility-first command matrix, but none of that surface exists in code yet.
