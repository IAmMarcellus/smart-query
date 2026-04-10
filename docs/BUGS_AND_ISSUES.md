# Bugs and Issues

## Tracked issues

- **Issue**: No runnable Rust project exists in `smart-query/` yet.
  - **Impact**: This is no longer the main blocker. The repo now has a Cargo workspace scaffold and a first runnable retrieval slice.
  - **Evidence**: Resolved by the 2026-04-10 scaffold and follow-up implementation work that added working `search`, `get`, `multi-get`, `ls`, and `status` handlers on top of the fixture corpus.
  - **Status**: resolved
  - **Next action**: keep this issue closed and track remaining parity gaps separately.

- **Issue**: The host currently has no working Rust toolchain on PATH.
  - **Impact**: Previously blocked live `cargo fmt`, `cargo clippy`, and `cargo test` verification.
  - **Evidence**: Resolved on 2026-04-10 by installing Rust 1.85.0 through mise shims and then running `make check` successfully.
  - **Status**: resolved
  - **Next action**: keep the pinned toolchain and continue using `make check` as the baseline gate.

- **Issue**: The required QMD-compatible CLI surface is only partially implemented.
  - **Impact**: Drop-in replacement risk is still high because `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
  - **Evidence**: `search`, `get`, `multi-get`, `collection`, `ls`, `status`, and `update` run against the deterministic fixture corpus / registry path, but the remaining MVP commands still return the scaffold or unimplemented message.
  - **Status**: open
  - **Next action**: keep shrinking the remaining MVP stub surface after the new `update` implementation.

- **Issue**: qmd-style collection lifecycle and metadata parity is still partial.
  - **Impact**: The runnable commands now resolve qmd-style URIs through a real registry, but qmd-like workflows still diverge because richer lifecycle, file-state, and health metadata are missing.
  - **Evidence**: smart-query now stores registered collections in `state/collections.json`, implements `collection add/list/remove/show/rename/update`, resolves `qmd://sq-fixtures/<file>` targets through that registry, persists scan summaries plus per-file metadata through `update`, stores a real collection `glob` scope, compares saved snapshot metadata against the live filesystem for the active selected collection, surfaces drift or live-check failures for non-selected snapshot-backed collections during whole-registry `status`, and now emits a top-level aggregate `registry` summary in human and `--json` status output. Output parity still diverges and there is still no persistent index layer.
  - **Status**: open
  - **Next action**: keep the registry-backed behavior green while widening corpus evidence and deciding how much richer the aggregate registry summary should get before a real persistent index exists.

- **Issue**: `multi-get` parity is still incomplete.
  - **Impact**: Batch-fetch workflows are much closer to qmd, but they are not yet side-by-side locked across broader corpora.
  - **Evidence**: smart-query now supports comma-separated bare-path lists, comma-separated qmd URI lists, glob-style batch selection, qmd-like bare file headings plus title/truncation-oriented Markdown output on the runnable subset, and qmd-like no-match handling for line-suffixed glob targets such as `qmd://<collection>/*.md:2`. The remaining drift is in exact broader-corpus `multi-get --md` behavior, not in the previously extra line-suffixed glob expansion.
  - **Status**: open
  - **Next action**: expand broader-corpus comparison coverage for `multi-get --md` and keep the new line-suffixed glob no-match contract green.

- **Issue**: `search` output parity is still incomplete.
  - **Impact**: Agents or users expecting qmd's `search --json` contract still cannot treat smart-query as a drop-in replacement yet, even though the fixture top hit is now much closer and more fully locked.
  - **Evidence**: smart-query `search` now defaults to human-readable hit blocks and its `--json` path emits qmd-style `docid`, `file`, `title`, exact qmd-like snippet text, a qmd-like normalized `score`, and a heuristic `score_percent` while preserving `source`, `raw_score`, `hit_source`, and `raw_snippet`. The lexical path now also collapses same-document hits to one best document hit, prefers the strongest matched-term coverage for multi-term queries, prefers earlier matching lines before path order when equal-score document hits still tie, canonicalizes simple plural query variants to the same runnable lexical term root as their singular forms, preserves non-plural `-us` endings like `corpus`, anchors canonical-only inflection matches at the document start when the exact query form never appears in that document, drops filler query terms like `and`, `the`, and `by` from qmd-like score estimation when real terms remain, and applies stronger penalties for compact broader-phrase matches that qmd scores less aggressively while still restoring a small boost for exact mixed-frequency or raw filler-bridge phrases that qmd clearly treats as cohesive evidence. Live qmd-backed tests now lock both the trust-query top hit and the two-hit `line mapping` fixture results by docid, qmd URI path, title, exact snippet text, current fixture ordering, default-output score percents within a one-point tolerance, JSON score drift within 0.011 on the tiny fixture corpus, eleven expanded-corpus queries on the new four-file parity corpus, and twenty-eight expanded-corpus score probes with explicit tolerances. The latest score-calibration passes also brought the named expanded-corpus drift probes (`line mapping`, `trust`, `cargo workspace`, `query coverage`, `deterministic corpus`, `cell wants`, `corpus`, `memory`, `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold`) into line with live qmd on the active parity corpus, while `path and line mapping` is now down to only 0.02 drift and `qmd evidence` plus `aggregate registry health` are still down at 0.01 drift.
  - **Status**: open
  - **Next action**: widen live-qmd coverage into additional score-sensitive, inflection, snippet-selection, ordering, and path-formatting cases beyond the newly locked `snippet stability` and `side by side parity` probes, without regressing the newly locked score probes or the locked hit/snippet contracts.

- **Issue**: Expanded-corpus `search snippet` ordering still diverges from live qmd.
  - **Impact**: This was the first explicit broader-corpus multi-document ordering mismatch and is now resolved, which lowers the main ordering risk from “known concrete drift” to “find the next broader-corpus drift.”
  - **Evidence**: Resolved on 2026-04-10 by changing equal-score cross-document tie-breaking to prefer earlier matching lines before path order, adding a focused core regression, and widening the live qmd side-by-side harness so the expanded-corpus `snippet` query now matches qmd in-order.
  - **Status**: resolved
  - **Next action**: keep the new regression green and probe for the next expanded-corpus ordering mismatch beyond `snippet`.

- **Issue**: Expanded-corpus plural query variants could miss obvious qmd results.
  - **Impact**: Queries like `registries` could previously return nothing in smart-query even though live qmd still surfaced `registry` hits, which made broader-corpus lexical parity weaker than it looked from exact-form probes.
  - **Evidence**: Resolved on 2026-04-10 by canonicalizing simple plural query variants to the same runnable lexical term root as their singular forms during both retrieval and qmd-like display-score estimation, adding focused core and CLI regressions, and widening the live qmd side-by-side harness so the expanded-corpus `registries` query now matches qmd's exact hit contract.
  - **Status**: resolved
  - **Next action**: keep the new regression green and probe for harder inflection/snippet-selection drift such as `matters` and `summary`.

- **Issue**: Canonical-only expanded-corpus inflection matches anchored the wrong snippet line.
  - **Impact**: Queries like `matters` and `summary` could return the right document but still show the wrong qmd-like snippet anchor, which made inflection parity look better than it really was.
  - **Evidence**: Resolved on 2026-04-10 by detecting when a document only matches through singular/plural canonicalization, anchoring the compatibility hit at the document start in that case, updating the focused core regression expectations, and widening the live qmd side-by-side harness so the expanded-corpus `matters` and `summary` queries now match qmd's exact hit contract.
  - **Status**: resolved
  - **Next action**: keep the new regression green and probe for broader canonical-only inflection cases plus remaining score drift.

- **Issue**: The current runnable retrieval slice is still fixture-scoped and line-based.
  - **Impact**: Retrieval trust is improving, but parity claims are still narrow because there is no persistent index and broader-corpus evidence is still limited to fixture-style corpora.
  - **Evidence**: The current lexical engine still scans files directly and scores individual lines, but the deterministic parity evidence now includes both the original two-file fixture corpus and a new four-file expanded parity corpus under `fixtures/corpus-expanded`.
  - **Status**: open
  - **Next action**: add broader multi-document and lifecycle/output cases on top of the expanded corpus, then decide the next chunking step before hybrid retrieval lands.

- **Issue**: Side-by-side qmd compatibility coverage is still partial.
  - **Impact**: “match or beat QMD” is more testable now, but most automated evidence is still concentrated in the original fixture corpus plus a small expanded-corpus search set, and the current live harness is still stricter for some commands than others.
  - **Evidence**: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now runs live qmd-backed comparisons for `search`, `get`, `ls`, `multi-get --md`, and `status`. `get` and `ls` are exact fixture-corpus comparisons, while `search` now locks the trust-query top hit plus both `line mapping` hits by docid/path/title/snippet contract, current fixture ordering, default-output score percents, and JSON score drift within 0.011 on the original fixture corpus, plus eleven expanded-corpus queries on the new four-file parity corpus, including the explicit multi-document `snippet` ordering case, the newer `snippet stability` and `side by side parity` phrase cases, and the explicit `registries`, `matters`, and `summary` inflection/snippet-selection cases. The expanded-corpus score harness now tracks twenty-eight explicit probes, and the previously fixed `cell wants`, `corpus`, `memory`, `aggregate registry`, and `snapshot` cases plus the newer `snippet stability`, `side by side parity`, `ship cargo workspace`, and `cargo workspace scaffold` cases are now held to live-qmd parity or 0.01 drift, while `path and line mapping` is now held to 0.02 drift instead of the earlier 0.11 miss. There is still no benchmark corpus, and broader inflection/snippet-selection plus multi-document ordering parity is still only partially locked.
  - **Status**: open
  - **Next action**: keep the new expanded-corpus search harness green and widen it again into additional inflection/snippet-selection, multi-document ordering, and score-calibration coverage.

- **Issue**: The corpus loader still eagerly scans the filesystem on each command.
  - **Impact**: Larger corpora will still be slow, and unscoped loads remain more brittle than a real ingestion/index boundary.
  - **Evidence**: `load_text_documents` still recursively walks the corpus root on each command. This run fixed the collection-backed mixed-corpus crash by making glob-scoped loads skip non-matching files before `fs::read_to_string`, but the overall architecture is still direct-scan rather than indexed.
  - **Status**: open
  - **Next action**: introduce collection metadata plus a more explicit ingestion/index boundary before broadening corpus scope.

- **Issue**: Collection-backed loads previously crashed on ignored non-UTF8 files before glob filtering.
  - **Impact**: A registered `*.md` collection could fail on mixed corpora even when the offending file was outside the collection glob.
  - **Evidence**: Resolved on 2026-04-10 by moving collection-glob filtering ahead of UTF-8 reads and adding `filtered_loader_skips_non_matching_non_utf8_files_before_reading` coverage in `smart-query-core`.
  - **Status**: resolved
  - **Next action**: keep the new regression test green and avoid reintroducing post-read glob filtering in future collection-load refactors.

- **Issue**: CLI output semantics still diverge from qmd defaults.
  - **Impact**: Even where commands exist, user and agent expectations can still break because output shape and lifecycle semantics are only partially aligned with qmd.
  - **Evidence**: smart-query now exposes registry-backed `collection`, `collection_root`, `display_root`, `qmd_uri_prefix`, persisted scan-summary plus per-file metadata from `update`, collection `glob`, derived refresh commands, snapshot metadata source, selected-collection freshness/drift summaries, whole-registry per-collection live-check failures, a top-level aggregate `registry` summary in `status`, and explicit index/model/device sections; `get`, `ls`, `status`, and now `search` default to human-readable output with explicit `--json` escape hatches; `ls --json` now exposes snapshot-vs-live lifecycle metadata plus per-file freshness state; `multi-get --md` now follows qmd much more closely; `search` now carries qmd-style `docid` / `file` / `title` / exact snippet JSON fields, a qmd-like normalized `score`, structured `score_percent`, and preserved `raw_score`; and the live harness now covers `search`, `get`, `ls`, `multi-get --md`, and `status` on the fixture corpus, including the second multi-hit `search` query, its current ordering, default-output score-percent drift, and JSON score drift. The remaining drift is concentrated in broader-corpus behavior and the lack of real persistent index/model/device backing.
  - **Status**: open
  - **Next action**: keep widening the search/query evidence beyond the tiny current fixture corpus and avoid over-claiming parity before the persistent index/model/device layer exists.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
