# Worklog

## 2026-04-10
- Created dedicated project-memory files for smart-query based on the HubSpot project's hybrid markdown + JSON memory loop.
- Added canonical memory files, append-only logs, a machine-readable state file, and a feature-parity tracker.
- Planned three autonomous cron lanes for smart-query: builder, memory management, and testing/review.
- Scaffolded the initial Rust workspace with `smart-query-core` and `smart-query-cli`.
- Added pinned toolchain metadata, cargo aliases, a `Makefile`, deterministic fixtures, and first-pass line-mapping/result-contract tests.
- Hit an environment blocker: `rustc` and `cargo` are not available on PATH on this host, so live Cargo verification is still pending.
- Restored Rust 1.85.0 on the host via mise shims and confirmed `cargo` / `rustc` resolve on PATH.
- Ran `make check` successfully and cleared the scaffold from “toolchain blocked” to green quality gates.
- Added recursive text-document loading with repo-relative path preservation plus typed IO/target/document lookup errors.
- Implemented the first fixture-backed lexical retrieval path in `smart-query-core`, including smoke-fixture-driven tests and qmd-style `path:start_line` slicing.
- Wired `smart-query-cli` so `search`, `get`, `multi-get`, `ls`, and `status` now run against the deterministic fixture corpus.
- Live-verified the new CLI slice with `cargo run -q -p smart-query-cli -- search/get/status/ls/multi-get`.
- Memory-management pass consolidated the parity-first focus into canonical docs, added missing open questions around default-output fidelity, metadata layout, and chunking strategy, and removed duplicated backlog wording around corpus expansion.
- Added collection-aware path plumbing so the loader now preserves both repo-relative and collection-relative paths for the fixture corpus.
- Implemented qmd-style `qmd://<collection>/<file>` target resolution for `get` and `multi-get` on the current single-corpus loader.
- Added CLI path rewriting so `ls`, `search`, `get`, `multi-get`, and `status` can emit qmd-style URIs when `--collection <name>` is supplied.
- Re-ran `make check` and live smoke-checked `ls`, `search`, `get`, `multi-get`, and `status` with `--collection sq-fixtures`; all passed.
- Added a real collection registry in `state/collections.json` plus core lifecycle helpers for add/show/list/rename/remove.
- Implemented runnable `smart-query collection ...` commands and switched CLI collection loading from a temporary shim to registry-backed resolution.
- Live-verified `collection add`, `collection list`, `get qmd://sq-fixtures/...` without `--collection`, and `status --collection sq-fixtures`; `make check` stayed green.
- Memory-management pass reconciled the durable docs and machine state around the new registry-backed collection lifecycle/addressing reality, tightened the parity backlog toward output + metadata gaps, and promoted runnable qmd-style URI addressing from a partial gap to an evidenced feature on the implemented subset.
- Flipped `get` to qmd-like plain-text default output, added an explicit `--json` flag for structured output, and added CLI regression tests for both modes.
- Re-ran `cargo test -p smart-query-cli`, `cargo test -p smart-query-core`, live `cargo run ... get` / `get --json` smoke checks, and `make check`; all passed.
- Narrowed another default-output parity gap: `ls` now defaults to qmd-like plain-text size/mtime/path rows, with an explicit `--json` escape hatch for structured output.
- Added CLI regression coverage for default `ls` rows, explicit `ls --json`, and the new small-size formatting helper.
- Re-ran `cargo fmt --all`, `cargo test --workspace`, live `cargo run ... ls` / `ls --json` smoke checks, and `make check`; all passed.
