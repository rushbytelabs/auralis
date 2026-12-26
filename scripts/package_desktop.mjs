/**
 * Package the Auralis desktop shell with @electron/packager and assemble the
 * complete app folder that the Inno Setup script turns into AuralisSetup.exe.
 *
 *   node scripts/package_desktop.mjs
 *
 * Inputs:
 *   desktop/                       Electron main/preload/splash + build/icon.ico
 *   build/stage/engine/            staged Python runtime + backend + frontend dist
 * Output:
 *   build/app/Auralis/Auralis.exe  unpacked, ready-to-run app folder
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const DESKTOP = path.join(ROOT, 'desktop');
const STAGE_ENGINE = path.join(ROOT, 'build', 'stage', 'engine');
const APP_OUT_ROOT = path.join(ROOT, 'build', 'app');
const APP_OUT = path.join(APP_OUT_ROOT, 'Auralis');

const require = createRequire(path.join(DESKTOP, 'package.json'));
const electronVersion = require('electron/package.json').version;
const packagerModule = await import(pathToFileURL(require.resolve('@electron/packager')).href);
const packager = packagerModule.packager || packagerModule.default?.packager || packagerModule.default;

function dirSize(dir) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) total += dirSize(full);
    else total += fs.statSync(full).size;
  }
  return total;
}

if (!fs.existsSync(path.join(STAGE_ENGINE, 'python.exe'))) {
  console.error('Missing build/stage/engine — run scripts/build_engine_bundle.py first.');
  process.exit(1);
}
if (!fs.existsSync(path.join(ROOT, 'frontend', 'dist', 'index.html'))) {
  console.error('Missing frontend/dist — run `npm run build` in frontend/ first.');
  process.exit(1);
}

fs.rmSync(APP_OUT_ROOT, { recursive: true, force: true });
fs.mkdirSync(APP_OUT_ROOT, { recursive: true });

console.log(`Packaging Auralis desktop shell (Electron ${electronVersion}) ...`);
const started = Date.now();
const appPaths = await packager({
  dir: DESKTOP,
  out: APP_OUT_ROOT,
  name: 'Auralis',
  executableName: 'Auralis',
  platform: 'win32',
  arch: 'x64',
  electronVersion,
  electronZipDir: process.env.AURALIS_ELECTRON_ZIP_DIR || undefined,
  icon: path.join(DESKTOP, 'build', 'icon.ico'),
  appVersion: '1.0.0',
  buildVersion: '1.0.0',
  appCopyright: 'Copyright © 2026 Auralis',
  asar: true,
  prune: true,
  overwrite: true,
  derefSymlinks: true,
  ignore: [/^\/node_modules(\/.*)?$/, /^\/package-lock\.json$/, /^\/\.cache/],
  win32metadata: {
    CompanyName: 'Auralis',
    FileDescription: 'Auralis — AI Voice Studio',
    ProductName: 'Auralis',
    InternalName: 'Auralis',
    OriginalFilename: 'Auralis.exe',
  },
});

const packagedDir = appPaths[0];
console.log('Packager output:', packagedDir, `(${((Date.now() - started) / 1000).toFixed(1)}s)`);

// Packager names the folder after the app; make sure it lives at build/app/Auralis.
if (path.resolve(packagedDir) !== path.resolve(APP_OUT)) {
  fs.rmSync(APP_OUT, { recursive: true, force: true });
  fs.renameSync(packagedDir, APP_OUT);
}

// Drop Electron's default sample app if the packager left one behind.
const resourcesDir = path.join(APP_OUT, 'resources');
for (const stale of ['default_app.asar', 'app']) {
  const target = path.join(resourcesDir, stale);
  if (fs.existsSync(target) && stale === 'default_app.asar') fs.rmSync(target, { force: true });
}

// Ship the Python engine runtime next to app.asar.
const engineTarget = path.join(resourcesDir, 'engine');
console.log('Copying engine runtime →', engineTarget);
fs.cpSync(STAGE_ENGINE, engineTarget, { recursive: true, force: true });

// Optional: pre-seed an empty user-data marker (first launch creates it anyway).
const exe = path.join(APP_OUT, 'Auralis.exe');
if (!fs.existsSync(exe)) {
  console.error('Auralis.exe was not produced by the packager.');
  process.exit(1);
}
for (const required of [
  path.join(resourcesDir, 'app.asar'),
  path.join(resourcesDir, 'engine', 'python.exe'),
  path.join(resourcesDir, 'engine', 'backend', 'run_mcp.py'),
  path.join(resourcesDir, 'engine', 'backend', 'engine_entry.py'),
  path.join(resourcesDir, 'engine', 'frontend', 'dist', 'index.html'),
]) {
  if (!fs.existsSync(required)) {
    console.error('Missing packaged file:', required);
    process.exit(1);
  }
}

const totalMb = dirSize(APP_OUT) / 1e6;
console.log(`Packaged app ready: ${APP_OUT}`);
console.log(`  Auralis.exe + app.asar + engine runtime — ${totalMb.toFixed(1)} MB`);
