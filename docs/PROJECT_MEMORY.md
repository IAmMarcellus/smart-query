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
The project is past scaffold-only status. The current state is a live, fixture-backed lexical retrieval slice with working Rust quality gates, a real on-disk collection registry, registry-backed qmd-style addressing on the runnable command subset, persisted per-file metadata snapshots behind `update`, real collection-glob filtering, freshness-aware lifecycle/index-health metadata in `status --collection <name>` and `ls --json`, whole-registry per-collection drift/error rendering, a top-level aggregate registry-health summary in `status` human and `--json` output, qmd-like default-result-count behavior on human `search` (`5`) plus the observed no-`-n` `search --json` and `search --files` paths (`20`), real qmd-like `search --all` and `search --min-score` behavior on the covered subset, qmd-like `search --csv`, `search --md`, `search --xml`, structured-output `search --full` full-body behavior on the covered subset, human `search --full` deliberately preserving qmd's observed snippet-style block contract on the current lexical slice, observed-output `search --explain` behavior on the covered subset, newly automated expanded-corpus human `search --full`, `search --full --line-numbers`, and `search --explain` parity coverage on four richer queries, a dedicated richer-full-output corpus that now locks human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, structured `search --full --json` / `--csv` / `--md` / `--xml`, and dedicated score-watch coverage across five focused queries, a nested-path full-output slice that now locks human `search --full` / `--full --line-numbers` / `--explain` plus structured `search --full --json` / `--csv` / `--md` / `--xml` across four focused nested-path queries, a new blocky-full-output corpus that now locks those same human and structured full-output modes across `rendered bodies`, `code fence visibility`, `blockquote detail`, `appendix body visibility`, and `release notes`, a new listy-full-output corpus that now locks those same human and structured full-output modes across `checklist items`, `ordered rollout`, `nested bullets visible`, `release readiness`, and `mapping substeps`, a new tabley-full-output corpus that now locks those same human and structured full-output modes across `table headers visible`, `owner column stays visible`, `readiness status rows`, `mapping confidence cells`, and `release table notes`, a new linky-full-output corpus that now locks those same human and structured full-output modes across `inline link labels`, `reference target definitions`, `autolink witness lines`, `audit trail anchors`, and `release handoff links`, a new sectiony-full-output corpus that now locks those same human and structured full-output modes across `milestone headings visible`, `decision section anchors`, `registry chapter markers`, `handoff subsection detail`, and `mapping appendix headings`, a new inliney-full-output corpus that now locks those same human and structured full-output modes across `bold emphasis visible`, `inline code spans`, `escaped markdown markers`, `command backticks visible`, and `strikethrough audit note`, a contained XML text-output fix that now keeps `>` literal inside XML text nodes to match live qmd's block-heavy full-output contract, accepted `-C/--candidate-limit` and `--no-rerank` compatibility shims until reranking exists, qmd-like human-default `search` no-hit and document-start display behavior, runnable `search --files` and `multi-get --files` output rows, explicit `multi-get --json`, `multi-get --csv`, and `multi-get --xml`, qmd-like `multi-get --max-bytes` skip behavior on the covered subset, broader `multi-get --md` target-shape parity backed by shared qmd-like segment-local glob semantics plus explicit missing-target no-match and mixed existing-plus-missing partial-output behavior, richer `multi-get` output-format parity on the blocky, listy, tabley, linky, sectiony, inliney, and footnotey corpora across Markdown, JSON, CSV, XML, and files output, newly widened `multi-get` output-format parity for single explicit qmd targets, expanded-corpus explicit qmd URI lists, `qmd://<collection>/nested/*.md`, and `qmd://<collection>/*/*.md`, richer nested-path `multi-get` target-shape coverage on `fixtures/corpus-search-paths` for recursive globs, explicit qmd URI lists, segment globs, and single-wildcard-directory globs, a current live `smart-query-cli` `qmd_side_by_side` suite that finishes at `213 passed; 0 failed`, a fresh whole-package `cargo test -p smart-query-cli --quiet` rerun at **375 passed; 0 failed** (`162` CLI/unit/help plus `213` live-qmd side-by-side), a real persisted `embed` slice that stores deterministic full-document `local-hash` / `hash-terms-v1` vectors under `state/embeddings/<collection>.json`, mirrors summary metadata plus source snapshots into `state/collections.json`, reports `current for latest snapshot`, `stale vs latest snapshot`, or `freshness unknown`, auto-invalidates stale or freshness-unknown summaries during `update` refreshes, powers a narrow persisted-state-backed `vsearch` path that requires a registered collection plus matching registry/state source snapshots, rejects stale or orphaned state, and reuses the existing search output pipeline for vector hits, a routed `query` front door that falls back to lexical-only results unless one selected registered collection has current matching persisted embedding state, and a real `cleanup` surface that now routes `cleanup --help` / `-h` to the root help shell like live qmd while still keeping focused guardrail coverage for collection-scoped repairs, orphaned or invalid state-file removal, JSON dry-run accounting, apply-time partial failure when persisted-state deletion fails, and recovery from leftover unreferenced invalid state on a later run. The repo also carries shardable live-qmd rerun wrappers in `Makefile` (`make test-qmd`, `make test-qmd-search`, `make test-qmd-full-output`, `make test-qmd-multi-get`, plus ad hoc `QMD_TEST_FILTER=...`) and a new in-repo Criterion benchmark harness in `crates/smart-query-core/benches/fixture_retrieval.rs` with a `make bench` entry point plus sequential `make bench-watch` support for the current watchlist. Fresh 2026-04-13 05:35 UTC benchmark evidence initially made three local watch cases explicit instead of hand-wavy: `fixture_loads/load_text_documents/blocky-full-output`, `fixture_loads/load_text_documents/inliney-full-output`, and `fixture_searches/lexical_search/trust` regressed against the local Criterion baseline while the rest of the broadened harness stayed within noise or improved. Fresh 2026-04-13 06:28 UTC isolated reruns then flipped all three watch cases to local improvements, while later single-filter reruns kept lexical `trust` noisy enough that the remaining benchmark gap is still qmd CLI-surface parity, broader benchmark corpus breadth, and repeated evidence gathering rather than immediate hot-path tuning.

## Current focus
1. Keep the active parity lane on the broader maintained-corpus standalone `expand:` seam and keep judging it by a checked sibling/family, not by a single attractive rerun: fresh 10:29 UTC helper-backed refresh promoted `/tmp/sq-20260511T1029Z-family.json`, and smart-query runtime still stays fixed.
2. Treat the newest local pair as evidence, not as runtime-retarget license: `/tmp/sq-20260511T1029Z-pair.json` now matches smart-query default/replay exactly on qmd default/replay, while the active latest-local anchor remains older bundle `1778494691785501101-108484` as a carried-drift-only `after_reset_order` anchor.
3. Treat the live-family blocker split as the next concrete question: `/tmp/sq-20260511T1029Z-family.json` re-hardened only because bundle-count drift now spans `default_order + replay_order + after_reset_order + query_two`, with `after_reset_order` newly entering pending persistence review, while `later_query_drift` is the lone family runtime-only blocker.
4. Preserve the dedicated two-doc `fixtures/corpus-query-expand` closure and the already-exact adjacent routed-query closures, so the next follow-through starts from guarded adjacent lanes instead of reopening them while the broader maintained-corpus lane is still evidence-first.
5. Keep the benchmark and rerun boundaries explicit: prefer focused routed-query/runtime/help reruns plus shardable `make test-qmd*`, and treat the broader maintained-corpus `expand:` probe artifacts as evidence work rather than broader package-test justification.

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
Keep the next move on one more helper-backed comparable sibling/family refresh: `/tmp/sq-20260511T1029Z-family.json` is now the authoritative live family at `contract_changed` / `blocked_on_contract_change` because bundle-count drift spans `default_order + replay_order + after_reset_order + query_two`, while `/tmp/sq-20260511T1029Z-pair.json` shows the newest local pair itself is green and `/tmp/sq-20260511T1029Z-family-current-code-reread.json` still carries the same frozen subset forward exactly on current code. The next milestone is therefore to judge whether family-side `after_reset_order` persistence review survives one more comparable family while `later_query_drift` remains the lone family runtime-only blocker, without regressing the dedicated small-corpus `query expand:` contract or the already-green adjacent routed-query and `multi-get` closures.
