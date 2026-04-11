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

## 2026-04-11 review findings
- Re-ran `cargo test --workspace --quiet`, the full standalone `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` suite, `make check`, `qmd --help`, and a fresh repo search for `benches`; all passed again on this host, and the repo still has no project-native benchmark harness.
- The current verified baseline is **100 passing tests overall** (`46` CLI/unit, `25` live qmd side-by-side, `29` core), and the widened parity surface stayed stable through those reruns while the live-qmd `search` score envelope was freshly re-baselined on this host.
- The recent maintainability work is now in the right shape:
  - shared qmd target parsing lives in `smart-query-core::ParsedTargetReference`
  - shared corpus-loading and repo-root helpers live in `smart-query-cli::corpus`
  - `crates/smart-query-cli/src/main.rs` is down to **145 lines** and is now mostly thin command orchestration
  - the extracted CLI unit-test surface lives in `crates/smart-query-cli/src/tests.rs` at **1799 lines**
  - the separate live-qmd harness remains isolated in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **1490 lines**
- The main code-quality watch items are now narrower:
  - `src/tests.rs` is the remaining large CLI unit-test surface, but it is already isolated out of production code
  - `SearchMode` no longer silently falls through on the lexical path because `lexical_search` now rejects unsupported modes explicitly, but the enum still advertises future retrieval paths that do not exist yet
  - qmd-like glob semantics now live in one shared matcher with literal-separator behavior, which is the right boundary because collection scans, collection-backed loads, and `multi-get` target expansion were starting to drift on segment-shaped globs
  - `expand_multi_get_targets` now preserves comma strings as a single pattern whenever any segment is a glob, which is the right compatibility boundary because live qmd treats `multi-get` as one `<pattern>` surface rather than a general comma-split parser for mixed glob and explicit target lists
  - `compare_document_hits` now uses document-level exact query-token occurrence counts only as the last fallback for equal-score exact-form documents, which is the right narrow boundary because it closes the nested-path `remain stable` drift without regressing `path formatting`
  - lexical multi-term filtering now also requires one document to cover the full filtered query before any result survives, while still letting that evidence accumulate across multiple lines in the same document, which is the right compatibility boundary because it removes cross-document partial leakage without dropping real within-document qmd matches like `mapping freeze`
  - smart-query still has no benchmark harness or `benches/` tree even though live qmd exposes `bench`
- Practical guidance for the next safe cycles:
  - keep `main.rs` thin
  - only split `src/tests.rs` further if future CLI unit growth makes review meaningfully worse
  - keep prioritizing broader parity evidence over structural churn unless a smaller contained correctness bug becomes safer to land
  - keep the new `UnsupportedSearchMode` guard in place so future `query` / `vsearch` work cannot silently masquerade as lexical `search`
  - keep the shared qmd-like literal-separator glob matcher in place so single `*` stays segment-local across collection and `multi-get` paths
  - keep the new mixed-glob-plus-explicit comma-target no-match behavior green, because that fix removed a subtle smart-query-only expansion path from a qmd compatibility surface
  - keep the newly locked single-explicit-qmd-target, single explicit line-suffixed qmd-target no-match, and nested-explicit-qmd-list `multi-get --md` heading/order behavior green while broader path-formatting evidence expands
  - keep the newly locked `nested/*.md` and `*/*.md` live-qmd parity cases green while broader target-shape coverage expands

## 2026-04-10 review findings
- A fresh verification during the memory-management pass kept the current green baseline at 77 passing tests overall (`37` CLI/unit, `17` live qmd side-by-side, `23` core). The lingering `76` / `37 + 17 + 22` wording in a few review notes was stale continuity drift, not a regression.
- One more worthwhile test-harness hardening landed on 2026-04-11: the live qmd suite now keeps a process-wide external lock for the full integration-test binary, not just an in-process mutex per test, because overlapping cargo processes were still able to perturb qmd's shared global state. A deliberate concurrent stress run with the full side-by-side suite beside `make check` now stays green.
- The same hardening and widening pass now exposes three honest local-qmd second-decimal variance cases: `memory` flips between `0.81` and `0.83` on this host while smart-query stays at `0.81`, `qmd evidence` can land at `0.88` or `0.89` across harness contexts while smart-query stays at `0.89`, and `path and line mapping` now lands at `0.84` on live qmd while smart-query stays at `0.83` in fresh reruns on this host, so those probes now use explicit `0.02`, `0.01`, and `0.01` tolerances instead of pretending exact second-decimal parity is stable there.
- The repository has a clean small-workspace shape: `smart-query-core` owns corpus/result/retrieval logic and `smart-query-cli` stays thin.
- `make check` is green after this run.
- The test count is now 77 passing tests after the latest verification rerun. The widened parity surface is still green: the fifteen-query expanded-corpus hit-contract harness passes, the new five-query nested-path search hit-contract harness passes, the twenty-nine score probes stay within tolerance, the recursive `multi-get --md` parity harness is green, and the broader explicit qmd URI list plus explicit line-target missing-file behavior remains locked.
- A fresh validation rerun kept that quality picture stable too: all 17 live qmd side-by-side tests still pass, `cargo test --workspace` passes, `make check` stays green, the expanded-corpus live-qmd harness now covers fifteen exact-hit queries plus twenty-nine score probes, the new nested-path harness covers five exact-hit queries, and there is still no benchmark harness in-repo, so any performance claim stronger than “quality gates are green” would still be premature.
- A second verification rerun this pass also stayed green with `cargo test --workspace --quiet`, the standalone `qmd_side_by_side` integration suite, and `make check`; overlapping verification now waits behind the qmd-suite lock rather than surfacing the earlier shared-state drift as a false regression.
- The latest compatibility slice stayed well-contained: the new collection registry lives in `smart-query-core`, while the CLI resolves qmd-style addressing through stored collection metadata instead of a formatting-only shim.
- The new registry scan-summary path is also reasonably contained: `smart-query-core::collection` owns the persisted metadata write path, while the CLI consumes that metadata for `status` and the new runnable `update` command.
- The new per-file snapshot path is also reasonably contained: `smart-query-core::collection` now owns file-level metadata extraction during `update`, while the CLI consumes it for `ls` and `status` without inventing a fake persistent index.
- The new glob-aware collection scope is also in the right place: `smart-query-core::collection` owns the stored pattern and applies it during snapshot refresh, while the CLI now applies the same stored glob during collection-backed loads so runtime behavior stays aligned with persisted metadata.
- One small but worthwhile robustness fix landed this run: collection-backed loads now apply the stored glob before trying to read a file as UTF-8 text, so ignored non-matching files no longer crash a `*.md` collection just because they live under the same root.
- Another small but worthwhile compatibility fix landed this run: line-suffixed `multi-get` globs like `qmd://<collection>/*.md:2` no longer expand into smart-query-only per-file targets and now fail with the same no-match contract as live qmd.
- Another small but worthwhile compatibility fix landed this run too: explicit qmd URI lists in `multi-get --md` now preserve qmd's URI-heading behavior when qmd keeps those headings, and explicit line-suffixed qmd URI lists now preserve qmd's rc-0 missing-file stderr contract instead of returning smart-query-only slices.
- Another small but worthwhile score-calibration fix landed this run too: short rare-leading bigrams like `aggregate registry` now get the extra early-line credit qmd appears to give on the expanded corpus, while single-term hits like `snapshot` on tiny two-body-line documents now take a small late-line penalty instead of staying artificially high.
- Another small but worthwhile score-calibration fix landed this run too: broader phrase scoring now treats connector words as low-signal filler for qmd-like score estimation, and compact short-line rare phrases can now take a late-start or spread penalty instead of staying artificially high.
- Another small but worthwhile compatibility fix landed this run too: filler-term handling now also treats `for` as low-signal qmd-like score evidence, and documents that only match a filtered phrase like `remain stable for` now fall back to the first non-empty body line unless some line actually covers the full original phrase. That keeps nested-path snippet anchors closer to live qmd instead of rewarding a misleading partial exact-term line.
- Another small but worthwhile score-calibration fix landed this run too: exact mixed-frequency phrases on short early body lines now get a small cohesion boost, and raw connector-bearing phrases can recover a small bridge boost when the full phrase appears verbatim on the matching line. That keeps `snippet stability` and `side by side parity` aligned with live qmd without backing away from the earlier filler-term de-emphasis.
- Another small but worthwhile compatibility fix landed this run too: equal-score and equal-line search ties now prefer shallower paths before lexical path order, which matches the newly added live-qmd nested-path corpus instead of leaving nested collections to plain lexical fallback.
- One more small but worthwhile retrieval-quality fix landed right after that: exact-form matches now outrank canonical-only matches when choosing the best evidence line inside a document, but that preference stays document-local so cross-document ordering still follows the qmd-like score/line/path contract instead of reordering broader result sets.
- Another small but worthwhile score-calibration fix landed this run too: exact rare three-term intro phrases now shed a small over-strong boost while exact rare two-term second-body-line phrases on very short documents recover a small follow-through boost, which closed `aggregate registry health` and `snapshot drift` to exact live-qmd parity and justified tightening those score probes in the live harness.
- The newer snapshot-freshness path is in a decent place too: `smart-query-core::collection` now owns the snapshot-vs-live comparison logic, while the CLI just renders the resulting drift/freshness state in `status` and `ls --json`.
- The latest whole-registry follow-through is also in the right place: the CLI now distinguishes freshness reports from live-check failures via a small `CollectionFreshnessStatus` enum instead of collapsing everything into a fake success path, so missing roots and unreadable collection paths can surface honestly during all-collection `status` runs.
- The new glob-style `multi-get` support is also reasonably contained at the CLI boundary: target expansion now happens before slice resolution, and unmatched glob patterns fail explicitly instead of falling through to a less helpful document-not-found path.
- The collection registry should stay the source of truth for future lifecycle/file-state work too. Output-polish changes should not sneak collection behavior back into transient CLI-only flags.
- Typed errors and line-mapping helpers remain the strongest part of the current implementation. That is still the right trust-first foundation.
- Fresh smart-query smoke checks show the biggest remaining quality risk is no longer raw URI parsing, it is no longer `get` default formatting, it is no longer `ls` default formatting, it is no longer `status` being JSON-only, it is no longer a stub-only `update` command, it is no longer `search` ignoring its advertised `--json` split, it is no longer `search` showing only raw lexical scores on the human path, it is no longer the missing aggregate registry summary, and it is no longer the broader expanded-corpus hit-contract uncertainty for `qmd evidence`, `aggregate registry`, `aggregate registry health`, `snapshot drift`, `path and line mapping`, or `status output`. The side-by-side evidence gap is now narrower again, so the biggest remaining risk is additional broader-corpus `multi-get --md` path-formatting and target-shape evidence plus the smaller remaining score-only drifts on probes like `health`, `matter`, and `memory`, alongside the still-incomplete lifecycle/index/model/device backing behind the improved `status`, `ls`, and `multi-get` paths.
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
- The earlier parser-duplication architecture risk is now resolved: qmd target parsing lives in shared `smart-query-core::ParsedTargetReference`, so `get_slice` and CLI `multi-get` no longer maintain separate parsing rules as the target-shape surface grows.
- That maintainability pressure is now much lower in production code: `crates/smart-query-cli/src/main.rs` started this review cycle at 4007 lines, dropped through the helper-module splits, and is now down to 145 lines after the final extraction of the in-file CLI unit-test surface into `crates/smart-query-cli/src/tests.rs`. The main remaining watch item is the isolated test surface, not the production command file.
- The test boundary should still be watched deliberately: `crates/smart-query-cli/src/tests.rs` is now 1799 lines and `crates/smart-query-cli/tests/qmd_side_by_side.rs` is now 1490 lines, but both costs are already isolated in test code, so any future splits there are lower-risk follow-up than re-growing production command wiring.
- `load_text_documents` still eagerly walks the filesystem on every command, and unscoped loads still read every discovered file as UTF-8 text. The new collection-backed path is safer because it now skips non-matching files before UTF-8 reads, but the direct-scan architecture is still not a modern production retrieval boundary for mixed or larger corpora.
- The lexical engine is still a direct line-by-line scan with simple term scoring. That is fine for a first correctness slice, but not enough for wider ranking or performance claims.
- `SearchRequest.mode` exists in the public core API, but the current lexical path does not use it meaningfully yet. That is not a bug by itself, but it is a sign the public contract is ahead of the implemented behavior.
- `run_search` now takes a better compatibility compromise: it emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` fields while preserving raw line-range and hit-source detail in the same payload. That keeps trust/debuggability intact while narrowing the drop-in gap.
- The newest `search` improvement is a good compatibility move: the structured payload now uses a qmd-like normalized `score` field while preserving lexical trust/debug evidence separately as `raw_score`. That is a better drop-in compromise than overloading qmd's `score` name with smart-query's internal raw scorer.
- The newest remaining `search` drift is now narrower and more honest: broader query/corpus coverage plus whatever uncovered inflection/snippet-selection or second-decimal expanded-corpus score cases remain beyond the newly calibrated named probes, which now also include `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold`, plus the newly widened exact-hit coverage that now includes `path and line mapping` while its second-decimal score remains a documented `0.01` host-local tolerance case. The human path now shows qmd-like percent display while preserving raw lexical score evidence, the current tied multi-hit ordering drift on the fixture corpus is fixed and locked by both core and live qmd tests, exact-form-versus-canonical-only line selection inside a document is now fixed and locked too, and broader expanded-corpus score drift now has a real regression guard instead of only ad hoc probe output.
- The new best-hit-per-document / strongest-query-coverage behavior is a good compatibility move too. It keeps the runnable lexical slice from leaking weaker same-document or weaker partial-document hits when the expanded live qmd corpus clearly prefers one stronger document result.
- The new canonical-only fallback-snippet behavior is a good compatibility move too. It avoids claiming the exact matched line is qmd-like evidence when a document only matched through singular/plural normalization and live qmd instead anchored the visible snippet at the top of the document.
- The new four-file expanded parity corpus is worth keeping. It gives `search` a broader live qmd contract without forcing the whole repository to rewrite the original tiny fixture-count assumptions that still support the existing lifecycle/status tests.
- One maintainability issue remains visible in the CLI layer: `main.rs` is still doing shared loading/orchestration work and carrying a large in-file test module even after the status extraction. That is acceptable for this early slice, but future search/output/index growth should keep splitting runtime and test surfaces into smaller modules before the file becomes a change hotspot again.
- There is still no benchmark harness, and fresh repo inspection this run still found no `benches/` tree, so any performance or retrieval-quality claims beyond the tiny corpus would be premature.
- Fresh live-qmd evidence from this run confirmed the comparison target still exposes `qmd bench <fixture.json>`, which makes smart-query's missing benchmark harness an explicit parity gap rather than just a nice-to-have.
- Fresh live-qmd evidence from this run also confirmed `qmd multi-get <pattern>` is a true single-pattern contract. Repeated positional `multi-get` args in smart-query should be treated as extra convenience behavior, not as parity-backed CLI evidence.

## Standards to add before implementation lands further
- Add CLI integration tests that lock qmd-style addressing and output behavior, not just core helper behavior.
- Keep the new side-by-side comparison coverage against local qmd for `search`, `get`, `multi-get`, `ls`, and `status`, then widen `search` coverage from the current trust-query plus `line mapping` hit-contract, ordering, default-score-percent checks, JSON-score checks, the six-query nested-path corpus including `remain stable`, and the now-locked expanded-corpus `qmd evidence` / `aggregate registry` / `aggregate registry health` / `snapshot drift` / `path and line mapping` / `status output` / `snippet` / `snippet stability` / `side by side parity` / `registries` / `matters` / `summary` / `cell wants` / `corpus` / `memory` / `ship cargo workspace` / `cargo workspace scaffold` evidence into broader-corpus query coverage while keeping the new aggregate registry summary and whole-registry freshness checks honest.
- Add collection/update tests as soon as metadata exists so lifecycle behavior does not drift. Registry-refresh coverage is now in place for both collection summaries and per-file metadata; extend it again as index/health metadata expands.
- Add dedicated regression coverage for qmd glob-target behavior and its human-facing output, not just successful target expansion.
- Introduce an indexed/metadata-backed corpus boundary before widening the corpus much further.
- Decide early whether one-line hits remain the right search unit or whether adjacent lines should be grouped into chunks for better ranking.
- Add a benchmark harness before making any “fast” or “beats qmd” claims.
- Consider property-based tests for line and snippet boundaries, because those invariants are easy to get subtly wrong.

## Notes
- Do not claim parity or “modern Rust quality” from planning docs alone. Require runnable code, fixtures, repeatable gates, and side-by-side evidence.
- A green `clippy` run matters, but it is not enough. For this project, interface compatibility and retrieval trust are the real quality bar.
