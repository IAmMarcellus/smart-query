#!/usr/bin/env node

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const https = require('node:https');
const { pipeline } = require('node:stream');
const { promisify } = require('node:util');
const { spawnSync } = require('node:child_process');

const streamPipeline = promisify(pipeline);
const pkg = require('../package.json');

const platformMap = {
  linux: 'unknown-linux-gnu',
  darwin: 'apple-darwin',
  win32: 'pc-windows-msvc',
};

const archMap = {
  x64: 'x86_64',
  arm64: 'aarch64',
};

const platform = process.platform;
const arch = process.arch;
const targetPlatform = platformMap[platform];
const targetArch = archMap[arch];
const exeName = platform === 'win32' ? 'smart-query.exe' : 'smart-query';
const wrapperRoot = path.resolve(__dirname, '..');
const vendorDir = path.join(wrapperRoot, 'vendor', `${platform}-${arch}`);
const vendorBinaryPath = path.join(vendorDir, exeName);

function log(message) {
  console.log(`smart-query postinstall: ${message}`);
}

function warn(message) {
  console.warn(`smart-query postinstall: ${message}`);
}

function hasFile(filePath) {
  try {
    return fs.statSync(filePath).isFile();
  } catch {
    return false;
  }
}

function getReleaseBaseUrl() {
  if (process.env.SMART_QUERY_RELEASE_BASE_URL) {
    return process.env.SMART_QUERY_RELEASE_BASE_URL.replace(/\/$/, '');
  }
  const version = pkg.version;
  return `https://github.com/IAmMarcellus/smart-query/releases/download/v${version}`;
}

function getAssetName() {
  if (!targetPlatform || !targetArch) {
    return null;
  }
  return `smart-query-v${pkg.version}-${targetArch}-${targetPlatform}.tar.gz`;
}

function request(url) {
  const client = url.startsWith('https:') ? https : http;
  return new Promise((resolve, reject) => {
    const req = client.get(url, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        resolve(request(res.headers.location));
        return;
      }
      if (res.statusCode !== 200) {
        res.resume();
        reject(new Error(`HTTP ${res.statusCode} for ${url}`));
        return;
      }
      resolve(res);
    });
    req.on('error', reject);
  });
}

async function download(url, destination) {
  const res = await request(url);
  await fs.promises.mkdir(path.dirname(destination), { recursive: true });
  const file = fs.createWriteStream(destination);
  await streamPipeline(res, file);
}

async function main() {
  if (process.env.SMART_QUERY_SKIP_DOWNLOAD === '1') {
    log('skipping download because SMART_QUERY_SKIP_DOWNLOAD=1');
    return;
  }

  if (process.env.SMART_QUERY_BIN) {
    log('skipping download because SMART_QUERY_BIN is set');
    return;
  }

  if (hasFile(vendorBinaryPath)) {
    log(`using existing vendored binary at ${vendorBinaryPath}`);
    return;
  }

  const assetName = getAssetName();
  if (!assetName) {
    warn(`unsupported platform/arch for automatic download: ${platform}/${arch}`);
    return;
  }

  const releaseBaseUrl = getReleaseBaseUrl();
  const assetUrl = `${releaseBaseUrl}/${assetName}`;
  const tmpDir = await fs.promises.mkdtemp(path.join(os.tmpdir(), 'smart-query-install-'));
  const archivePath = path.join(tmpDir, assetName);

  try {
    log(`downloading ${assetUrl}`);
    await download(assetUrl, archivePath);
    await fs.promises.mkdir(vendorDir, { recursive: true });

    const tarArgs = platform === 'win32'
      ? ['-xzf', archivePath, '-C', vendorDir]
      : ['-xzf', archivePath, '-C', vendorDir];
    const tar = spawnSync('tar', tarArgs, { stdio: 'inherit' });
    if (tar.error) {
      throw tar.error;
    }
    if (tar.status !== 0) {
      throw new Error(`tar exited with status ${tar.status}`);
    }

    if (!hasFile(vendorBinaryPath)) {
      throw new Error(`archive extracted, but ${vendorBinaryPath} was not found`);
    }

    if (platform !== 'win32') {
      await fs.promises.chmod(vendorBinaryPath, 0o755);
    }

    log(`installed ${vendorBinaryPath}`);
  } catch (error) {
    warn(`automatic binary download failed: ${error.message}`);
    warn('you can still use this package by setting SMART_QUERY_BIN or by building the Rust binary locally.');
  }
}

main().catch((error) => {
  warn(`unexpected install failure: ${error.message}`);
  process.exit(0);
});
