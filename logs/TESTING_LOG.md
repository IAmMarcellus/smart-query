# Testing Log

Append concise summaries of testing, benchmarks, compatibility checks, and focused review runs here.

## 2026-04-10
- Initialized testing and review log.
- No smart-query code exists yet, so no functional tests or parity benchmarks have run.
- Evidence-based review run:
  - Confirmed the repo is still docs-only. `Cargo.toml`, `src/`, `crates/`, and `tests/` are all absent.
  - Collected live QMD baseline evidence from local CLI help and smoke-tested a temporary named index with `collection add`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, and `status`.
  - Observed that `qmd query` attempts a first-run generation-model download on this host, which is relevant for future operational parity review.
  - Conclusion: smart-query parity remains at zero implemented features. Highest priority is now workspace scaffolding plus compatibility fixtures.
- Builder scaffold follow-up:
  - Added a real Cargo workspace, core/CLI crates, deterministic fixtures, and line-mapping/raw-hit contract tests.
  - Could not run `cargo fmt`, `cargo clippy`, or `cargo test` because `rustc` and `cargo` are not available on PATH on this host.
  - Performed lightweight static validation by parsing the new TOML manifests and JSON fixture successfully with `python3`.
- Builder implementation follow-up:
  - Installed Rust 1.85.0 through mise shims and verified `cargo` / `rustc` on PATH.
  - Ran `make check` successfully.
  - `cargo test --workspace` now passes 9 tests covering line mapping, fixture loading, lexical search smoke fixtures, direct slice retrieval, and helper reporting.
  - Live CLI smoke checks passed for `search`, `get`, `multi-get --md`, `ls`, and `status` against the deterministic fixture corpus.
- Testing/review follow-up (08:15 UTC):
  - Re-ran `make check` after the review pass; the workspace is still green.
  - `cargo test --workspace` now passes 10 tests after adding CLI coverage for comma-separated `multi-get` targets.
  - Re-ran live smart-query smoke checks for `status`, `ls`, `search`, `get`, and `multi-get --md`.
  - Re-ran live qmd smoke checks on the same fixture corpus via a temporary named index: `collection add --name sq-fixtures fixtures/corpus --glob '*.md'`, `update`, `ls`, `search --json`, `get`, `multi-get --md`, `status`, and `collection remove` all worked.
  - Fresh parity findings:
    - qmd uses `qmd://<collection>/<file>` URIs across `ls`, search hits, and fetch commands; smart-query still does not.
    - qmd `get` defaults to plain text and `multi-get --md` returns title/truncation-oriented Markdown; smart-query remains JSON-centric with thinner Markdown formatting.
    - smart-query now supports comma-separated bare-path lists for `multi-get`, but qmd URI lists and glob-style batch selection are still missing.
  - No benchmark harness exists yet in smart-query, so no project-native benchmark run was possible this pass.
- Builder compatibility follow-up (08:45 UTC):
  - Ran `cargo fmt --all` and `make check`; the workspace is still green.
  - `cargo test --workspace` now passes 11 tests after adding coverage for qmd-style target resolution and collection-path URI formatting.
  - Live smart-query smoke checks now pass for `ls`, `search`, `get`, `multi-get --md`, and `status` with `--collection sq-fixtures`.
  - Fresh parity findings:
    - `get` and `multi-get` now resolve `qmd://<collection>/<file>` targets on the current fixture corpus.
    - Implemented-command outputs can now emit qmd-style URIs when `--collection` is provided.
    - The main remaining compatibility gaps on the runnable subset are metadata-backed collection lifecycle, glob-style `multi-get`, and qmd-like default human outputs.
- Builder collection-registry follow-up (09:15 UTC):
  - Re-ran `cargo fmt --all` and `make check`; the workspace is still green.
  - `cargo test --workspace` now passes 16 tests after adding collection-registry coverage in core and CLI.
  - Live smart-query smoke checks now pass for `collection add`, `collection list`, `get qmd://sq-fixtures/...` without `--collection`, and `status --collection sq-fixtures`.
  - Fresh parity findings:
    - qmd-style addressing on the runnable subset is now backed by a real registry file in `state/collections.json`.
    - `collection add/list/remove/show/rename` now exist, but the registry still lacks qmd-like health/index metadata.
    - The main remaining compatibility gaps on the runnable subset are default human output parity, glob-style `multi-get`, and `update` semantics.
