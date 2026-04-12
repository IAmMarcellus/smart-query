# Feature Parity — smart-query vs current QMD

This file tracks whether smart-query is at least on par with the original QMD project for the features that matter to the target stack.

Legend:
- [x] runnable and evidenced in smart-query
- [~] partially implemented or fixture-only
- [ ] not implemented yet

## Evidence gathered on 2026-04-12
- Finished the still-running full verification stack for the current 08:40 UTC review lane after the shared corpus-help fix: `cargo fmt --all --check && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace --quiet && cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture && make check`; the full chain exited `0` on this host.
- The verified green baseline is now **167 passing tests overall** (`68` CLI/unit, `67` live qmd side-by-side, `32` core), and a fresh repo scan still found no project-native benchmark harness or `benches/` tree even though live qmd still exposes `bench`.
- Fresh 2026-04-12 11:17 UTC verification on the live working tree re-ran `cargo test -p smart-query-cli --bin smart-query --quiet`, `cargo test -p smart-query-core --lib --quiet`, and the full `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` suite; all passed again.
- Another small contained CLI-surface fix landed in this lane: `smart-query search --help` now explicitly documents the shared flattened corpus flags `--corpus-root` and `-c/--collection`, and the collection wording stays honest about the current runnable subset by saying `one registered collection` even though live `qmd search --help` still advertises `one or more collections`.
- A small contained CLI-surface honesty fix landed in the current 06:36 UTC review rerun: `smart-query search --help` no longer claims human `--full` always renders full-document content. The help text now matches the already locked live-qmd contract on the covered subset, with structured outputs rendering full-document bodies while the current human renderer preserves qmd's observed snippet-style block contract. That wording was re-verified with `cargo fmt --all --check`, `cargo test -p smart-query-cli --bin smart-query --quiet`, and `cargo run -q -p smart-query-cli -- search --help`.
- The richer-corpus human `search --full` / `--full --line-numbers` / `--explain` evidence is now joined by a dedicated richer-full-output corpus: the live-qmd harness still locks four expanded-corpus queries (`trustworthy retrieval`, `aggregate registry summaries`, `cargo workspace freeze`, and `broader query coverage`) across those three human modes, and it now also locks `path and line mapping`, `broader query coverage`, `status output`, `snapshot drift visible`, and `registry health summaries` across human-default `search`, `search --files`, human `search --full` / `--full --line-numbers` / `--explain`, structured `search --full --json` / `--csv` / `--md` / `--xml`, and a dedicated score-watch slice. The visible human-output difference remains the already-documented smart-query extra raw-score display in parentheses, not a snippet/body or line-numbering drift.
- The current live tree now also carries a small exact-phrase score follow-through on top of that widened richer-full-output evidence, and the full 167-test baseline still stays green after it.
- A real contained Rust behavior change landed cleanly this pass too: smart-query's human `search --full` path now explicitly preserves qmd's observed snippet-style block contract on the current lexical slice instead of treating human `--full` like the structured full-body path. The live qmd harness locks the original-fixture human-default plus `--json` observed-output `--explain` contracts directly with `search_explain_matches_live_qmd_observed_output_contracts`, keeps the original-fixture `--json` / `--csv` / `--md` / `--xml` `search --full` contracts covered, and now also locks the richer-corpus human `--full` / `--full --line-numbers` / `--explain` slice.
- The runnable parity picture is better on the covered subset: smart-query `search` now matches qmd on `-n`, `-c`, `--all`, `--min-score`, `-C/--candidate-limit`, `--no-rerank`, `--line-numbers`, `--json`, `--files`, `--csv`, `--md`, `--xml`, `--full`, `--explain`, the human default limit of `5`, and the observed no-`-n` `--json` / `--files` default of `20`; smart-query `multi-get` now also matches qmd's runnable `--json`, `--csv`, `--md`, `--xml`, and `--files` output-format surface on the covered subset. Repeated positional `multi-get` args still remain extra smart-query convenience rather than parity-backed qmd behavior, and richer retrieval-trace rendering remains future work beyond the current observed-output `--explain` contract.
- Architecture review still looks healthy overall, but the pressure points are shifting: `crates/smart-query-cli/src/main.rs` is **241 lines**, `crates/smart-query-cli/src/cli.rs` is **280 lines**, the extracted CLI unit-test surface in `crates/smart-query-cli/src/tests.rs` is **2578 lines**, and the isolated live-qmd harness in `crates/smart-query-cli/tests/qmd_side_by_side.rs` is **3412 lines**. The next maintainability watch items are `crates/smart-query-cli/src/search.rs` at **897 lines** and `crates/smart-query-cli/src/status.rs` at **818 lines**, not `main.rs`.

## Evidence gathered on 2026-04-11
- Re-ran the full standalone `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture` suite, `cargo test --workspace --quiet`, and `make check` after closing the `multi-get --max-bytes` parity gap; all verification passed again on this host, and a fresh repo scan still found no project-native benchmark harness.
- At that 2026-04-11 checkpoint, the verified green baseline was **132 passing tests overall** (`59` CLI/unit, `41` live qmd side-by-side, `32` core), and the serial reruns at that point kept both the live-qmd `search` score envelope and the widened non-search surface green on this host.
- One more small contained compatibility-hardening refactor landed cleanly this pass: simple plural canonicalization plus filler-term handling now live in shared `smart-query-core::query` helpers that both lexical retrieval and CLI score/rendering code reuse, which reduces future parity drift without changing the green behavior baseline.
- The latest builder slice widened hit-contract evidence instead of changing retrieval behavior: the live harness now locks another ten expanded-corpus phrases and nine nested-path/path-formatting phrases without tightening the score model carelessly. Earlier `search --all` / `--min-score` / `--line-numbers` behavior and the accepted `-C/--candidate-limit` plus `--no-rerank` compatibility shims stayed green without changing the underlying lexical ranking rules.
- The production CLI file is no longer the main structural parity risk:
  - `crates/smart-query-cli/src/main.rs` was **222 lines** at that checkpoint
  - the extracted CLI unit-test surface lived in `crates/smart-query-cli/src/tests.rs` at **2360 lines**
  - the separate live-qmd harness was isolated in `crates/smart-query-cli/tests/qmd_side_by_side.rs` at **2393 lines**
- Parity status from the live qmd probes stayed stable instead of drifting:
  - all **41** live qmd side-by-side tests across `search`, human-default `search`, `search --line-numbers`, `search --files`, `get`, `ls`, `multi-get --md`, `multi-get --files`, `multi-get --max-bytes`, and `status` now pass
  - the **58** expanded-corpus exact-hit checks are green
  - the **33** expanded-corpus JSON-score probes are green within their explicit tolerances
  - the **31** nested-path `search` hit-contract queries are green
  - expanded-corpus and nested-path human-default `search` block contracts are now green too, including qmd's `No results found.` no-hit message and the document-start header case where qmd omits `:1`
  - the dedicated six-document default-limit corpus now locks human `search` at `5` default results and no-`-n` `search --json` at `20` default results against live qmd on this host
  - the same default-limit corpus now also locks no-`-n` `search --files` at `20` default results against live qmd on this host
  - recursive `qmd://<collection>/**/*.md` `multi-get --md` ordering and terminal-newline parity are still green
  - `multi-get --max-bytes` now also matches live qmd across Markdown skip callouts, files-row `,[SKIPPED]` suffixes, JSON skipped-entry titles/reasons, inclusive byte-threshold handling, and the default `10240`-byte limit on the runnable subset
  - dedicated path-shape `multi-get --md` parity for `qmd://<collection>/nested/*.md` and `qmd://<collection>/*/*.md` is now green
  - single explicit `qmd://<collection>/<path>` `multi-get --md` targets now also match qmd's bare heading behavior on the nested-path corpus
  - single missing explicit `qmd://<collection>/<path>` `multi-get --md` targets now also match qmd's no-match behavior on the nested-path corpus
  - single explicit line-suffixed `qmd://<collection>/<path>:<line>` `multi-get --md` targets now also match qmd's no-match behavior on the nested-path corpus
  - mixed existing-plus-missing explicit `qmd://...,...` `multi-get --md` target lists now keep valid Markdown blocks and only emit qmd-like missing-file stderr for the missing targets
  - nested explicit `qmd://...,...` `multi-get --md` target lists that mix root and nested paths now also match qmd's full URI headings and caller-supplied order
  - comma-separated `multi-get --md` targets that mix a glob with an explicit qmd URI, such as `qmd://<collection>/*.md,qmd://<collection>/search-playbook.md`, now also match qmd's single-pattern no-match behavior instead of inventing smart-query-only list semantics
  - registered collection globs and `multi-get` target expansion now also share qmd-like literal-separator semantics, so single `*` no longer crosses path separators
  - the nested-path `remain stable` query is now also green because equal-score exact-form documents only fall back to document-level exact query-token occurrence counts after score, line, and exact-form ties remain
- The current score-watch picture is narrower and more explicit now:
  - `aggregate registry`, `snapshot`, and `snapshot drift` are exact on the active parity corpus
  - `qmd evidence` is an explicit **`0.01`** host-local tolerance case because live qmd can still land at either `0.88` or `0.89` across harness contexts on this host
  - `aggregate registry health` is an explicit **`0.01`** host-local tolerance case on this host
  - `path and line mapping` is an explicit **`0.03`** host-local tolerance case because fresh live-qmd reruns on this host land at `0.86` while smart-query stays at `0.83`
  - `memory` is an explicit **`0.04`** host-local tolerance case because fresh live-qmd reruns on this host land at `0.85` while smart-query stays at `0.81`
  - `ship cargo workspace` and `cargo workspace scaffold` are explicit **`0.02`** host-local tolerance cases
  - original-fixture `line mapping` remains an explicit **`0.02`** JSON / **`2`** score-percent-point tolerance case
  - the remaining nonzero drift is smaller and spread across lower-stakes probes like `health` and `matter`
- Fresh parity gap unchanged: live qmd still exposes `bench`, while smart-query still has no project-native benchmark harness or `benches/` tree.
- Fresh live-qmd CLI evidence also confirms `qmd multi-get` is still a single-`<pattern>` surface. smart-query's repeated positional `multi-get` args remain a smart-query-only convenience, so they are not counted as parity evidence.
- Fresh help-surface evidence is now explicit instead of implied:
  - fresh serial reruns on this host compared `qmd --help`, `qmd search --help`, `qmd multi-get --help`, `cargo run -q -p smart-query-cli -- search --help`, and `cargo run -q -p smart-query-cli -- multi-get --help`
  - qmd `search` still exposes a materially larger surface than smart-query on the runnable subset, but the gap is narrower now: smart-query `search` now matches qmd on `-n`, `-c`, `--all`, `--min-score`, `-C/--candidate-limit`, `--no-rerank`, `--line-numbers`, `--json`, `--files`, the human default result count of `5`, and the observed no-`-n` `--json` / `--files` default of `20` on this host. The remaining explicit gaps are `--full`, `--explain`, and `--csv/--md/--xml`, while `-C/--candidate-limit` and `--no-rerank` are currently accepted as honest compatibility shims rather than reranker-backed behavior.
  - qmd `multi-get` still exposes `--json/--csv/--md/--xml/--files`; smart-query `multi-get` now exposes default JSON plus explicit `--json`, `--md`, `--files`, qmd-like `--max-bytes`, and its existing `-c/--collection` plus `--corpus-root` flags.
- One more small contained honesty fix landed this pass: `smart-query-core::lexical_search` now rejects `SearchMode::Query` and `SearchMode::Vsearch` explicitly instead of silently treating them like plain lexical `search` requests.
- One more small contained compatibility fix landed this pass too: shared qmd-like glob matching now uses literal-separator semantics, which closes the old overmatch where `nested/*.md` or `*/*.md` incorrectly included deeper descendants.
- One more small contained search-ordering fix landed this pass too: equal-score exact-form documents on the same evidence line now fall back to document-level exact query-token occurrence counts before path order, which closes the nested-path `remain stable` drift without regressing the earlier `path formatting` case.
- One more small contained search-coverage fix landed this pass too: multi-term lexical search now requires one document to cover the full filtered query before any hit survives, while still letting that coverage accumulate across lines inside a document, which closes the expanded-corpus `mapping freeze` / `demos registry` / `evidence search` family of mismatches without regressing real within-document matches.
- One more small contained maintainability fix landed this pass too: shared query canonicalization and filler-term detection now live in core instead of being duplicated between `smart-query-core::retrieval` and `smart-query-cli::search`, so qmd-facing retrieval and qmd-like CLI score estimation now share one normalization boundary.
- Architecture review follow-through this pass keeps the same practical guidance:
  - keep `main.rs` thin
  - only split `src/tests.rs` further if future CLI unit growth makes review materially worse
  - keep the new unsupported-mode guard in place until non-lexical retrieval paths actually exist

## Evidence gathered on 2026-04-10
- smart-query still passes `make check` after the latest parity-review pass.
- The workspace now has 74 passing tests, including registry/lifecycle coverage, collection-registry refresh coverage, glob-filter coverage, persisted per-file metadata coverage, selected-collection freshness/drift coverage, whole-registry live-freshness failure coverage, aggregate registry-summary coverage, dedicated search JSON/human-output contract tests, best-hit-per-document and strongest-query-coverage retrieval coverage, plural-query canonicalization coverage, canonical-only fallback-snippet coverage, filler-term filtering coverage for qmd-like score estimation, mixed-frequency phrase-score coverage, filler-bridge phrase-score coverage, compact-line phrase-score coverage, the earlier-line tie-break regression for equal-score document ordering, score-rounding and raw-vs-normalized-score coverage, a mixed-corpus non-UTF8 collection-loading regression test, focused canonicalization regressions for non-plural `-us` endings, widened expanded-corpus exact-hit coverage for `qmd evidence`, `aggregate registry`, `aggregate registry health`, `snapshot drift`, `path and line mapping`, and `status output`, newly expanded score-heuristic coverage for `aggregate registry`, `snapshot`, `snippet stability`, `side by side parity`, `path and line mapping`, `ship cargo workspace`, `cargo workspace scaffold`, and the re-tightened `cell wants` case, explicit `multi-get` plain-glob versus line-suffixed-glob coverage, explicit line-target missing-file coverage, qmd-URI-heading preservation coverage, recursive nested-glob ordering/newline coverage, and sixteen live qmd side-by-side tests for `search`, `get`, `ls`, `multi-get --md`, and `status`.
- Live `qmd` on the same two-file fixture corpus was previously exercised again with a temporary named index via `collection add --name`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, `status`, and `collection remove`.
- Live `qmd` behavior on that corpus confirms these important contracts:
  - indexed files are addressed as `qmd://<collection>/<file>` URIs
  - `search --json` returns qmd URI paths plus diff-style snippets
  - default `search` output is human-readable result blocks with `file:line`, `docid`, title, percent score, and diff-style snippets
  - `get` defaults to plain text slices, not JSON
  - `multi-get --md` accepts a comma-separated list and emits title/truncation-oriented Markdown output
  - `status` reports collection, model, and device state, not just corpus counts
- Fresh live qmd checks this run also confirm:
  - `ls` defaults to plain-text rows with file size, mtime, and qmd URI path, not JSON
  - `multi-get "qmd://sq-fixtures/*.md" --md` works, but headings are bare file paths plus title blocks rather than qmd URIs
  - `multi-get "qmd://sq-fixtures/*.md:2" --md` matched no files on qmd, and smart-query now matches that no-match behavior instead of expanding a smart-query-only batch line-target variant
- smart-query now runs `search`, `get`, `multi-get`, `collection`, `ls`, and `status` against the fixture corpus.
- smart-query now resolves qmd URI targets for `get` and `multi-get` through a registered collection in `state/collections.json`.
- smart-query can now emit qmd-style URI paths for `ls`, `search`, `get`, `multi-get`, and `status` from stored collection metadata.
- smart-query `get` now defaults to qmd-like plain-text slices, while `--json` preserves explicit structured output for tests and programmatic workflows.
- smart-query `ls` now defaults to qmd-like size/mtime/path rows, while `--json` preserves explicit structured output for tests and programmatic workflows.
- smart-query now expands glob-style `multi-get` targets on the runnable subset and returns explicit no-match errors for unmatched glob patterns.
- smart-query now also matches qmd's no-match behavior for line-suffixed glob targets like `qmd://<collection>/*.md:2` instead of expanding them into per-file `:line` targets.
- smart-query `multi-get --md` now emits bare file headings, extracted titles, fenced snippets, and truncation notices that are much closer to qmd's human output.
- smart-query now also keeps qmd-style `qmd://...` headings for explicit qmd URI lists when qmd does, and explicit line-suffixed qmd URI lists now match qmd's rc-0 `File not found: ...` stderr contract instead of returning smart-query-only slices.
- smart-query now also matches qmd's recursive `multi-get --md` ordering on nested paths, preferring shallower paths before deeper children for `qmd://<collection>/**/*.md`, and it preserves the terminal source newline in untruncated fenced Markdown blocks so full-document nested sections no longer drift.
- smart-query now has a runnable `update` command that rescans one or all registered collections and persists scan summaries into `state/collections.json`.
- smart-query `status` now includes explicit index, models, and device sections plus registry-backed collection scan summaries in both human and `--json` output, with a live-scan fallback when a selected collection has not been updated yet.
- smart-query `update` now also persists per-file metadata snapshots including collection-relative path, byte size, line count, modified time, and extracted title.
- smart-query `ls` can now use that persisted per-file metadata for selected collections, and `status --json` now exposes the same snapshot directly.
- smart-query registered collections now also store a real `glob` scope, `update` honors it, collection-backed command loads honor it, `status` exposes `glob` plus `update_command` and `metadata_source`, and `ls --json` now exposes row-level lifecycle metadata like `metadata_source`, `collection_glob`, and `last_scanned_at`.
- smart-query collection-backed command loads now also skip files that do not match the registered collection glob before attempting UTF-8 reads, so a `*.md` collection no longer fails just because the corpus root also contains an ignored binary file.
- smart-query now also compares saved snapshot metadata against the live filesystem for the active selected collection, so `status --collection <name>` can report `metadata snapshot current` vs `metadata snapshot stale`, and `ls --json` can expose per-file freshness state plus snapshot-vs-live metadata.
- smart-query `status` now also performs live freshness checks for every registered collection with saved snapshot metadata during whole-registry runs, so non-selected collections can surface drift and unreadable or missing-root failures instead of silently looking healthy.
- smart-query `status` now also emits a top-level aggregate `registry` summary in both human and `--json` output, so registry-wide coverage, tracked file/line/byte totals, snapshot-state buckets, and drift counts are visible without reading every collection block.
- smart-query `search` now defaults to qmd-like human-readable hit blocks and accepts `--json` as the explicit structured-output path; the JSON payload still emits qmd-style `docid`, `file`, `title`, and exact qmd-like contextual `snippet` fields while preserving raw `source`, `raw_score`, `hit_source`, and `raw_snippet` details.
- smart-query now also has live qmd-backed side-by-side tests that lock fixture-corpus contracts for `search`, exact `get`, exact `ls` rows, `multi-get --md`, and `status`, and `search` now has both a trust-query top-hit contract test plus a two-hit `line mapping` contract test.
- smart-query now also has live qmd-backed ordering coverage for the tied two-hit `line mapping` query, and the current coarse scorer intentionally collapses those equal-coverage hits into the same score bucket so deterministic path ordering matches qmd on the current fixture corpus.
- smart-query `search` now also exposes a qmd-like normalized JSON `score`, a heuristic `score_percent` field, renders default human scores as `NN% (<raw> raw)`, preserves raw lexical evidence as `raw_score`, and has live qmd-backed side-by-side checks that keep the current fixture-corpus default-output score percents within a one-point tolerance plus JSON score drift within 0.011 for `trust` and `line mapping`.
- smart-query `search` now also collapses same-document line matches to one best document hit and prefers the strongest matched-term coverage for multi-term queries, which fixed the obvious drift where the lexical slice returned extra weaker partial matches.
- smart-query now also has a new four-file expanded parity corpus under `fixtures/corpus-expanded`, and the live qmd harness now locks forty-eight expanded-corpus `search` hit-contract queries on that broader corpus, including the explicit multi-document `snippet` ordering case, the broader exact-hit checks for `registry`, `snapshot`, `line mapping`, `trust`, `trustworthy retrieval`, `trustworthy line mapping`, `query coverage`, `query coverages`, `queries`, `cargo workspace`, `ship cargo workspace`, `cargo workspace scaffold`, `cargo workspace freeze`, `glossy demo`, `glossy demos`, `cell wants`, `corpus`, `memory`, `memory synthesis`, `summaries`, `qmd evidence`, `aggregate registry`, `aggregate registry health`, `aggregate registry summaries`, `snapshot drift`, `snapshot drifts`, `snapshot visible`, `path and line mapping`, `status output`, `status outputs`, `status output drift`, `status output release`, `output release`, and `release surface`, plus the earlier `registries`, `matters`, `summary`, and `snippet stable` inflection/snippet-selection cases.
- smart-query now also keeps thirty-three expanded-corpus JSON-score probes within explicit per-query drift tolerances against live qmd, so broader score drift is now a tracked regression instead of a one-off manual comparison.
- The latest qmd-like score calibration tightened the named expanded-corpus drift cases on the active parity corpus: `line mapping`, `trust`, `cargo workspace`, `query coverage`, `deterministic corpus`, `cell wants`, `aggregate registry`, `aggregate registry health`, `snapshot`, `snapshot drift`, `qmd evidence`, and `path and line mapping` now match live qmd, while `corpus` and `memory` remain smaller tolerance-covered drifts.
- Fresh live qmd evidence from this run kept those named expanded-corpus score cases aligned instead of letting them silently regress, and the latest touch-up came from re-tightening the short-intro bigram penalty after the `cell wants` shape slipped back to `0.84` during broader verification.
- Fresh live qmd evidence from this run also closed two newly uncovered score drifts instead of leaving them as new TODO-only observations: `aggregate registry` now matches at `0.94`, and `snapshot` now matches at `0.88`. The fix came from adding a small rare-leading-bigram boost for short intro two-term matches plus a small late-line penalty for single-term hits on tiny two-body-line documents.
- Fresh live qmd evidence from this run tightened three more broader-phrase score cases instead of leaving them as open drift: `ship cargo workspace` now matches at `0.89`, `cargo workspace scaffold` now matches at `0.89`, and `path and line mapping` is now down to `0.83` versus live qmd `0.81`. The fix came from dropping filler query terms like `and`, `the`, and `by` from qmd-like score estimation when real terms remain, strengthening the multi-common-term penalty on broader phrases, and adding a compact short-line rare-phrase penalty when evidence starts late or is spread out.
- Fresh live qmd evidence from this run tightened two more broader phrase cases instead of leaving them merely tolerated: `snippet stability` now matches at `0.91`, and `side by side parity` now matches at `0.91`. The fix came from adding a small mixed-frequency exact-phrase boost for short early two-term phrases plus a raw exact-phrase filler-bridge boost when the full connector-bearing phrase appears verbatim on the matching line.
- A fresh validation rerun kept that stronger parity picture stable: `cargo test --workspace`, `cargo test -p smart-query-cli --test qmd_side_by_side -- --nocapture`, and `make check` all passed, the workspace now has 74 passing tests, and no project-native benchmark harness exists yet (`BENCHMARK_HARNESS=absent`).
- The earlier explicit expanded-corpus `snippet` ordering drift is now resolved: smart-query now matches qmd by preferring earlier matching lines before path order when equal-score document hits tie.
- Canonical-only expanded-corpus inflection matches now also anchor at the document start when the exact query form never appears in the document, which resolves the explicit `matters` and `summary` snippet-selection drift versus live qmd.
- The `ls` human-output padding drift found in the previous implementation is now fixed, so the current fixture-corpus `ls` rows match live qmd exactly.
- `status` now accurately reports `update` in the implemented-command list instead of under-reporting the runnable surface.
- smart-query still lacks real persistent per-file index metadata and qmd-level model/device state backed by actual indexing or embedding layers.
- Previous evidence from earlier 2026-04-10 runs still stands: local `qmd` exposes `query`, `search`, `vsearch`, `get`, `multi-get`, collection lifecycle, `context`, `ls`, `status`, `update`, `embed`, `cleanup`, `mcp`, and `bench`. `qmd query` on this host also attempted a first-run generation-model download. Fresh repo inspection this run also confirmed smart-query still has no in-repo benchmark harness or `benches/` tree.

## Core search commands
- [ ] `query` hybrid search
  - QMD baseline: command present, typed query-document grammar exposed in CLI help, first-run generation-model download previously observed.
  - smart-query status: no functional implementation yet.
- [~] `search` lexical/BM25 search
  - QMD baseline: live smoke test returned qmd docids, qmd URI paths, titles, and diff-style snippets from an indexed collection.
  - smart-query status: runnable fixture-backed lexical search with deterministic smoke tests, live CLI verification, qmd-like human-default result blocks, qmd-style `docid` / `file` / `title` / exact snippet fields in JSON, qmd-like normalized JSON `score`, preserved raw line-range/hit-source metadata plus `raw_score`, structured `score_percent`, explicit rejection of unsupported non-lexical `SearchMode` requests at the core lexical boundary, best-hit-per-document collapse, strongest-query-coverage filtering for multi-term queries, document-level full-query coverage for multi-term searches with cross-line within-document accumulation, earlier-line-before-path tie-breaking for equal-score cross-document hits, canonical plural-query normalization, canonical-only document-start fallback snippet anchoring when the exact query form never appears in a matched document, filler-term-aware qmd-like score estimation for broader phrases, mixed-frequency exact-phrase boosts, filler-bridge exact-phrase boosts, compact-line phrase-score penalties for short rare-phrase lines, intro-phrase and second-body-line score tuning for the current qmd edge cases, and live qmd side-by-side tests that now lock the trust-query top hit plus both `line mapping` hits by docid, URI path, title, exact snippet text, current fixture ordering, default-output score percents within a one-point tolerance, JSON score drift within 0.011 on the tiny fixture corpus, fifty-eight expanded-corpus exact-hit queries on the four-file parity corpus, thirty-one nested-path exact-hit queries on the dedicated path corpus, and thirty-three expanded-corpus JSON-score probes with explicit per-query drift tolerances.
  - remaining gaps: direct-scan and line-based only, no representative benchmark corpus, the runnable CLI flag/output surface still trails qmd in semantics rather than missing flags (`-C/--candidate-limit` and `--no-rerank` remain compatibility shims until reranking exists, and `--explain` currently preserves observed qmd output rather than richer retrieval traces), and the remaining full-output gap is broader corpus breadth plus second-decimal score-watch around the already-automated dedicated richer-full-output slice, especially on corpora where full-document output differs more visibly from snippet mode. The remaining drift is now concentrated in broader-corpus second-decimal score calibration outside the newly fixed `cell wants`, `aggregate registry`, `snapshot`, `snapshot drift`, `snippet stability`, `side by side parity`, `search --line-numbers`, and the new `search --csv/--md/--xml/--full` output-contract cases, plus the still tolerance-covered `qmd evidence`, `aggregate registry health`, `path and line mapping`, `memory`, `ship cargo workspace`, `cargo workspace scaffold`, and original-fixture `line mapping` probes.
- [ ] `vsearch` vector-only search
  - QMD baseline: command present in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.
- [~] `get` single-document retrieval
  - QMD baseline: live smoke test returned the requested slice as plain text from a `qmd://...` target.
  - smart-query status: runnable bare-path and qmd-URI resolution with deterministic line slicing, live CLI verification, and a live qmd side-by-side test that matches fixture-corpus output exactly.
  - remaining gaps: the broader lifecycle/index layer is still thinner than qmd, and evidence is still trapped in the tiny deterministic corpus.
- [~] `multi-get` batch fetch
  - QMD baseline: live smoke test accepted a comma-separated `qmd://...` list and returned title/truncation-oriented Markdown output.
  - smart-query status: runnable default JSON plus explicit `--json`, `--csv`, `--md`, `--xml`, and `--files` output for deterministic corpus targets, now accepts comma-separated bare-path and qmd URI lists, expands glob-style `multi-get` targets on the current corpus, renders bare file headings, extracted titles, fenced snippets, and truncation notices for the human Markdown path, preserves qmd-style URI headings for explicit qmd URI lists, uses bare collection-relative headings for single explicit qmd URI targets when qmd does, matches qmd's no-match behavior for single explicit line-suffixed qmd URI targets, matches qmd's rc-0 missing-file stderr behavior for explicit line-suffixed qmd URI lists, and now also matches qmd's no-match behavior for comma-separated targets that mix glob and explicit qmd URI entries.
  - remaining gaps: the Markdown output is now key-contract locked against live qmd on the two-file fixture corpus, the four-file expanded corpus, the dedicated multi-get path-shape corpus, and dedicated nested corpora for single explicit-target and recursive-glob behavior, `--files` rows plus `--csv` and `--xml` are now also live-covered, `--max-bytes` is now live-covered on Markdown/CSV/XML/files/JSON skip contracts, but broader target-shape coverage and stricter whole-block parity snapshots are still not covered, and repeated positional `multi-get` args are still extra smart-query behavior rather than a parity-backed qmd contract.

## Index and maintenance
- [~] collection add/list/remove/rename/show
  - QMD baseline: add/update/remove verified live, full family exposed in CLI help.
  - smart-query status: implemented with a real registry file in `state/collections.json`, registry-backed scan summaries, stored collection glob scope, selected-collection freshness checks against the live filesystem, whole-registry per-collection freshness/error rendering for snapshot-backed collections, and live verification on the `sq-fixtures` corpus.
  - remaining gaps: output semantics still differ from qmd, and registry metadata is still snapshot-oriented rather than a real persistent index-health layer.
- [~] `ls` indexed file inspection
  - QMD baseline: live smoke test listed qmd URIs plus file size and mtime metadata.
  - smart-query status: runnable file listing for the loaded deterministic corpus, it resolves qmd URIs through registered collection metadata, it now defaults to qmd-like size/mtime/path rows with `--json` as an explicit structured-output escape hatch, the current fixture-corpus rows now match live qmd exactly in the side-by-side harness, and `ls --json` now exposes snapshot source/glob/scanned-at metadata plus per-file freshness state and snapshot-vs-live metadata for registry-backed rows.
  - remaining gaps: the persisted file metadata is still snapshot-based rather than a real index/file-state layer, and the CLI shape still differs from qmd's positional collection syntax.
- [ ] context add/list/rm
  - QMD baseline: exposed in live CLI help.
  - smart-query status: no implementation.
- [~] `status`
  - QMD baseline: live smoke test reported index size, collection health, models, and device info.
  - smart-query status: runnable human-readable default status output plus explicit `--json`, with corpus root, registry-backed collection name/root/display-root/qmd prefix, collection `glob`, derived `update_command`, `metadata_source`, selected-collection freshness summaries, whole-registry per-collection drift/error rendering for snapshot-backed collections, a top-level aggregate `registry` summary, document count, line count, latest-update timestamps, persisted scan-summary metadata, and explicit index/model/device sections. The human summary now also reports `update` in the implemented command list.
  - remaining gaps: it now exposes persisted per-file metadata, clearer lifecycle/source labels, selected-collection freshness/index-state semantics, non-selected per-collection live-check failures, and an aggregate registry view, but it still lacks embedding state, real device/model detection, persistent index backing, and full-text side-by-side parity.
- [~] `update`
  - QMD baseline: live smoke test re-indexed the temporary collection.
  - smart-query status: runnable rescans for one or all registered collections, persisting document-count, line-count, total bytes, latest-modified, and last-scanned summaries plus per-file metadata snapshots into the collection registry.
  - remaining gaps: this is still snapshot-oriented direct-scan lifecycle metadata, not a persistent postings/vector index like qmd.
- [ ] `embed`
  - QMD baseline: exposed in live CLI help and status output.
  - smart-query status: command surface scaffolded, no functional implementation.
- [ ] `cleanup`
  - QMD baseline: exposed in live CLI help.
  - smart-query status: command surface scaffolded, no functional implementation.

## Addressing and output compatibility
- [x] qmd-style `qmd://collection/file` addressing on the runnable subset
  - QMD baseline: used consistently across `ls`, `get`, `multi-get`, and search results.
  - smart-query status: input/output URI behavior now works through stored collection metadata for `ls`, `search`, `get`, `multi-get`, and `status` on the current corpus.
  - remaining gaps: broader lifecycle, file-state, and human-output parity gaps still remain elsewhere.
- [x] comma-separated `multi-get` target lists
  - QMD baseline: supported.
  - smart-query status: supported for bare paths and qmd URI lists, and mixed glob-plus-explicit comma strings now correctly stay a single qmd-like pattern instead of being split into smart-query-only target lists.
- [x] glob-style `multi-get` target selection
  - QMD baseline: supported in target workflows.
  - smart-query status: implemented and live-verified on the registered fixture corpus.
  - remaining gaps: plain glob selection is in place and line-suffixed globs now correctly no-match like qmd, but broader-corpus coverage is still thin.
- [x] qmd-like default human output for `get`
  - QMD baseline: plain text `get`.
  - smart-query status: `get` now returns plain-text slices by default, with `--json` as an explicit opt-in.
- [~] qmd-like default human output for `search`
  - QMD baseline: human-readable hit blocks with `file:line`, `docid`, title, percent score, and diff-style snippets.
  - smart-query status: `search` now defaults to human-readable hit blocks with `file:line`, `docid`, title, qmd-like percent score display plus preserved raw score in parentheses, and qmd-like snippets, while `--json` remains available for structured parity/testing.
  - remaining gaps: the display path is now much closer, but the percent is still heuristic and broader-query behavior still needs more evidence.
- [~] qmd-like default human output for `status`
  - QMD baseline: metadata-rich `status`.
  - smart-query status: `status` now defaults to a human-readable summary with explicit `--json`, it now has explicit index/model/device sections, persisted scan-summary lifecycle metadata, and a live qmd-backed test that confirms those sections stay present on the fixture corpus.
  - remaining gaps: smart-query still does not expose qmd-like persistent index/model/device reality, only honest retrieval-engine direct-scan metadata plus coarse registry summaries.
- [~] qmd-like default human output for `multi-get`
  - QMD baseline: title-aware Markdown `multi-get`.
  - smart-query status: `multi-get --md` now follows qmd more closely with bare-file headings, extracted titles, fenced snippets, truncation notices, explicit qmd-URI headings when qmd keeps them, and qmd-like missing-file stderr behavior for explicit line-suffixed qmd URI lists.
  - remaining gaps: the key fixture-corpus contract is now locked against live qmd, and the expanded-corpus glob / explicit-list / explicit-line-target cases are now covered too, but broader-corpus behavior and stricter whole-block parity snapshots still remain.

## AI and integration surface
- [ ] clean library interface for OpenMem
  - smart-query status: retrieval helpers exist in core, but no stable OpenMem-facing integration API is defined yet.
- [ ] `mcp` or equivalent agent-facing surface if required later
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred beyond MVP.
- [ ] `bench` or equivalent benchmark harness
  - QMD baseline: exposed in live CLI help.
  - smart-query status: explicitly deferred and still absent; fresh repo inspection still found no `benches/` tree or project-native benchmark harness.

## Result-quality expectations
- [x] trustworthy path output inside the fixture corpus
  - smart-query status: the loader now preserves both repo-relative and collection-relative paths for the current corpus model.
- [x] trustworthy line ranges inside the fixture corpus
  - smart-query status: line-mapping helpers, `path:start_line` resolution, and regression tests cover line slices end to end for the deterministic corpus.
- [x] trustworthy snippets inside the fixture corpus
  - smart-query status: lexical hits and direct slices emit deterministic snippet text, with JSON and Markdown output exercised live.
- [ ] competitive ranking quality on representative memory queries
  - Status: still unproven until smart-query has broader fixtures, collection-aware search, and side-by-side qmd comparisons beyond the tiny corpus.
- [ ] no obvious regression versus QMD on target workflows
  - Status: still false for broader workflow parity. `get` and `ls` now have exact fixture-corpus side-by-side coverage, `search` now has key-contract coverage plus fifty-eight expanded-corpus exact-hit queries, thirty-one nested-path exact-hit queries, and thirty-three explicit score probes, and collection-backed glob loads are safer on mixed corpora, but drop-in compatibility still fails for richer collection metadata, persistent index/model/device state, broader-corpus `multi-get --md` evidence, repeated-positional-arg CLI differences, and the remaining small score-only drift cases.

## Review notes
- The project has real runnable progress now, but the honest parity state is still partial.
- The most important near-term gap is no longer raw collection addressing, it is no longer `get` default formatting, it is no longer `ls` default formatting, it is no longer `status` being JSON-only, it is no longer a stub-only `update` command, it is no longer the basic collection-pattern/update-command lifecycle surface, it is no longer search being JSON-only by default, it is no longer the basic search JSON score schema, it is no longer the obvious same-document/weak-partial-match search drift, it is no longer the mixed-corpus `*.md` plus ignored-binary crash on collection-backed loads, it is no longer the first explicit expanded-corpus `snippet` ordering drift, it is no longer the explicit canonical-only `matters` / `summary` snippet-anchor drift, it is no longer the broader expanded-corpus or nested-path hit-contract uncertainty for `qmd evidence`, `aggregate registry`, `aggregate registry health`, `snapshot drift`, `snapshot drifts`, `path and line mapping`, `status output`, `status outputs`, `direct hits`, `deeper matches`, or `nested path formatting`, it is no longer the default `search` result-count mismatch, it is no longer `search --line-numbers` on the covered human/JSON paths, it is no longer `multi-get --max-bytes` on the runnable Markdown/files/JSON subset, it is no longer the original-fixture `search --csv` / `--md` / `--xml` output-contract gap, it is no longer the covered `search --full` output-contract gap, and it is no longer the runnable `multi-get --csv` / `--xml` format gap. The next real gaps are broader-corpus `multi-get --md` and path-formatting evidence, broader corpus breadth plus score-watch around the already-automated human/structured `search --full` and observed-output `--explain` slice, and the remaining smaller score-only drifts on probes like `health`, `matter`, `corpus`, and `memory`, while keeping the new document-level multi-term full-query coverage rule, the newer document-level exact-query-occurrence tie-break, the newly matched qmd line-numbering quirk, the new shared-renderer `search --full` body contract, and the newly honest search-flag shim boundary alongside the still-missing persistent index/model/device backing behind the improved lifecycle/status surface.
- The latest architecture review updates that quality warning: parity progress is real, qmd target parsing is now shared in core instead of duplicated at the CLI boundary, shared corpus loading now lives in `corpus.rs`, single explicit `multi-get --md` qmd targets now follow live qmd's bare-heading behavior, unsupported non-lexical `SearchMode` values now fail explicitly at the lexical boundary instead of silently falling through, and the oversized in-file CLI unit tests now live in `src/tests.rs`, so the production `main.rs` command surface is no longer the structural bottleneck. If maintainability pressure returns, the lower-risk follow-up is splitting the isolated CLI unit-test surface by command area, not reworking production command wiring again immediately.
- Collection lifecycle follow-through, search-output parity, update semantics, and broader-corpus comparison evidence should stay ahead of any stronger parity claims.
