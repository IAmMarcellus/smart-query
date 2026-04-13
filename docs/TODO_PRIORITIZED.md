# Prioritized TODO

## NOW
1. **Widen routed-`query`, `cleanup`, and persisted-`vsearch` guardrails from the green front-door rerun baseline**
   - Fresh 2026-04-13 21:51 UTC per-crate verification is green on the edited tree: `cargo test -p smart-query-cli` passed at **292 tests** (`118` CLI/unit, `174` live qmd side-by-side) and `cargo test -p smart-query-core --quiet` passed at **43 tests**, so the current rerun evidence on this tree is **335 passing tests combined** without needing to pretend a fresh single-command workspace rerun happened.
   - Fresh 2026-04-13 16:51 UTC coverage now also locks the routed-`query` merge boundary more explicitly: merged query ordering now uses a comparable rank-based sort score instead of mixing raw lexical scores with fused hybrid scores, while focused tests now preserve lexical anchors for hybrid hits and keep vector-only carry-through visible beside lexical-only hits.
   - Fresh 2026-04-13 17:36 UTC coverage also locks cleanup reporting for the readable wrong-collection-state case, so human and JSON dry-run output now keep the referencing collection context instead of falling back to the loaded state's self-declared owner. That now sits on top of the earlier missing-state-file no-removal, unreadable-state context, no-op JSON, stale-summary/untrusted-state, missing-summary-snapshot, missing-state-snapshot, collection-scoped repair, orphaned/invalid-state cleanup, JSON dry-run accounting, and cleanup `--apply` partial-failure/recovery slices.
   - Fresh 2026-04-13 18:19 UTC coverage now also locks cleanup reporting for unreadable unreferenced canonical-state files, so human and JSON dry-run output keep the registry collection context even when the persisted state payload cannot be parsed and no current embedding summary remains.
   - Fresh 2026-04-13 18:31 UTC coverage now also locks readable wrong-collection canonical-state attribution, so human and JSON dry-run output keep the registry collection that owns the canonical path instead of falling back to the embedded state's self-declared owner when no current embedding summary remains.
   - Fresh 2026-04-13 19:23 UTC coverage now also locks scoped cleanup ownership for canonical-path collisions: `cleanup --collection <name>` no longer plans or applies removal of another collection's canonical state file just because the readable payload inside that other file claims the scoped collection.
   - Fresh 2026-04-13 20:03 UTC coverage now also locks the adjacent wrong-summary seam: scoped cleanup clears a broken collection summary that points at another collection's still-valid state file without planning or applying removal of that valid other collection state.
   - Fresh 2026-04-13 20:36 UTC coverage now also locks the next scoped-cleanup ownership seam: an out-of-scope broken summary no longer shields the scoped collection's own canonical state file, so `cleanup --collection alpha` can still plan/apply removal of `state/embeddings/alpha.json` when `alpha` has no current embedding summary even if another collection's stale summary incorrectly points at that file.
   - Fresh 2026-04-13 21:51 UTC follow-through now locks that preferred higher-level slice directly in `crates/smart-query-cli/src/tests.rs`: `query_front_door_preserves_hybrid_and_vector_only_hits_with_current_embeddings` keeps the routed `query` front door honest on current persisted embeddings without reopening implementation.
   - Next follow-through: keep `cleanup` opportunistic unless review turns up another concrete ownership/reporting seam, and prefer either more routed-`query` front-door breadth or one more documented persisted-`vsearch` parity slice before touching implementation again.

2. **Broaden search and non-search parity from the re-baselined live-qmd inventory**
   - Keep the `174`-test live-qmd suite and the broader `333`-test workspace baseline green while widening `search`, `multi-get`, and lifecycle evidence.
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
