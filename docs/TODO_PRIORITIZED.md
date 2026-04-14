# Prioritized TODO

## NOW
1. **Widen routed-`query` typed-document, `cleanup`, and persisted-`vsearch` guardrails from the green front-door rerun baseline**
   - Fresh 2026-04-14 00:37 UTC targeted query verification is green on the edited tree: `cargo fmt --all`, `cargo test -p smart-query-core query -- --nocapture`, `cargo test -p smart-query-cli query_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side query_ -- --nocapture` all passed, with the routed-query slice now covering `16` core query checks, `17` CLI/unit/help checks, and `10` live-qmd checks.
   - Fresh 2026-04-14 00:37 UTC follow-through closed the next concrete typed-document wording seam against local qmd instead of leaving it as a vague backlog note: `smart_query_core::plan_query_routing(...)` now rejects intent-only typed query documents with qmd's `intent: cannot appear alone. Add at least one lex:, vec:, or hyde: line.` failure wording, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks that intent-only failure contract directly against local qmd.
   - Fresh 2026-04-14 00:12 UTC targeted query verification is green on the edited tree: `cargo fmt --all`, `cargo test -p smart-query-core query -- --nocapture`, `cargo test -p smart-query-cli query_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side query_ -- --nocapture` all passed, with the routed-query slice now covering `15` core query checks, `17` CLI/unit/help checks, and `9` live-qmd checks.
   - Fresh 2026-04-14 00:12 UTC follow-through closed the next concrete typed-document parser seams against local qmd instead of leaving them as vague parity debt: `smart_query_core::plan_query_routing(...)` now rejects empty typed `lex:` / `vec:` / `hyde:` lines and unmatched double quotes on typed plus leading `intent:` lines, and `crates/smart-query-cli/tests/qmd_side_by_side.rs` now locks live-qmd key contracts for `intent:` + `lex:`, `intent:` + `hyde:`, empty `vec:`, and unmatched-quote `lex:` cases.
   - Fresh 2026-04-13 23:37 UTC targeted query verification is green on the edited tree: `cargo fmt --all`, `cargo test -p smart-query-core query -- --nocapture`, `cargo test -p smart-query-cli query_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side query_ -- --nocapture` all passed, with the routed-query slice now covering `13` core query checks plus `17` CLI/unit/help checks and `5` live-qmd checks.
   - Fresh 2026-04-13 23:37 UTC follow-through widened the routed-`query` contract from one opaque string into qmd-style typed query documents: `smart_query_core::plan_query_routing(...)` now accepts plain queries, standalone `expand:` documents, optional leading `intent:` lines, and typed `lex:` / `vec:` / `hyde:` branches, rejects mixed typed documents with stray untyped lines, and `crates/smart-query-cli/src/main.rs` now routes lexical and vector branches independently instead of forcing every `query` input through one shared branch.
   - Fresh 2026-04-13 22:42 UTC targeted query verification is green on the edited tree: `cargo fmt --all`, `cargo test -p smart-query-cli query_ -- --nocapture`, and `cargo test -p smart-query-cli --test qmd_side_by_side query_ -- --nocapture` all passed, with the routed-query slice then covering `14` unit/help checks plus `3` live-qmd checks.
   - Fresh 2026-04-13 22:24 UTC targeted `vsearch` verification is green on the edited tree: `cargo fmt --all`, `cargo test -p smart-query-cli --test qmd_side_by_side vsearch_ -- --nocapture`, and `cargo test -p smart-query-cli vsearch_ -- --nocapture` all passed, with the focused `vsearch` family now covering `4` CLI/unit checks plus `4` live-qmd side-by-side checks.
   - Fresh 2026-04-13 21:51 UTC per-crate verification is green on the edited tree: `cargo test -p smart-query-cli` passed at **292 tests** (`118` CLI/unit, `174` live qmd side-by-side) and `cargo test -p smart-query-core --quiet` passed at **43 tests**, so the current rerun evidence on this tree is **335 passing tests combined** without needing to pretend a fresh single-command workspace rerun happened.
   - Fresh 2026-04-13 16:51 UTC coverage now also locks the routed-`query` merge boundary more explicitly: merged query ordering now uses a comparable rank-based sort score instead of mixing raw lexical scores with fused hybrid scores, while focused tests now preserve lexical anchors for hybrid hits and keep vector-only carry-through visible beside lexical-only hits.
   - Fresh 2026-04-13 17:36 UTC coverage also locks cleanup reporting for the readable wrong-collection-state case, so human and JSON dry-run output now keep the referencing collection context instead of falling back to the loaded state's self-declared owner. That now sits on top of the earlier missing-state-file no-removal, unreadable-state context, no-op JSON, stale-summary/untrusted-state, missing-summary-snapshot, missing-state-snapshot, collection-scoped repair, orphaned/invalid-state cleanup, JSON dry-run accounting, and cleanup `--apply` partial-failure/recovery slices.
   - Fresh 2026-04-13 18:19 UTC coverage now also locks cleanup reporting for unreadable unreferenced canonical-state files, so human and JSON dry-run output keep the registry collection context even when the persisted state payload cannot be parsed and no current embedding summary remains.
   - Fresh 2026-04-13 18:31 UTC coverage now also locks readable wrong-collection canonical-state attribution, so human and JSON dry-run output keep the registry collection that owns the canonical path instead of falling back to the embedded state's self-declared owner when no current embedding summary remains.
   - Fresh 2026-04-13 19:23 UTC coverage now also locks scoped cleanup ownership for canonical-path collisions: `cleanup --collection <name>` no longer plans or applies removal of another collection's canonical state file just because the readable payload inside that other file claims the scoped collection.
   - Fresh 2026-04-13 20:03 UTC coverage now also locks the adjacent wrong-summary seam: scoped cleanup clears a broken collection summary that points at another collection's still-valid state file without planning or applying removal of that valid other collection state.
   - Fresh 2026-04-13 20:36 UTC coverage now also locks the next scoped-cleanup ownership seam: an out-of-scope broken summary no longer shields the scoped collection's own canonical state file, so `cleanup --collection alpha` can still plan/apply removal of `state/embeddings/alpha.json` when `alpha` has no current embedding summary even if another collection's stale summary incorrectly points at that file.
   - Fresh 2026-04-13 21:51 UTC follow-through now locks that preferred higher-level slice directly in `crates/smart-query-cli/src/tests.rs`: `query_front_door_preserves_hybrid_and_vector_only_hits_with_current_embeddings` keeps the routed `query` front door honest on current persisted embeddings without reopening implementation.
   - Fresh 2026-04-13 22:24 UTC follow-through widens the documented persisted-`vsearch` parity slice beyond JSON only: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now adds `vsearch_files_runtime_contract_matches_live_qmd_key_contracts` plus `vsearch_default_output_runtime_contract_matches_live_qmd_key_contracts`, and the harness now trims qmd's vector-search prelude before comparing the actual files-row and human-default result contract.
   - Fresh 2026-04-13 22:42 UTC follow-through closes one low-risk routed-query front-door seam without pretending the semantic gap is solved: `smart-query query` now accepts qmd's shared `--chunk-strategy <auto|regex>` surface as an explicit compatibility shim, and the live-qmd help lane now locks that contract directly.
   - Next follow-through: keep `cleanup` opportunistic unless review turns up another concrete ownership/reporting seam, and prefer the next routed-`query` slice on the remaining semantic gaps, especially broader auto-expansion/reranking behavior or richer hybrid semantics now that typed `lex:` / `vec:` routing, `intent:` + typed `lex:` / `hyde:` front-door contracts, intent-only rejection wording, empty-line and unmatched-quote rejection, the shared `--chunk-strategy` parser/help seam, and the scoped persisted-`vsearch` JSON / `--files` / human-default contract are all locked.

2. **Broaden search and non-search parity from the re-baselined live-qmd inventory**
   - Keep the last fully rerun `174`-test live-qmd baseline and the broader `333`-test workspace baseline green while widening `search`, `multi-get`, and lifecycle evidence, and treat the newly added targeted `vsearch_` rerun as the cheap validation slice when only persisted-vector parity changed.
   - Fresh 2026-04-13 20:19 UTC coverage now also locks the persisted `vsearch` harness to qmd's documented `--collection <name>` path, and one scoped `trustworthy retrieval` fixture query now compares exact parsed doc/path/title/snippet key-contract equality instead of merely proving non-empty JSON.
   - Fresh 2026-04-13 21:51 UTC CLI coverage widens the smart-query side of that same slice by asserting collection-scoped persisted-state `--json --all` returns all three current vector hits with stable `qmd://sq-fixtures/...` file URIs and `Alpha` / `Beta` / `Gamma` titles.
   - Favor new targeted contract coverage over more score churn unless fresh local qmd evidence demands a tolerance update, and widen `vsearch` breadth only from that documented scoped invocation.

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
