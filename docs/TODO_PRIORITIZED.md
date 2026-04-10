# Prioritized TODO

## NOW
1. **Tighten `search` parity on the runnable subset**
   - `search` now defaults to qmd-like human result blocks, emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` headers/body in `--json`, exposes a qmd-like normalized JSON `score`, and preserves trust/debug fields as `raw_score`, `source`, `hit_source`, `raw_snippet`, and `score_percent`.
   - The runnable lexical path now collapses same-document line matches to one best document hit, prefers the strongest matched-term coverage for multi-term queries, prefers earlier matching lines before path order when equal-score document hits tie, and now canonicalizes simple plural query variants like `registries` → `registry`, `summaries` → `summary`, and `matters` → `matter`.
   - The live qmd side-by-side harness now covers the trust top-hit contract, both `line mapping` hits plus their current tied-hit ordering, default-output score-percent drift within a tight tolerance, JSON score drift within 0.01 on the tiny fixture corpus, ten expanded-corpus exact-hit `search` queries on the four-file parity corpus, and eighteen expanded-corpus JSON-score probes that now fail loudly when per-query drift grows past the current evidence-backed envelope.
   - The explicit expanded-corpus `snippet` ordering drift is now fixed by preferring earlier matching lines before path order when equal-score document hits tie, the explicit plural-variant `registries` miss is now fixed by canonical query-term matching on the runnable lexical slice, and canonical-only inflection matches now anchor their qmd-like snippet at the document start when the exact query form never appears in that document.
   - The next concrete `search` drift is now tightening the highest-drift expanded-corpus score cases inside that new envelope, especially `line mapping`, `trust`, `cargo workspace`, `qmd evidence`, and related single-term / two-term probes, plus any broader inflection/snippet-selection cases beyond the now-locked `registries`, `matters`, and `summary` probes.
   - Keep the corrected line-mapping smoke fixture, the new best-hit-per-document / strongest-coverage regressions, the earlier-line tie-break regression, the plural-variant regressions, the new canonical-only fallback-snippet behavior, and the expanded-corpus live qmd contract green while this contract tightens.

2. **Broaden parity evidence beyond the current locked fixture and expanded-corpus cases**
   - A four-file expanded parity corpus now exists for broader `search` comparisons (`memory-notes`, `release-checklist`, `search-playbook`, and `registry-health`).
   - The next gap is broader regression coverage for inflection handling, multi-document ordering, snippet selection, score calibration, path formatting, line mapping, and glob-style `multi-get` behavior beyond the current original-fixture evidence plus the ten exact-hit and eighteen score-tolerance expanded-corpus probes.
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
