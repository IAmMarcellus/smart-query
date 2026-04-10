# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

Legend:
- [x] runnable and evidenced in smart-query
- [~] partially implemented or fixture-only
- [ ] not implemented yet

## Evidence gathered on 2026-04-10
- smart-query now has a real Cargo workspace with `smart-query-core` and `smart-query-cli` plus deterministic smoke fixtures.
- Rust 1.85.0 is now installed on this host through mise shims, and `make check` passes.
- Live `qmd` CLI/help confirms the current surface includes `query`, `search`, `vsearch`, `get`, `multi-get`, `collection`, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`.
- Live smoke checks against a temporary named index previously verified `collection add`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, and `status` in local `qmd`.
- The smart-query CLI now runs `search`, `get`, `multi-get`, `ls`, and `status` against the deterministic fixture corpus.
- The smart-query core crate now includes recursive document loading, line-mapped lexical search, qmd-style `path:start_line` resolution, and regression tests driven by `fixtures/queries/smoke-queries.json`.
- `qmd query` was not fully exercised because first use on this host attempted to download the 1.28 GB generation model. That behavior still matters for operational parity, but smart-query has no `query` implementation yet.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run model download observed.
  - smart-query status: no functional implementation yet.
- [x] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned JSON hits from a temporary corpus.
  - smart-query status: runnable fixture-backed lexical search with deterministic smoke tests and live CLI verification.
  - gap to close: still direct-scan and line-based, not a broader indexed corpus yet.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [x] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested line slice.
  - smart-query status: runnable `path:start_line` resolution with deterministic line slicing and live CLI verification.
  - gap to close: no collection metadata or alternate output modes yet.
- [x] `multi-get` batch fetch
  - QMD baseline: live smoke test returned Markdown-formatted batch output.
  - smart-query status: runnable JSON and `--md` output for deterministic corpus targets.
  - gap to close: still fixture-backed only.

## Index and maintenance
- [ ] collection add/list/remove/rename/show
  - QMD baseline: add/remove verified live, full family exposed in CLI help.
  - smart-query status: no functional implementation yet.
- [x] `ls` indexed file inspection
  - QMD baseline: live smoke test listed indexed files with URI-like paths.
  - smart-query status: runnable file listing for the loaded deterministic corpus.
  - gap to close: this is still loader-backed, not collection/index backed.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [x] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: runnable status output for corpus root, document count, line count, and implemented-vs-stub command surface.
  - gap to close: no persistent index or embedding/device health reporting yet.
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
  - smart-query status: retrieval helpers exist in core, but no stable OpenMem-facing integration API is defined yet.
- [ ] `mcp` or equivalent agent-facing surface if required later
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred beyond MVP.
- [ ] `bench` or equivalent benchmark harness
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred beyond MVP.

## Result-quality expectations
- [x] trustworthy path output
  - QMD baseline: live smoke test returned stable `qmd://collection/file` paths.
  - smart-query status: recursive loader preserves repo-relative paths and search/get flows return stable fixture paths.
- [x] trustworthy line ranges
  - QMD baseline: partially evidenced via `get file:line -l N` and diff-style snippet output.
  - smart-query status: line-mapping helpers, `path:start_line` resolution, and regression tests now cover line ranges end to end for the deterministic corpus.
- [x] trustworthy snippets
  - QMD baseline: live smoke test returned focused snippets in JSON and Markdown modes.
  - smart-query status: lexical hits and direct slices now emit deterministic snippet text, with JSON and Markdown output exercised live.
- [ ] competitive ranking quality on representative memory queries
  - Status: still untestable until smart-query has broader fixtures, corpus samples, and side-by-side qmd comparisons.
- [ ] no obvious regression versus QMD on target workflows
  - Status: partially improving, but still unproven outside the tiny deterministic corpus.

## Review notes
- Current parity is no longer zero, but it is still narrow and explicitly fixture-backed.
- The biggest immediate parity gap is now collection/index lifecycle behavior and side-by-side qmd comparison coverage.
- The codebase has crossed the line from scaffold-only to runnable raw retrieval, which makes the next work substantially more concrete.
