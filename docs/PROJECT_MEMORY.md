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
The project is past scaffold-only status. The current state is a live, fixture-backed lexical retrieval slice with working Rust quality gates, a real on-disk collection registry, registry-backed qmd-style addressing on the runnable command subset, persisted per-file metadata snapshots behind `update`, real collection-glob filtering, freshness-aware lifecycle/index-health metadata in `status --collection <name>` and `ls --json`, whole-registry per-collection drift/error rendering, a top-level aggregate registry-health summary in `status` human and `--json` output, qmd-like default-result-count behavior on human `search` (`5`) plus the observed no-`-n` `search --json` and `search --files` paths (`20`), real qmd-like `search --all` and `search --min-score` behavior on the covered subset, qmd-like `search --csv`, `search --md`, `search --xml`, structured-output `search --full` full-body behavior on the covered subset, human `search --full` deliberately preserving qmd's observed snippet-style block contract on the current lexical slice, observed-output `search --explain` behavior on the covered subset, newly automated expanded-corpus human `search --full`, `search --full --line-numbers`, and `search --explain` parity coverage on four richer queries, a dedicated richer-full-output corpus that now locks human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, structured `search --full --json` / `--csv` / `--md` / `--xml`, and dedicated score-watch coverage across five focused queries, a nested-path full-output slice that now locks human `search --full` / `--full --line-numbers` / `--explain` plus structured `search --full --json` / `--csv` / `--md` / `--xml` across four focused nested-path queries, a new blocky-full-output corpus that now locks those same human and structured full-output modes across `rendered bodies`, `code fence visibility`, `blockquote detail`, `appendix body visibility`, and `release notes`, a new listy-full-output corpus that now locks those same human and structured full-output modes across `checklist items`, `ordered rollout`, `nested bullets visible`, `release readiness`, and `mapping substeps`, a new tabley-full-output corpus that now locks those same human and structured full-output modes across `table headers visible`, `owner column stays visible`, `readiness status rows`, `mapping confidence cells`, and `release table notes`, a contained XML text-output fix that now keeps `>` literal inside XML text nodes to match live qmd's block-heavy full-output contract, accepted `-C/--candidate-limit` and `--no-rerank` compatibility shims until reranking exists, qmd-like human-default `search` no-hit and document-start display behavior, runnable `search --files` and `multi-get --files` output rows, explicit `multi-get --json`, `multi-get --csv`, and `multi-get --xml`, qmd-like `multi-get --max-bytes` skip behavior on the covered subset, broader `multi-get --md` target-shape parity backed by shared qmd-like segment-local glob semantics plus explicit missing-target no-match and mixed existing-plus-missing partial-output behavior, and a small post-widening exact multi-term document-start score follow-through that still keeps the live 205-test baseline green.

## Current focus
1. Broaden side-by-side qmd compatibility evidence beyond the original fixture queries and the currently locked fifty-eight-query expanded-corpus hit set, thirty-three expanded-corpus score probes, thirty-one-query nested-path hit set, the original-fixture `search --csv` / `--md` / `--xml` / structured `--full` / observed-output `--explain` contracts, the newer four-query expanded-corpus human `--full` / `--full --line-numbers` / `--explain` slice, the dedicated richer-full-output corpus that now covers human-default `search`, `search --files`, human and structured `--full` modes together, the newer nested-path full-output slice that now covers human and structured `--full` modes together, the new blocky-full-output corpus that now covers code fences, blockquotes, appendix-style bodies, and release-note style documents, and the current human-default search block contracts elsewhere, especially into harder inflection, snippet-selection, ordering, path-formatting, and additional corpora where full-document output is more visibly distinct from snippet mode.
2. Keep the newly widened and explicitly covered expanded-corpus search cases locked, especially the fifty-eight-query hit-contract set, the newer phrasing variants like `snippet stable`, `aggregate registry summaries`, `snapshot visible`, `trustworthy line mapping`, `query coverages`, `status output drift`, `status output release`, `cargo workspace freeze`, `memory synthesis`, `release surface`, `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`, the exact-match score cases `aggregate registry`, `snapshot`, and `snapshot drift`, the still-named `qmd evidence` host-local variance case (`0.01`), and the refreshed host-local tolerance probes `aggregate registry health` (`0.01`), `memory` (`0.04`), `path and line mapping` (`0.03`), `ship cargo workspace` (`0.02`), `cargo workspace scaffold` (`0.02`), `queries` (`0.02`), and `status outputs` (`0.02`), plus original-fixture `line mapping` (`0.02` JSON / `2` score-percent points), until fresh live-qmd evidence says those second decimals have stabilized. Keep the dedicated richer-full-output corpus green too across `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries`, including its human-default, `search --files`, and dedicated score-watch coverage, and keep the nested-path full-output corpus green across `path formatting survive`, `nested path formatting visible`, `snippet anchors remain stable`, and `deeper matches path order`.
3. Keep the newer best-hit-per-document / strongest-query-coverage search behavior, the new document-level multi-term full-query coverage rule, cross-line document coverage accumulation for cases like `mapping freeze`, exact-form-over-canonical-only line selection inside a document, simple plural canonicalization, canonical-only fallback-snippet behavior, and aggregate registry-health summary green as lifecycle metadata gets richer.
4. Keep the new document-level exact-query-occurrence tie-break green when equal-score exact-form documents still tie, because live qmd needs that fallback on the nested-path `remain stable` corpus without regressing the earlier `path formatting` ordering case.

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
Turn the current fixture-backed partial parity slice with registered collection lifecycle/addressing, persisted per-file metadata, glob-aware collection loading, freshness-aware `status` / `ls --json` lifecycle metadata, whole-registry per-collection freshness/error reporting, the aggregate registry-health summary, the qmd-style `search` score/docid/snippet contract, qmd-like default-result-count behavior on human `search` (`5`) plus the observed no-`-n` `search --json` and `search --files` paths (`20`), the new qmd-like `search --all`, `search --min-score`, `search --csv`, `search --md`, `search --xml`, structured-output `search --full`, observed-output `search --explain`, richer-corpus human `search --full` / `--full --line-numbers` / `--explain` contracts, the dedicated richer-full-output corpus contracts across human-default `search`, `search --files`, human plus structured full-output modes, dedicated score-watch coverage, the newer nested-path full-output contracts across human plus structured full-output modes, the accepted `-C/--candidate-limit` and `--no-rerank` compatibility shims, the new human-default `search` no-hit and document-start display contracts, the new runnable `search --files` / `multi-get --files` / explicit `multi-get --json` / `--csv` / `--xml` surface plus `multi-get --max-bytes`, the newer best-hit-per-document / strongest-query-coverage search behavior, the new document-level multi-term full-query coverage rule with cross-line document accumulation, exact-form-over-canonical-only line selection inside a document, the new document-level exact-query-occurrence tie-break for equal-score exact-form documents, canonical-only fallback-snippet behavior, the now-broader fifty-eight-query expanded-corpus hit-contract set, the thirty-one-query nested-path hit-contract set, the exact expanded-corpus `aggregate registry`, `snapshot`, and `snapshot drift` score cases, the refreshed host-local tolerance cases `qmd evidence`, `aggregate registry health`, `memory`, `path and line mapping`, `ship cargo workspace`, `cargo workspace scaffold`, `queries`, `status outputs`, `glossy demo`, and original-fixture `line mapping`, and the newly locked segment-local plus explicit-missing-target `multi-get --md` target-shape contracts into a broader evidence-backed parity layer by widening coverage beyond the currently locked fixture, four-file expanded-corpus, dedicated richer-full-output, nested-path full-output, and dedicated multi-get path-shape corpora.
