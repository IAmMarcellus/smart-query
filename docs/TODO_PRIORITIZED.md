# Prioritized TODO

## NOW
1. **Widen routed `query` semantics from the current green typed-document baseline**
   - Fresh 2026-04-14 16:35 UTC follow-through kept the breadth pass split by command family and landed one smaller persisted-`vsearch` ranking fix: `crates/smart-query-cli/src/main.rs` now orders merged vector-variant hits by `primary_rank_score` before aggregate breadth score, so exhaustive `vsearch --all` no longer flips the primary literal ordering behind semantic tail variants on the checked six-doc corpus.
   - The same 16:35 UTC follow-through widened durable evidence too: `crates/smart-query-cli/src/tests.rs` now adds `vsearch_all_preserves_primary_ordering_ahead_of_semantic_tail_hits`, while the earlier split-selection and semantic-tail regressions stay in place.
   - Fresh 16:35 UTC verification is green on the landed slice, including both persisted-`vsearch` live-qmd fixture contracts that still matter for safety: `cargo test -p smart-query-cli vsearch_all_preserves_primary_ordering_ahead_of_semantic_tail_hits -- --nocapture`, `cargo test -p smart-query-cli vsearch_variant_selection_stays_split_from_routed_query_breadth -- --nocapture`, `cargo test -p smart-query-cli vsearch_multi_term_query_expansion_surfaces_semantic_tail_hits_when_all_hits_are_requested -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_json_runtime_contract_matches_live_qmd_key_contracts -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_default_output_runtime_contract_matches_live_qmd_key_contracts_with_explicit_result_window -- --nocapture`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
   - The remaining explicit unchecked item is still broader pure vector-led parity, but it is narrower now: on the checked variant-shaped six-doc corpus, smart-query `vsearch` default and `--all` both now keep `epsilon, alpha, zeta, beta, delta, gamma`, while local qmd still keeps `alpha, epsilon, zeta, beta, delta, gamma` on both paths and announces `Searching 3 vector queries...`. The next open question is default persisted-`vsearch` breadth/top-two ordering, not the earlier exhaustive-path inversion.
   - Fresh 2026-04-14 15:27 UTC follow-through kept the breadth pass split by command family, but made persisted exhaustive `vsearch` a little more host-qmd-shaped: `crates/smart-query-core/src/query.rs` still exports `expand_vsearch_query_variants(...)`, yet that helper now uses a four-query focus-term family for multi-term persisted `vsearch` (`literal`, `definition`, `importance`, `topic`) instead of the earlier technical-context/understanding pair; `crates/smart-query-cli/src/main.rs` still routes only exhaustive persisted `vsearch` through `vsearch_query_variants_for_execution(...)`, default `vsearch` still stays literal, and routed `query` still keeps the earlier contained exhaustive-only widening path.
   - The same 15:27 UTC follow-through kept the evidence honest instead of preserving a brittle synthetic ordering claim: `crates/smart-query-core/src/query.rs` now locks the newer focus-term helper family directly, and `crates/smart-query-cli/src/tests.rs` keeps `vsearch_variant_selection_stays_split_from_routed_query_breadth` while narrowing the exhaustive-tail regression to the actual contract, namely that semantic tail hits surface when exhaustive breadth is requested.
   - The remaining explicit unchecked item is still broader pure vector-led parity, not parser drift or the already-covered score seams: the exhaustive persisted-`vsearch` helper family is now closer to the earlier host-qmd four-query observation, but broader six-doc ordering still does not match host qmd, and the broader qmd boundary stays open, especially around default non-exhaustive breadth and wider pure-vector corpora beyond the now-green fixture-backed live-qmd `vsearch` JSON plus human-default contracts.
   - Already-covered seams that should stay closed: typed-document parser boundaries, standalone `expand:` routing plus its covered `--candidate-limit` / `--no-rerank` checks, literal structured `vec:` behavior, structured mixed-source `lex:` + `vec:` default-rerank / `--candidate-limit` / `--no-rerank`, richer mixed `lex:` + `vec:` + `hyde:` default-rerank / `--no-rerank`, vector-led multi-term `vec:` and `vec:` + `hyde:` default-rerank score contracts, vector-only multi-line candidate limiting, and pure multi-line `hyde:` matched-line / `--no-rerank` behavior.
   - Fresh 2026-04-14 14:14 UTC follow-through still frames that next breadth decision: on a second custom six-doc corpus, host qmd kept routed `query vec:` conservative on both default and `--all` paths, while host `vsearch` already expanded across four vector queries on both default and `--all` paths and only widened result count under `--all`.
   - Fresh 15:27 UTC local follow-through narrowed only the persisted exhaustive helper family, not the final answer: on the same style of variant-shaped corpus, smart-query exhaustive `vsearch` now reflects the newer focus-term family but still does not match the earlier host-qmd top-five ordering, so the next pass should review persisted vector-variant merge/ranking behavior on wider corpora before reopening default `vsearch` or routed `query vec:` semantics.
   - Next follow-through: keep the pure-vector breadth pass split by command family, and decide separately whether routed `query vec:` should stay conservative while persisted `vsearch` adopts more host-qmd-like breadth/ranking on broader corpora instead of widening both defaults or both exhaustive paths together. Do not reopen the now-covered typed-document parser, standalone `expand:`, structured mixed-source default-rerank / `--candidate-limit` / `--no-rerank`, vector-led multi-term default-rerank score seams, vector-only multi-line candidate-limit, literal structured `vec:`, or pure-`hyde:` snippet-anchor / `--no-rerank` seams unless fresh evidence breaks them.

2. **Keep the current collection-scoped persisted-state slice honest around `vsearch`**
   - Keep the last fully rerun `174`-test live-qmd inventory and `333`-test workspace baseline green while using the newer `335`-combined per-crate rerun plus targeted `vsearch_` and `query_` slices as the cheap edited-tree checks.
   - The current persisted-`vsearch` contract already has exact scoped JSON key-contract coverage against qmd's documented `--collection <name>` path, plus live-qmd `--files` and human-default checks and a smart-query-side `--json --all` regression that keeps the current three-hit collection-scoped result set explicit.
   - Next follow-through: keep broader pure-vector breadth and ranking decisions in item 1, and only widen adjacent collection-scoped lifecycle or non-search evidence from documented qmd behavior here; keep `cleanup` opportunistic unless review uncovers another concrete ownership or reporting seam.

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
