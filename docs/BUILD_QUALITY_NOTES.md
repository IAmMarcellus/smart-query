# Build Quality Notes

This file stores implementation guidance, quality notes, and review findings for smart-query.

## Baseline standards
- Prefer clear Rust module boundaries over clever abstractions.
- Keep unsafe code out unless there is a very strong, benchmarked need.
- Use `cargo fmt`, `clippy`, and tests as baseline gates.
- Favor explicit types and data structures where they improve readability and debuggability.
- Keep path, offset, and line-mapping logic heavily tested.

## Modern Rust expectations
- idiomatic error handling with well-typed errors
- minimal global mutable state
- clear ownership boundaries between scanning, indexing, search, and formatting layers
- reproducible tests and fixtures
- benchmark-backed performance claims
- compatibility behavior covered by regression tests

## Review priorities
1. retrieval quality
2. snippet/path/line correctness
3. compatibility with target QMD workflows
4. maintainable crate boundaries
5. performance and startup characteristics

## 2026-04-10 review findings
- The repository has a clean small-workspace shape: `smart-query-core` owns corpus/result/retrieval logic and `smart-query-cli` stays thin.
- `make check` is green after this run.
- The test count is now 74 passing tests after the latest verification rerun. The widened parity surface is still green: the fifteen-query expanded-corpus hit-contract harness passes, the twenty-eight score probes stay within tolerance, the recursive `multi-get --md` parity harness is green, and the broader explicit qmd URI list plus explicit line-target missing-file behavior remains locked.
- A fresh validation rerun kept that quality picture stable too: all 16 live qmd side-by-side tests still pass, `cargo test --workspace` passes, `make check` stays green, the expanded-corpus live-qmd harness now covers fifteen exact-hit queries plus twenty-eight score probes, and there is still no benchmark harness in-repo, so any performance claim stronger than “quality gates are green” would still be premature.
- The latest compatibility slice stayed well-contained: the new collection registry lives in `smart-query-core`, while the CLI resolves qmd-style addressing through stored collection metadata instead of a formatting-only shim.
- The new registry scan-summary path is also reasonably contained: `smart-query-core::collection` owns the persisted metadata write path, while the CLI consumes that metadata for `status` and the new runnable `update` command.
- The new per-file snapshot path is also reasonably contained: `smart-query-core::collection` now owns file-level metadata extraction during `update`, while the CLI consumes it for `ls` and `status` without inventing a fake persistent index.
- The new glob-aware collection scope is also in the right place: `smart-query-core::collection` owns the stored pattern and applies it during snapshot refresh, while the CLI now applies the same stored glob during collection-backed loads so runtime behavior stays aligned with persisted metadata.
- One small but worthwhile robustness fix landed this run: collection-backed loads now apply the stored glob before trying to read a file as UTF-8 text, so ignored non-matching files no longer crash a `*.md` collection just because they live under the same root.
- Another small but worthwhile compatibility fix landed this run: line-suffixed `multi-get` globs like `qmd://<collection>/*.md:2` no longer expand into smart-query-only per-file targets and now fail with the same no-match contract as live qmd.
- Another small but worthwhile compatibility fix landed this run too: explicit qmd URI lists in `multi-get --md` now preserve qmd's URI-heading behavior when qmd keeps those headings, and explicit line-suffixed qmd URI lists now preserve qmd's rc-0 missing-file stderr contract instead of returning smart-query-only slices.
- Another small but worthwhile score-calibration fix landed this run too: short rare-leading bigrams like `aggregate registry` now get the extra early-line credit qmd appears to give on the expanded corpus, while single-term hits like `snapshot` on tiny two-body-line documents now take a small late-line penalty instead of staying artificially high.
- Another small but worthwhile score-calibration fix landed this run too: broader phrase scoring now treats connector words as low-signal filler for qmd-like score estimation, and compact short-line rare phrases can now take a late-start or spread penalty instead of staying artificially high.
- Another small but worthwhile score-calibration fix landed this run too: exact mixed-frequency phrases on short early body lines now get a small cohesion boost, and raw connector-bearing phrases can recover a small bridge boost when the full phrase appears verbatim on the matching line. That keeps `snippet stability` and `side by side parity` aligned with live qmd without backing away from the earlier filler-term de-emphasis.
- The newer snapshot-freshness path is in a decent place too: `smart-query-core::collection` now owns the snapshot-vs-live comparison logic, while the CLI just renders the resulting drift/freshness state in `status` and `ls --json`.
- The latest whole-registry follow-through is also in the right place: the CLI now distinguishes freshness reports from live-check failures via a small `CollectionFreshnessStatus` enum instead of collapsing everything into a fake success path, so missing roots and unreadable collection paths can surface honestly during all-collection `status` runs.
- The new glob-style `multi-get` support is also reasonably contained at the CLI boundary: target expansion now happens before slice resolution, and unmatched glob patterns fail explicitly instead of falling through to a less helpful document-not-found path.
- The collection registry should stay the source of truth for future lifecycle/file-state work too. Output-polish changes should not sneak collection behavior back into transient CLI-only flags.
- Typed errors and line-mapping helpers remain the strongest part of the current implementation. That is still the right trust-first foundation.
- Fresh smart-query smoke checks show the biggest remaining quality risk is no longer raw URI parsing, it is no longer `get` default formatting, it is no longer `ls` default formatting, it is no longer `status` being JSON-only, it is no longer a stub-only `update` command, it is no longer `search` ignoring its advertised `--json` split, it is no longer `search` showing only raw lexical scores on the human path, it is no longer the missing aggregate registry summary, and it is no longer the broader expanded-corpus hit-contract uncertainty for `qmd evidence`, `aggregate registry`, `aggregate registry health`, `snapshot drift`, `path and line mapping`, or `status output`. The side-by-side evidence gap is now narrower again, so the biggest remaining risk is additional broader-corpus `multi-get --md` path-formatting and target-shape evidence plus the remaining small score-only drifts on `qmd evidence`, `aggregate registry health`, `snapshot drift`, and `path and line mapping`, alongside the still-incomplete lifecycle/index/model/device backing behind the improved `status`, `ls`, and `multi-get` paths.
- The new `get --json`, `ls --json`, and `status --json` flags are good compatibility compromises: human defaults now track qmd more closely, while explicit structured output remains available for tests and automation.
- The same is now true for `search`: default output is human-readable, and `--json` is now an actually honored structured-output path instead of a no-op compatibility flag.
- The latest `multi-get --md` renderer is also a good compatibility move: the CLI now prefers qmd-like bare file headings, extracted titles, fenced snippets, and truncation notices over URI-heavy slice headings for the human path.
- The expanded `crates/smart-query-cli/tests/qmd_side_by_side.rs` integration test is a good quality step too: it now exercises live qmd comparisons for `search`, `get`, `ls`, `multi-get --md`, and `status` without forcing hard dependency failures when qmd is absent, and the latest `search` assertions now lock exact docid/path/title/snippet contracts for both the trust query and the two-hit `line mapping` query plus the current fixture ordering for that tied multi-hit case.
- One important testing-quality fix landed this run: the live qmd tests now serialize access through a shared lock. That is the right move because qmd mutates shared global collection/index state, and parallel Rust test execution was causing intermittent false failures.
- The small `ls` padding fix was worth doing. The previous implementation had a subtle human-output drift even after the broad shape matched qmd. Exact row parity on the fixture corpus is now protected by the live harness.
- `status` now reports the implemented command set more honestly by including `update`; that kind of small surface-accuracy fix matters in compatibility-first tooling.
- The live-scan fallback for `status` is also a good trust move: it avoids silently reporting zero files for a selected collection just because the registry metadata has not been refreshed yet.
- Using persisted file metadata for selected-collection `ls` is also a good move. It lets lifecycle-aware commands behave more like snapshot/index tooling once `update` has run, while the existing live-scan fallback keeps the no-snapshot path honest.
- The newer `metadata_source`, `collection_glob`, and `update_command` fields are worth keeping. They make the lifecycle boundary explicit instead of forcing users or tests to infer whether output came from a persisted snapshot or a live scan.
- The newer freshness summary is worth keeping too. It turns `status` from “a snapshot exists” into “the snapshot is current or stale”, which is a more honest retrieval-tool contract even before a real index exists.
- The newer whole-registry status behavior is worth keeping too. A registry-wide `status` run can now show both a stale-but-readable collection and a missing-root failure in the same output, which is a much more trustworthy operational story than only checking the actively selected collection.
- The new aggregate `registry` summary is worth keeping too. It gives the registry-backed lifecycle path a stable top-level contract for coverage, snapshot-state buckets, and drift totals instead of hiding that state only inside collection blocks.
- One architecture risk is now easier to see: multi-get target parsing exists in both `smart-query-core::retrieval` and the CLI's new `ParsedTargetReference`. That duplication is acceptable for a small step, but it should be consolidated into core before the command surface widens further.
- That maintainability pressure is now concrete, not hypothetical: `crates/smart-query-cli/src/main.rs` started this review cycle at 4007 lines, dropped to 2952 after extracting `cli.rs`, `formatting.rs`, `search.rs`, and `multi_get.rs`, dropped again to 2625 after extracting `ls.rs` plus `collection.rs`, dropped to 2605 after extracting `get.rs`, and is now down to 1806 after extracting `status.rs`. Those safe splits were the right move, but `main.rs` still concentrates shared corpus-loading helpers, multi-command orchestration, and a very large in-file test surface, so more boundary-focused extractions should happen before additional parity work lands there.
- `load_text_documents` still eagerly walks the filesystem on every command, and unscoped loads still read every discovered file as UTF-8 text. The new collection-backed path is safer because it now skips non-matching files before UTF-8 reads, but the direct-scan architecture is still not a modern production retrieval boundary for mixed or larger corpora.
- The lexical engine is still a direct line-by-line scan with simple term scoring. That is fine for a first correctness slice, but not enough for wider ranking or performance claims.
- `SearchRequest.mode` exists in the public core API, but the current lexical path does not use it meaningfully yet. That is not a bug by itself, but it is a sign the public contract is ahead of the implemented behavior.
- `run_search` now takes a better compatibility compromise: it emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` fields while preserving raw line-range and hit-source detail in the same payload. That keeps trust/debuggability intact while narrowing the drop-in gap.
- The newest `search` improvement is a good compatibility move: the structured payload now uses a qmd-like normalized `score` field while preserving lexical trust/debug evidence separately as `raw_score`. That is a better drop-in compromise than overloading qmd's `score` name with smart-query's internal raw scorer.
- The newest remaining `search` drift is now narrower and more honest: broader query/corpus coverage plus whatever uncovered inflection/snippet-selection or second-decimal expanded-corpus score cases remain beyond the newly calibrated named probes, which now also include `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold`, plus the newly tightened `path and line mapping` phrase case. The human path now shows qmd-like percent display while preserving raw lexical score evidence, the current tied multi-hit ordering drift on the fixture corpus is fixed and locked by both core and live qmd tests, and broader expanded-corpus score drift now has a real regression guard instead of only ad hoc probe output.
- The new best-hit-per-document / strongest-query-coverage behavior is a good compatibility move too. It keeps the runnable lexical slice from leaking weaker same-document or weaker partial-document hits when the expanded live qmd corpus clearly prefers one stronger document result.
- The new canonical-only fallback-snippet behavior is a good compatibility move too. It avoids claiming the exact matched line is qmd-like evidence when a document only matched through singular/plural normalization and live qmd instead anchored the visible snippet at the top of the document.
- The new four-file expanded parity corpus is worth keeping. It gives `search` a broader live qmd contract without forcing the whole repository to rewrite the original tiny fixture-count assumptions that still support the existing lifecycle/status tests.
- One maintainability issue remains visible in the CLI layer: `main.rs` is still doing shared loading/orchestration work and carrying a large in-file test module even after the status extraction. That is acceptable for this early slice, but future search/output/index growth should keep splitting runtime and test surfaces into smaller modules before the file becomes a change hotspot again.
- There is still no benchmark harness, and fresh repo inspection this run still found no `benches/` tree, so any performance or retrieval-quality claims beyond the tiny corpus would be premature.
- Fresh live-qmd evidence from this run confirmed the comparison target still exposes `qmd bench <fixture.json>`, which makes smart-query's missing benchmark harness an explicit parity gap rather than just a nice-to-have.

## Standards to add before implementation lands further
- Add CLI integration tests that lock qmd-style addressing and output behavior, not just core helper behavior.
- Keep the new side-by-side comparison coverage against local qmd for `search`, `get`, `multi-get`, `ls`, and `status`, then widen `search` coverage from the current trust-query plus `line mapping` hit-contract, ordering, default-score-percent checks, JSON-score checks, and the now-locked expanded-corpus `qmd evidence` / `aggregate registry` / `aggregate registry health` / `snapshot drift` / `path and line mapping` / `status output` / `snippet` / `snippet stability` / `side by side parity` / `registries` / `matters` / `summary` / `cell wants` / `corpus` / `memory` / `ship cargo workspace` / `cargo workspace scaffold` evidence into broader-corpus query coverage while keeping the new aggregate registry summary and whole-registry freshness checks honest.
- Add collection/update tests as soon as metadata exists so lifecycle behavior does not drift. Registry-refresh coverage is now in place for both collection summaries and per-file metadata; extend it again as index/health metadata expands.
- Add dedicated regression coverage for qmd glob-target behavior and its human-facing output, not just successful target expansion.
- Introduce an indexed/metadata-backed corpus boundary before widening the corpus much further.
- Decide early whether one-line hits remain the right search unit or whether adjacent lines should be grouped into chunks for better ranking.
- Add a benchmark harness before making any “fast” or “beats qmd” claims.
- Consider property-based tests for line and snippet boundaries, because those invariants are easy to get subtly wrong.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, repeatable gates, and side-by-side evidence.
- A green `clippy` run matters, but it is not enough. For this project, interface compatibility and retrieval trust are the real quality bar.
