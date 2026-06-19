# Decisions

## 2026-06-19 — Backfill stale latest-run direct-variability root metadata before broader-family carry
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When an older saved direct-variability payload reaches the broader-family refresh helper with stale blank or empty latest-run root fields even though `latest_run_effect` and the embedded latest-run reports still carry the authoritative witness, treat those root gaps as backfillable metadata rather than authoritative absence.
- Carry repaired latest-run witness/provenance metadata all the way through refresh-helper summary/report/stdout output and the rebuild-helper provenance surface so saved-summary-first rereads stay reviewable before reopening runtime work.

## 2026-06-19 — Backfill stale empty-array direct-variability metadata from embedded reports
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When an older saved direct-variability payload reaches the broader-family refresh helper with stale empty derived arrays/counts at summary root even though its embedded reports still carry enough evidence, treat those empties as backfillable metadata rather than authoritative absence.
- Repopulate fields like `saved_summary_inputs`, report-source counts, and bundle-label counts from the embedded reports so saved-summary-first rereads stay provenance-explicit and reviewable across schema-evolved summaries before reopening runtime work.

## 2026-06-19 — Keep first saved-summary provenance explicit after multi-summary dedupe
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When multiple saved summaries contribute provenance to one deduped authoritative same-label raw-bundle report, keep `source_summary_input` / `latest_run_source_summary_input` populated with the first normalized saved-summary path instead of nulling the single-value field just because merged `source_summary_inputs` has length greater than one.
- Preserve the full merged `source_summary_inputs` list alongside that primary path so mixed-source rereads stay reviewable without obscuring which saved summary should be treated as the canonical first provenance witness.

## 2026-06-19 — Prefer raw-bundle authority for same-label latest-run root fields
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a saved-summary report and a raw local bundle share the same `bundle_label`, the summary root's `latest_run_*` fields must prefer the raw bundle's report authority instead of depending on input order or whichever same-label report happened to sort last incidentally.
- Preserve any participating saved-summary provenance on that authoritative latest-run root/source line so mixed-source rereads stay reviewable without obscuring that the raw qmd-backed bundle owns the newest-run witnesses.

## 2026-06-19 — Keep mixed-source saved-summary human rereads explicit about qmd prelude witnesses
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a saved-summary report and raw local bundle share the same bundle label but differ in `qmd_expansion_prelude`, human stdout must render that `qmd-prelude=...` witness on each per-report line too instead of leaving the distinction recoverable only from JSON or aggregate variant arrays.
- Use that explicit qmd-prelude surface to keep saved-summary-first parity rereads reviewable before reopening live reruns or runtime work.

## 2026-06-19 — Preserve deduped saved-summary provenance on surviving direct-variability rereads
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When an identical raw bundle or later saved summary wins direct-summary dedupe, preserve the merged saved-summary input provenance on the surviving report/root/latest-run fields and human report lines instead of silently dropping which checked saved summary participated.
- Use that explicit deduped provenance to keep saved-summary-first parity checks honest and reviewable before reopening live reruns or runtime work.

## 2026-06-19 — Keep saved-summary human rereads explicit about default variant and stable-pool context
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a saved direct-variability summary already carries qmd / smart-query default variant arrays and frequencies plus the stable smart-query reference-pool relation, human stdout must render that aggregate default/pool context too instead of leaving it recoverable only from JSON/root fields.
- Use that explicit human reread surface to keep saved-summary-first parity checks JSON-free and reviewable before reopening live reruns or runtime work.

## 2026-06-19 — Keep saved-summary human rereads explicit about smart-query replay lex-only / vec-only witnesses
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a saved direct-variability summary already carries or backfills `latest_run_smart_query_replay_lex_only_order` and `latest_run_smart_query_replay_vec_only_order`, human stdout must render those newest-run witnesses too instead of leaving them recoverable only from JSON/root fields.
- Use that explicit human reread surface to keep saved-summary-first parity checks JSON-free and reviewable before reopening live reruns or runtime work.

## 2026-06-19 — Keep standalone rebuild stdout aligned with the full carried direct-variability summary surface
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a broader-family report is rebuilt from prior checked summaries, preserve the full carried direct-variability summary surface in human stdout too — not just provenance or one newest-run witness subset — including aggregate counts, order relations, variant fanout, document pools, replay/default match counts, latest-run branch orders/flags, classification, and the recommended next-step text.
- Use that fuller standalone rebuild output to keep saved-summary-first rereads JSON-free and reuse-friendly before reopening live reruns or runtime work.

## 2026-06-18 — Keep standalone rebuild stdout explicit about the direct keep-runtime-fixed diagnosis
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a broader-family report is rebuilt from prior checked summaries, preserve the carried direct-variability runtime posture / justification / stable-pool diagnosis / ordering / newest-run witnesses in human stdout too instead of leaving them recoverable only from rebuilt JSON.
- Use that explicit standalone rebuild output to keep saved-summary-first rereads honest and reuse-friendly before reopening live reruns or runtime work.

## 2026-06-18 — Keep saved-summary provenance explicit in direct variability rereads
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a checked candidate-limit or no-rerank rerun is reread through saved summaries, preserve report-source kind counts, saved-summary input paths, and latest-run source provenance in both summary-root JSON fields and the non-JSON human summary instead of leaving saved-summary-first rereads visually indistinguishable from raw bundle rereads.
- Use that explicit provenance to keep manual parity calls anchored to checked saved evidence before reopening live reruns or runtime work.

## 2026-06-18 — Keep newest-run after-reset/default-reuse witnesses explicit in human direct summaries
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a checked candidate-limit or no-rerank rerun is reread through saved summaries, preserve the latest run's qmd after-reset order, default-branch reuse booleans, and full qmd replay / qmd after-reset / smart-query after-reset / smart-query replay / smart-query replay-lex-only / smart-query replay-vec-only match-vs-qmd-default witness line in the non-JSON human summary, not only in JSON/root fields.
- Use those explicit human-readable witnesses to support saved-summary-first parity rereads before reopening live reruns or runtime work.

## 2026-06-18 — Preserve newest-run replay/order branch reuse as first-class direct-variability evidence
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a checked candidate-limit or no-rerank rerun is reread through saved summaries, preserve whether the newest run's qmd replay / qmd after-reset / smart-query replay / smart-query replay-lex-only / smart-query replay-vec-only order variants were already seen before that newest run instead of inferring from aggregate match-count deltas alone.
- Use those explicit `*_variant_seen_before_latest_run` witnesses to distinguish a genuinely new replay/order branch from a newest rerun that only widened qmd default while replay-family evidence stayed old before reopening live reruns or runtime work.

## 2026-06-18 — Keep newest-run replay/default-alignment witnesses flattened in direct variability handoffs
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When a checked candidate-limit or no-rerank rerun is reread through saved summaries, preserve the newest run's qmd replay / qmd after-reset / smart-query replay vs qmd-default match flags and whether each branch increased the qmd-default match count as root-level fields instead of leaving them only inside nested latest-run payloads.
- Use those explicit witnesses to tell whether the newest rerun merely repeated a qmd-default-aligned branch or actually strengthened a smart-query-side runtime-retarget case before reopening live reruns or runtime work.

## 2026-06-17 — Preserve direct runtime-retarget posture as first-class evidence in recorded variability summaries
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- Once the direct variability helper can distinguish stable-slice outcomes, record its `runtime_retarget_posture`, `runtime_retarget_justified`, and `recommended_next_step` fields in downstream summaries instead of re-inferring them from prose later.
- Use that explicit posture to keep candidate-limit and no-rerank reruns gated until one repeatable smart-query-side mismatch family emerges.

## 2026-06-17 — Treat stable smart-query default-pool relation as first-class evidence on direct live-qmd variability seams
- The active broader direct `expand:` contract call still belongs in comparison tooling and checked artifacts, not in smart-query runtime behavior.
- When smart-query default stays fixed across repeated live-qmd runs, summarize whether qmd's changing default orders stay within that stable smart-query document pool or escape it, instead of collapsing both shapes into one generic “changed order” story.
- Use that explicit pool diagnosis to separate likely qmd head rotation from a possible smart-query missing-window defect before proposing any candidate-limit or no-rerank runtime retarget.

## 2026-05-30 — Treat surviving qmd replay heads as first-class evidence on zero-prefix replay seams
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the active live-root replay seam still spans both lexical-only and vector-only replay branches and preserves no qmd replay prefix on either branch, do not stop at the zero-prefix fact alone.
- Carry an explicit replay-head witness forward so the next pass can distinguish a dropped-head document from a head-order rotation among qmd's surviving top replay docs before proposing any runtime retarget.

## 2026-05-30 — Treat active-vs-frozen different-bundle anchor shifts as first-class continuity evidence
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the active comparable refresh and the explicit frozen-subset reread no longer land on the same bundle label, keep that handoff explicit as a continuity signal instead of silently dropping back to two disconnected stories.
- If the frozen-subset reread anchor is already `exact_match`, render that as `different_bundle_exact_match_anchor_shift` and carry both the replay summary and query-document handoff wording forward so the next pass can judge whether the split is expected qmd continuity behavior or an open parity gap.

## 2026-05-30 — Only treat same-bundle replay contrast as meaningful when the query-document is still the same
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When an active comparable refresh and an explicit frozen-subset reread land on the same bundle label, only render that as a replay-only same-bundle contrast if their query-document source/signature still match.
- If the same bundle is reached through a different query-document source/shape handoff, keep that boundary explicit as a query-document relation (`same_bundle_query_document_changed`) instead of smoothing it into misleading replay-only continuity.

## 2026-05-15 — Keep active-anchor handoffs explicit when the query-document shape flips
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the newest checked sibling flips the query-document source/shape (for example from `qmd-state-typed-plan` to `qmd-output-revealed-typed-query`) and also becomes the new active latest local red anchor, treat that as a real checked handoff rather than smoothing it into the prior greener-sibling story.
- Do **not** treat a narrowed reopen (`after_reset_order` only), a passing live guard, or exact default+replay local alignment as runtime-retarget evidence by itself when the family still stays `contract_changed` / `blocked_on_contract_change` / `blocked_by_branch_fanout` on the same broader blocker set.

## 2026-05-15 — Keep greener newest siblings separate from older active red anchors
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the newest checked sibling goes locally green again while an older sibling remains the active latest local red anchor, treat those as separate checked claims: newest-bundle green status is evidence about that sibling only, while parity closure and runtime posture still depend on whether the active red anchor re-closes, persists, or hands off across the checked family.
- Do **not** treat a greener newest sibling, passing live guard, or qmd-internal-only replay seam by itself as runtime-retarget evidence when the family still stays `contract_changed` / `blocked_on_contract_change` / `blocked_by_branch_fanout` on the same broader blocker set.

## 2026-05-14 — Keep qmd default-vs-replay relation as its own explicit checked claim
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the newest checked sibling keeps qmd default/replay either collapsed together or diverged apart, helper summaries and rebuilt pair/family/current-code-reread reports must surface that relation as its own explicit claim instead of leaving it implicit inside the broader qmd-internal shape string.
- Do **not** treat a collapsed qmd default/replay row as closure by itself: smart-query default and/or replay can still stay locally red, `after_reset_order` can still remain qmd-internal, and the checked family can still be blocked on the same five-bucket metadata-only contract-review group.

## 2026-05-13 — Keep newest-local replay exactness as its own explicit checked claim
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When the newest checked sibling exact-matches qmd replay on `replay_order`, helper summaries and rebuilt pair/family/current-code-reread reports must surface that replay exactness as its own explicit claim rather than leaving it implicit inside the broader newest-local open/closed bucket picture.
- Do **not** treat that replay exactness as closure by itself: `default_order` and/or `after_reset_order` may still remain locally open, qmd replay may still diverge from qmd default, and the checked family may still be blocked on the same broader metadata-only contract-review group.

## 2026-05-09 — Accept lone later-query-drift bundle-count carry once query-#2 context is already settled
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** lone `later_query_drift`, and the carried representative keeps the same settled `query_two` context plus the same dominant/stable later-query state label, that bundle-count churn is acceptable inside the narrowed compatibility target and may take the accepted-policy / freezeable path.
- This also permits broader metadata-only carry sets to embed accepted `later_query_drift` alongside already accepted exact slices (`query_two`, lone `default_order`, exact `default_order + query_two`, exact `default_order + replay_order`) while keeping any remaining `after_reset_order` persistence refresh or non-accepted contract-review buckets explicit.
- Do **not** widen that acceptance beyond the same settled-context bundle-count-only case: if the `query_two` context changes, the later-query representative state changes, or any non-accepted bucket still remains outside embedded accepted carry / persistence refresh, keep the broader carry explicit instead of silently widening acceptance.

## 2026-05-07 — Accept exact default-order + query-#2 bundle-count carry as an exact accepted contract slice
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** the carried `default_order` + `query_two` pair, that bundle-count churn is acceptable inside the narrowed compatibility target and may take the accepted-policy / freezeable path.
- Do **not** widen that acceptance beyond the exact pair: if `replay_order`, `after_reset_order`, `later_query_drift`, or any other bucket also changes, keep the broader carry explicit through embedded accepted carry, persistence refresh, and/or runtime-only blocker reporting instead of silently widening acceptance to the whole mixed family.

## 2026-05-05 — Accept lone default-order bundle-count carry as an exact accepted contract slice
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** lone `default_order`, that bundle-count churn is acceptable inside the narrowed compatibility target and may take the accepted-policy / freezeable path.
- Do **not** widen that acceptance beyond the exact lone bucket: if `replay_order`, `after_reset_order`, `query_two`, `later_query_drift`, or any other bucket also changes, keep the broader carry explicit through embedded accepted carry, persistence refresh, and/or runtime-only blocker reporting instead of silently widening acceptance to the whole mixed family.

## 2026-05-10 — Accept lone replay-order bundle-count carry as an exact accepted contract slice
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** lone `replay_order`, that bundle-count churn is acceptable inside the narrowed compatibility target and may take the accepted-policy / freezeable path.
- Do **not** widen that acceptance beyond the exact lone bucket: if `after_reset_order`, `query_two`, `later_query_drift`, or any other bucket also changes, keep the broader carry explicit through embedded accepted carry, persistence refresh, and/or runtime-only blocker reporting instead of silently widening acceptance to the whole mixed family.

## 2026-05-05 — Promote lone replay-order bundle-count drift to its own explicit review slice
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** lone `replay_order`, continuity / freeze-gate / freeze-vs-runtime and focus-review summaries should keep that bucket on one first-class explicit accept/reject contract-review path.
- Do **not** widen accepted carry policy at the same time: lone `replay_order` remains a review seam, while only the already accepted exact slices (`query_two`, lone `default_order`, and exact `default_order + replay_order`) may take the accepted-policy / freezeable path.

## 2026-05-03 — Accept lone query-#2 bundle-count carry as an exact accepted contract slice
- The active broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** lone `query_two`, that bundle-count churn is acceptable inside the narrowed compatibility target and may take the accepted-policy / freezeable path.
- If any other bucket also changes, keep the broader carry explicit: preserve accepted `query_two` carry as its own embedded accepted slice, keep lone `after_reset_order` on persistence refresh, and keep every remaining bucket on explicit contract review instead of silently widening acceptance to the whole broader group.

## 2026-05-03 — Promote exact replay/after-reset bundle-count drift to its own review pair
- The active broader `expand:` carry review still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** the carried `replay_order` + `after_reset_order` pair, continuity / freeze-gate / freeze-vs-runtime should keep that exact pair on one first-class explicit accept/reject contract-review path.
- Do **not** widen the accepted-policy boundary at the same time: only the exact `default_order` + `replay_order` pair may still take the accepted-policy / freezeable path.

## 2026-05-02 — Accept exact carried default/replay bundle-count drift only as an exact pair
- The broader `expand:` contract call still belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift is **exactly** the carried `default_order` + `replay_order` pair, that bundle-count churn is acceptable inside the narrowed compatibility target and may report the accepted-policy / freezeable path.
- Do **not** widen that acceptance beyond the exact pair: if `after_reset_order`, `query_two`, or any other bucket also changes, continuity / freeze-gate / freeze-vs-runtime must stay on the explicit contract-change review path.

## 2026-05-02 — Keep explicit bundle-count contract decisions scoped to real carry groups, not continuity focus expansion
- The broader `expand:` bundle-count accept/reject decision belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- When metadata-only continuity drift narrows to either lone `query_two` or the exact carried `default_order` + `replay_order` pair, `compatibility_target_contract_continuity`, `compatibility_target_freeze_gate`, and `freeze_vs_runtime_decision` should all phrase the next move as one explicit accept/reject contract decision.
- Do **not** widen `COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS` just to make that wording possible; `replay_order` stays outside the general continuity-focus summary unless the actual carried contract-decision grouping itself is under review.

## 2026-04-28 — Let later-query drift join the narrowing contract only after query-#2 settles
- Later-query drift narrowing belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- The harness may carry a later-query-drift representative inside the partial/freeze-ready compatibility target only when one query-`#2` branch is already stable or uniquely dominant for the checked family.
- If query-`#2` is still tied, later-query drift should stay explicitly blocked on `needs_query_two_resolution`; if the chosen branch still has multiple tied later-query states, the bucket should stay explicitly tied instead of being silently treated as generic deeper review.

## 2026-04-28 — Prove narrower compatibility-target continuity from prior family reports
- Exact carry-forward checking for the broader `expand:` lane belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- Continuity must compare the exact bucket-contract state map, not only a rendered `contract_key`, so partial contracts can be carried forward honestly even when preview text is truncated or older reports predate the newer fields.
- That exact state map includes the representative `state_label`, the surfaced `candidate_status`, and the representative `bundle_count`; reusing the same state label alone is not enough to call a bucket unchanged.
- The harness should expose that continuity through `--prior-family-report-json` on multi-bundle family summaries and report `carried_forward_exactly`, `contract_changed`, or `no_prior_contract` explicitly before another freeze or runtime-retarget decision.

## 2026-04-28 — Freeze-ready narrowing still needs an explicit freeze gate
- A `freeze_ready=true` narrower target is still only a candidate until exact continuity is proven; that judgment belongs in the compare harness and family-summary artifacts, not in smart-query runtime behavior.
- Required-family summaries should therefore emit a separate `compatibility_target_freeze_gate` that only reaches `ready_to_freeze` when `compatibility_target_contract_continuity.status=carried_forward_exactly`.
- If continuity is `no_prior_contract` or `contract_changed`, the narrowed target must stay in an explicit fresh-review posture even when every seam bucket already has a stable/dominant representative state.

## 2026-04-10 — Build smart-query as a standalone Rust retrieval engine
- smart-query is the Rust rewrite and replacement for QMD.
- It remains independently useful as a retrieval product, not just an internal library.

## 2026-04-10 — Keep retrieval and modeled memory separate
- smart-query owns retrieval only.
- Higher-level memory systems own user/agent/relationship modeling and unified response composition.

## 2026-04-10 — Patch OpenClaw memory-core first
- The first implementation step for the broader stack is to fork and patch OpenClaw so `memory-core` supports pluggable backends.
- This preserves dreaming and memory orchestration while allowing a higher-level memory backend to plug in.

## 2026-04-10 — smart-query is the raw retrieval substrate for downstream systems
- Downstream systems can import smart-query directly.
- OpenClaw agents should keep getting trustworthy raw retrieval through smart-query even when higher-level systems augment results.

## 2026-04-10 — Preserve qmd-compatible result behavior where it matters
- The goal is not byte-for-byte cloning of QMD internals.
- The goal is preserving the retrieval behavior contract users and agents depend on: good hits, good snippets, path and line mapping, and hybrid search quality.

## 2026-04-10 — Pin the initial Rust baseline to edition 2024 / MSRV 1.85
- The first runnable scaffold uses Rust edition 2024.
- The initial pinned MSRV/toolchain target is Rust 1.85.0 so the CLI/library scaffold and quality gates stay deterministic.

## 2026-04-10 — Freeze the MVP compatibility matrix and defer `mcp` / `bench`
- MVP compatibility commands are `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `ls`, `status`, `update`, `embed`, and `cleanup`.
- `mcp` and `bench` are explicitly follow-up phases, not part of the first drop-in parity target.
- Early implementation should keep making partial progress inside that MVP set rather than expanding sideways.

## 2026-04-10 — Require evidence-backed parity claims, not command-name parity
- smart-query should not claim meaningful qmd compatibility just because matching command names exist.
- Parity claims must be backed by live qmd comparisons, deterministic fixtures, and coverage for addressing and default-output behavior.
- Interface drift on already-runnable commands is important enough to prioritize before broader parity claims.

## 2026-04-10 — Registered collections are the source of truth for qmd-style addressing on the runnable subset
- smart-query stores registered collection metadata in `state/collections.json`.
- `qmd://<collection>/<file>` resolution for `get`, `multi-get`, `ls`, `search`, and `status` should use stored collection metadata, not transient CLI-only shims.
- Future lifecycle and file-state work should extend that registry-backed path instead of reintroducing formatting-only collection assumptions.

## 2026-04-13 — Treat Criterion watchlists as sequential single-filter reruns
- Criterion 0.5 for `fixture_retrieval` on this host rejects a combined multi-positional-filter invocation.
- `make bench BENCH_FILTER=...` is the primitive benchmark rerun path.
- `make bench-watch` should loop the watchlist sequentially instead of passing multiple positional filters at once.

## 2026-04-13 — Do not treat one red Criterion watch run as a confirmed regression
- The 2026-04-13 05:35 UTC broadened benchmark pass is evidence, but not by itself a reason to start hot-path tuning.
- The immediate 06:28 UTC isolated `make bench-watch` reruns for `blocky-full-output`, `inliney-full-output`, and lexical `trust` all reported `Performance has improved.` instead.
- Until repeated isolated reruns stay red, treat those cases as benchmark-watch items and likely local baseline noise rather than confirmed runtime regressions.

## 2026-04-13 — Land `embed` first as persisted deterministic state before building `vsearch`
- The first acceptable `embed` vertical slice is not another scaffold command, it is persisted deterministic vector state that later retrieval code can trust.
- The initial implementation uses full-document `local-hash` / `hash-terms-v1` embeddings stored at `state/embeddings/<collection>.json` and mirrors summary metadata into the collection registry at `state/collections.json`.
- `vsearch`, `query`, `cleanup`, and any future `update` coupling should build on that stored-state contract instead of bypassing it with transient in-memory vectors.

## 2026-04-13 — `update` should auto-invalidate stale embedding summaries instead of silently keeping or auto-refreshing them
- Collection refresh owns the truth about the latest scanned snapshot, so persisted embedding summaries cannot keep claiming validity once that refreshed snapshot no longer matches the one recorded at embed time.
- Auto-refresh would hide extra compute/provider work behind a metadata-oriented lifecycle command, while leaving stale summaries in place would misstate the registry state after refresh.
- The chosen lifecycle rule is therefore: top-level `update` clears persisted embedding summaries when freshness is no longer `Current`, then reports that invalidation and tells the user to rerun `smart-query embed -c <collection>`.

## 2026-04-13 — The first real `vsearch` contract should be collection-scoped persisted-state retrieval, not a broader hybrid promise
- `vsearch` now exists to consume the deterministic persisted embedding slice, not to invent a second vector/index contract before real hybrid retrieval, reranking, or richer backends exist.
- The authoritative inputs are the registry embedding summary plus the persisted state file, and both must carry source snapshots that match the current live collection snapshot.
- When those snapshots are missing, stale, or orphaned, `vsearch` should fail with explicit rerun guidance (`smart-query embed -c <collection>`) instead of silently trusting old vectors or widening into a hidden fallback path.
- The CLI contract should stay honest too: `vsearch` requires `-c/--collection`, does not advertise unsupported `--corpus-root`, and may accept compatibility shims like `-C/--candidate-limit` / `--no-rerank` / `--explain` only as explicit no-op placeholders until richer retrieval behavior is real.

## 2026-04-15 — `cleanup --help` should route to root help like live qmd
- `smart-query cleanup --help` and `smart-query cleanup -h` should print rendered root help instead of the narrower cleanup subcommand help because local qmd currently answers that path with its root help shell.
- Keep the behavior change help-surface-only: direct cleanup runtime semantics and the command-specific safety-contract coverage stay intact.
- Make the route explicit in pre-parse CLI handling and keep it locked with both unit/help checks and a live-qmd side-by-side contract.

## 2026-04-13 — `cleanup --apply` must prefer honest repair and later recovery over fake all-or-nothing semantics
- If cleanup can safely repair registry state before a persisted-state deletion fails, it should report that partial failure honestly instead of rolling the registry summary back into a misleading "still current" state.
- A later `cleanup --apply` run should then be able to remove the leftover now-unreferenced invalid state artifact cleanly.
- The acceptable durability rule stays safety-first: dry-run by default, collection-scoped repair only, and explicit partial-failure/recovery semantics instead of silent best-effort deletion.

## 2026-04-10 — `get` defaults to qmd-like plain-text output, with `--json` opt-in
- The runnable `get` command should behave more like qmd by defaulting to plain-text slices instead of JSON.
- Structured JSON output remains available behind an explicit `--json` flag so tests and programmatic workflows keep a stable escape hatch.
- This change narrows compatibility drift without forcing the whole CLI to become JSON-first.

## 2026-04-10 — `ls` and `status` should also default to human-first output, with explicit `--json` escape hatches
- The runnable subset should follow qmd's human-first direction for `ls` and `status`, not stay JSON-only by default.
- Structured output still matters for tests and automation, so `--json` remains the explicit opt-in path.
- This keeps default CLI behavior closer to qmd without removing a stable machine-readable contract.

## 2026-04-10 — `multi-get --md` should prefer qmd-like human blocks over URI-heavy headings
- On the runnable subset, `multi-get --md` should render bare file headings, extracted document titles, fenced snippets, and truncation notices instead of URI-and-range headings.
- qmd-compatibility for the human path matters more here than exposing raw smart-query-specific headings.
- Exact block fidelity should still be validated with side-by-side qmd comparisons before claiming parity.

## 2026-04-10 — The collection registry owns persisted lifecycle metadata written by `update`
- `state/collections.json` is not just a naming registry anymore. It is also the persisted home for collection scan summaries and per-file metadata snapshots.
- `update` is the write path for that lifecycle metadata, and `ls` plus `status` are the main read paths on the runnable subset.
- smart-query should keep extending this registry-backed lifecycle path until a real persistent index boundary exists, instead of scattering snapshot logic across CLI-only code.

## 2026-04-10 — `status` may expose placeholder sections before real index/model/device backing exists
- It is acceptable for smart-query `status` to add explicit index, model, and device sections before those fields have real persistent-index or embedding-backed values.
- The goal is to create a stable output landing spot for future lifecycle metadata without pretending the underlying systems already exist.
- Placeholder language should stay honest and clearly distinguish direct-scan reality from future indexed behavior.

## 2026-04-10 — Live qmd side-by-side checks should be runnable integration tests and must serialize qmd access
- Parity evidence should move out of one-off shell notes and into runnable integration coverage as soon as a workflow stabilizes.
- The current live harness scope is `search`, `get`, `ls`, `multi-get --md`, and `status` on the deterministic fixture corpus.
- The harness may skip cleanly when `qmd` is unavailable, but when `qmd` is present it should lock key behavior contracts before broader parity claims are made.
- The tests must serialize qmd access because qmd mutates shared global collection/index state and parallel execution causes false failures.

## 2026-04-10 — `search` JSON should expose qmd-style fields without hiding raw retrieval evidence
- Runnable `search` should now surface qmd-style `docid`, `file`, `title`, and exact qmd-like `snippet` fields.
- The structured compatibility payload should use a qmd-like normalized `score`, while raw trust/debug evidence stays visible through `source`, `raw_score`, `hit_source`, and `raw_snippet`.
- Remaining parity work is now narrower search drift in score/order/default-output behavior, not whether qmd-style docid/title/snippet fields belong in the contract.

## 2026-04-10 — The collection registry should also own collection glob scope and lifecycle-source metadata
- Registered collections should store the glob/pattern that defines their scope, not just root/display paths.
- `update` and collection-backed command loads should honor that stored glob so registry metadata and live command behavior stay aligned.
- `status` and `ls --json` should say whether metadata came from a persisted registry snapshot or a live filesystem scan, and they should expose the derived refresh command instead of hiding that lifecycle boundary.

## 2026-04-10 — Selected-collection lifecycle output should compare saved snapshots against the live filesystem
- When a registered collection already has snapshot metadata from `update`, `status --collection <name>` and `ls --json` should compare that snapshot against a live filesystem rescan instead of only reporting that a snapshot exists.
- The compatibility-first goal is not to invent a fake persistent index, it is to make snapshot-backed lifecycle metadata honest enough to say whether it is current or stale.
- Per-file freshness states belong in structured listing output, while higher-level health/index-state labels belong in `status`.

## 2026-04-10 — Whole-registry `status` should expose a top-level aggregate registry summary
- Registry-wide `status` runs should not make users infer health only by reading each collection block.
- A top-level aggregate `registry` section should summarize coverage, tracked files/lines/bytes, snapshot-state buckets, and drift counts in both human and `--json` output.
- Per-collection detail still matters, but the aggregate view is now part of the stable status contract for registry-backed lifecycle work.

## 2026-04-10 — Runnable lexical `search` should collapse to the best hit per document and prefer strongest query coverage
- The compatibility-first lexical slice should not emit multiple same-document hits when qmd would surface one best document hit.
- When multiple documents match a multi-term query, the current runnable subset should prefer documents with the strongest matched-term coverage before keeping weaker partial matches.
- This keeps raw retrieval honest while narrowing the broader-query parity gap without pretending the direct-scan lexical path is already a full qmd clone.

## 2026-04-10 — Equal-score cross-document lexical ties should prefer earlier matching lines before path order
- The broader expanded-corpus qmd parity pass now shows at least one real cross-document tie case where qmd prefers the document whose best evidence appears earlier in the file.
- smart-query should therefore break equal-score cross-document ties by earlier matching line before falling back to path order.
- This keeps the current deterministic lexical slice closer to live qmd without inventing a more complex ranker too early.

## 2026-04-10 — Canonical-only inflection matches should anchor compatibility snippets at the document start
- The broader expanded-corpus qmd parity pass now shows real cases like `matters` and `summary` where qmd still returns the right document after singular/plural normalization, but anchors the visible snippet at the document start when the exact query form never appears in that document.
- smart-query should therefore treat “canonical-only” matches as a document-level compatibility fallback, not as proof that the canonicalized body line was the exact qmd-like snippet anchor.
- This keeps the current deterministic lexical slice closer to live qmd on the expanded corpus while preserving the simpler line-based retrieval internals for now.

## 2026-04-10 — Line-suffixed `multi-get` globs should follow qmd's no-match behavior
- Live qmd treats targets like `qmd://<collection>/*.md:2` as no-match patterns instead of expanding them into per-file line-target lists.
- smart-query should therefore reject those line-suffixed glob targets with the same `No files matched pattern: ...` behavior instead of preserving extra smart-query-only expansion semantics.
- This keeps raw retrieval and compatibility behavior more trustworthy by avoiding a surprising non-qmd batch-target variant.

## 2026-04-11 — Single explicit `multi-get --md` qmd targets should use bare collection-relative headings
- Live qmd preserves full `qmd://...` headings for explicit multi-target URI lists, but a single explicit `qmd://<collection>/<path>` target renders a bare collection-relative heading like `nested/child.md`.
- smart-query should therefore only preserve qmd URI headings for explicit qmd target lists, while single explicit qmd targets should render the same bare collection-relative heading qmd shows.
- This keeps the human Markdown path closer to real qmd behavior without weakening raw target resolution or line/path trust.

## 2026-04-11 — qmd-like single `*` glob segments should stay segment-local across the whole runnable path
- qmd-like glob matching should treat single `*` path segments as segment-local instead of letting them cross directory separators.
- The same matcher semantics should apply consistently in collection scans, collection-backed loads, and `multi-get` target expansion.
- This keeps collection scope and batch-fetch behavior aligned with live qmd and avoids path-shape overmatches that would weaken trust.

## 2026-04-10 — qmd-like phrase scoring should de-emphasize filler connector terms and compact late-start phrases
- Broader live-qmd phrase probes now show that treating connector terms like `and`, `the`, and `by` as full-weight score evidence keeps some expanded-corpus phrase scores artificially high.
- qmd-like score estimation should therefore drop those filler terms when real query terms remain, strengthen penalties when broader 3+ term phrases include multiple non-rare terms, and penalize compact short-line rare phrases when the evidence starts late or is spread out.
- This keeps the compatibility score closer to live qmd on cases like `ship cargo workspace`, `cargo workspace scaffold`, and `path and line mapping` without changing the underlying trust-first lexical retrieval path.

## 2026-04-10 — qmd-like phrase scoring should still reward exact mixed-frequency and filler-bridge phrases
- Broader live-qmd phrase probes also show that some exact phrases deserve a small cohesion boost even after filler-term filtering, especially when one term is common but the combined phrase is still distinctive or when filler words bridge a verbatim phrase that qmd clearly treats as one unit.
- smart-query should therefore add a small mixed-frequency exact-phrase boost for short early two-term phrases like `snippet stability`, and a small raw exact-phrase bridge boost for filtered two-term cases like `side by side parity` where the full raw phrase appears verbatim on the matching line.
- This keeps the compatibility score closer to live qmd on those broader phrase cases without backing away from the earlier filler-term de-emphasis or changing raw retrieval behavior.

## 2026-04-11 — Reduce the CLI hotspot through incremental verified module splits
- The CLI compatibility layer should keep moving out of `smart-query-cli/src/main.rs` in small steps instead of waiting for one large rewrite.
- The first split extracted clap args, formatting helpers, search helpers, and multi-get helpers into dedicated modules while keeping `cargo test --workspace --quiet` and `make check` green.
- The second split extracted `ls` plus collection/update wiring into dedicated modules while keeping the same gates green.
- The third split extracted `get` wiring plus output rendering into a dedicated module while keeping the same gates green.
- The fourth split extracted `status` wiring plus status registry/data/rendering helpers into `status.rs` while keeping the same gates green and reducing `main.rs` to 1806 lines.
- A later follow-through extracted the oversized in-file CLI unit-test surface into `src/tests.rs`, leaving `main.rs` as a thin production orchestration file; after the later parity follow-through it now sits at 210 lines.
- Future maintainability work should prefer isolated test-surface splits only when new coverage actually makes `src/tests.rs` hard to review, rather than re-expanding production command wiring.

## 2026-04-11 — Explicit missing `multi-get --md` qmd targets should follow qmd's no-match and partial-output contract
- A single missing explicit `qmd://...` target should fail with qmd's `No files matched pattern: ...` behavior.
- A mixed existing-plus-missing explicit qmd target list should keep valid Markdown output and only emit qmd-like `File not found: ...` stderr for the missing entries.
- This keeps missing-target behavior aligned with live qmd without throwing away usable existing-document output.

## 2026-04-11 — Exact-form line selection should stay document-local
- When smart-query picks the best evidence line inside one matched document, exact-form hits should outrank canonical-only hits.
- That preference should stay local to line choice inside the document, not become a global ranking boost across documents.
- Cross-document ordering should keep following the qmd-like score, line, and path contract.

## 2026-04-11 — Document-level exact query-token occurrence tie-breaking only belongs at the last cross-document fallback
- When two documents already tie on qmd-like score, evidence line, and exact-form presence, smart-query should prefer the document with more exact query-token occurrences before falling back to path order.
- That tie-break should only apply once both documents already have exact-form hits, so it closes the nested-path `remain stable` drift without reintroducing the earlier `path formatting` ordering regression.
- Cross-document ordering should still stay primarily score, line, depth, and path driven outside that narrow fallback case.

## 2026-04-11 — Multi-term lexical parity should require one document to cover the full filtered query
- For multi-term lexical `search`, smart-query should not keep results when the query terms are only spread across different documents and no single document covers the whole filtered query.
- That coverage check should accumulate across lines within one document, because live qmd still keeps documents like `mapping freeze` when the terms appear on different lines of the same file.
- This keeps the compatibility-first lexical slice honest: partial cross-document leakage is suppressed, but real within-document coverage is preserved.

## 2026-04-11 — Runnable `search` defaults should match qmd's observed result-count behavior
- Human `search` without an explicit `-n` should default to `5` results on the runnable subset.
- No-`-n` `search --json` should default to `20` results to match the live qmd behavior observed on this host.
- This keeps common CLI behavior closer to qmd without changing the underlying retrieval contract.

## 2026-04-11 — Runnable CLI output modes should be explicit and qmd-shaped where the subset is already live
- `search` and `multi-get` should resolve output modes through explicit enums instead of ad hoc boolean rendering checks, so new parity paths stay easy to reason about.
- `search --files` should share qmd's observed no-`-n` default count behavior with `search --json`, and `multi-get` should keep JSON as the default while also exposing explicit `--json` and qmd-like `--files` rows.
- This keeps the help surface and renderer behavior aligned with live qmd on the covered subset without widening the retrieval scope itself.

## 2026-04-12 — Land qmd-like `search --csv`, `--md`, and `--xml` as real runnable output modes
- The live qmd baseline was concrete enough on the covered fixture corpus to implement `search --csv`, `search --md`, and `search --xml` instead of only documenting them as missing help-surface gaps.
- The search renderer should keep those modes inside the existing explicit output-format path rather than inventing a parallel compatibility layer.
- Side-by-side live qmd tests should lock those new modes directly so future search work treats them as covered behavior, not as optional formatting extras.

## 2026-04-12 — `search --explain` should preserve qmd's observed output until richer traces exist
- On the current lexical slice, smart-query should accept qmd-like `--explain` without inventing smart-query-only trace payloads.
- The compatibility contract is the currently observed human-default plus `--json` output that live qmd emits on this host.
- Richer retrieval-trace semantics stay future work until reranking or non-lexical paths exist.

## 2026-04-12 — `search --full` should stay on the shared renderer boundary
- Full-mode `search` output should flow through the same renderer boundary as the other output modes instead of forking into one-off per-format behavior.
- Structured outputs should keep using full-document body content where live qmd does.
- On the current lexical slice, human `search --full` should deliberately preserve qmd's observed snippet-style block contract instead of inventing a smart-query-only full-body block.
- Broader corpus breadth, score-watch around the dedicated richer-full-output corpus, and any richer trace semantics are still future work beyond that compatibility boundary.

## 2026-04-12 — Richer full-output parity should widen evidence before re-tuning heuristics
- Once the dedicated richer-full-output corpus is green, the next safe move is to widen coverage horizontally, for example human-default `search`, `search --files`, and explicit score-watch on that same corpus, before changing ranking heuristics again.
- When live qmd still shows real host-local score spread on a covered richer-output query, smart-query should prefer explicit named tolerances over broad heuristic churn that risks regressing already-locked search behavior.
- This keeps the project evidence-first: widen the contract surface first, then revisit scoring only if the broader evidence says the drift is actually systematic.

## 2026-04-12 — Small exact-phrase score follow-through is acceptable once the richer-output slice is locked
- After the richer-full-output corpus is side-by-side locked, small qmd-facing score adjustments are acceptable if they explain behavior on that widened corpus and the full live-qmd suite stays green.
- The current working tree now uses that narrower rule for short exact two-term and broader exact multi-term phrase follow-through instead of treating the richer-output slice as evidence-only forever.
- Host-local tolerance notes should still stay explicit after those adjustments; a green tolerant slice is not a license to claim fake exact second-decimal parity.

## 2026-04-13 — Preserve the green baseline when review finds no smaller safe runtime fix
- When a focused review rerun does not surface a smaller contained runtime/code change that is clearly safer than the current green tree, preserve the verified baseline instead of churning `search.rs` or `status.rs` just to “do something.”
- In that situation, the durable next step is to document the benchmark/parity boundary explicitly and widen evidence instead, especially because the remaining covered-subset gap is now mostly semantic breadth plus the still-missing project-native benchmark harness rather than missing runnable flags.

## 2026-04-11 — Human-default `search` output should follow qmd's no-result and document-start display behavior
- Empty human `search` results should render qmd's literal `No results found.` message instead of returning an empty string.
- Document-start compatibility hits should preserve raw line mapping internally while omitting a synthetic `:1` suffix from the displayed location header when live qmd does.
- This keeps the human-default contract closer to live qmd without weakening raw source-range trust in JSON or internal retrieval state.
