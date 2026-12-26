'use strict';

/**
 * Tells the shell (and the MCP registry) where the engine lives for the two
 * supported layouts:
 *
 *   packaged  <install>/resources/engine/python.exe
 *             <install>/resources/engine/backend/run_mcp.py
 *             <install>/resources/engine/backend/engine_entry.py
 *   dev       <repo>/backend/.venv/Scripts/python.exe
 *             <repo>/backend/run_mcp.py
 */

const fs = require('fs');
const os = require('os');
const path = require('path');

function localAppData(env = process.env) {
  return env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local');
}

function dataDir(env = process.env) {
  if (env.AURALIS_DATA_DIR) return path.resolve(env.AURALIS_DATA_DIR);
  return path.join(localAppData(env), 'Auralis', 'data');
}

function logsDir(env = process.env) {
  if (env.AURALIS_LOGS_DIR) return path.resolve(env.AURALIS_LOGS_DIR);
  return path.join(localAppData(env), 'Auralis', 'logs');
}

/**
 * @param {{isPackaged: boolean, resourcesPath: string, appDir: string, env?: NodeJS.ProcessEnv}} opts
 *        appDir = folder holding main.js (desktop/ in dev, app.asar when packaged)
 */
function resolveLayout(opts) {
  const env = opts.env || process.env;
  let enginePython;
  let engineBackend;
  let frontendDist;
  let workspaceRoot;

  if (opts.isPackaged) {
    const engineRoot = path.join(opts.resourcesPath, 'engine');
    enginePython = path.join(engineRoot, 'python.exe');
    engineBackend = path.join(engineRoot, 'backend');
    frontendDist = path.join(engineRoot, 'frontend', 'dist');
    workspaceRoot = engineRoot;
  } else {
    workspaceRoot = path.resolve(opts.appDir, '..');
    engineBackend = path.join(workspaceRoot, 'backend');
    frontendDist = path.join(workspaceRoot, 'frontend', 'dist');
    enginePython = path.join(engineBackend, '.venv', 'Scripts', 'python.exe');
    if (!fs.existsSync(enginePython)) enginePython = 'python';
  }

  const data = dataDir(env);
  const logs = logsDir(env);
  const envForMcp = {};
  if (env.AURALIS_DATA_DIR) envForMcp.AURALIS_DATA_DIR = data;

  return {
    workspaceRoot,
    enginePython,
    engineBackend,
    engineEntry: path.join(engineBackend, 'engine_entry.py'),
    runMcp: path.join(engineBackend, 'run_mcp.py'),
    runnerModule: path.join(engineBackend, 'app', 'main.py'),
    frontendDist,
    dataDir: data,
    logsDir: logs,
    mcp: {
      command: enginePython,
      args: [path.join(engineBackend, 'run_mcp.py')],
      env: envForMcp,
    },
  };
}

module.exports = { resolveLayout, dataDir, logsDir };
