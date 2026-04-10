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
