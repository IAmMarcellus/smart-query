# Prioritized TODO

## NOW
1. **Honestly keep the broader maintained-corpus `expand:` qmd seam active and explicitly host-sensitive on the six-doc corpus**
   - The earlier narrow runtime work still stands, but the latest pass did not land another broader runtime retarget because the live-qmd oracle is still moving under isolated fresh-harness checks.
   - The local broader guards remain the durable edited-tree baseline, not live-parity proof: `crates/smart-query-cli/src/tests.rs` keeps `query_expand_on_broader_query_shaped_corpus_captures_current_local_top_window`, `query_expand_candidate_limit_on_broader_query_shaped_corpus_captures_current_local_top_pair`, and `query_expand_no_rerank_on_broader_query_shaped_corpus_captures_current_local_top_window`, which now lock local default / `--no-rerank` `zeta.md, epsilon.md, beta.md, alpha.md, delta.md, gamma.md` plus the local `-C 2` pair `zeta.md, epsilon.md`.
   - Focused verification is green on the edited tree: `cargo test -q -p smart-query-cli 'tests::query_expand_on_broader_query_shaped_corpus_captures_current_local_top_window' -- --exact`, `cargo test -q -p smart-query-cli 'tests::query_expand_candidate_limit_on_broader_query_shaped_corpus_captures_current_local_top_pair' -- --exact`, `cargo test -q -p smart-query-cli 'tests::query_expand_no_rerank_on_broader_query_shaped_corpus_captures_current_local_top_window' -- --exact`, and `cargo test -q -p smart-query-cli 'tests::query_expand_document_prunes_weak_secondary_only_vector_tails_with_current_embeddings' -- --exact` all pass.
  - The parity-unblocking probe tooling still stands, and it is more honest again now: `scripts/probe_query_expand_broader_order.sh` and `make probe-query-expand-broader-order QUERY_EXPAND_BROADER_PROBE_RUNS=<n>` now rerun **both** smart-query and qmd on matched fresh split workdirs with the same per-run collection name, normalize file-order summaries back to collection-relative paths, record query-count and expansion-prelude breadcrumbs, and preserve the per-run workdir/collection/stdout/stderr paths in `target/probe-artifacts/query-expand-broader/`.
  - Fresh 21:29 UTC follow-through made that maintained probe query-family-aware too instead of only order-aware: it now stores normalized expansion signatures beside the raw prelude lines and summarizes which signatures produced which broader orders and top pairs.
  - The first confirming signature-aware rerun (`./scripts/probe_query_expand_broader_order.sh 3`) gave the broader seam one concrete new clue: the smart-query-like `zeta.md, epsilon.md, ...` / `zeta.md, epsilon.md` mode only appeared on the wider six-query family with extra `lex: importance of retrieval` plus `vec: importance of retrieval ...`, while the recurring beta-first / beta-pair mode came from a shorter four-query definition-led family.
  - Fresh 21:52 UTC follow-through pushed that clue through a closer side-by-side mirror instead of only another qmd-only rerun: the maintained probe now repeats smart-query and qmd together on matched split harnesses, and `./scripts/probe_query_expand_broader_order.sh 2` came back fully stable on the shorter four-query definition-led qmd family across both runs (`beta.md, epsilon.md, alpha.md, zeta.md, delta.md, gamma.md` plus `-C 2` `beta.md, epsilon.md`) while smart-query stayed deterministic on `zeta.md, epsilon.md, beta.md, alpha.md, delta.md, gamma.md` plus local `-C 2` `zeta.md, epsilon.md`.
  - Fresh 18:45 UTC follow-through still matters too: `crates/smart-query-cli/tests/qmd_side_by_side.rs` isolates the broader ignored live-qmd `expand:` checks into separate smart-query and qmd temp workspaces, so the side-by-side oracle no longer shares on-disk state between tools before comparison.
  - Fresh 20:54 UTC probe follow-through made the host-sensitivity story sharper instead of fuzzier. `make probe-query-expand-broader-order QUERY_EXPAND_BROADER_PROBE_RUNS=10` showed five distinct qmd default orders, four distinct qmd `-C 2` pairs, five distinct qmd `--no-rerank` orders, and query-count drift across `3`, `4`, `5`, and `6` queries on the same six-doc corpus.
  - The maintained report is more specific now instead of anecdotal: the modal qmd default / `--no-rerank` order is `beta.md, epsilon.md, alpha.md, zeta.md, delta.md, gamma.md`, but the same ten-run sample still included a smart-query-like `zeta`-first rerun, an `alpha`-first rerun, and one five-hit default / `--no-rerank` rerun that dropped `gamma.md`.
  - Fresh isolated side-by-side evidence still refuses to converge to one oracle too: `cargo test -q -p smart-query-cli --test qmd_side_by_side query_expand_document_broader_query_shaped_corpus_matches_live_qmd_order_and_hit_set -- --ignored --exact --nocapture` failed with qmd using a five-query plan and returning `epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md`.
  - The open blocker is therefore no longer just “probe vs shared workspace contamination.” It is now the smaller but still real problem that fresh isolated qmd itself can move between leaders, candidate-limit pairs, hit-counts, and query-plan width on this host, while smart-query remains deterministic on `zeta.md, epsilon.md, beta.md, alpha.md, delta.md, gamma.md` plus local `-C 2` `zeta.md, epsilon.md`.
  - The next narrow parity-first pass should therefore stay on this broader maintained-corpus `expand:` route only if it keeps strengthening oracle/raw-capture evidence before another runtime tweak, using the fresh paired split-probe artifacts plus ignored side-by-side/manual qmd checks to explain why the maintained probe's shorter definition-led family now looks repeatably beta-first under matched split reruns, why the wider importance-bearing family can still come back `zeta`-first, and why the isolated side-by-side rerun still came back `epsilon.md, beta.md, zeta.md, ...`.

2. **Keep the now-exact broader single-term vector / hybrid `-C 2` routed-query lane durable without letting it retake backlog priority**
   - Fresh 14:19 UTC follow-through closed the adjacent maintained-corpus candidate-limit seam on the six-doc `fixtures/corpus-vsearch-query-shaped` corpus for pure `vec:`, `intent+vec`, pure `hyde:`, `intent+hyde`, `lex+vec`, `lex+hyde`, `intent+lex+vec`, and `intent+lex+hyde` routes.
   - The runtime change stayed narrow and parity-first inside `crates/smart-query-cli/src/main.rs`: structured single-term vector branches now keep broader retrieval breadth before `-C` truncation, and structured single-term lexical+vector/hyde hybrids no longer truncate their lexical branch before merge when `-C` is present. Final truncation still happens after the qmd-like rerank/merge stage.
   - Durable coverage now exists in both local and live-qmd suites: `crates/smart-query-cli/src/tests.rs` adds `query_candidate_limit_on_broader_query_shaped_corpus_tracks_qmd_like_single_term_and_hybrid_orders`, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` adds `query_candidate_limit_on_broader_query_shaped_corpus_matches_live_qmd_for_single_term_and_hybrid_routes`.
   - Focused verification is green with `cargo test -p smart-query-cli query_candidate_limit_on_broader_query_shaped_corpus_tracks_qmd_like_single_term_and_hybrid_orders -- --nocapture` and `cargo test -p smart-query-cli --test qmd_side_by_side query_candidate_limit_on_broader_query_shaped_corpus_matches_live_qmd_for_single_term_and_hybrid_routes -- --nocapture`.

3. **Keep already matched routed-query parity slices durable without letting them retake backlog priority**
   - Treat the now-exact broader pure-`hyde:` / dual-`hyde:` six-doc guards, the now-exact broader pure-`vec:` and vec+hyde six-doc guards, the now-exact broader pure structured single-term `lex:` default / `--no-rerank` / `-C 2` guards, the now-exact broader `intent+lex -C 2` guard, the now-exact broader single-term vector / hybrid `-C 2` guards, the now-exact broader hyde-led mixed six-doc default and `--no-rerank` guards, the now-exact broader lexical-plus-vector default plus trailing-`hyde:` six-doc guards, the now-exact broader lex+hyde six-doc guards, the now-exact broader intent+vec / intent+hyde / intent+lex / intent+lex+vec / intent+lex+hyde / intent+lex+vec+hyde six-doc guards, the maintained hyde-led mixed two-doc harness, the broader lexical-dropout `--no-rerank` slice, the parser-tolerance fixes, the `query --help` surfaces, the cleanup-help route, the scoped cleanup ownership rule, the shared batch-limit/help shims, and the embed chunk-strategy shim as green durability work, not as new backlog heads.
   - Prefer focused reruns on only the touched guardrails, for example the exact local/live-qmd shards for `query_typed_single_term_lex_on_broader_query_shaped_corpus_*`, `query_candidate_limit_on_broader_query_shaped_corpus_*single_term*`, `query_typed_hyde_on_broader_query_shaped_corpus_*`, `query_typed_hyde_then_vec_on_broader_query_shaped_corpus_*`, `query_typed_lex_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_and_hyde_on_broader_query_shaped_corpus_*`, `query_intent_and_single_term_lex_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_and_vec_on_broader_query_shaped_corpus_*`, `query_typed_intent_lex_vec_and_hyde_on_broader_query_shaped_corpus_*`, `query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_*`, plus `query_help_describes_routed_retrieval_surface`, `query_help_surface_matches_live_qmd_key_contracts`, `cleanup_help_request_routes_to_root_help`, and `make test-vsearch-broader` only when the touched slice justifies the wider rerun.

3. **Keep the broader `multi-get --md` inventory durable without letting it retake priority**
   - Treat the explicit-target missing-file family, mixed-glob and line-suffixed-glob sibling families, missing-glob siblings, repeated-positional first-target contract, dedicated explicit-target failure checks, and path-block skip/truncation contracts as maintained green evidence while routed-query parity remains the live backlog head.
   - Prefer focused reruns like `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_pathy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_path_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_blocky_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_listy_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_sectiony_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_footnotey_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_tabley_ -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_linky_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side multi_get_inliney_ -- --nocapture` before paying for another full `multi_get_` or whole-package pass.

4. **Keep the edited-tree verification story explicit and cheap**
   - Use focused routed-query/help reruns, shardable `make test-qmd*`, targeted multi-get/query/help checks, and `cargo test -p smart-query-cli --quiet` only when a broader package rerun is worth the cost.
  - The latest focused checkpoint is green on the edited tree for the still-stable local shards: `cargo test -q -p smart-query-cli 'tests::query_expand_on_broader_query_shaped_corpus_captures_current_local_top_window' -- --exact && cargo test -q -p smart-query-cli 'tests::query_expand_candidate_limit_on_broader_query_shaped_corpus_captures_current_local_top_pair' -- --exact && cargo test -q -p smart-query-cli 'tests::query_expand_no_rerank_on_broader_query_shaped_corpus_captures_current_local_top_window' -- --exact && cargo test -q -p smart-query-cli 'tests::query_expand_document_prunes_weak_secondary_only_vector_tails_with_current_embeddings' -- --exact`. The same pass also rechecked the fresh-per-run maintained probe, which kept the route honest by surfacing exact outlier runs and raw-capture paths, including one 45-query expansion blow-up and a later two-run sample where qmd `-C 2` even flipped to `epsilon.md, alpha.md`, so the broader maintained-corpus `expand:` target still cannot be promoted to one harness-independent guard.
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
