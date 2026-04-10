# Prioritized TODO

## NOW
1. **Broaden `search` parity evidence beyond the currently locked score cases**
   - `search` now defaults to qmd-like human result blocks, emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` headers/body in `--json`, exposes a qmd-like normalized JSON `score`, and preserves trust/debug fields as `raw_score`, `source`, `hit_source`, `raw_snippet`, and `score_percent`.
   - The runnable lexical path still keeps the newer best-hit-per-document collapse, strongest matched-term coverage preference for multi-term queries, earlier-line-before-path tie-breaking for equal-score document hits, and simple plural canonicalization like `registries` → `registry`, `summaries` → `summary`, and `matters` → `matter`.
   - The latest score-calibration pass tightened the new heuristic so the previously highest-drift expanded-corpus probes now line up much more closely with live qmd: `line mapping`, `trust`, `cargo workspace`, `query coverage`, and `deterministic corpus` now match on the current parity corpus, while `qmd evidence` and `aggregate registry health` are down to only 0.01 drift.
   - This run also tightened three more broader-phrase score cases instead of leaving them as uncovered drift: filler query terms like `and`, `the`, and `by` are now dropped from qmd-like score estimation when real terms remain, broader 3+ term queries with multiple common terms now take a stronger penalty, and short compact rare-phrase lines can take an extra spread/late-start penalty.
   - This run tightened two more broader phrase cases instead of only leaving them on the watch list: a mixed-frequency exact-phrase boost now lifts `snippet stability` to qmd's `0.91`, and a raw exact-phrase filler-bridge adjustment now lifts `side by side parity` to qmd's `0.91` without regressing the already fixed broader-phrase cases.
   - The live qmd side-by-side harness now locks eleven expanded-corpus exact-hit queries and twenty-eight expanded-corpus score probes, including the already-fixed `cell wants`, `corpus`, `memory`, `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold` cases, and the full live side-by-side suite plus `make check` remain green.
   - The next concrete `search` gap is broader evidence beyond those newly tightened named cases: widen coverage for additional second-decimal score-sensitive queries like `qmd evidence`, `aggregate registry health`, and `snapshot drift`, plus still-unlocked phrase-ordering and broader-corpus `multi-get` cases without regressing the locked probes.
   - Keep the corrected line-mapping smoke fixture, the best-hit-per-document / strongest-coverage regressions, the earlier-line tie-break regression, the plural-variant regressions, the canonical-only fallback-snippet behavior, and the expanded-corpus live qmd contract green while evidence broadens.

2. **Broaden parity evidence beyond the current locked fixture and expanded-corpus cases**
   - A four-file expanded parity corpus now exists for broader `search` comparisons (`memory-notes`, `release-checklist`, `search-playbook`, and `registry-health`).
   - The next gap is broader regression coverage for inflection handling, multi-document ordering, snippet selection, score calibration, path formatting, line mapping, and glob-style `multi-get` behavior beyond the current original-fixture evidence plus the eleven exact-hit and twenty-eight score-tolerance expanded-corpus probes.
   - Live qmd and smart-query now both reject line-suffixed glob targets like `qmd://<collection>/*.md:2` as no-match patterns, so the remaining `multi-get` glob gap is broader corpus/output evidence, not extra smart-query-only expansion behavior.
   - Keep the new mixed-corpus collection-loading regression green so registered `*.md` collections do not regress on ignored binary files while the corpus broadens.
   - Decide the next ingestion and chunking boundary before widening the corpus much further.

3. **Keep the new aggregate registry-health summary and JSON contract green**
   - Whole-registry `status` now emits a top-level `registry` summary in both human and `--json` output, aggregating collection coverage, tracked files/lines/bytes, snapshot-health buckets, and drift counts instead of only repeating those signals inside collection blocks.
   - The CLI now has focused aggregation coverage, so registry-summary regressions fail before status drift hides them.
   - The next metadata question is how much richer the aggregate summary should get once incomplete snapshots, empty snapshots, or more mixed collection states become common.
   - Keep `collection add/list/remove/show/rename/update`, `ls`, and `status` covered with regression tests as the registry grows.

## NEXT
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin, non-qmd backend.
   - Keep dreaming and existing orchestration behavior intact.
   - Document what `open-mem` will need to implement.

2. **Implement hybrid retrieval**
   - Vector retrieval
   - Candidate merge
   - Reranking

3. **Create the OpenMem library interface**
   - Expose clean Rust APIs for retrieval calls.
   - Avoid early process-boundary brittleness where possible.

## LATER
1. CLI breadth expansion beyond the MVP parity set
2. Daemon/service mode if justified
3. Broader corpus support
4. Performance tuning and packaging polish

## BLOCKED / WATCH
- No immediate toolchain blocker remains. Rust 1.85.0 is installed via mise shims and `make check` is green on this host.
- The current runnable implementation is still fixture-corpus only. The parity evidence is broader now, but there is still no persistent index or real embedding/model backing.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a concrete benchmark corpus for parity claims.
