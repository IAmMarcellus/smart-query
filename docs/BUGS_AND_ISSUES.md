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
  - **Impact**: Drop-in replacement risk is still high because `query`, `vsearch`, `update`, `embed`, and `cleanup` remain scaffold stubs.
  - **Evidence**: `search`, `get`, `multi-get`, `collection`, `ls`, and `status` now run against the deterministic fixture corpus, but the remaining MVP commands still return the scaffold/unimplemented message.
  - **Status**: open
  - **Next action**: implement `update` next, then keep shrinking the remaining MVP stub surface.

- **Issue**: qmd-style collection lifecycle and metadata parity is still partial.
  - **Impact**: The runnable commands now resolve qmd-style URIs through a real registry, but qmd-like workflows still diverge because richer lifecycle, file-state, and health metadata are missing.
  - **Evidence**: smart-query now stores registered collections in `state/collections.json`, implements `collection add/list/remove/show/rename`, resolves `qmd://sq-fixtures/<file>` targets through that registry, and can load `ls` / `search` / `get` / `multi-get` / `status` from stored collection metadata. Output parity still diverges and there is still no persistent index layer.
  - **Status**: open
  - **Next action**: keep the registry-backed behavior green while layering richer `ls` / `status` metadata and `update` semantics on top.

- **Issue**: `multi-get` parity is still incomplete.
  - **Impact**: Batch-fetch workflows still differ from qmd even though compatibility improved again.
  - **Evidence**: smart-query now supports comma-separated bare-path lists, comma-separated qmd URI lists, and glob-style batch selection on the runnable subset. The remaining drift is in human output: qmd's glob-based Markdown output uses bare file headings plus title/truncation blocks, while smart-query still emits thinner URI-and-range headings.
  - **Status**: open
  - **Next action**: keep glob-pattern handling green, then narrow the Markdown/output-parity drift.

- **Issue**: The current runnable retrieval slice is fixture-only and line-based.
  - **Impact**: Retrieval trust is improving, but parity claims are still narrow because there is no persistent index and no broader-corpus behavior yet.
  - **Evidence**: The current lexical engine scans files directly and scores individual lines from `fixtures/corpus`, with smoke fixtures in `fixtures/queries/smoke-queries.json`.
  - **Status**: open
  - **Next action**: expand corpus coverage, add broader scanning cases, and decide the next chunking step before hybrid retrieval lands.

- **Issue**: No side-by-side qmd compatibility harness or benchmark corpus exists.
  - **Impact**: “match or beat QMD” still remains mostly an aspiration, not a testable claim.
  - **Evidence**: There are deterministic smoke fixtures, fresh manual qmd comparisons, and live smart-query smoke checks, but still no automated comparison against local `qmd` behavior and no benchmark harness.
  - **Status**: open
  - **Next action**: expand the current fixtures into automated comparison tests and add a benchmark corpus.

- **Issue**: The corpus loader eagerly reads every file as UTF-8 text on each command.
  - **Impact**: Larger or mixed corpora will be slow and brittle, and non-UTF8 files will fail hard instead of being filtered or modeled explicitly.
  - **Evidence**: `load_text_documents` recursively walks the corpus root and calls `fs::read_to_string` for every file before each command.
  - **Status**: open
  - **Next action**: introduce collection metadata plus a more explicit ingestion/index boundary before broadening corpus scope.

- **Issue**: CLI output semantics still diverge from qmd defaults.
  - **Impact**: Even where commands exist, user and agent expectations will still break because output shape and lifecycle semantics do not line up with qmd.
  - **Evidence**: smart-query now exposes registry-backed `collection`, `collection_root`, `display_root`, and `qmd_uri_prefix` in `status`, `get` now defaults to qmd-like plain-text slices with an explicit `--json` escape hatch, `ls` now defaults to qmd-like size/mtime/path rows with an explicit `--json` escape hatch, and `multi-get` now expands glob-style patterns on the runnable subset. `status` remains thinner than qmd's index/model/device report, and `multi-get --md` still diverges from qmd's title/truncation-oriented output.
  - **Status**: open
  - **Next action**: add explicit output-mode parity tests and narrow the remaining `multi-get` / `status` mismatches on the implemented command subset.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review
