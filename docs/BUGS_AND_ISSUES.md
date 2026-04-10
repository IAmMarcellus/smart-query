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
  - **Evidence**: smart-query now supports comma-separated bare-path lists, comma-separated qmd URI lists, glob-style batch selection, and qmd-like bare file headings plus title/truncation-oriented Markdown output on the runnable subset. The remaining drift is in exact broader-corpus behavior and in smart-query's extra line-suffixed glob behavior.
  - **Status**: open
  - **Next action**: expand broader-corpus comparison coverage for `multi-get --md` and decide whether to keep or remove the extra line-suffixed glob behavior.

- **Issue**: `search` output parity is still incomplete.
  - **Impact**: Agents or users expecting qmd's `search --json` contract still cannot treat smart-query as a drop-in replacement yet, even though the fixture top hit is now much closer and more fully locked.
  - **Evidence**: smart-query `search` now defaults to human-readable hit blocks and its `--json` path emits qmd-style `docid`, `file`, `title`, exact qmd-like snippet text, a qmd-like normalized `score`, and a heuristic `score_percent` while preserving `source`, `raw_score`, `hit_source`, and `raw_snippet`. The lexical path now also collapses same-document hits to one best document hit and prefers the strongest matched-term coverage for multi-term queries, which fixed the obvious broader-query drift where weaker partial matches leaked into results. Live qmd-backed tests now lock both the trust-query top hit and the two-hit `line mapping` fixture results by docid, qmd URI path, title, exact snippet text, current fixture ordering, default-output score percents within a one-point tolerance, JSON score drift within 0.01 on the tiny fixture corpus, and six additional single-result queries on the new four-file expanded parity corpus. Remaining drift is now explicit expanded-corpus multi-document ordering, starting with `snippet`, plus some second-decimal score stability rather than the basic JSON score schema.
  - **Status**: open
  - **Next action**: widen the live comparison coverage from the new expanded single-result queries into harder multi-document ordering and score-stability cases.

- **Issue**: Expanded-corpus `search snippet` ordering still diverges from live qmd.
  - **Impact**: smart-query now returns the same two relevant documents as qmd for at least one broader-corpus multi-document query, but not in qmd's observed order, so parity claims for broader ranking are still incomplete.
  - **Evidence**: Fresh manual parity probing on 2026-04-10 against a temporary four-file collection found `smart-query search snippet --collection <temp> --json` returned `release-checklist.md` then `search-playbook.md`, while `qmd search snippet <temp> --json` returned `search-playbook.md` then `release-checklist.md`.
  - **Status**: open
  - **Next action**: turn this concrete drift into a live side-by-side regression test, then decide whether the fix belongs in tie-breaking, score normalization, or snippet-hit selection.

- **Issue**: The current runnable retrieval slice is fixture-only and line-based.
  - **Impact**: Retrieval trust is improving, but parity claims are still narrow because there is no persistent index and no broader-corpus behavior yet.
  - **Evidence**: The current lexical engine still scans files directly and scores individual lines, but the deterministic parity evidence now includes both the original two-file fixture corpus and a new four-file expanded parity corpus under `fixtures/corpus-expanded`.
  - **Status**: open
  - **Next action**: add broader multi-document and lifecycle/output cases on top of the expanded corpus, then decide the next chunking step before hybrid retrieval lands.

- **Issue**: Side-by-side qmd compatibility coverage is still partial.
  - **Impact**: “match or beat QMD” is more testable now, but parity evidence is still trapped in a two-file fixture corpus and the current live harness is still stricter for some commands than others.
  - **Evidence**: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now runs live qmd-backed comparisons for `search`, `get`, `ls`, `multi-get --md`, and `status`. `get` and `ls` are exact fixture-corpus comparisons, while `search` now locks the trust-query top hit plus both `line mapping` hits by docid/path/title/snippet contract, current fixture ordering, default-output score percents, and JSON score drift within 0.01 on the original fixture corpus, plus six additional single-result queries on the new four-file expanded parity corpus. There is still no benchmark corpus, and broader multi-document ordering parity is still not locked.
  - **Status**: open
  - **Next action**: keep the new expanded-corpus search harness green and widen it again into multi-document ordering coverage.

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
