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
  - **Impact**: Drop-in replacement risk is still high because `query`, `vsearch`, collection lifecycle, `update`, `embed`, and `cleanup` remain scaffold stubs.
  - **Evidence**: `search`, `get`, `multi-get`, `ls`, and `status` run against the deterministic fixture corpus, but the remaining MVP commands still return the scaffold/unimplemented message.
  - **Status**: open
  - **Next action**: implement collection/update plumbing next, then keep shrinking the remaining MVP stub surface.

- **Issue**: qmd-style collection URI addressing is still unsupported.
  - **Impact**: Current target workflows are not drop-in compatible because qmd users and agents address documents as `qmd://<collection>/<file>`.
  - **Evidence**: During this run, `cargo run -q -p smart-query-cli -- get 'qmd://sq-fixtures/memory-notes.md:3' -l 2` failed with `document not found in corpus`.
  - **Status**: open
  - **Next action**: add collection-aware document addressing for `get`, `multi-get`, search results, and `ls` output.

- **Issue**: `multi-get` parity is still incomplete.
  - **Impact**: Batch-fetch workflows still differ from qmd even though a small compatibility improvement landed.
  - **Evidence**: This run added support for comma-separated bare-path targets, but qmd URI lists and glob-style batch selection still fail, and smart-query's Markdown output does not match qmd's title/truncation-oriented format.
  - **Status**: open
  - **Next action**: keep the new comma-list support green, then add qmd URI and glob-pattern handling plus output-parity tests.

- **Issue**: The current runnable retrieval slice is fixture-only and line-based.
  - **Impact**: Retrieval trust is improving, but parity claims are still narrow because there is no persistent index, no collection metadata, and no broader-corpus behavior yet.
  - **Evidence**: The current lexical engine scans files directly and scores individual lines from `fixtures/corpus`, with smoke fixtures in `fixtures/queries/smoke-queries.json`.
  - **Status**: open
  - **Next action**: expand corpus coverage, add broader scanning cases, and decide the next chunking step before hybrid retrieval lands.

- **Issue**: No side-by-side qmd compatibility harness or benchmark corpus exists.
  - **Impact**: “match or beat QMD” still remains mostly an aspiration, not a testable claim.
  - **Evidence**: There are deterministic smoke fixtures and fresh manual qmd comparisons, but still no automated comparison against local `qmd` behavior and no benchmark harness.
  - **Status**: open
  - **Next action**: expand the current fixtures into automated comparison tests and add a benchmark corpus.

- **Issue**: The corpus loader eagerly reads every file as UTF-8 text on each command.
  - **Impact**: Larger or mixed corpora will be slow and brittle, and non-UTF8 files will fail hard instead of being filtered or modeled explicitly.
  - **Evidence**: `load_text_documents` recursively walks the corpus root and calls `fs::read_to_string` for every file before each command.
  - **Status**: open
  - **Next action**: introduce collection metadata plus a more explicit ingestion/index boundary before broadening corpus scope.

- **Issue**: CLI output semantics still diverge from qmd defaults.
  - **Impact**: Even where commands exist, user and agent expectations will still break because output shape and addressing do not line up with qmd.
  - **Evidence**: This run reconfirmed that qmd `get` defaults to plain text, `ls` includes metadata and qmd URIs, `status` reports model/device state, and `multi-get --md` emits title-aware truncated Markdown, while smart-query remains JSON-centric with thinner metadata.
  - **Status**: open
  - **Next action**: add explicit output-mode parity tests and narrow the default-output mismatches on the implemented command subset.

## What belongs here
- incorrect path or line mapping
- degraded search quality versus QMD
- missing or broken compatibility behavior
- benchmark regressions
- code-quality or architecture issues found during review