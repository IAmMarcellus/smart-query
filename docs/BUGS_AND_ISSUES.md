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

- **Issue**: Project memory/state drifted from the actual verified test baseline.
  - **Impact**: Review lanes could understate the real validation surface and leave future parity decisions anchored to stale counts or stale maintainability metadata.
  - **Evidence**: This drift showed up multiple times during the 2026-04-11 and 2026-04-13 widening passes as the verified baseline moved from 78 to 83, then 91, then 96, then 100, then 104, then 110, then 112, then 116, then 119, then 122, then 132, then 140, then 146, then 152, then 155, then 162, then 165, then 167, then 205, then 210, then 214, then 225, then 236, then 247, then 258, then 267, then 275, then 278, then 286, and now **287 tests overall** (`78 + 166 + 43`). The issue is resolved when canonical markdown, append-only logs, and `state/project_state.json` all point at the same latest verified baseline instead of leaving older intermediate counts behind. The current aligned baseline is now 287 tests overall (`78 + 166 + 43`), and this pass also reconciled the current 2026-04-13 runtime measurements to the actual working tree: a `404`-line `main.rs`, `442`-line `cli.rs`, `978`-line `retrieval.rs`, `899`-line `search.rs`, `900`-line `status.rs`, `2966`-line extracted CLI unit-test surface, and `5719`-line live-qmd harness.
  - **Status**: resolved
  - **Next action**: keep canonical markdown, testing/work logs, and `state/project_state.json` aligned whenever the verified baseline or tracked maintainability metadata changes.

- **Issue**: Durable project docs overstated the runnable collection lifecycle surface.
  - **Impact**: Review lanes could claim a nonexistent `collection update` subcommand, which weakens trust in parity tracking and CLI-surface documentation.
  - **Evidence**: Resolved on 2026-04-12 by fresh code/help review of `crates/smart-query-cli/src/cli.rs` plus live help captures, confirming the actual lifecycle surface is `collection add/list/remove/show/rename` plus top-level `update`; canonical docs/state/log wording was corrected in the same run.
  - **Status**: resolved
  - **Next action**: keep durable parity docs aligned with the real CLI parser surface whenever command wiring changes.

- **Issue**: `search --full` help text overstated the human output contract.
  - **Impact**: Users or future review lanes could think human `--full` should render full-document bodies, which contradicted the live-qmd contract already locked in tests and could push parity work toward the wrong behavior.
  - **Evidence**: Resolved on 2026-04-12 by reviewing `crates/smart-query-cli/src/cli.rs`, updating the `--full` help text to state the actual covered contract, and re-verifying with `cargo fmt --all --check`, `cargo test -p smart-query-cli --bin smart-query --quiet`, and `cargo run -q -p smart-query-cli -- search --help`.
  - **Status**: resolved
  - **Next action**: keep help text and durable docs aligned whenever human and structured qmd-compatibility contracts intentionally diverge.

- **Issue**: `smart-query embed --help` overstated the runnable CLI surface for the new persisted embedding slice.
  - **Impact**: Users and parity-review lanes could believe unregistered `--corpus-root` embedding runs were supported, but the command actually failed unless `--collection` was provided, which weakened trust in the new embed surface and left avoidable help drift versus qmd's explicit collection-scoped usage.
  - **Evidence**: Resolved on 2026-04-13 during the 08:05 UTC testing/review rerun by replacing flattened corpus args in `crates/smart-query-cli/src/cli.rs` with explicit required `-c/--collection`, adding qmd-like `-f/--force`, wiring `crates/smart-query-cli/src/embed.rs` directly to the required collection string, and locking the help/error contract with `embed_help_requires_registered_collection_and_omits_corpus_root` in `crates/smart-query-cli/src/tests.rs`. Post-fix verification then stayed green with `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `cargo test --workspace`, `cargo run -p smart-query-cli -- embed --help`, and a fresh local `qmd embed --help` capture.
  - **Status**: resolved
  - **Next action**: keep embed help/docs aligned with the real collection-scoped persisted-state contract until unregistered-corpus embedding is actually implemented.

- **Issue**: XML full-output text rendering over-escaped block-heavy content versus live qmd.
  - **Impact**: `search --full --xml` could drift on block-heavy documents by emitting `&gt;` inside text nodes where live qmd keeps literal `>` characters, which weakens trust in full-output parity on richer corpora.
  - **Evidence**: Resolved on 2026-04-12 by narrowing `escape_xml_text` in `crates/smart-query-cli/src/search.rs` to escape `&` and `<` but not `>`, adding the new blocky-full-output corpus in `fixtures/corpus-search-blocks/`, widening `crates/smart-query-cli/tests/qmd_side_by_side.rs` with ten new `search_blocky_full_output_corpus_*` live-qmd checks, and re-verifying the full lane cleanly.
  - **Status**: resolved
  - **Next action**: keep the new blocky-full-output XML contracts green while fuller-output parity coverage expands.

- **Issue**: `cargo clippy -D warnings` regressed on the live-qmd side-by-side harness.
  - **Impact**: The canonical “full verification stack is green” claim had become stale on the current working tree, so review lanes could have trusted an invalid baseline and skipped a real quality gate failure.
  - **Evidence**: Resolved on 2026-04-12 by a fresh 11:39 UTC rerun that caught `clippy::needless_borrow` in `crates/smart-query-cli/tests/qmd_side_by_side.rs`, replaced `run_qmd_harness(&harness, ...)` with `run_qmd_harness(harness, ...)` in the score-parity loop, and then re-ran `cargo fmt --all --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace --quiet && cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture && make check` successfully.
  - **Status**: resolved
  - **Next action**: keep full Clippy reruns in the live verification stack before claiming the workspace is green.

- **Issue**: Shared flattened corpus flags were underdocumented on `smart-query search --help`.
  - **Impact**: The runnable `search` CLI accepted `--corpus-root` and `-c/--collection`, but the shared flattened-arg help surface left `-c, --collection` effectively undocumented and made the corpus-root contract too implicit for parity review.
  - **Evidence**: Resolved on 2026-04-12 by updating `crates/smart-query-cli/src/cli.rs` help text for both flattened `CorpusArgs` fields, adding `search_help_documents_shared_corpus_flags` in `crates/smart-query-cli/src/tests.rs`, and re-verifying the full chain `cargo fmt --all --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace --quiet && cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture && make check`.
  - **Status**: resolved
  - **Next action**: keep flattened/shared clap args explicitly documented on every qmd-facing command surface instead of assuming clap's merged help will stay obvious.

- **Issue**: Root `smart-query --help` was materially thinner than the local qmd root help.
  - **Impact**: Review lanes and users could see bare top-level command names without enough guidance to distinguish the real runnable slice from the remaining stubs, which weakened CLI honesty around `query`, `vsearch`, and especially `cleanup`.
  - **Evidence**: Resolved on 2026-04-13 by adding explicit clap doc strings for the top-level commands in `crates/smart-query-cli/src/cli.rs`, adding `root_help_describes_current_command_surface` in `crates/smart-query-cli/src/tests.rs`, and re-verifying with `cargo fmt --all --check`, `cargo clippy --workspace --all-targets -- -D warnings`, `/usr/bin/time -p cargo test --workspace --quiet`, and `cargo run -q -p smart-query-cli -- --help`. The current root help now explicitly says `query` is still a front-door lexical-only slice, `vsearch` is collection-scoped persisted-state vector search, and `cleanup` is not implemented yet.
  - **Status**: resolved
  - **Next action**: keep root help descriptions aligned with the real command contract whenever top-level wiring changes, especially while `query` and `cleanup` remain incomplete.

- **Issue**: The required QMD-compatible CLI surface is only partially implemented.
  - **Impact**: Drop-in replacement risk is still high because `query` and `cleanup` remain scaffold stubs, and the new `embed` / `vsearch` slice is still a first deterministic foundation rather than full vector-search parity.
  - **Evidence**: `search`, `vsearch`, `get`, `multi-get`, `collection`, `ls`, `status`, and `update` now run against the deterministic fixture corpus / registry path, and `embed` has a first persisted deterministic implementation backed by `state/embeddings/<collection>.json` plus registry metadata. The remaining MVP stub surface is now `query` and `cleanup`.
  - **Status**: open
  - **Next action**: keep shrinking the remaining MVP stub surface after the new persisted-state `vsearch` landing, starting with explicit `cleanup` rules and then a real `query` contract.

- **Issue**: The new persisted `embed` slice is now coupled to `vsearch`, but `cleanup` semantics are still undefined.
  - **Impact**: Embedding state is now real, `update` keeps it honest by invalidating stale summaries, and `vsearch` can query current stored vectors, but there is still no defined destructive/repair path.
  - **Evidence**: `smart-query embed` now writes deterministic full-document vectors plus registry summaries, embedding summaries persist a source snapshot, both `status` and `update` report `current for latest snapshot`, `stale vs latest snapshot`, or `freshness unknown`, top-level `update` auto-invalidates stale or freshness-unknown embedding summaries when a collection refresh changes the snapshot, and `smart-query vsearch` now consumes only current persisted state by requiring a registered collection plus matching registry/state snapshots. Future `cleanup` rules are still undefined.
  - **Status**: open
  - **Next action**: define safe `cleanup` rules now that `vsearch` consumes the stored embedding state and refresh invalidation semantics are fixed.

- **Issue**: The core lexical path silently accepted unsupported `SearchMode` values.
  - **Impact**: Internal callers could accidentally send `Query` or `Vsearch` requests into `lexical_search` and get plain lexical `search` behavior without an explicit failure, which overstated the implemented API surface.
  - **Evidence**: Resolved on 2026-04-11 by adding `SmartQueryError::UnsupportedSearchMode`, teaching `SearchMode` to render stable names, rejecting non-`Search` modes at the top of `smart_query_core::lexical_search`, and locking that behavior with `retrieval::tests::lexical_search_rejects_non_search_modes`.
  - **Status**: resolved
  - **Next action**: keep the explicit unsupported-mode guard until the remaining `query` retrieval implementation exists.

- **Issue**: qmd-style collection lifecycle and metadata parity is still partial.
  - **Impact**: The runnable commands now resolve qmd-style URIs through a real registry, but qmd-like workflows still diverge because richer lifecycle, file-state, and health metadata are missing.
  - **Evidence**: smart-query now stores registered collections in `state/collections.json`, implements `collection add/list/remove/show/rename`, resolves `qmd://sq-fixtures/<file>` targets through that registry, persists scan summaries plus per-file metadata through top-level `update`, stores a real collection `glob` scope, compares saved snapshot metadata against the live filesystem for the active selected collection, surfaces drift or live-check failures for non-selected snapshot-backed collections during whole-registry `status`, and now emits a top-level aggregate `registry` summary in human and `--json` status output. Output parity still diverges and there is still no persistent index layer.
  - **Status**: open
  - **Next action**: keep the registry-backed behavior green while widening corpus evidence and deciding how much richer the aggregate registry summary should get before a real persistent index exists.

- **Issue**: `multi-get` parity is still incomplete.
  - **Impact**: Batch-fetch workflows are much closer to qmd, but they are not yet side-by-side locked across broader corpora.
  - **Evidence**: smart-query now supports comma-separated bare-path lists, comma-separated qmd URI lists, glob-style batch selection, qmd-like bare file headings plus title/truncation-oriented Markdown output on the runnable subset, qmd-like no-match handling for line-suffixed glob targets such as `qmd://<collection>/*.md:2`, qmd-style URI headings for explicit qmd URI lists when qmd keeps them, qmd-like bare collection-relative headings for single explicit `qmd://<collection>/<path>` targets, preserved qmd URI headings plus caller order for nested explicit qmd target lists that mix root and nested paths, qmd-like `No files matched pattern: ...` no-match behavior for single explicit line-suffixed qmd URI targets, qmd-like rc-0 `File not found: ...` stderr behavior for explicit line-suffixed qmd URI lists, qmd-like no-match behavior for comma-separated targets that mix glob and explicit qmd URI entries, qmd-like segment-local glob behavior so `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md` no longer overmatch deeper descendants, and now qmd-like `multi-get --csv` / `--xml` output plus matching `--max-bytes` skipped-entry contracts on the covered fixture corpus. Live qmd side-by-side tests now lock the expanded-corpus glob, dedicated segment-glob and single-wildcard-directory path-shape cases, mixed glob-plus-explicit comma patterns, single-explicit-target, nested-explicit-list, explicit-qmd-list, explicit-line-target, recursive-glob cases, `--files`, `--csv`, `--xml`, and `--max-bytes` skip behavior across Markdown/CSV/XML/files/JSON. The remaining drift is in broader target-shape and whole-block `multi-get --md` evidence, not in the previously extra line-suffixed glob expansion, the fixed segment-glob overmatch, the fixed mixed-glob comma-list expansion, the single-target heading behavior, the single explicit line-suffixed target no-match behavior, the nested explicit-list path-formatting behavior, or the earlier explicit-list behaviors.
  - **Status**: open
  - **Next action**: expand broader-corpus comparison coverage for additional `multi-get --md` target shapes and stricter whole-block/path-formatting comparisons, and keep the new glob, segment-glob, single-wildcard-directory, mixed-glob-comma-list, single-explicit-target, nested-explicit-list, explicit-qmd-list, explicit-line-target, recursive-glob, `--csv`, `--xml`, and `--max-bytes` contracts green.

- **Issue**: Single-segment qmd-like globs were overmatching deeper descendants.
  - **Impact**: `multi-get --md` and collection-backed loads could silently include files that live qmd would not match, which weakens trust in path-level retrieval and collection-scope behavior.
  - **Evidence**: Resolved on 2026-04-11 by introducing shared `qmd_glob_matches` literal-separator semantics in `smart-query-core`, using them from collection scans, collection-backed CLI loads, and `multi-get` target expansion, and locking the fix with new core/CLI regressions plus live qmd side-by-side tests for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md`.
  - **Status**: resolved
  - **Next action**: keep the shared matcher green while broader target-shape coverage expands.

- **Issue**: `multi-get` target parsing existed in both core and CLI.
  - **Impact**: Wider target-shape work risked drifting `get` and `multi-get` away from each other on qmd URI validation and line-suffixed target handling.
  - **Evidence**: Resolved on 2026-04-11 by adding shared `smart_query_core::ParsedTargetReference`, using it from core `get_slice`, reusing it from CLI `multi_get`, and adding typed `SmartQueryError::InvalidQmdTarget` handling for malformed `qmd://...` targets.
  - **Status**: resolved
  - **Next action**: keep the shared parser path green while widening broader `multi-get --md` target-shape and path-formatting evidence.

- **Issue**: Search query normalization logic was duplicated between core retrieval and CLI score estimation.
  - **Impact**: Plural canonicalization and filler-term handling could quietly drift between actual retrieval behavior and qmd-like displayed score behavior, which would make future parity regressions harder to reason about.
  - **Evidence**: Resolved on 2026-04-11 by moving `canonicalize_search_term` and `is_search_filler_term` into shared `smart-query-core::query` helpers, re-exporting them through `smart-query-core`, reusing them from `smart-query-core::retrieval` and `smart-query-cli::search`, and adding focused `query` tests for the shared boundary.
  - **Status**: resolved
  - **Next action**: keep search normalization rules shared at the core boundary while broader search parity coverage expands.

- **Issue**: Repeated positional `multi-get` args are still a smart-query-only CLI behavior.
  - **Impact**: Unsupported invocations can still diverge from qmd even when the underlying pattern semantics are now closer on the canonical single-string path.
  - **Evidence**: Fresh 2026-04-11 live-qmd review reconfirmed `qmd --help` documents `qmd multi-get <pattern>` as a single-pattern surface. Manual probes on this host showed qmd does not treat repeated positional args as a parity-backed list contract, while smart-query still accepts `Vec<String>` targets as an extra convenience path.
  - **Status**: watch
  - **Next action**: if stricter CLI drop-in parity becomes important, narrow smart-query to the single-pattern contract or explicitly document the repeated-args path as non-parity convenience.

- **Issue**: Runnable CLI flag/help parity still trails qmd on the implemented command subset.
  - **Impact**: Even where command behavior is green, users and agents still see a smaller CLI surface than qmd, which weakens drop-in compatibility for scripts, habits, and docs.
  - **Evidence**: Fresh 2026-04-12 help and live-qmd review compared `qmd --help`, `qmd search --help`, `qmd multi-get --help`, `smart-query search --help`, and `smart-query multi-get --help`, then locked the new surface with unit and side-by-side tests. A later 22:33 UTC full current-tree rerun repeated the same local help capture on the post-linky working tree and exited `0`, so the claim is not resting on stale pre-linky evidence. smart-query now accepts qmd-like `-n` for search limit, qmd-like `-c` for collection selection, qmd-like `--all`, qmd-like `--min-score`, qmd-like `-C/--candidate-limit`, qmd-like `--no-rerank`, qmd-like `--line-numbers`, qmd-like `--csv`, qmd-like `--md`, qmd-like `--xml`, qmd-like `--full`, and qmd-like `--explain`, matches qmd's human default search limit of `5`, matches the observed no-`-n` `--json` and `--files` default of `20` on this host, exposes `search --files`, exposes default `multi-get` JSON plus explicit qmd-like `multi-get --json/--csv/--md/--xml/--files`, and exposes qmd-like `multi-get --max-bytes` semantics on the runnable subset. The remaining boundary is now narrower and more semantic than missing-flag driven: `--explain` currently preserves qmd's observed output contract on this host, human `--full` now has automated expanded-corpus parity coverage and matches qmd's observed snippet-style block contract on the current lexical slice, while `-C/--candidate-limit` and `--no-rerank` are currently honest compatibility shims because the lexical path still has no reranker and richer retrieval traces still do not exist.
  - **Status**: open
  - **Next action**: keep the new `search --explain` compatibility slice green, preserve the new expanded-corpus automated `--full` / `--full --line-numbers` / `--explain` evidence, then widen that slice onto corpora where human `--full` differs more visibly from snippet mode or richer trace semantics once reranking exists.

- **Issue**: `search` output parity is still incomplete.
  - **Impact**: Agents or users expecting qmd's `search --json` contract still cannot treat smart-query as a drop-in replacement yet, even though the fixture top hit is now much closer and more fully locked.
  - **Evidence**: smart-query `search` now defaults to human-readable hit blocks; its `--json` path emits qmd-style `docid`, `file`, `title`, exact qmd-like snippet text, a qmd-like normalized `score`, and a heuristic `score_percent` while preserving `source`, `raw_score`, `hit_source`, and `raw_snippet`; it now also exposes qmd-like `--csv`, `--md`, `--xml`, and structured-output `--full` modes that match live qmd on the original fixture corpus. The lexical path now also collapses same-document hits to one best document hit, prefers the strongest matched-term coverage for multi-term queries, requires one document to cover the full filtered query before any multi-term result survives while still allowing that coverage to accumulate across lines inside the same document, prefers earlier matching lines before path order when equal-score document hits still tie, prefers shallower paths before lexical path order when score and line ties still remain, prefers exact-form matches over canonical-only matches when choosing the best evidence line inside a document, prefers documents with more exact query-token occurrences when score, line, and exact-form ties still remain, canonicalizes simple plural query variants to the same runnable lexical term root as their singular forms, preserves non-plural `-us` endings like `corpus`, anchors canonical-only inflection matches at the document start when the exact query form never appears in that document, drops filler query terms like `and`, `the`, `by`, and `for` from qmd-like score estimation when real terms remain, falls back to the first non-empty body line when a filtered phrase match never covers the full original phrase on any line, applies a small intro-phrase penalty to rare exact three-term intro lines when qmd does not reward them as strongly, restores a small follow-through boost for rare exact two-term second-body-line matches on very short documents when qmd does, and now also keeps a small exact-phrase follow-through for short/common exact two-term phrases plus broader exact multi-term phrases where the widened richer-full-output corpus still needed qmd-like cohesion. The newest contained output-format fix also keeps empty human `search` results rendering qmd's literal `No results found.` message, document-start fallback hits omitting a synthetic `:1` suffix in the displayed location header when live qmd does, `search --line-numbers` matching live qmd's surprising split where human output uses source line numbers but `--json` numbers from snippet-relative line `1`, and structured `search --full` switching from `snippet` to full-document `body` where qmd does, while human `search --full` deliberately stays on qmd's observed snippet-style block contract on the current lexical path. Live qmd-backed tests now lock both the trust-query top hit and the two-hit `line mapping` fixture results by docid, qmd URI path, title, exact snippet text, current fixture ordering, default-output score percents within a one-point tolerance, JSON score drift within 0.011 on the tiny fixture corpus, the new `--csv` / `--md` / `--xml` / structured-output `--full` output contracts, human-default plus JSON `search --line-numbers` contracts, the new expanded-corpus human `search --full` / `--full --line-numbers` / `--explain` contracts across four richer queries, fifty-eight expanded-corpus hit-contract queries on the four-file parity corpus, thirty-one nested-path hit-contract queries on `fixtures/corpus-search-paths`, expanded-corpus and nested-path human-default output block contracts, and thirty-three expanded-corpus score probes with refreshed explicit tolerances. The remaining nonzero score drift is smaller and distributed across tolerance-covered probes such as `health` (0.03), `matter` (0.02), `aggregate registry health` (0.01), `path and line mapping` (0.03), `memory` (0.04), `ship cargo workspace` (0.02), `cargo workspace scaffold` (0.02), `queries` (0.02), `status outputs` (0.02), `glossy demo` (0.02), and original-fixture `line mapping` (`0.02` JSON / `2` score-percent points).
  - **Status**: open
  - **Next action**: keep the new `--csv` / `--md` / `--xml` / structured-output `--full` / observed-output `--explain` contracts green while widening broader-corpus `search` evidence.

- **Issue**: The live qmd side-by-side suite was too brittle under overlapping cargo runs.
  - **Impact**: Review automation could report false parity regressions even when smart-query itself had not changed.
  - **Evidence**: Resolved on 2026-04-11 by keeping a process-wide external lock for the full `qmd_side_by_side` test binary instead of only an in-process mutex, then proving it with a concurrent stress run of the full side-by-side suite beside `make check`. The later host-local rebaseline kept that lock in place and refreshed the documented variance envelope instead of pretending exact second-decimal parity everywhere: `qmd evidence` and `aggregate registry health` now sit at `0.01`, `path and line mapping` at `0.03`, `memory` at `0.04`, `ship cargo workspace` and `cargo workspace scaffold` at `0.02`, and original-fixture `line mapping` at `0.02` / `2` score-percent points.
  - **Status**: resolved
  - **Next action**: keep the external lock in place and only retighten the documented host-local tolerance probes if fresh local qmd evidence shows the second decimal has stabilized again.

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
  - **Evidence**: The current lexical engine still scans files directly and scores individual lines, but the deterministic parity evidence now includes the original two-file fixture corpus, the four-file expanded parity corpus under `fixtures/corpus-expanded`, and the dedicated nested-path search corpus under `fixtures/corpus-search-paths`.
  - **Status**: open
  - **Next action**: add broader multi-document and lifecycle/output cases on top of the expanded corpus, then decide the next chunking step before hybrid retrieval lands.

- **Issue**: Side-by-side qmd compatibility coverage is still partial.
  - **Impact**: “match or beat QMD” is more testable now, but most automated evidence is still concentrated in fixture-style corpora and the current live harness is still stricter for some commands than others.
  - **Evidence**: `crates/smart-query-cli/tests/qmd_side_by_side.rs` now runs one hundred sixty-six live qmd-backed comparisons for `search`, human-default `search`, `search --line-numbers`, `search --files`, `search --csv`, `search --md`, `search --xml`, `search --full --json`, `search --full --csv`, `search --full --md`, `search --full --xml`, `search --explain`, the dedicated richer-full-output, nested-path, blocky, listy, tabley, linky, sectiony, inliney, and footnotey corpus variants of those same search modes, plus `get`, `ls`, `multi-get --md`, `multi-get --csv`, `multi-get --xml`, `multi-get --files`, `multi-get --max-bytes`, the richer blocky/listy/tabley/linky/sectiony/inliney/footnotey `multi-get` corpus-output comparisons, the newer single-explicit-target / explicit-qmd-list / segment-glob / single-wildcard-directory / richer pathy raw-Markdown `multi-get` output-format comparisons, and `status`, and the full verified workspace baseline is now **287 tests overall** (`78 + 166 + 43`). `get` and `ls` are exact fixture-corpus comparisons, while `search` now locks the trust-query top hit plus both `line mapping` hits by docid/path/title/snippet contract, current fixture ordering, default-output score percents, JSON score drift within 0.011 on the original fixture corpus, human-default plus JSON `--line-numbers` contracts, `--files` docid/path contracts, original-fixture `--csv` / `--md` / `--xml` / structured-output `--full` / observed-output `--explain` contracts, fifty-eight expanded-corpus hit-contract queries on the four-file parity corpus, thirty-one nested-path hit-contract queries on `fixtures/corpus-search-paths`, expanded-corpus and nested-path human-default output block contracts, dedicated human, no-`-n` `--json`, and no-`-n` `--files` default-result-count parity on the six-document default-limit corpus, the `search --all` human-output contract, the `search --min-score` JSON-filtering contract, the dedicated richer-full-output corpus contracts across `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries`, the nested-path full-output contracts across `path formatting survive`, `nested path formatting visible`, `snippet anchors remain stable`, and `deeper matches path order`, the blocky-full-output contracts across `rendered bodies`, `code fence visibility`, `blockquote detail`, `appendix body visibility`, and `release notes`, the listy-full-output contracts across `checklist items`, `ordered rollout`, `nested bullets visible`, `release readiness`, and `mapping substeps`, the tabley-full-output contracts across `table headers visible`, `owner column stays visible`, `readiness status rows`, `mapping confidence cells`, and `release table notes`, the linky-full-output contracts across `inline link labels`, `reference target definitions`, `autolink witness lines`, `audit trail anchors`, and `release handoff links`, the sectiony-full-output contracts across `milestone headings visible`, `decision section anchors`, `registry chapter markers`, `handoff subsection detail`, and `mapping appendix headings`, the inliney-full-output contracts across `bold emphasis visible`, `inline code spans`, `escaped markdown markers`, `command backticks visible`, and `strikethrough audit note`, and the footnotey-full-output contracts across `footnote labels visible`, `backreference markers`, `citation detail`, `supporting note body`, and `release footnote trail`. The expanded-corpus score harness still tracks thirty-three explicit probes with refreshed host-local tolerances for `qmd evidence`, `aggregate registry health`, `memory`, `path and line mapping`, `ship cargo workspace`, `cargo workspace scaffold`, `queries`, `status outputs`, `glossy demo`, and original-fixture `line mapping`, while the richer-full-output corpus keeps `snapshot drift visible` at an explicit `0.10` tolerance instead of pretending exact second-decimal parity there. `multi-get` now also has live coverage for explicit `--json`, `--csv`, `--xml`, `--files`, `--max-bytes`, expanded-corpus globbed Markdown targets, dedicated `nested/*.md` and `*/*.md` path-shape cases, mixed glob-plus-explicit comma patterns, single explicit qmd URI targets, single explicit missing qmd URI targets, mixed existing-plus-missing explicit qmd URI target lists, single explicit line-suffixed qmd URI targets, nested explicit qmd URI lists that mix root and nested paths, explicit qmd URI lists, explicit line-suffixed qmd URI lists, recursive nested-glob targets, and the richer blocky/listy/tabley/linky/sectiony/inliney/footnotey full-corpus output-format checks across Markdown, JSON, CSV, XML, and files rows. There is still no benchmark corpus, and broader target-shape plus stricter whole-block `multi-get --md` / path-formatting parity is still only partially locked.
  - **Status**: open
  - **Next action**: keep the expanded-corpus search and `multi-get --md` harness coverage green and widen it again into broader target-shape / path-formatting cases plus any new inflection, ordering, or score-calibration gaps that show up beyond the current fifty-eight expanded-corpus hit-contract queries, thirty-one nested-path hit-contract queries, thirty-three score probes, and the widened sectiony/inliney/footnotey output-contract family.

- **Issue**: `smart-query-cli/src/main.rs` had become a maintainability hotspot.
  - **Impact**: Production CLI changes previously risked tangling command wiring with a large in-file unit-test surface.
  - **Evidence**: Resolved on 2026-04-11 by extracting the oversized in-file CLI unit tests into `crates/smart-query-cli/src/tests.rs`. After the earlier helper-module splits plus the later parity follow-through, `crates/smart-query-cli/src/main.rs` now measures 241 lines and is mostly thin command orchestration, while the 2578-line CLI unit-test surface is isolated outside the production file.
  - **Status**: resolved
  - **Next action**: keep `main.rs` thin and avoid moving large test/helper surfaces back into the production command file.

- **Issue**: `crates/smart-query-cli/src/tests.rs` is now a large isolated CLI unit-test surface.
  - **Impact**: Test-review ergonomics may degrade as more command coverage lands there, even though the production command file is no longer the hotspot.
  - **Evidence**: The extracted CLI unit-test module now measures 2578 lines, while `crates/smart-query-cli/tests/qmd_side_by_side.rs` now measures 5719 lines as a separate integration harness.
  - **Status**: watch
  - **Next action**: split `src/tests.rs` by command area only if future coverage growth makes it meaningfully harder to review or maintain.

- **Issue**: `crates/smart-query-core/src/retrieval.rs`, `crates/smart-query-cli/src/search.rs`, and `crates/smart-query-cli/src/status.rs` are now the runtime maintainability hotspots.
  - **Impact**: Production parity work now risks piling more retrieval, renderer, and orchestration detail into three already-large runtime files even though `main.rs` itself is back under control.
  - **Evidence**: Fresh 2026-04-13 05:35 UTC line counts put `crates/smart-query-core/src/retrieval.rs` at **979** lines, `crates/smart-query-cli/src/search.rs` at **894** lines, and `crates/smart-query-cli/src/status.rs` at **818** lines, while `crates/smart-query-cli/src/main.rs` remains only **241** lines. The same rerun also revalidated that the larger isolated costs are still `crates/smart-query-cli/src/tests.rs` at **2578** lines and `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **5719** lines.
  - **Status**: watch
  - **Next action**: prefer smaller helper extractions inside `retrieval`, `search`, or `status` only when new parity work makes those modules materially harder to review; keep broader parity evidence ahead of structural churn.

- **Issue**: Full live-qmd compatibility verification is getting expensive.
  - **Impact**: The parity suite is trustworthy, but its runtime now meaningfully slows review cadence and increases the temptation to rely on partial reruns or stale green notes.
  - **Evidence**: Fresh 2026-04-13 05:35 UTC verification re-ran `cargo test --workspace --quiet` cleanly on the broader current tree, but the live-qmd integration slice alone took `447.97s` for `166` tests and the full timed workspace run took `450.09s` wall-clock, with repeated libtest over-60-second notices across many qmd-backed search parity cases while staying green. The sanctioned shard targets help, but the canonical full-suite cost is still real.
  - **Status**: watch
  - **Next action**: preserve the full serial gate, but start treating suite sharding, lighter developer-targeted rerun slices, and broader benchmark-corpus follow-through as the quality-of-life priority now that the first in-repo harness exists.

- **Issue**: The widened Criterion harness now has named benchmark watch cases that still need repeated confirmation.
  - **Impact**: Correctness is still green, but performance claims could drift if a single red benchmark readout is treated as either a confirmed slowdown or something to ignore completely.
  - **Evidence**: Fresh 2026-04-13 05:35 UTC `make bench` output reported `Performance has regressed.` for `fixture_loads/load_text_documents/blocky-full-output` (+2.16% time), `fixture_loads/load_text_documents/inliney-full-output` (+1.37% time), and `fixture_searches/lexical_search/trust` (+2.40% time). Fresh 2026-04-13 06:28 UTC sequential single-filter reruns through `make bench-watch` then reported `Performance has improved.` for all three. Fresh 2026-04-13 08:05 UTC single-filter rerun on the current edited tree, `make bench BENCH_FILTER=fixture_searches/lexical_search/trust`, flipped the lexical watch case back to `Performance has regressed.` at about **+2.21%** time, so the watchlist is still noisy rather than settled.
  - **Status**: watch
  - **Next action**: keep the watchlist rerunnable through `make bench-watch`, and only escalate these cases from noise-checks to real regressions if repeated isolated reruns stay red.

- **Issue**: qmd still exposes a broader `bench` CLI surface than smart-query.
  - **Impact**: smart-query can now gather in-repo benchmark evidence, but it still cannot claim qmd-like CLI parity for `bench`, and the current benchmark corpus breadth is still narrower than the broader parity story.
  - **Evidence**: Resolved the total-harness absence on 2026-04-13 02:46 UTC by adding `crates/smart-query-core/benches/fixture_retrieval.rs`, wiring Criterion through `crates/smart-query-core/Cargo.toml`, adding `make bench`, and successfully running `make bench` on this host. A later 2026-04-13 05:35 UTC rerun broadened that harness across the newer fuller-output corpora and still completed successfully, but local qmd still exposes CLI `bench` while smart-query currently exposes the benchmark path through Cargo/Make rather than a qmd-like top-level command.
  - **Status**: watch
  - **Next action**: decide whether to add a qmd-like CLI `bench` surface or keep `cargo bench` / `make bench` as the sanctioned path, and broaden the benchmark corpus beyond the first fixture-backed harness before making strong speed claims.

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
  - **Evidence**: smart-query now exposes registry-backed `collection`, `collection_root`, `display_root`, `qmd_uri_prefix`, persisted scan-summary plus per-file metadata from `update`, collection `glob`, derived refresh commands, snapshot metadata source, selected-collection freshness/drift summaries, whole-registry per-collection live-check failures, a top-level aggregate `registry` summary in `status`, and explicit index/model/device sections; `get`, `ls`, `status`, and now `search` default to human-readable output with explicit `--json` escape hatches; `ls --json` now exposes snapshot-vs-live lifecycle metadata plus per-file freshness state; `multi-get --md` now follows qmd much more closely, including bare headings for single explicit qmd targets and qmd URI headings for explicit qmd target lists; `search` now carries qmd-style `docid` / `file` / `title` / exact snippet JSON fields, a qmd-like normalized `score`, structured `score_percent`, and preserved `raw_score`; and the live harness now covers `search`, `get`, `ls`, `multi-get --md`, and `status` on the fixture corpus, including the second multi-hit `search` query, its current ordering, default-output score-percent drift, and JSON score drift. The remaining drift is concentrated in broader-corpus behavior and the lack of real persistent index/model/device backing.
  - **Status**: open
  - **Next action**: keep widening the search/query evidence beyond the tiny current fixture corpus and avoid over-claiming parity before the persistent index/model/device layer exists.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
