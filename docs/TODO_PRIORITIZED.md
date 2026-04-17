# Prioritized TODO

## NOW
1. **Reclose the broader maintained-corpus `expand:` qmd seam on the six-doc corpus, which the fresh 11:11 UTC live probe reopened beyond the old tail-only claim**
   - The earlier narrow runtime work still stands: `crates/smart-query-cli/src/main.rs` keeps the dedicated standalone single-term `expand:` bucket path after hybrid merge, and the helper-family widening for standalone single-term `expand:` remains isolated instead of widening unrelated routed-query behavior.
   - The local broader guards are now named honestly instead of overclaiming live parity: `crates/smart-query-cli/src/tests.rs` keeps `query_expand_on_broader_query_shaped_corpus_captures_current_local_top_window`, `query_expand_candidate_limit_on_broader_query_shaped_corpus_captures_current_local_top_pair`, and `query_expand_no_rerank_on_broader_query_shaped_corpus_captures_current_local_top_window` beside the earlier helper-family and small-corpus `expand:` guards.
   - Focused verification stayed green on the edited tree this run: `cargo test -p smart-query-cli query_expand_on_broader_query_shaped_corpus_captures_current_local_top_window -- --nocapture`, `cargo test -p smart-query-cli query_expand_candidate_limit_on_broader_query_shaped_corpus_captures_current_local_top_pair -- --nocapture`, `cargo test -p smart-query-cli query_expand_no_rerank_on_broader_query_shaped_corpus_captures_current_local_top_window -- --nocapture`, and `cargo test -p smart-query-cli query_expand_document_prunes_secondary_only_vector_tails_with_current_embeddings -- --nocapture` all passed.
   - Fresh temp-harness live-qmd probes on `fixtures/corpus-vsearch-query-shaped` materially disagree with that local broader baseline on the checked host sample: smart-query kept default / `--no-rerank` order `beta.md, epsilon.md, alpha.md, zeta.md, delta.md` and `-C 2` pair `beta.md, epsilon.md`, while live qmd returned default `epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md`, `--no-rerank` `epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md`, and `-C 2` `epsilon.md, beta.md`.
   - The open broader difference is therefore not just the qmd-only `gamma.md` secondary tail anymore. On the checked 11:11 UTC host sample it also still includes default top-window order, `-C 2` order, and `--no-rerank` top-window order.
   - The next narrow parity-first pass should therefore stay on the broader maintained-corpus `expand:` route one more time, now to close or honestly rescope that reopened order-plus-tail seam before the adjacent single-term vector / hybrid candidate-limit lane retakes priority.

2. **Keep already matched routed-query parity slices durable without letting them retake backlog priority**
   - Treat the now-exact broader pure-`hyde:` / dual-`hyde:` six-doc guards, the now-exact broader pure-`vec:` and vec+hyde six-doc guards, the now-exact broader pure structured single-term `lex:` default / `--no-rerank` / `-C 2` guards, the now-exact broader `intent+lex -C 2` guard, the now-exact broader hyde-led mixed six-doc default and `--no-rerank` guards, the now-exact broader lexical-plus-vector default plus trailing-`hyde:` six-doc guards, the now-exact broader lex+hyde six-doc guards, the now-exact broader intent+vec / intent+hyde / intent+lex / intent+lex+vec / intent+lex+hyde / intent+lex+vec+hyde six-doc guards, the maintained hyde-led mixed two-doc harness, the broader lexical-dropout `--no-rerank` slice, the parser-tolerance fixes, the `query --help` surfaces, the cleanup-help route, the scoped cleanup ownership rule, the shared batch-limit/help shims, and the embed chunk-strategy shim as green durability work, not as new backlog heads.
   - Prefer focused reruns on only the touched guardrails, for example the exact local/live-qmd shards for `query_typed_single_term_lex_on_broader_query_shaped_corpus_*`, `query_candidate_limit_on_broader_query_shaped_corpus_*single_term_lexical*`, `query_typed_hyde_on_broader_query_shaped_corpus_*`, `query_typed_hyde_then_vec_on_broader_query_shaped_corpus_*`, `query_typed_lex_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_hyde_on_broader_query_shaped_corpus_*`, `query_intent_and_single_term_lex_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_vec_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_*`, plus `query_help_describes_routed_retrieval_surface`, `query_help_surface_matches_live_qmd_key_contracts`, `cleanup_help_request_routes_to_root_help`, and `make test-vsearch-broader` only when the touched slice justifies the wider rerun.

3. **Keep the broader `multi-get --md` inventory durable without letting it retake priority**
   - Treat the explicit-target missing-file family, mixed-glob and line-suffixed-glob sibling families, missing-glob siblings, repeated-positional first-target contract, dedicated explicit-target failure checks, and path-block skip/truncation contracts as maintained green evidence while routed-query parity remains the live backlog head.
   - Prefer focused reruns like `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_listy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_sectiony_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_tabley_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_linky_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_inliney_ -- --nocapture` before paying for another full `multi_get_` or whole-package pass.

4. **Keep the edited-tree verification story explicit and cheap**
   - Use focused routed-query/help reruns, shardable `make test-qmd*`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` only when a broader package rerun is worth the cost.
   - The latest focused checkpoint is green on the edited tree: `cargo fmt --all && cargo test -q -p smart-query-cli query_structured_single_term_lexical_ -- --nocapture && cargo test -q -p smart-query-cli query_typed_single_term_lex_on_broader_query_shaped_corpus_ -- --nocapture && cargo test -q -p smart-query-cli query_candidate_limit_on_broader_query_shaped_corpus_tracks_qmd_like_single_term_lexical_orders -- --nocapture && cargo test -q -p smart-query-cli query_expand_document_ -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_typed_single_term_lex_on_broader_query_shaped_corpus_ -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_candidate_limit_on_broader_query_shaped_corpus_matches_live_qmd_for_single_term_lexical_routes -- --nocapture && cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_ -- --nocapture`.
   - The broader `multi-get --md` shard is still expensive and already green on the earlier edited-tree checkpoint, so prefer fresh routed-query probes or filtered inventory greps until another wider runtime change justifies a new full `multi_get_` or whole-package pass.

## NEXT
1. **Patch OpenClaw `memory-core` for pluggable backends**
   - Define the minimal backend contract needed for a non-builtin, non-qmd backend.
   - Keep dreaming and existing orchestration behavior intact.
   - Document what `open-mem` will need to implement.

2. **Implement a persistent retrieval index instead of relying on fixture/direct-scan plus narrow persisted embeddings**
   - Choose and implement the persistent postings/vector-index shape needed for qmd-like retrieval breadth.
   - Preserve trust in path/line mapping and raw retrieval behavior while moving beyond the current narrow persisted state.
   - Promote this from parity note to explicit backlog item so the remaining retrieval-architecture gap is ranked, not implied.

3. **Implement hybrid retrieval parity, not just a narrow hybrid slice**
   - Vector retrieval
   - Candidate merge
   - Reranking
   - Carry this through to reranker-backed hybrid retrieval behavior broad enough to replace the current fixture-shaped approximations.

4. **Expand vector backend/model parity beyond the current narrow slice**
   - Inventory where local qmd relies on broader vector backend/model behavior than smart-query currently reproduces.
   - Decide what must match for target-workflow parity versus what can remain intentionally different.
   - Turn the current "no broad vector backend/model parity" watch item into concrete implementation work.

5. **Create the OpenMem library interface**
   - Expose clean Rust APIs for retrieval calls.
   - Avoid early process-boundary brittleness where possible.

6. **Decide and implement the benchmark surface**
   - Decide whether smart-query should grow a qmd-like CLI `bench` surface or keep `cargo bench` / `make bench` as the sanctioned benchmark entry points.
   - If qmd-like CLI breadth matters for operator parity, promote it from watch item into implementation.

## LATER
1. CLI breadth expansion beyond the MVP parity set
2. Daemon/service mode if justified
3. Broader corpus support
4. Performance tuning and packaging polish

## BLOCKED / WATCH
- No immediate toolchain blocker remains.
- The current runnable implementation is still fixture/direct-scan plus narrow persisted embeddings, so the new ranked work above should be treated as the active path for closing the remaining retrieval-architecture gap rather than as a vague note.
- `vsearch`, `embed`, `query`, and `cleanup` are real on the current narrow slice and should not be described as missing. The remaining gap is breadth, side-by-side parity evidence, and backend/lifecycle sophistication.
- Exact vector-index implementation choice is still open.
- Exact reranker strategy is still open.
- The live-qmd `smart-query-cli` package gate is expensive (`240` listed tests on the current edited tree, and earlier whole-package reruns already spent about `703.52s` in the live-qmd half), so prefer shardable reruns until a wider change justifies the broader pass.
- The benchmark watchlist remains noisy. Use `make bench-watch` before treating any slowdown as real tuning work.
