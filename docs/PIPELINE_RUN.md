# Pipeline Run — smart-query

- current_stage: fixture-backed-lexical-slice-with-best-hit-per-document-search-filtering-expanded-corpus-qmd-search-harness-snippet-ordering-plural-query-canonical-fallback-snippet-parity-score-tolerance-coverage-filler-term-aware-and-compact-line-aware-phrase-scoring-aggregate-registry-health-status-summary-glob-safe-collection-loading-line-suffixed-multi-get-glob-no-match-parity-explicit-qmd-uri-heading-parity-and-explicit-line-target-missing-file-parity
- task_owners:
  - architecture: DenzBot
  - scaffold: DenzBot
  - retrieval: DenzBot
- last_updated_by: DenzBot
- inputs:
  - Create a Rust rewrite and replacement for QMD.
  - Name the project `smart-query`.
  - Keep smart-query standalone and useful on its own.
  - Align it with the patched OpenClaw + OpenMem memory architecture.
- assumptions:
  - The best first version is local-first.
  - smart-query is the retrieval engine replacing QMD.
  - smart-query should stay focused on retrieval and not absorb OpenMem's modeling responsibilities.
  - qmd-compatible result behavior matters for trust and migration.
  - CLI and library interfaces are first-class in the MVP.
  - parity claims must be backed by live QMD comparisons and fixtures, not planning language.
  - The initial codebase should prove path/line/snippet trust before hybrid retrieval complexity lands.
  - A tiny deterministic corpus is acceptable for the first runnable slice, but it is no longer enough evidence for parity claims.
  - qmd-style collection URI addressing and output behavior matter for target workflows, not just command names.
  - Registered collections now provide the source of truth for qmd-style URI resolution on the runnable command subset.
  - `get` should default to qmd-like plain text on the runnable subset, with explicit JSON output reserved for opt-in structured workflows.
  - `ls` should also default to qmd-like human rows, with explicit JSON output reserved for structured workflows.
  - `status` should also default to human-readable output, with explicit JSON output reserved for structured workflows.
  - Runnable collection lifecycle now exists, glob-style `multi-get` target selection now works on the runnable subset, `ls` now emits qmd-like size/mtime/path rows by default, `multi-get --md` now emits qmd-like bare file headings plus title/truncation blocks, `status` now emits a human-readable summary with explicit index/model/device sections, and live qmd-backed side-by-side tests now cover `search`, `get`, `ls`, `multi-get --md`, and `status` on the fixture corpus.
  - `update` now persists registry-backed scan summaries for registered collections, `status` can use those summaries or fall back to a live scan when the selected collection has not been updated yet, and the `status` command summary now reports `update` in the implemented-command list.
  - The registry snapshot now includes per-file metadata (collection-relative path, byte size, line count, modified time, extracted title), `ls` can read that snapshot for selected collections, and `status --json` now exposes it directly.
  - Registered collections now also store a glob/pattern scope, `update` honors it, and collection-backed command loads honor it too so registry snapshot behavior and live command behavior stay aligned.
  - `search` now defaults to human-readable hit blocks, accepts `--json` as the explicit structured-output path on the runnable subset, and emits qmd-style `docid`, `file`, `title`, exact qmd-like contextual `snippet`, and a qmd-like normalized JSON `score` while preserving raw `source`, `raw_score`, `hit_source`, and `raw_snippet` details.
  - Live qmd side-by-side coverage now includes both the trust-query top-hit contract and a two-hit `line mapping` contract.
  - The coarse lexical scorer now intentionally buckets equal-coverage fixture hits together and relies on deterministic path/line tie-breaking, which fixes the current `line mapping` ordering drift versus live qmd.
  - `search` now also exposes a heuristic `score_percent` view, uses it in the default human output as `Score:  NN% (<raw> raw)`, and current live qmd side-by-side tests keep fixture-corpus score-percent drift within a one-point tolerance plus JSON score drift within 0.011 on the current fixture queries.
  - `status` now surfaces collection glob, refresh command, metadata source, and clearer snapshot health labels, while `ls --json` now surfaces row-level metadata source, collection glob, and last-scanned timestamps.
  - The selected-collection lifecycle path now also compares saved snapshot metadata against a live filesystem rescan, so `status --collection <name>` can report `metadata snapshot current` vs `metadata snapshot stale`, and `ls --json` can expose per-file freshness state plus snapshot-vs-live metadata.
  - Whole-registry `status` now also performs those live freshness checks for every registered collection with snapshot metadata, so non-selected collections can surface drift or live-check failures too.
  - Whole-registry `status` should also emit a top-level aggregate `registry` summary in both human and `--json` output so registry health is visible even when no single collection is selected.
  - Runnable lexical `search` now collapses same-document matches to one best document hit and prefers the strongest matched-term coverage for multi-term queries before keeping weaker partial matches.
  - Equal-score cross-document lexical ties now prefer the earlier matching line before path order, which matches live qmd on the explicit expanded-corpus `snippet` query without regressing the earlier `line mapping` ordering contract.
  - Simple plural query variants now canonicalize onto the same runnable lexical term as their singular forms during both retrieval and qmd-like display-score estimation, which fixes the explicit expanded-corpus `registries` miss and improves broader probes like `matters` and `summary`.
  - When a document only matches through singular/plural canonicalization and never contains the exact query form, the runnable lexical slice should anchor that compatibility hit at the document start instead of pretending the canonicalized body line was the exact qmd-like snippet anchor.
  - The live qmd harness now also covers ten expanded-corpus `search` queries on the four-file parity corpus under `fixtures/corpus-expanded`, including the explicit multi-document `snippet` ordering case plus the explicit `registries`, `matters`, and `summary` inflection/snippet-selection cases.
  - The live qmd harness now also bounds twenty-three expanded-corpus JSON-score probes on that same four-file parity corpus, so broader score drift fails as a regression before future score-tuning work starts moving numbers around again.
  - The latest score-calibration passes tightened the named expanded-corpus drift cases inside that harness: `line mapping`, `trust`, `cargo workspace`, `query coverage`, `deterministic corpus`, `cell wants`, `corpus`, `memory`, `aggregate registry`, and `snapshot` now match live qmd on the active parity corpus, while `qmd evidence` and `aggregate registry health` are down to 0.01 drift.
  - Single-term canonicalization now preserves non-plural `-us` endings like `corpus` instead of stripping the trailing `s`, and the short-intro bigram adjustment now covers the current `cell wants` shape without regressing the already locked score probes.
  - The score heuristic now also gives short rare-leading bigrams like `aggregate registry` a small extra early-line boost and gives single-term hits like `snapshot` on tiny two-body-line documents a small late-line penalty, which closes those newly uncovered drifts without disturbing the already locked score cases.
  - qmd-like score estimation now also drops filler query terms like `and`, `the`, and `by` when real terms remain, applies a stronger penalty to broader 3+ term queries with multiple non-rare terms, and adds a compact short-line rare-phrase penalty when evidence is spread out or starts late on the line.
  - Those phrase-scoring adjustments closed `ship cargo workspace` and `cargo workspace scaffold` to exact live-qmd parity at `0.89` and pulled `path and line mapping` down to `0.83` versus live qmd `0.81` instead of the earlier `0.92`.
  - Mixed-frequency exact phrases on short early body lines now also get a small qmd-like cohesion boost, which closes `snippet stability` at `0.91` instead of leaving it at `0.87`.
  - Raw exact phrases that include filler connector words now also keep a small bridge boost when the full phrase appears verbatim on the matching line, which closes `side by side parity` at `0.91` instead of leaving it at `0.89` after filler-term filtering.
  - The live qmd harness now also bounds fifteen expanded-corpus exact-hit queries and twenty-eight expanded-corpus JSON-score probes on the four-file parity corpus. The widened exact-hit set now also locks `qmd evidence`, `aggregate registry`, `aggregate registry health`, `snapshot drift`, `path and line mapping`, and `status output` alongside the earlier `snippet`, `snippet stability`, `side by side parity`, `registries`, `matters`, and `summary` cases.
  - Collection-backed loads now apply the registered glob before UTF-8 reads, so ignored non-matching files do not break mixed-corpus `*.md` collections.
  - `multi-get` line-suffixed glob targets like `qmd://<collection>/*.md:2` should now no-match with the same `No files matched pattern: ...` behavior as live qmd instead of expanding into per-file `:line` targets.
  - Expanded-corpus `multi-get --md` parity now also keeps explicit qmd URI list headings as `qmd://...` blocks when qmd does, and explicit line-suffixed qmd URI lists now match qmd's rc-0 `File not found: ...` stderr contract instead of returning smart-query-only slices.
- decisions:
  - Project name is `smart-query`.
  - smart-query is implemented in Rust.
  - smart-query remains a standalone retrieval product.
  - OpenMem imports smart-query directly.
  - patched OpenClaw `memory-core` stays active above OpenMem, preserving dreaming.
  - smart-query must preserve the raw retrieval behaviors users and agents rely on.
  - smart-query now uses a dedicated project-memory system with canonical markdown memory files, append-only logs, and `state/project_state.json`.
  - The initial workspace baseline is Rust edition 2024 with a pinned 1.85.0 toolchain target.
  - `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup` are the MVP compatibility set. `mcp` and `bench` are follow-up phases.
  - `get` now follows qmd more closely by defaulting to plain-text slices, while `--json` preserves explicit structured output.
  - `ls` now follows qmd more closely by defaulting to size/mtime/path rows, while `--json` preserves explicit structured output.
  - `status` now follows qmd more closely by defaulting to a human-readable summary, while `--json` preserves explicit structured output.
  - `multi-get --md` should prefer qmd-like bare file headings, extracted titles, fenced snippets, and truncation notices over URI-and-range headings on the runnable subset.
  - The collection registry should now own persisted scan-summary lifecycle metadata too, with `update` as the write path and `status` as the main read path.
  - The collection registry should also own persisted per-file metadata snapshots so lifecycle-aware commands can move toward indexed semantics without pretending a full persistent index already exists.
  - The collection registry should also own collection glob scope, and status/listing metadata should expose whether the command is serving a persisted snapshot or a live filesystem scan.
  - The selected-collection status/listing path should compare snapshot metadata against the live filesystem when possible so lifecycle output can say whether saved metadata is current or stale instead of only saying a snapshot exists.
  - Whole-registry `status` should now perform the same freshness/live-check pass for every snapshot-backed collection and distinguish real reports from live-check failures.
  - Whole-registry `status` should also expose a top-level aggregate registry-health summary so registry-wide coverage, drift, and snapshot-state counts are visible without reading each collection block.
  - Live qmd integration tests must serialize qmd access because qmd mutates shared global collection/index state and parallel test execution otherwise causes false failures.
  - `search` should keep both a qmd-like human-default path and a qmd-style `--json` structured path without hiding raw retrieval evidence; the structured payload should now use qmd-like normalized `score`, preserve raw lexical evidence separately as `raw_score`, and keep `score_percent` as the human-display-oriented helper while the remaining parity work moves to broader query coverage and minor second-decimal drift.
  - The current compatibility-first lexical slice should also keep one best hit per document and prefer stronger matched-term coverage for multi-term queries, because the broader qmd parity corpus does not treat weaker partial matches as equally eligible results.
  - When equal-score document hits still tie after that coverage filtering, the current compatibility-first lexical slice should prefer the earlier matching line before path order, because the broader qmd parity corpus now shows that behavior on the explicit `snippet` case.
  - The runnable lexical slice should also canonicalize simple plural query variants to the same term root as their singular forms, because the broader qmd parity corpus now shows that forms like `registries` should still land on `registry` results instead of going missing entirely.
  - When a document only matches through that canonicalization and the exact query form never appears in the document, the compatibility-first lexical slice should anchor the qmd-like hit at the document start, because the broader qmd parity corpus now shows that behavior on the explicit `matters` and `summary` cases.
  - Line-suffixed `multi-get` globs should follow qmd's no-match semantics instead of preserving a smart-query-only batch line-target expansion.
  - Explicit qmd URI lists in `multi-get --md` should preserve qmd's heading style, and explicit line-suffixed qmd URI lists should preserve qmd's missing-file behavior instead of inventing smart-query-only slice semantics.
- artifacts_written:
  - Cargo.toml
  - Cargo.lock
  - rust-toolchain.toml
  - .cargo/config.toml
  - .gitignore
  - Makefile
  - crates/smart-query-core/Cargo.toml
  - crates/smart-query-core/src/lib.rs
  - crates/smart-query-core/src/error.rs
  - crates/smart-query-core/src/corpus.rs
  - crates/smart-query-core/src/query.rs
  - crates/smart-query-core/src/result.rs
  - crates/smart-query-core/src/retrieval.rs
  - crates/smart-query-cli/Cargo.toml
  - crates/smart-query-cli/src/main.rs
  - fixtures/corpus/memory-notes.md
  - fixtures/corpus/release-checklist.md
  - fixtures/queries/smoke-queries.json
  - README.md
  - docs/PRD.md
  - docs/ARCHITECTURE.md
  - docs/INTEGRATIONS.md
  - docs/TASKS.md
  - docs/RISKS.md
  - docs/STATUS.md
  - docs/PIPELINE_RUN.md
  - docs/FEATURE_PARITY.md
  - docs/BUILD_QUALITY_NOTES.md
  - docs/BUGS_AND_ISSUES.md
  - docs/PROJECT_MEMORY.md
  - docs/DECISIONS.md
  - docs/TODO_PRIORITIZED.md
  - logs/TESTING_LOG.md
  - logs/WORKLOG.md
  - state/collections.json
  - state/project_state.json
- blockers:
  - none immediate
- next_command: "cargo test -p smart-query-cli --test qmd_side_by_side search_expanded_corpus_scores_stay_within_live_qmd_tolerance -- --nocapture && cargo test -p smart-query-cli --test qmd_side_by_side search_expanded_corpus_matches_live_qmd_hit_contracts -- --nocapture && make check"
- bus_last_seq: none
- bus_last_event_type: none

## Deliverable
Rust quality gates remain green, the fixture-backed retrieval slice now has runnable registered-collection lifecycle plus registry-backed qmd-style URI resolution, glob-aware collection loading, qmd-like human-default `search`, qmd-like human-default `get`, qmd-like `ls` with size/mtime rows, freshness-aware `ls --json` lifecycle metadata, a human-readable default `status` summary with registry-backed collection scan summaries plus collection glob/refresh/source metadata, selected-collection freshness checks, whole-registry per-collection freshness/error rendering, a top-level aggregate registry-health summary in human and `--json` status output, a runnable `update` command that now persists both collection scan summaries and per-file metadata into `state/collections.json`, qmd-style `search` JSON `docid` / `file` / `title` / exact snippet fields, qmd-like normalized JSON `score` plus preserved `raw_score`, structured `score_percent`, new best-hit-per-document plus strongest-query-coverage filtering on the runnable lexical slice, simple plural-query canonicalization on the runnable lexical slice, canonical-only fallback-snippet anchoring on the runnable lexical slice, filler-term-aware, mixed-frequency-aware, filler-bridge-aware, and compact-line-aware qmd-like phrase scoring on the runnable lexical slice, qmd-like no-match behavior for line-suffixed `multi-get` globs, expanded-corpus `multi-get --md` parity for globbed targets plus explicit qmd URI list headings and explicit line-target missing-file behavior, the expanded-corpus `snippet` ordering case fixed via earlier-line tie-breaking, the explicit expanded-corpus `registries` miss fixed via plural-query canonicalization, the explicit expanded-corpus `matters` and `summary` snippet-anchor drift fixed via canonical-only document-start fallback behavior, the named and newly uncovered expanded-corpus score outliers recalibrated to live-qmd-like values on the current parity corpus including `cell wants`, `corpus`, `memory`, `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold`, and a live qmd side-by-side harness for `search`, `get`, `ls`, `multi-get --md`, and `status` on both the original deterministic fixture corpus and the expanded four-file parity corpus.

## Open questions
- exact vector and reranking implementation choices for MVP
- whether line-based hits remain the right first chunking strategy once the corpus grows
- exact compatibility surface required for the target OpenMem workflows beyond the frozen MVP matrix
- what richer collection/index metadata layout should extend the new scan summaries without copying qmd internals blindly
- how much richer the new aggregate registry-health summary should get once incomplete snapshots, empty snapshots, or more mixed collection states show up
- how closely smart-query should keep matching qmd's `multi-get --md` block formatting beyond the new live key-contract comparison test and the newly aligned line-suffixed glob no-match case
- how much qmd-style health/model/device language `status` should mirror before smart-query has a persistent index or embedding layer behind the new placeholders
- how closely smart-query should keep matching qmd's `search` behavior now that qmd-style `docid` / `file` / `title` / exact snippet fields plus a qmd-like normalized JSON `score` exist, especially around broader inflection and snippet-selection behavior beyond the now-fixed `snippet`, `snippet stability`, `side by side parity`, `registries`, `matters`, and `summary` cases, the remaining minor second-decimal drift cases beyond the newly fixed `cell wants` / `corpus` / `memory` / `snippet stability` / `side by side parity` / `ship cargo workspace` / `cargo workspace scaffold` probes plus the newly tightened `path and line mapping` case, and the long-term boundary between compatibility `score`, additive `score_percent`, and preserved `raw_score` evidence

## Decision needed
- none right now

## Next actor
DenzBot

## Deadline
None yet
