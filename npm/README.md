# smart-query npm wrapper

This package provides an npm-installed `smart-query` launcher for the Rust CLI.

## Current state

This wrapper can now try to download a matching prebuilt binary during `npm install`.

The launcher looks for a usable `smart-query` binary in this order:

1. `SMART_QUERY_BIN`
2. `npm/vendor/<platform>-<arch>/smart-query`
3. `target/release/smart-query`
4. `target/debug/smart-query`

On Windows it looks for `smart-query.exe`.

## Install behavior

During `postinstall`, the package tries to fetch a release asset from:

```text
https://github.com/IAmMarcellus/smart-query/releases/download/v<version>/smart-query-v<version>-<target>.tar.gz
```

Current target mapping:
- Linux x64 → `x86_64-unknown-linux-gnu`
- Linux arm64 → `aarch64-unknown-linux-gnu`
- macOS x64 → `x86_64-apple-darwin`
- macOS arm64 → `aarch64-apple-darwin`
- Windows x64 → `x86_64-pc-windows-msvc`
- Windows arm64 → `aarch64-pc-windows-msvc`

The downloaded archive is expected to extract a `smart-query` binary directly into the package vendor directory.

## Useful environment variables

- `SMART_QUERY_BIN` — bypass downloader and use an explicit binary path
- `SMART_QUERY_SKIP_DOWNLOAD=1` — skip postinstall download attempt
- `SMART_QUERY_RELEASE_BASE_URL` — override the GitHub Releases base URL

## Local development

From the repo root:

```bash
cargo build --release -p smart-query-cli
npm --prefix npm link
smart-query --help
```

Or point directly at an existing binary:

```bash
SMART_QUERY_BIN=/path/to/smart-query npm --prefix npm link
smart-query --help
```

## Release packaging expectation

To publish this wrapper for real `npm install -g smart-query` use, release assets should be uploaded with names like:

```text
smart-query-v0.1.0-x86_64-unknown-linux-gnu.tar.gz
smart-query-v0.1.0-aarch64-apple-darwin.tar.gz
smart-query-v0.1.0-x86_64-pc-windows-msvc.tar.gz
```

Each archive should unpack to a binary named:
- `smart-query`
- `smart-query.exe` on Windows
