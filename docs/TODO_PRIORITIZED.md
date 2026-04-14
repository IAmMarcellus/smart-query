# Prioritized TODO

## NOW
1. **Keep pure-vector breadth split by command family, now with a broader-corpus-only default `vsearch` helper-family step**
   - Fresh 2026-04-14 21:15 UTC follow-through landed a contained default persisted-`vsearch` helper-family change instead of widening routed `query` or the sparse fixture path: `crates/smart-query-core/src/query.rs` now exports `expand_default_vsearch_query_variants(...)`, and `crates/smart-query-cli/src/main.rs` now uses that qmd-shaped three-query family only for broader default `vsearch` collections (`>=5` documents) while exhaustive persisted `vsearch` still uses the separate four-query helper family.
   - The same pass kept the already-green sparse live-qmd fixture contract intact instead of over-broadening default JSON output: small collections still keep literal default `vsearch`, `crates/smart-query-cli/src/tests.rs` now makes that size-gated split explicit in `vsearch_default_variant_selection_stays_split_from_routed_query_breadth`, and the existing live-qmd default-prefix plus explicit-window human-default checks stayed green.
   - Fresh 21:15 UTC verification is green on that landed slice: `cargo fmt --all`, `cargo test -p smart-query-core query::tests::default_vsearch_query_expansion_ -- --nocapture`, `cargo test -p smart-query-cli vsearch_default_variant_selection_stays_split_from_routed_query_breadth -- --nocapture`, `cargo test -p smart-query-cli vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_json_runtime_contract_matches_live_qmd_primary_prefix_contracts -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_default_output_runtime_contract_matches_live_qmd_key_contracts_with_explicit_result_window -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_default_output_low_score_fixture_remains_unstable_on_live_qmd_without_explicit_result_window -- --nocapture`, `cargo test -p smart-query-cli query_typed_multi_term_vec_all_matches_qmd_like_scores -- --nocapture`, `cargo test -p smart-query-cli query_typed_multi_term_vec_and_hyde_all_matches_qmd_like_scores -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side query_multi_term_typed_vec_document_all_matches_live_qmd_key_contracts -- --nocapture`, `cargo test -p smart-query-cli --test qmd_side_by_side query_multi_term_typed_vec_and_hyde_document_all_matches_live_qmd_key_contracts -- --nocapture`, `cargo clippy -p smart-query-core --tests -- -D warnings`, and `cargo clippy -p smart-query-cli --tests -- -D warnings` all passed.
   - The checked routed `query --all` multi-term `vec:` and `vec:` + `hyde:` seams are now already corroborated locally plus side by side against live qmd, so keep them closed. The active unchecked item is narrower: broader live-qmd oracle coverage for the new default persisted-`vsearch` helper-family step, especially because banner/prelude behavior proved capture-path-sensitive while the stable sparse fixture prefix/default-window contracts stayed green.
   - Next follow-through: keep the pure-vector breadth pass split by command family, and keep pushing persisted default-`vsearch` helper-family/oracle parity on broader corpora without reopening routed `query vec:` breadth, the typed-document parser, standalone `expand:`, structured mixed-source default-rerank / `--candidate-limit` / `--no-rerank`, vector-led multi-term default-rerank score seams, vector-only multi-line candidate-limit, literal structured `vec:`, or pure-`hyde:` snippet-anchor / `--no-rerank` seams unless fresh evidence breaks them.

2. **Keep the current collection-scoped persisted-state slice honest around `vsearch`**
   - Keep the last fully rerun `174`-test live-qmd inventory and `333`-test workspace baseline green while using the newer `335`-combined per-crate rerun plus targeted `vsearch_` and `query_` slices as the cheap edited-tree checks.
   - The current persisted-`vsearch` contract now keeps the scoped qmd path honest at the level the host will actually support: leading-prefix JSON coverage against qmd's documented `--collection <name>` path, exact explicit-window human-default coverage, an explicit low-score human-default instability note, live-qmd `--files` rows, a smart-query-side `--json --all` regression that keeps the current three-hit collection-scoped result set explicit, and the broader-corpus `vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order` guardrail that keeps the checked six-hit smart-query order aligned with the current local qmd-like shape while the qmd-shaped default-family decision stays open.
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
