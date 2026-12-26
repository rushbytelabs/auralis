'use strict';

const {
  app,
  BrowserWindow,
  Menu,
  clipboard,
  dialog,
  ipcMain,
  screen,
  session,
  shell,
} = require('electron');
const fs = require('fs');
const path = require('path');
const { resolveLayout } = require('./lib/layout');
const { startEngine, stopEngine } = require('./lib/engine');
const mcpClients = require('./lib/mcp-clients');

const APP_ID = 'com.auralis.studio';
const APP_TITLE = 'Auralis — AI Voice Studio';
const SPLASH_SIZE = { width: 460, height: 330 };

const argv = process.argv.slice(1);

// When Auralis is started from an Electron-hosted terminal (VS Code, OpenCode,
// etc.) the terminal's crashpad pipe is inherited. That pipe belongs to another
// app, so Chromium's crashpad falls back to dropping a debug.log next to the
// executable. Drop the stale variable; Auralis does not share a crash reporter.
delete process.env.CHROME_CRASHPAD_PIPE_NAME;

// ---------------------------------------------------------------------------
// Layout + headless CLI (MCP registration from scripts / installer)
// ---------------------------------------------------------------------------

function currentLayout() {
  return resolveLayout({
    isPackaged: app.isPackaged,
    resourcesPath: process.resourcesPath,
    appDir: __dirname,
    env: process.env,
  });
}

function runCli() {
  const mode = argv.find((arg) => arg.startsWith('--mcp-'));
  if (!mode) return false;
  const layout = currentLayout();
  const spec = { command: layout.mcp.command, args: layout.mcp.args, env: layout.mcp.env };
  const id = argv[argv.indexOf(mode) + 1];
  let output;
  let code = 0;
  try {
    if (mode === '--mcp-status') {
      output = { ok: true, clients: mcpClients.listClients(undefined, spec) };
    } else if (mode === '--mcp-register' && mcpClients.CLIENT_IDS.includes(id)) {
      output = mcpClients.registerClient(id, spec);
      if (!output.ok) code = 1;
    } else if (mode === '--mcp-unregister' && mcpClients.CLIENT_IDS.includes(id)) {
      output = mcpClients.unregisterClient(id, spec);
      if (!output.ok) code = 1;
    } else {
      output = { ok: false, message: `Usage: Auralis.exe --mcp-status | --mcp-register <${mcpClients.CLIENT_IDS.join('|')}> | --mcp-unregister <id>` };
      code = 2;
    }
  } catch (error) {
    output = { ok: false, message: error && error.message ? error.message : String(error) };
    code = 1;
  }
  process.stdout.write(`${JSON.stringify(output, null, 2)}\n`);
  app.exit(code);
  return true;
}

const cliMode = argv.some((arg) => arg.startsWith('--mcp-'));
if (cliMode) runCli();

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

let layout = null;
let splashWindow = null;
let mainWindow = null;
let engine = null; // { url, owned, pid, proc }
let booting = false;
let quitting = false;
let splashStatusTimer = null;

if (!cliMode) {
  const gotLock = app.requestSingleInstanceLock();
  if (!gotLock) {
    app.quit();
  }
  app.setAppUserModelId(APP_ID);
}

// ---------------------------------------------------------------------------
// Window state persistence
// ---------------------------------------------------------------------------

function stateFile() {
  return path.join(app.getPath('userData'), 'window-state.json');
}

function loadWindowState() {
  const fallback = { width: 1440, height: 900, maximized: false, x: undefined, y: undefined };
  let saved;
  try {
    saved = JSON.parse(fs.readFileSync(stateFile(), 'utf8'));
  } catch {
    return fallback;
  }
  if (!saved || typeof saved !== 'object') return fallback;
  const width = Math.max(1080, Math.min(6000, Number(saved.width) || fallback.width));
  const height = Math.max(680, Math.min(4000, Number(saved.height) || fallback.height));
  const state = { width, height, maximized: Boolean(saved.maximized), x: undefined, y: undefined };
  if (Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
    const bounds = { x: saved.x, y: saved.y, width, height };
    const display = screen.getDisplayMatching(bounds);
    const area = display.workArea;
    const visible =
      saved.x < area.x + area.width - 80 &&
      saved.x + width > area.x + 80 &&
      saved.y >= area.y - 8 &&
      saved.y < area.y + area.height - 60;
    if (visible) {
      state.x = Math.round(saved.x);
      state.y = Math.round(saved.y);
    }
  }
  return state;
}

function saveWindowState() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  try {
    const bounds = mainWindow.getNormalBounds();
    const data = {
      x: bounds.x,
      y: bounds.y,
      width: bounds.width,
      height: bounds.height,
      maximized: mainWindow.isMaximized(),
    };
    fs.mkdirSync(path.dirname(stateFile()), { recursive: true });
    fs.writeFileSync(stateFile(), JSON.stringify(data), 'utf8');
  } catch {
    // window state is best-effort
  }
}

// ---------------------------------------------------------------------------
// Splash
// ---------------------------------------------------------------------------

function splashStatus(state, message) {
  if (!splashWindow || splashWindow.isDestroyed()) return;
  splashWindow.webContents.send('splash:status', { state, message });
}

function createSplash() {
  splashWindow = new BrowserWindow({
    width: SPLASH_SIZE.width,
    height: SPLASH_SIZE.height,
    frame: false,
    resizable: false,
    movable: true,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    skipTaskbar: false,
    show: true,
    center: true,
    backgroundColor: '#07080a',
    title: APP_TITLE,
    icon: path.join(__dirname, 'build', 'icon.ico'),
    webPreferences: {
      preload: path.join(__dirname, 'splash-preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
      devTools: false,
    },
  });
  splashWindow.on('closed', () => {
    splashWindow = null;
  });
  splashWindow.loadFile(path.join(__dirname, 'splash.html'));
}

function closeSplash() {
  if (splashStatusTimer) {
    clearInterval(splashStatusTimer);
    splashStatusTimer = null;
  }
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.close();
  }
  splashWindow = null;
}

// ---------------------------------------------------------------------------
// Main window
// ---------------------------------------------------------------------------

let saveTimer = null;
function scheduleSave() {
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = setTimeout(saveWindowState, 350);
}

function engineOrigin() {
  if (!engine || !engine.url) return null;
  try {
    return new URL(engine.url).origin;
  } catch {
    return null;
  }
}

function isEngineUrl(target) {
  const origin = engineOrigin();
  if (!origin) return false;
  try {
    return new URL(target).origin === origin;
  } catch {
    return false;
  }
}

function createMainWindow(url) {
  return new Promise((resolve, reject) => {
    const state = loadWindowState();
    const win = new BrowserWindow({
      width: state.width,
      height: state.height,
      x: state.x,
      y: state.y,
      minWidth: 1080,
      minHeight: 680,
      show: false,
      backgroundColor: '#07080a',
      title: APP_TITLE,
      icon: path.join(__dirname, 'build', 'icon.ico'),
      autoHideMenuBar: true,
      webPreferences: {
        preload: path.join(__dirname, 'preload.js'),
        contextIsolation: true,
        nodeIntegration: false,
        sandbox: true,
        webSecurity: true,
        spellcheck: false,
        backgroundThrottling: false,
        devTools: !app.isPackaged,
      },
    });
    mainWindow = win;
    let shown = false;

    win.once('ready-to-show', () => {
      if (win.isDestroyed()) return;
      if (state.maximized) win.maximize();
      shown = true;
      win.show();
      win.focus();
      if (splashWindow) {
        // Let the first studio frame paint before retiring the splash.
        setTimeout(closeSplash, 60);
      }
      resolve();
    });

    win.on('resize', scheduleSave);
    win.on('move', scheduleSave);
    win.on('maximize', scheduleSave);
    win.on('unmaximize', scheduleSave);
    win.on('close', saveWindowState);
    win.on('closed', () => {
      if (mainWindow === win) mainWindow = null;
    });

    win.webContents.setWindowOpenHandler(({ url: target }) => {
      if (/^https?:\/\//i.test(target) && !isEngineUrl(target)) shell.openExternal(target);
      return { action: 'deny' };
    });

    win.webContents.on('will-navigate', (event, target) => {
      if (isEngineUrl(target)) return;
      event.preventDefault();
      if (/^https?:\/\//i.test(target)) shell.openExternal(target);
    });

    win.webContents.on('before-input-event', (event, input) => {
      if (input.type !== 'keyDown') return;
      const key = input.key;
      const ctrl = input.control || input.meta;
      if (key === 'F12' && !app.isPackaged) {
        win.webContents.toggleDevTools();
        event.preventDefault();
      } else if (key === 'F5' || (ctrl && key === 'r')) {
        win.webContents.reload();
        event.preventDefault();
      } else if (key === 'F11') {
        win.setFullScreen(!win.isFullScreen());
        event.preventDefault();
      }
    });

    win.webContents.on('did-fail-load', (_event, code, description, validatedUrl, isMainFrame) => {
      if (!isMainFrame || code === -3) return;
      if (!shown) {
        reject(new Error(`The studio interface failed to load (${description || code}).`));
      } else if (mainWindow && !mainWindow.isDestroyed()) {
        dialog.showMessageBox(mainWindow, {
          type: 'error',
          title: 'Auralis',
          message: "The studio couldn't reach its local engine.",
          detail: `${description || code}\n\n${validatedUrl || ''}\n\nUse Reload (F5) to try again.`,
        });
      }
    });

    win.loadURL(url).catch((error) => {
      if (!shown) reject(error);
    });
  });
}

function showMainWindow() {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

// ---------------------------------------------------------------------------
// Boot sequence
// ---------------------------------------------------------------------------

async function boot() {
  if (booting) return;
  booting = true;
  if (splashWindow && !splashWindow.isDestroyed()) splashStatus('starting', 'Starting the studio…');
  if (splashStatusTimer) clearInterval(splashStatusTimer);
  splashStatusTimer = setInterval(() => {
    if (booting) splashStatus('busy', 'Waking the voice engine…');
  }, 260);

  try {
    const started = await startEngine(layout, { isPackaged: app.isPackaged });
    engine = started;
    if (booting) splashStatus('busy', 'Opening your studio…');
    if (mainWindow && !mainWindow.isDestroyed()) {
      await mainWindow.loadURL(started.url);
    } else {
      await createMainWindow(started.url);
    }
    booting = false;
    if (splashStatusTimer) {
      clearInterval(splashStatusTimer);
      splashStatusTimer = null;
    }
  } catch (error) {
    booting = false;
    if (splashStatusTimer) {
      clearInterval(splashStatusTimer);
      splashStatusTimer = null;
    }
    const detail = error && error.message ? error.message : String(error);
    if (splashWindow && !splashWindow.isDestroyed()) splashStatus('error', detail);
  }
}

// ---------------------------------------------------------------------------
// Menu
// ---------------------------------------------------------------------------

function buildMenu() {
  const template = [
    {
      label: 'Auralis',
      submenu: [
        {
          label: 'About Auralis',
          click: () => {
            dialog.showMessageBox(mainWindow || undefined, {
              type: 'info',
              title: 'About Auralis',
              message: 'Auralis — AI Voice Studio',
              detail: [
                `Version ${app.getVersion()}`,
                '',
                'Studio-mastered text-to-speech with 14 directed voice templates, 300+ neural voices and a built-in MCP server.',
                '',
                `Engine: ${engine ? engine.url : 'not running'}`,
                `Data: ${layout ? layout.dataDir : ''}`,
                `Electron ${process.versions.electron} · Chromium ${process.versions.chrome}`,
              ].join('\n'),
              icon: nativeIcon(),
              noLink: true,
              buttons: ['OK'],
            });
          },
        },
        { type: 'separator' },
        { label: 'Open Data Folder', click: () => shell.openPath(layout.dataDir) },
        { label: 'Open Logs Folder', click: () => shell.openPath(layout.logsDir) },
        { label: 'Open Studio in Browser', click: () => engine && shell.openExternal(engine.url) },
        { type: 'separator' },
        { label: 'Quit Auralis', accelerator: 'Alt+F4', click: () => app.quit() },
      ],
    },
    {
      label: 'View',
      submenu: [
        { label: 'Reload', accelerator: 'F5', click: () => mainWindow && mainWindow.webContents.reload() },
        { label: 'Toggle Full Screen', accelerator: 'F11', click: () => mainWindow && mainWindow.setFullScreen(!mainWindow.isFullScreen()) },
        ...(!app.isPackaged
          ? [
              { type: 'separator' },
              { role: 'toggleDevTools', label: 'Toggle Developer Tools', accelerator: 'F12' },
            ]
          : []),
      ],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'Connect AI Agents (MCP)…',
          click: () => mainWindow && mainWindow.webContents.send('auralis:menu', 'connect'),
        },
        { label: 'Open Logs Folder', click: () => shell.openPath(layout.logsDir) },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

let cachedIcon = null;
function nativeIcon() {
  if (!cachedIcon) cachedIcon = path.join(__dirname, 'build', 'icon.png');
  return cachedIcon;
}

// ---------------------------------------------------------------------------
// IPC
// ---------------------------------------------------------------------------

function infoPayload() {
  return {
    appName: 'Auralis',
    appVersion: app.getVersion(),
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
    platform: process.platform,
    arch: process.arch,
    isPackaged: app.isPackaged,
    engineUrl: engine ? engine.url : '',
    engineOwned: Boolean(engine && engine.owned),
    enginePid: engine ? engine.pid || null : null,
    dataDir: layout.dataDir,
    logsDir: layout.logsDir,
    mcp: layout.mcp,
  };
}

function mcpSpec() {
  return { command: layout.mcp.command, args: layout.mcp.args, env: layout.mcp.env };
}

function registerIpc() {
  ipcMain.handle('auralis:info', () => infoPayload());

  ipcMain.handle('auralis:open-folder', async (_event, kind) => {
    const targets = {
      data: layout.dataDir,
      logs: layout.logsDir,
      app: app.isPackaged ? path.dirname(app.getPath('exe')) : layout.workspaceRoot,
    };
    const target = targets[kind] || targets.data;
    try {
      fs.mkdirSync(target, { recursive: true });
    } catch {
      // openPath will report the failure
    }
    const error = await shell.openPath(target);
    return !error;
  });

  ipcMain.handle('auralis:open-external', async (_event, target) => {
    if (typeof target === 'string' && /^https?:\/\//i.test(target)) {
      await shell.openExternal(target);
      return true;
    }
    return false;
  });

  ipcMain.handle('auralis:copy', (_event, text) => {
    clipboard.writeText(typeof text === 'string' ? text : '');
    return true;
  });

  ipcMain.handle('auralis:mcp-clients', () => mcpClients.listClients(undefined, mcpSpec()));

  ipcMain.handle('auralis:mcp-register', (_event, id) => mcpClients.registerClient(id, mcpSpec()));

  ipcMain.handle('auralis:mcp-unregister', (_event, id) => mcpClients.unregisterClient(id, mcpSpec()));
}

// ---------------------------------------------------------------------------
// App lifecycle
// ---------------------------------------------------------------------------

if (!cliMode) {
  app.on('second-instance', () => {
    if (mainWindow) showMainWindow();
    else if (splashWindow && !splashWindow.isDestroyed()) splashWindow.focus();
  });

  app.whenReady().then(() => {
    layout = currentLayout();
    try {
      fs.mkdirSync(layout.dataDir, { recursive: true });
      fs.mkdirSync(layout.logsDir, { recursive: true });
    } catch {
      // best effort
    }

    session.defaultSession.setPermissionRequestHandler((_webContents, permission, callback) => {
      callback(permission === 'clipboard-sanitized-write');
    });
    session.defaultSession.setPermissionCheckHandler((_webContents, permission) => permission === 'clipboard-sanitized-write');

    registerIpc();
    buildMenu();

    ipcMain.on('splash:retry', () => {
      void boot();
    });
    ipcMain.on('splash:open-logs', () => {
      shell.openPath(layout.logsDir);
    });
    ipcMain.on('splash:quit', () => {
      app.quit();
    });

    createSplash();
    void boot();
  });

  app.on('window-all-closed', () => {
    if (quitting) return;
    quitting = true;
    app.quit();
  });

  app.on('before-quit', () => {
    quitting = true;
    saveWindowState();
  });

  app.on('will-quit', () => {
    if (engine && engine.owned) {
      stopEngine(engine);
      engine = null;
    }
  });
}
