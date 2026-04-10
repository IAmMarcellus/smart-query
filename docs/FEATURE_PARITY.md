# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

Legend:
- [x] runnable and evidenced in smart-query
- [~] partially implemented or fixture-only
- [ ] not implemented yet

## Evidence gathered on 2026-04-10
- smart-query still passes `make check` after the latest parity-review pass.
- The workspace now has 41 passing tests, including registry/lifecycle coverage, collection-registry refresh coverage, persisted per-file metadata coverage, dedicated search JSON/human-output contract tests, and eight live qmd side-by-side tests for `search`, `get`, `ls`, `multi-get --md`, and `status`.
- Live `qmd` on the same two-file fixture corpus was previously exercised again with a temporary named index via `collection add --name`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, `status`, and `collection remove`.
- Live `qmd` behavior on that corpus confirms these important contracts:
  - indexed files are addressed as `qmd://<collection>/<file>` URIs
  - `search --json` returns qmd URI paths plus diff-style snippets
  - default `search` output is human-readable result blocks with `file:line`, `docid`, title, percent score, and diff-style snippets
  - `get` defaults to plain text slices, not JSON
  - `multi-get --md` accepts a comma-separated list and emits title/truncation-oriented Markdown output
  - `status` reports collection, model, and device state, not just corpus counts
- Fresh live qmd checks this run also confirm:
  - `ls` defaults to plain-text rows with file size, mtime, and qmd URI path, not JSON
  - `multi-get "qmd://sq-fixtures/*.md" --md` works, but headings are bare file paths plus title blocks rather than qmd URIs
  - `multi-get "qmd://sq-fixtures/*.md:2" --md` matched no files on qmd, so smart-query's current line-suffixed glob expansion is extra behavior, not parity evidence
- smart-query now runs `search`, `get`, `multi-get`, `collection`, `ls`, and `status` against the fixture corpus.
- smart-query now resolves qmd URI targets for `get` and `multi-get` through a registered collection in `state/collections.json`.
- smart-query can now emit qmd-style URI paths for `ls`, `search`, `get`, `multi-get`, and `status` from stored collection metadata.
- smart-query `get` now defaults to qmd-like plain-text slices, while `--json` preserves explicit structured output for tests and programmatic workflows.
- smart-query `ls` now defaults to qmd-like size/mtime/path rows, while `--json` preserves explicit structured output for tests and programmatic workflows.
- smart-query now expands glob-style `multi-get` targets on the runnable subset and returns explicit no-match errors for unmatched glob patterns.
- smart-query `multi-get --md` now emits bare file headings, extracted titles, fenced snippets, and truncation notices that are much closer to qmd's human output.
- smart-query now has a runnable `update` command that rescans one or all registered collections and persists scan summaries into `state/collections.json`.
- smart-query `status` now includes explicit index, models, and device sections plus registry-backed collection scan summaries in both human and `--json` output, with a live-scan fallback when a selected collection has not been updated yet.
- smart-query `update` now also persists per-file metadata snapshots including collection-relative path, byte size, line count, modified time, and extracted title.
- smart-query `ls` can now use that persisted per-file metadata for selected collections, and `status --json` now exposes the same snapshot directly.
- smart-query `search` now defaults to qmd-like human-readable hit blocks and accepts `--json` as the explicit structured-output path; the JSON payload still emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` fields while preserving raw `source`, `score`, `hit_source`, and `raw_snippet` details.
- smart-query now also has live qmd-backed side-by-side tests that lock fixture-corpus contracts for `search`, exact `get`, exact `ls` rows, `multi-get --md`, and `status`, and `search` now has both a trust-query top-hit contract test plus a two-hit `line mapping` contract test.
- smart-query now also has live qmd-backed ordering coverage for the tied two-hit `line mapping` query, and the current coarse scorer intentionally collapses those equal-coverage hits into the same score bucket so deterministic path ordering matches qmd on the current fixture corpus.
- smart-query `search` now also exposes a heuristic `score_percent` field, renders default human scores as `NN% (<raw> raw)`, and has a live qmd-backed side-by-side check that keeps the current fixture-corpus default-output score percents within a one-point tolerance for `trust` and `line mapping`.
- The `ls` human-output padding drift found in the previous implementation is now fixed, so the current fixture-corpus `ls` rows match live qmd exactly.
- `status` now accurately reports `update` in the implemented-command list instead of under-reporting the runnable surface.
- smart-query still lacks real persistent per-file index metadata and qmd-level model/device state backed by actual indexing or embedding layers.
- Previous evidence from earlier 2026-04-10 runs still stands: local `qmd` exposes `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`. `qmd query` on this host also attempted a first-run generation-model download.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run generation-model download previously observed.
  - smart-query status: no functional implementation yet.
- [~] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned qmd docids, qmd URI paths, titles, and diff-style snippets from an indexed collection.
  - smart-query status: runnable fixture-backed lexical search with deterministic smoke tests, live CLI verification, qmd-like human-default result blocks, qmd-style `docid` / `file` / `title` / exact snippet fields in JSON, preserved raw line-range/hit-source metadata, structured `score_percent`, and live qmd side-by-side tests that now lock the trust-query top hit plus both `line mapping` hits by docid, URI path, title, exact snippet text, current fixture ordering, and default-output score percents within a one-point tolerance.
  - remaining gaps: direct-scan and line-based only, no representative broader-corpus evidence, and the remaining drift is now in exact structured score semantics versus qmd JSON score behavior.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [~] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested slice as plain text from a `qmd://...` target.
  - smart-query status: runnable bare-path and qmd-URI resolution with deterministic line slicing, live CLI verification, and a live qmd side-by-side test that matches fixture-corpus output exactly.
  - remaining gaps: the broader lifecycle/index layer is still thinner than qmd, and evidence is still trapped in the tiny deterministic corpus.
- [~] `multi-get` batch fetch
  - QMD baseline: live smoke test accepted a comma-separated `qmd://...` list and returned title/truncation-oriented Markdown output.
  - smart-query status: runnable JSON and `--md` output for deterministic corpus targets, now accepts comma-separated bare-path and qmd URI lists, expands glob-style `multi-get` targets on the current corpus, and renders bare file headings, extracted titles, fenced snippets, and truncation notices for the human Markdown path.
  - remaining gaps: the Markdown output is now key-contract locked against live qmd on the two-file fixture corpus, but it is still not covered across broader corpora, and the current line-suffixed glob behavior is still extra behavior rather than parity evidence.

## Index and maintenance
- [~] collection add/list/remove/rename/show
  - QMD baseline: add/update/remove verified live, full family exposed in CLI help.
  - smart-query status: implemented with a real registry file in `state/collections.json`, registry-backed scan summaries, and live verification on the `sq-fixtures` corpus.
  - remaining gaps: output semantics still differ from qmd, and registry metadata is now richer than a coarse summary but still stops short of qmd-like pattern/update-command/index-health state.
- [~] `ls` indexed file inspection
  - QMD baseline: live smoke test listed qmd URIs plus file size and mtime metadata.
  - smart-query status: runnable file listing for the loaded deterministic corpus, it resolves qmd URIs through registered collection metadata, it now defaults to qmd-like size/mtime/path rows with `--json` as an explicit structured-output escape hatch, and the current fixture-corpus rows now match live qmd exactly in the side-by-side harness.
  - remaining gaps: the persisted file metadata is still snapshot-based rather than a real index/file-state layer, and the CLI shape still differs from qmd's positional collection syntax.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [~] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: runnable human-readable default status output plus explicit `--json`, with corpus root, registry-backed collection name/root/display-root/qmd prefix, document count, line count, latest-update timestamps, persisted scan-summary metadata, and explicit index/model/device sections. The human summary now also reports `update` in the implemented command list.
  - remaining gaps: it now exposes persisted per-file metadata, but it still lacks richer index-health, embedding state, and real device/model detection, and the live comparison currently locks section-contract presence rather than full text parity.
- [~] `update`
  - QMD baseline: live smoke test re-indexed the temporary collection.
  - smart-query status: runnable rescans for one or all registered collections, persisting document-count, line-count, total bytes, latest-modified, and last-scanned summaries plus per-file metadata snapshots into the collection registry.
  - remaining gaps: this is still snapshot-oriented direct-scan lifecycle metadata, not a persistent postings/vector index like qmd.
- [ ] `embed`
  - QMD baseline: exposed in live CLI help and status output.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `cleanup`
  - QMD baseline: exposed in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.

## Addressing and output compatibility
- [x] qmd-style `qmd://collection/file` addressing on the runnable subset
  - QMD baseline: used consistently across `ls`, `get`, `multi-get`, and search results.
  - smart-query status: input/output URI behavior now works through stored collection metadata for `ls`, `search`, `get`, `multi-get`, and `status` on the current corpus.
  - remaining gaps: broader lifecycle, file-state, and human-output parity gaps still remain elsewhere.
- [x] comma-separated `multi-get` target lists
  - QMD baseline: supported.
  - smart-query status: supported for bare paths and qmd URI lists.
- [x] glob-style `multi-get` target selection
  - QMD baseline: supported in target workflows.
  - smart-query status: implemented and live-verified on the registered fixture corpus.
  - remaining gaps: qmd did not accept a line-suffixed glob in the live check, so smart-query should treat that behavior as extra rather than parity evidence.
- [x] qmd-like default human output for `get`
  - QMD baseline: plain text `get`.
  - smart-query status: `get` now returns plain-text slices by default, with `--json` as an explicit opt-in.
- [~] qmd-like default human output for `search`
  - QMD baseline: human-readable hit blocks with `file:line`, `docid`, title, percent score, and diff-style snippets.
  - smart-query status: `search` now defaults to human-readable hit blocks with `file:line`, `docid`, title, qmd-like percent score display plus preserved raw score in parentheses, and qmd-like snippets, while `--json` remains available for structured parity/testing.
  - remaining gaps: the display path is now much closer, but the percent is still heuristic and the structured score contract still differs from qmd.
- [~] qmd-like default human output for `status`
  - QMD baseline: metadata-rich `status`.
  - smart-query status: `status` now defaults to a human-readable summary with explicit `--json`, it now has explicit index/model/device sections, persisted scan-summary lifecycle metadata, and a live qmd-backed test that confirms those sections stay present on the fixture corpus.
  - remaining gaps: smart-query still does not expose qmd-like persistent index/model/device reality, only honest retrieval-engine direct-scan metadata plus coarse registry summaries.
- [~] qmd-like default human output for `multi-get`
  - QMD baseline: title-aware Markdown `multi-get`.
  - smart-query status: `multi-get --md` now follows qmd more closely with bare-file headings, extracted titles, fenced snippets, and truncation notices.
  - remaining gaps: the key fixture-corpus contract is now locked against live qmd, but broader-corpus behavior and stricter whole-block parity snapshots still remain.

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
  - smart-query status: the loader now preserves both repo-relative and collection-relative paths for the current corpus model.
- [x] trustworthy line ranges inside the fixture corpus
  - smart-query status: line-mapping helpers, `path:start_line` resolution, and regression tests cover line slices end to end for the deterministic corpus.
- [x] trustworthy snippets inside the fixture corpus
  - smart-query status: lexical hits and direct slices emit deterministic snippet text, with JSON and Markdown output exercised live.
- [ ] competitive ranking quality on representative memory queries
  - Status: still unproven until smart-query has broader fixtures, collection-aware search, and side-by-side qmd comparisons beyond the tiny corpus.
- [ ] no obvious regression versus QMD on target workflows
  - Status: still false for broader workflow parity. `get` and `ls` now have exact fixture-corpus side-by-side coverage, `search` now has key-contract coverage, and the runnable surface is more compatible than before, but drop-in compatibility still fails for richer collection metadata, persistent index/model/device state, and qmd's fuller search-output contract.

## Review notes
- The project has real runnable progress now, but the honest parity state is still partial.
- The most important near-term gap is no longer raw collection addressing, it is no longer `get` default formatting, it is no longer `ls` default formatting, it is no longer `status` being JSON-only, it is no longer a stub-only `update` command, it is no longer search being JSON-only by default, and it is no longer search showing only raw lexical scores on the human path. The next real gap is tightening exact structured score semantics, then extending the new per-file metadata snapshots into richer index/health semantics on a less toy corpus.
- Collection lifecycle follow-through, search-output parity, update semantics, and broader-corpus comparison evidence should stay ahead of any stronger parity claims.
