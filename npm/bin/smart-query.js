#!/usr/bin/env node

const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

const exeName = process.platform === 'win32' ? 'smart-query.exe' : 'smart-query';
const wrapperDir = path.resolve(__dirname, '..');
const candidatePaths = [
  process.env.SMART_QUERY_BIN,
  path.join(wrapperDir, 'vendor', process.platform + '-' + process.arch, exeName),
  path.resolve(wrapperDir, '..', 'target', 'release', exeName),
  path.resolve(wrapperDir, '..', 'target', 'debug', exeName),
].filter(Boolean);

const binaryPath = candidatePaths.find((candidate) => {
  try {
    return fs.statSync(candidate).isFile();
  } catch {
    return false;
  }
});

if (!binaryPath) {
  console.error([
    'smart-query: no packaged binary was found.',
    '',
    'This npm wrapper currently expects one of:',
    '  - SMART_QUERY_BIN to point at a built smart-query binary, or',
    '  - an auto-downloaded or vendored binary at npm/vendor/<platform>-<arch>/smart-query, or',
    '  - a local repo build at target/release/smart-query or target/debug/smart-query.',
    '',
    'If postinstall download failed, build locally or set SMART_QUERY_BIN.',
    '',
    'Example local build flow:',
    '  cargo build --release -p smart-query-cli',
    '  npm --prefix npm link',
  ].join('\n'));
  process.exit(1);
}

const result = spawnSync(binaryPath, process.argv.slice(2), {
  stdio: 'inherit',
  env: process.env,
});

if (result.error) {
  console.error(`smart-query: failed to launch ${binaryPath}`);
  console.error(result.error.message);
  process.exit(1);
}

process.exit(result.status ?? 1);
