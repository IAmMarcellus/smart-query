# Releases and npm distribution

This document describes how `smart-query` becomes installable through the npm wrapper.

## Goal

Support:

```bash
npm install -g smart-query
```

with the wrapper automatically downloading a matching platform binary from GitHub Releases.

## Release asset contract

The npm wrapper currently expects GitHub Release assets named exactly like:

```text
smart-query-v<version>-x86_64-unknown-linux-gnu.tar.gz
smart-query-v<version>-aarch64-apple-darwin.tar.gz
smart-query-v<version>-x86_64-pc-windows-msvc.tar.gz
```

Each archive must contain just the executable at archive root:
- `smart-query`
- `smart-query.exe` on Windows

## Automation

GitHub Actions workflow:
- `.github/workflows/release-smart-query.yml`

The workflow:
1. triggers on tags like `v0.1.0`
2. builds `smart-query-cli` for the supported targets
3. packages the CLI into the exact archive names above
4. uploads those assets to the GitHub Release
5. publishes the npm wrapper from `npm/` if `NPM_TOKEN` is configured

The current workflow intentionally targets the subset that already builds reliably on hosted runners for this repo: Linux x64, Apple Silicon macOS, and Windows x64.

## Required secrets

To fully automate npm publication, configure:
- `NPM_TOKEN`

## Release checklist

1. Ensure `npm/package.json` version matches the intended release version.
2. Ensure the Rust CLI is releasable on the target platforms.
3. Commit release-ready changes.
4. Create and push a git tag like:

```bash
git tag v0.1.0
git push origin v0.1.0
```

5. Wait for the GitHub Actions release workflow to finish.
6. Verify:
   - GitHub Release assets exist with the expected names
   - `npm view smart-query version` matches the tag
   - `npm install -g smart-query` works on a clean machine

## Local testing options

Skip automatic download:

```bash
SMART_QUERY_SKIP_DOWNLOAD=1 npm install
```

Use an explicit binary:

```bash
SMART_QUERY_BIN=/path/to/smart-query npm install
```

Link the wrapper locally from the repo root:

```bash
cargo build --release -p smart-query-cli
npm --prefix npm link
smart-query --help
```

## Remaining caveats

This setup makes the install path operable, but real cross-platform success still depends on:
- the Rust CLI building successfully for each target in CI
- the GitHub tag/release workflow completing successfully
- the npm package being published to the public registry
