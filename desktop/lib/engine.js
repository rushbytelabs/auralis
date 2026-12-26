'use strict';

/**
 * Auralis engine supervisor for the desktop shell.
 *
 *   1. Reuse an engine that is already running (AURALIS_URL, data/runtime.json
 *      or the default port 8000) — the same engine the MCP server talks to.
 *   2. Otherwise spawn one on the first free port (preferring 8000) and wait
 *      for /api/health.
 */

const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const http = require('http');
const net = require('net');
const path = require('path');

const HOST = '127.0.0.1';
const DEFAULT_PORT = 8000;
const PORT_SCAN = 12;

function httpJson(url, timeoutMs) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (!settled) {
        settled = true;
        resolve(value);
      }
    };
    let request;
    try {
      request = http.get(url, { timeout: timeoutMs, headers: { Accept: 'application/json' } }, (response) => {
        let body = '';
        response.setEncoding('utf8');
        response.on('data', (chunk) => {
          if (body.length < 65536) body += chunk;
        });
        response.on('end', () => {
          try {
            finish({ status: response.statusCode, data: JSON.parse(body) });
          } catch {
            finish(null);
          }
        });
      });
    } catch {
      finish(null);
      return;
    }
    request.on('timeout', () => {
      request.destroy();
      finish(null);
    });
    request.on('error', () => finish(null));
  });
}

async function health(base, timeoutMs = 900) {
  const result = await httpJson(`${base.replace(/\/$/, '')}/api/health`, timeoutMs);
  if (result && result.status === 200 && result.data && result.data.service === 'auralis') return result.data;
  return null;
}

function portIsFree(port, host = HOST, timeoutMs = 220) {
  return new Promise((resolve) => {
    const socket = net.connect({ port, host });
    let done = false;
    const finish = (free) => {
      if (done) return;
      done = true;
      socket.destroy();
      resolve(free);
    };
    socket.setTimeout(timeoutMs);
    socket.once('connect', () => finish(false));
    socket.once('timeout', () => finish(true));
    socket.once('error', () => finish(true));
  });
}

function readRuntime(dataDir) {
  try {
    const raw = fs.readFileSync(path.join(dataDir, 'runtime.json'), 'utf8');
    const data = JSON.parse(raw);
    if (data && typeof data.url === 'string') return data;
  } catch {
    // no runtime file yet
  }
  return null;
}

async function findRunning(layout) {
  const candidates = [];
  if (process.env.AURALIS_URL) candidates.push(process.env.AURALIS_URL.replace(/\/$/, ''));
  const runtime = readRuntime(layout.dataDir);
  if (runtime && runtime.url) candidates.push(runtime.url.replace(/\/$/, ''));
  candidates.push(`http://${HOST}:${DEFAULT_PORT}`);
  const unique = [...new Set(candidates)];
  for (const base of unique) {
    const data = await health(base, 800);
    if (data) {
      let pid = null;
      if (runtime && runtime.url && runtime.url.replace(/\/$/, '') === base) pid = runtime.pid || null;
      else if (base === `http://${HOST}:${DEFAULT_PORT}`) {
        const defaultRuntime = readRuntime(layout.dataDir);
        if (defaultRuntime && defaultRuntime.url) pid = defaultRuntime.pid || null;
      }
      return { url: base, owned: false, pid: pid || null, health: data };
    }
  }
  return null;
}

function createLogger(layout) {
  fs.mkdirSync(layout.logsDir, { recursive: true });
  const file = path.join(layout.logsDir, 'engine.log');
  let tail = '';
  return {
    file,
    tail: () => tail,
    write(line) {
      const text = String(line);
      tail = (tail + text).slice(-6000);
      try {
        fs.appendFileSync(file, text, 'utf8');
      } catch {
        // logging must never crash the shell
      }
    },
  };
}

/**
 * @param {object} layout  result of resolveLayout()
 * @param {{isPackaged: boolean, log?: (line: string) => void}} opts
 */
async function startEngine(layout, opts) {
  const running = await findRunning(layout);
  if (running) return running;

  const logger = createLogger(layout);
  logger.write(`\n--- Auralis desktop ${new Date().toISOString()} starting engine ---\n`);

  let port = 0;
  for (let candidate = DEFAULT_PORT; candidate < DEFAULT_PORT + PORT_SCAN; candidate += 1) {
    // eslint-disable-next-line no-await-in-loop
    if (await portIsFree(candidate)) {
      port = candidate;
      break;
    }
  }
  if (!port) throw new Error(`No free port between ${DEFAULT_PORT} and ${DEFAULT_PORT + PORT_SCAN - 1}.`);

  const python = layout.enginePython;
  if (!fs.existsSync(python)) throw new Error(`The bundled engine runtime is missing: ${python}`);

  const args = opts.isPackaged
    ? [layout.engineEntry, '--engine', '--port', String(port)]
    : [
        '-m',
        'uvicorn',
        'app.main:app',
        '--app-dir',
        layout.engineBackend,
        '--host',
        HOST,
        '--port',
        String(port),
        '--log-level',
        'warning',
        '--no-access-log',
      ];

  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  delete env.ELECTRON_NO_ATTACH_CONSOLE;
  fs.mkdirSync(layout.dataDir, { recursive: true });
  env.AURALIS_DATA_DIR = layout.dataDir;
  env.AURALIS_HOST = HOST;
  env.AURALIS_PORT = String(port);
  env.PYTHONUNBUFFERED = '1';
  env.PYTHONIOENCODING = 'utf-8';
  env.PYTHONDONTWRITEBYTECODE = '1';

  const proc = spawn(python, args, {
    cwd: layout.engineBackend,
    env,
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  let exited = null;
  proc.on('exit', (code, signal) => {
    exited = { code, signal };
    logger.write(`--- engine exited code=${code} signal=${signal} ---\n`);
  });
  proc.stdout.on('data', (chunk) => logger.write(chunk.toString('utf8')));
  proc.stderr.on('data', (chunk) => logger.write(chunk.toString('utf8')));
  proc.on('error', (error) => {
    exited = { code: -1, signal: null, error };
    logger.write(`--- engine spawn error: ${error.message} ---\n`);
  });

  const base = `http://${HOST}:${port}`;
  const deadline = Date.now() + 25000;
  while (Date.now() < deadline) {
    if (exited) {
      const detail = logger.tail().trim().split(/\r?\n/).slice(-4).join(' · ');
      throw new Error(`The engine stopped while starting (exit ${exited.code}). ${detail}`);
    }
    // eslint-disable-next-line no-await-in-loop
    const data = await health(base, 700);
    if (data) {
      return { url: base, port, owned: true, pid: proc.pid, proc, health: data, logFile: logger.file };
    }
    // eslint-disable-next-line no-await-in-loop
    await new Promise((resolve) => setTimeout(resolve, 45));
  }

  stopEngineProc(proc);
  throw new Error(`The engine didn't answer on port ${port} within 25 seconds. See ${logger.file}`);
}

function stopEngineProc(proc) {
  if (!proc || proc.exitCode !== null || proc.killed) return;
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/pid', String(proc.pid), '/T', '/F'], { windowsHide: true, timeout: 5000, stdio: 'ignore' });
    } else {
      proc.kill('SIGTERM');
    }
  } catch {
    try {
      proc.kill();
    } catch {
      // already gone
    }
  }
}

function stopEngine(engine) {
  if (!engine || !engine.owned || !engine.proc) return;
  stopEngineProc(engine.proc);
}

module.exports = { startEngine, stopEngine, stopEngineProc, health, findRunning, readRuntime };
