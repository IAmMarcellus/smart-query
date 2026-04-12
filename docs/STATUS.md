# Status - smart-query

## Current state
- Fresh 2026-04-12 serial verification kept the full gate stack green on this host: `cargo fmt --all --check`, `cargo test --workspace --quiet`, `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`, `make check`, plus fresh live help captures for qmd and smart-query `search` / `multi-get`.
- The verified workspace baseline remains **132 passing tests overall** (`59` CLI/unit, `41` live qmd side-by-side, `32` core), and a fresh repo scan still found no project-native benchmark harness or `benches/` tree even though live qmd still exposes `bench`.
- The small contained fix in this lane was a durable-docs honesty correction rather than a new Rust behavior change: the runnable lifecycle surface is `collection add/list/remove/show/rename` plus top-level `update`, not a nonexistent `collection update` subcommand.
- The latest run closed the `multi-get --max-bytes` parity gap on the runnable subset without disturbing the broader `search` baseline.
  - smart-query now matches qmd's default `10240`-byte threshold, inclusive byte-limit handling, and skipped-entry semantics on `multi-get --md`, `--files`, and `--json`
  - skipped Markdown sections now keep qmd-like quote-only skip messages, skipped `--files` rows now keep qmd-like `,[SKIPPED]` suffixes, and skipped JSON entries now keep qmd-like basename titles plus reason strings
  - the live qmd harness now also locks those contracts directly with dedicated `multi_get_markdown_max_bytes_matches_live_qmd_skip_contracts`, `multi_get_files_max_bytes_matches_live_qmd_skip_contracts`, and `multi_get_json_max_bytes_matches_live_qmd_skip_contracts` cases
- The latest run widened live-qmd `search` hit-contract evidence without changing retrieval behavior or tightening the score model carelessly.
  - the live harness now locks **58** expanded-corpus hit-contract queries and **31** nested-path hit-contract queries while leaving the existing **33** score probes unchanged
  - the newest expanded-corpus locks cover phrases like `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`
  - the newest nested-path locks cover phrases like `path formatting survive`, `qmd style migration`, `snippet anchors remain stable`, `nested path formatting visible`, `direct hits remain stable`, `deeper matches remain stable`, `deeper matches path order`, `visible in qmd collection uris`, and `earlier matching lines path order`
  - the score-sensitive broader phrases stay honestly outside the named tolerance list for now; this slice broadened hit evidence, not second-decimal claims
- The current verified workspace baseline is **132 passing tests overall** (`59` CLI/unit, `41` live qmd side-by-side, `32` core) after re-running the full standalone `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` suite, `cargo test --workspace --quiet`, and `make check` on this host.
- The latest testing/review pass kept that 132-test baseline green while landing the contained `multi-get --max-bytes` parity slice and re-running the full suite after formatting cleanup.
- The latest builder slice changed only runnable `multi-get` parity behavior, not the ranking model, and the follow-through memory pass reconciled the durable docs/state slice to the widened evidence counts and the actual **2393-line** live-qmd harness.
- The latest verification is green:
  - `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`
  - `cargo test --workspace --quiet`
  - `make check`
- The production CLI file is still small enough to review directly:
  - `crates/smart-query-cli/src/main.rs` is now **222 lines**
  - the extracted CLI unit-test surface lives in `crates/smart-query-cli/src/tests.rs` at **2360 lines**
  - the separate live-qmd integration harness remains in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **2393 lines**
- Live qmd parity evidence currently covers:
  - `search`, `search --files`, `get`, `ls`, `multi-get --md`, `multi-get --files`, and `status`
  - **41** live qmd side-by-side tests
  - **58** expanded-corpus `search` hit-contract queries
  - **33** expanded-corpus score probes
  - **31** nested-path `search` hit-contract queries
  - expanded-corpus and nested-path `search --files` docid/path-order parity across the full **58-query** and **31-query** search sets
  - expanded-corpus and nested-path human-default `search` block-contract parity, including qmd's `No results found.` no-hit message and the document-start location-header case where qmd omits `:1`
  - dedicated default-result-count parity for human `search`, no-`-n` `search --json`, and no-`-n` `search --files` on the six-document default-limit corpus
  - expanded-corpus explicit-list / explicit-line-target / recursive-glob `multi-get --md` key contracts
  - original-fixture human-default and `--json` `search --line-numbers` parity against live qmd
  - explicit `multi-get --json` and `multi-get --files` output-format coverage on the runnable subset
  - explicit `multi-get --max-bytes` coverage across Markdown, files-row, and JSON skipped-entry contracts on the original fixture corpus
  - dedicated multi-get path-shape parity for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md`
  - broader expanded-corpus inflection and phrasing coverage for `queries`, `query coverages`, `status outputs`, `status output drift`, `status output release`, `glossy demo`, `snapshot drifts`, `snapshot visible`, `aggregate registry summaries`, `trustworthy line mapping`, `cargo workspace freeze`, `memory synthesis`, `release surface`, `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`
  - broader nested-path phrasing coverage for `path format`, `path formatting survive`, `qmd style migration`, `snippet anchor`, `snippet anchors remain stable`, `nested path`, `direct hit`, `direct hits`, `direct hits remain stable`, `stable direct hits`, `deeper match`, `deeper matches`, `deeper matches remain stable`, `deeper matches path order`, `stable deeper matches`, `nested collection uri`, `qmd collection uris`, `visible in qmd collection uris`, `earlier matching line`, `earlier matching lines`, `earlier matching lines path order`, `earlier line`, `earlier lines`, and `nested path formatting visible`
  - mixed glob-plus-explicit comma-pattern `multi-get --md` no-match parity
  - nested-corpus single explicit-qmd-target `multi-get --md` heading parity
  - nested-corpus single explicit missing qmd-target `multi-get --md` no-match parity
  - nested-corpus single explicit line-suffixed qmd-target `multi-get --md` no-match parity
  - nested-corpus mixed root-plus-nested explicit-qmd-list `multi-get --md` URI-heading and caller-order parity
  - nested-corpus mixed existing-plus-missing explicit-qmd-list `multi-get --md` partial-output parity
  - shared qmd-like literal-separator glob semantics across collection-backed loads, collection scans, and `multi-get` target expansion
- Registry-backed lifecycle behavior remains live on the runnable subset:
  - `collection add/list/remove/show/rename`
  - top-level `update`
  - persisted collection scan summaries and per-file metadata snapshots in `state/collections.json`
  - freshness-aware `status --collection <name>` and `ls --json`
  - whole-registry per-collection freshness/error rendering and top-level aggregate registry-health summary
- The current `search` parity slice now includes:
  - best-hit-per-document collapse
  - strongest-query-coverage filtering
  - document-level full-query coverage for multi-term searches, with cross-line document accumulation when one document contains all terms
  - earlier-line-before-path tie-breaking
  - shallower-path-before-lexical-path tie-breaking when score and line ties remain
  - exact-form-over-canonical-only line selection inside a document
  - document-level exact-query-occurrence tie-breaking when equal-score exact-form documents still tie
  - simple plural canonicalization with non-plural `-us` preservation
  - canonical-only document-start fallback snippets
  - filler-connector-aware body-start fallback when no line covers the full original phrase
  - explicit host-local score-variance tolerances for expanded-corpus `qmd evidence` (`0.01`), `aggregate registry health` (`0.01`), `memory` (`0.04`), `path and line mapping` (`0.03`), `ship cargo workspace` (`0.02`), `cargo workspace scaffold` (`0.02`), `queries` (`0.02`), `status outputs` (`0.02`), and `glossy demo` (`0.02`), plus original-fixture `line mapping` (`0.02` JSON / `2` score-percent points)
- Fresh help-surface evidence makes the remaining parity gap narrower and more explicit:
  - fresh serial reruns on this host compared `qmd --help`, `qmd search --help`, `qmd multi-get --help`, `cargo run -q -p smart-query-cli -- search --help`, and `cargo run -q -p smart-query-cli -- multi-get --help`
  - smart-query `search` now matches qmd on `-n`, `-c`, `--all`, `--min-score`, `-C/--candidate-limit`, `--no-rerank`, `--line-numbers`, `--json`, `--files`, the human default limit of `5`, and the observed no-`-n` `--json` / `--files` default of `20` on this host
  - the current lexical path is still honest about scope: `-C/--candidate-limit` and `--no-rerank` are compatibility shims until reranking exists, while live qmd still exposes additional runnable `search` surface that smart-query lacks, especially `--full`, `--explain`, and `--csv/--md/--xml`
  - qmd `multi-get` still exposes `--json/--csv/--md/--xml/--files`, while smart-query `multi-get` now exposes default JSON plus explicit `--json`, `--md`, `--files`, and qmd-like `--max-bytes`

## Current focus
1. Broaden `search` parity evidence from the freshly re-baselined host baseline, now that the expanded corpus also locks another ten phrasing variants like `snapshot drift visible`, `path mapping`, `line mapping matter`, `retrieval trust`, `broader query coverage`, `mapping matters`, `status drift`, `release checklist`, `freeze command surface`, and `vague synthesis`, and the nested-path corpus also locks another nine phrase/path variants like `path formatting survive`, `qmd style migration`, `snippet anchors remain stable`, `nested path formatting visible`, `direct hits remain stable`, `deeper matches remain stable`, `deeper matches path order`, `visible in qmd collection uris`, and `earlier matching lines path order`.
2. Broaden non-search parity evidence beyond the newly locked original-fixture, expanded-corpus, and nested-path `search --files` plus human-default `search` cases, the new `search --all`, `search --min-score`, and `search --line-numbers` paths, explicit `multi-get --json`, `multi-get --files`, `multi-get --max-bytes`, segment-glob, single-wildcard-directory, single-missing-explicit-target, and mixed-existing-plus-missing explicit-target cases, and keep the remaining runnable search/multi-get help-surface gaps explicit work rather than implied debt.
3. Keep the qmd-like literal-separator glob behavior, the refreshed score tolerances, and the registry/lifecycle contracts honest while parity coverage expands.
4. Keep `main.rs` thin and only split `crates/smart-query-cli/src/tests.rs` further if future CLI unit growth makes review materially worse.
5. Keep search normalization logic shared at the core boundary so retrieval behavior and qmd-like displayed score behavior cannot drift on plural/filler-term handling.

## Blocked / watch
- No immediate toolchain blocker remains.
- The full live-qmd side-by-side suite is green again on this host, but several score probes still require explicit host-local tolerances instead of pretending exact second-decimal parity.
- The newest output-format slice was not a retrieval-behavior rewrite: it widened runnable CLI parity on the existing corpora without changing the current lexical ranking rules.
- The runnable implementation is still fixture/direct-scan based and does not yet have a persistent postings/vector index or real embedding/model backing.
- `query`, `vsearch`, `embed`, and `cleanup` remain scaffold stubs.
- Live qmd still exposes `bench`, but smart-query still has no project-native benchmark harness or `benches/` tree.
- Help-surface parity is still materially incomplete on the runnable subset even after the new `--all` / `--min-score` / `--line-numbers` slice and the accepted `-C/--candidate-limit` / `--no-rerank` compatibility shims landed.
- Repeated positional `multi-get` args remain extra smart-query behavior, not a parity-backed qmd CLI contract.
- `SearchMode` no longer silently falls through on the lexical path, but the enum still advertises future `query` and `vsearch` modes that do not have runnable retrieval implementations yet.
- The remaining score-only watch cases are smaller probes like `health` and `matter`, plus the explicitly documented host-local variance cases on `qmd evidence`, `aggregate registry health`, `path and line mapping`, `memory`, `ship cargo workspace`, `cargo workspace scaffold`, and original-fixture `line mapping`.
- The newly closed non-search parity gaps were single explicit `qmd://...` `multi-get --md` heading behavior, single explicit missing `qmd://...` target no-match behavior, mixed existing-plus-missing explicit qmd target-list behavior, single explicit line-suffixed `qmd://...:line` no-match behavior, mixed root-plus-nested explicit qmd target-list behavior, and the old segment-glob overmatch where `nested/*.md` or `*/*.md` incorrectly pulled deeper descendants instead of treating single `*` as segment-local like live qmd.

## Next useful milestone
Turn the refreshed live-qmd baseline into broader evidence-backed coverage for `search`, human-default `search`, `search --files`, and the remaining `multi-get` output/target-shape paths on trickier corpora without regressing the newly widened 58-query expanded-corpus lockset, the 31-query nested-path lockset, the new no-hit/document-start human-output contracts, the shared qmd-like glob semantics, the new missing-explicit-target behavior, the new mixed-glob-plus-explicit comma-pattern behavior, the refreshed host-local score tolerances, the new document-level multi-term full-query coverage rule, the new document-level exact-query-occurrence tie-break, or the registry/lifecycle contracts.
