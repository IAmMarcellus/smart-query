# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

Legend:
- [x] runnable and evidenced in smart-query
- [~] partially implemented or fixture-only
- [ ] not implemented yet

## Evidence gathered on 2026-04-10
- smart-query still passes `make check` after this review pass.
- The workspace now has 10 passing tests, including a new CLI test for comma-separated `multi-get` targets.
- Live `qmd` on the same two-file fixture corpus was exercised again with a temporary named index via `collection add --name`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, `status`, and `collection remove`.
- Live `qmd` behavior on that corpus confirms these important contracts:
  - indexed files are addressed as `qmd://<collection>/<file>` URIs
  - `search --json` returns qmd URI paths plus diff-style snippets
  - `get` defaults to plain text slices, not JSON
  - `multi-get --md` accepts a comma-separated list and emits title/truncation-oriented Markdown output
  - `status` reports collection, model, and device state, not just corpus counts
- smart-query still runs `search`, `get`, `multi-get`, `ls`, and `status` against the fixture corpus.
- smart-query now accepts repeated args or a comma-separated bare-path list for `multi-get`.
- smart-query still rejects qmd URI targets and still lacks collection-backed addressing, glob-style `multi-get`, and qmd-like default output semantics.
- Previous evidence from earlier 2026-04-10 runs still stands: local `qmd` exposes `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`. `qmd query` on this host also attempted a first-run generation-model download.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run generation-model download previously observed.
  - smart-query status: no functional implementation yet.
- [~] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned qmd URI paths and diff-style snippets from an indexed collection.
  - smart-query status: runnable fixture-backed lexical search with deterministic smoke tests and live CLI verification.
  - remaining gaps: direct-scan and line-based only, no collection filters, no qmd-style output modes, no representative broader-corpus evidence.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [~] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested slice as plain text from a `qmd://...` target.
  - smart-query status: runnable bare-path `path:start_line` resolution with deterministic line slicing and live CLI verification.
  - remaining gaps: no qmd URI target support, default output is JSON instead of plain text, no collection metadata layer.
- [~] `multi-get` batch fetch
  - QMD baseline: live smoke test accepted a comma-separated `qmd://...` list and returned title/truncation-oriented Markdown output.
  - smart-query status: runnable JSON and `--md` output for deterministic corpus targets, and now accepts comma-separated bare-path lists.
  - remaining gaps: no qmd URI support, no glob-pattern support, markdown output contract still diverges from qmd.

## Index and maintenance
- [ ] collection add/list/remove/rename/show
  - QMD baseline: add/update/remove verified live, full family exposed in CLI help.
  - smart-query status: no functional implementation yet.
- [~] `ls` indexed file inspection
  - QMD baseline: live smoke test listed qmd URIs plus file size and mtime metadata.
  - smart-query status: runnable file listing for the loaded deterministic corpus.
  - remaining gaps: outputs bare repo-relative paths only, no collection/index metadata, no qmd URI addressing.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [~] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: runnable status output for corpus root, document count, line count, and implemented-vs-stub command surface.
  - remaining gaps: no persistent index, no collection health, no model/device info, no embedding state.
- [ ] `update`
  - QMD baseline: live smoke test re-indexed the temporary collection.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `embed`
  - QMD baseline: exposed in live CLI help and status output.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `cleanup`
  - QMD baseline: exposed in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.

## Addressing and output compatibility
- [ ] qmd-style `qmd://collection/file` addressing
  - QMD baseline: used consistently across `ls`, `get`, `multi-get`, and search results.
  - smart-query status: unsupported today; only repo-relative fixture paths work.
- [~] comma-separated `multi-get` target lists
  - QMD baseline: supported.
  - smart-query status: now supported for bare paths.
  - remaining gaps: qmd URI lists and glob patterns still fail.
- [ ] qmd-like default human output for `get`, `multi-get`, `ls`, and `status`
  - QMD baseline: plain text `get`, metadata-rich `ls`/`status`, and title-aware Markdown `multi-get`.
  - smart-query status: JSON-centric outputs and a thinner markdown formatter.

## AI and integration surface
- [ ] clean library interface for OpenMem
  - smart-query status: retrieval helpers exist in core, but no stable OpenMem-facing integration API is defined yet.
- [ ] `mcp` or equivalent agent-facing surface if required later
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred beyond MVP.
- [ ] `bench` or equivalent benchmark harness
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred and still absent.

## Result-quality expectations
- [x] trustworthy path output inside the fixture corpus
  - smart-query status: recursive loader preserves repo-relative paths consistently for its current corpus model.
- [x] trustworthy line ranges inside the fixture corpus
  - smart-query status: line-mapping helpers, `path:start_line` resolution, and regression tests cover line slices end to end for the deterministic corpus.
- [x] trustworthy snippets inside the fixture corpus
  - smart-query status: lexical hits and direct slices emit deterministic snippet text, with JSON and Markdown output exercised live.
- [ ] competitive ranking quality on representative memory queries
  - Status: still unproven until smart-query has broader fixtures, collection-aware search, and side-by-side qmd comparisons beyond the tiny corpus.
- [ ] no obvious regression versus QMD on target workflows
  - Status: still false for CLI/addressing parity. The current implementation remains useful, but not yet drop-in compatible for workflows that depend on qmd URIs, collection lifecycle, or qmd-like output formats.

## Review notes
- The project has real runnable progress now, but the honest parity state is still partial.
- The most important near-term gap is no longer just “more code exists.” It is the mismatch between smart-query's current bare-path/JSON fixture interface and qmd's collection-backed URI/output behavior.
- Collection lifecycle, update semantics, addressing parity, and a comparison harness should stay ahead of broader parity claims.