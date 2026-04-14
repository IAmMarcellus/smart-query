# Prioritized TODO

## NOW
1. **Widen routed `query` semantics from the current green typed-document baseline**
   - Current evidence is green on the already-covered narrow vector-led seam at 2026-04-14 12:24 UTC: `cargo test -p smart-query-cli query_typed_multi_term_vec_default_rerank_matches_qmd_like_scores -- --nocapture` and `cargo test -p smart-query-cli --test qmd_side_by_side query_typed_vec_document_matches_live_qmd_key_contracts -- --nocapture` both passed again, so the earlier multi-term typed-`vec:` score contract remains locked while the new work stays on broader breadth.
   - The newest explicit unchecked item is broader pure vector-led `--all` breadth, not parser drift or the already-covered score seams: on a custom six-doc corpus, `smart-query query $'vec: trustworthy retrieval' --json --all` returned all six hits but ordered them `alpha, beta, delta, epsilon, zeta, gamma`, while local qmd ordered the same probe `beta, zeta, delta, alpha, epsilon, gamma`; the lower-level `vsearch 'trustworthy retrieval' --json --all` probe showed the same family of drift and pointed at qmd-style multi-query vector expansion/reranking rather than another small display-score fix.
   - The routed front door now has explicit coverage for plain queries, standalone `expand:` documents, optional leading `intent:` lines, typed `lex:` / `vec:` / `hyde:` branches, intent-only rejection wording, empty typed-line rejection, unmatched-double-quote rejection, mixed `expand:` plus typed-line rejection wording, rank-based merged ordering, routed-score display that preserves `raw_score`, lexical-anchor preservation, vector-only carry-through, the covered standalone `expand:` candidate-limit seam, the covered standalone `expand:` `--no-rerank` seam, live-qmd key contracts for typed `lex:` + `vec:`, `intent:` + `lex:` + `vec:`, and now multi-term vector-led `vec:` plus `vec:` + `hyde:` default-rerank score contracts, the focused structured mixed-source `lex:` + `vec:` default-rerank display-score seam plus its `--candidate-limit` and `--no-rerank` companions, the richer mixed `lex:` + `vec:` + `hyde:` default-rerank and `--no-rerank` seams, the single-term and multi-term typed `vec:` front door, the multi-line `vec:` + `vec:` contract where structured vector lines stay literal per line and preserve qmd-like ordering, the multi-line vector-only `vec:` + `vec:` and `hyde:` + `hyde:` `--candidate-limit` seams where routed results now truncate after merged vector-variant ordering, and the pure multi-line `hyde:` contracts where secondary hits keep qmd-like matched-line snippets and `--no-rerank` keeps qmd-like final merged-rank scores.
   - Next follow-through: prefer the remaining semantic gaps, especially broader vector-led result breadth and richer hybrid semantics beyond the now-covered default-rerank score seams for structured mixed-source, mixed `lex:` + `vec:` + `hyde:`, and vector-led multi-term `vec:` / `vec:` + `hyde:` documents. Start with the newly explicit six-doc pure-`vec:` `--all` ordering seam and its lower-level `vsearch` corroboration. Do not reopen the now-covered typed-document parser, standalone `expand:`, structured mixed-source default-rerank / `--candidate-limit` / `--no-rerank`, vector-led multi-term default-rerank score seams, vector-only multi-line candidate-limit, literal structured `vec:`, or pure-`hyde:` snippet-anchor / `--no-rerank` seams unless fresh evidence breaks them.

2. **Broaden persisted `vsearch` and adjacent non-search parity from the current green baselines**
   - Keep the last fully rerun `174`-test live-qmd inventory and `333`-test workspace baseline green while using the newer `335`-combined per-crate rerun plus targeted `vsearch_` and `query_` slices as the cheap edited-tree checks.
   - The current persisted-`vsearch` contract already has exact scoped JSON key-contract coverage against qmd's documented `--collection <name>` path, plus live-qmd `--files` and human-default checks and a smart-query-side `--json --all` regression that keeps the current three-hit collection-scoped result set explicit.
   - Next follow-through: widen collection-scoped `vsearch` breadth or adjacent lifecycle evidence only from documented qmd behavior, and keep `cleanup` opportunistic unless review uncovers another concrete ownership or reporting seam.

3. **Keep benchmark conclusions evidence-first**
   - Use `make bench`, `make bench-watch`, and shardable `make test-qmd*` reruns as the sanctioned guardrails.
   - Treat lexical `trust` and the current watchlist as noisy until repeated isolated reruns stay red.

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
- No immediate toolchain blocker remains. Rust 1.85.0 is installed via mise shims and `make check` is green on this host after the fresh search rebaseline.
- The current runnable implementation is still fixture-corpus only. The parity evidence is broader now, and a first real persisted embedding/model slice exists, but there is still no persistent retrieval index, no broad vector backend/model parity, and no reranker-backed hybrid retrieval.
- `vsearch`, `embed`, and `cleanup` are real on the current narrow persisted-state slice and should no longer be described as missing; the remaining gap is breadth, side-by-side parity evidence, and backend/lifecycle sophistication.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- Need a broader benchmark corpus than the current fixture-backed Criterion harness before making strong speed or retrieval-throughput claims.
- Need to decide whether smart-query should grow a qmd-like CLI `bench` surface or keep the new `cargo bench` / `make bench` path as the sanctioned benchmark entry point.
- The current full live-qmd verification slice now takes about `462.43s` wall-clock for `174` tests, with `459.47s` spent inside the live-qmd slice itself, but the new `make test-qmd*` shard targets now provide a sanctioned lighter rerun path while broader coverage keeps growing.
- The current benchmark watchlist is real but not yet a confirmed slowdown story: the 05:35 UTC broadened run named `blocky-full-output`, `inliney-full-output`, and lexical `trust`, while the immediate 06:28 UTC isolated reruns for those same cases all improved. Keep using `make bench-watch` as the cheap noise-check before treating them as tuning work.
