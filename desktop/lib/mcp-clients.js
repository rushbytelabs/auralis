'use strict';

/**
 * MCP client registry — detects OpenCode, Claude Desktop and Cursor configs,
 * reads whether Auralis is registered and writes/removes the `auralis` entry.
 *
 * Pure Node (no Electron imports) so it can be unit-tested from the CLI:
 *   node desktop/lib/mcp-clients.js status
 *   node desktop/lib/mcp-clients.js register opencode
 *   node desktop/lib/mcp-clients.js unregister opencode
 */

const fs = require('fs');
const os = require('os');
const path = require('path');

const CLIENT_IDS = ['opencode', 'claude', 'cursor'];

function resolveRoots(env = process.env, home = os.homedir()) {
  const override = env.AURALIS_CONFIG_HOME; // test seam + portable setups
  if (override) {
    return {
      opencode: path.join(override, 'opencode', 'opencode.json'),
      claude: path.join(override, 'claude', 'claude_desktop_config.json'),
      cursor: path.join(override, 'cursor', 'mcp.json'),
    };
  }
  const appData = env.APPDATA || path.join(home, 'AppData', 'Roaming');
  const localAppData = env.LOCALAPPDATA || path.join(home, 'AppData', 'Local');
  const opencodeDir = env.XDG_CONFIG_HOME
    ? path.join(env.XDG_CONFIG_HOME, 'opencode')
    : path.join(home, '.config', 'opencode');
  return {
    opencode: env.OPENCODE_CONFIG || path.join(opencodeDir, 'opencode.json'),
    claude: env.CLAUDE_CONFIG_DIR
      ? path.join(env.CLAUDE_CONFIG_DIR, 'claude_desktop_config.json')
      : path.join(appData, 'Claude', 'claude_desktop_config.json'),
    cursor: path.join(env.CURSOR_CONFIG_DIR || path.join(home, '.cursor'), 'mcp.json'),
    _opencodeDir: opencodeDir,
    _cursorDir: path.join(home, '.cursor'),
    _claudeDir: path.join(appData, 'Claude'),
    _localAppData: localAppData,
  };
}

const CLIENTS = {
  opencode: { id: 'opencode', label: 'OpenCode', format: 'opencode' },
  claude: { id: 'claude', label: 'Claude Desktop', format: 'mcpServers' },
  cursor: { id: 'cursor', label: 'Cursor', format: 'mcpServers' },
};

function defaultsFor(id, roots) {
  switch (id) {
    case 'opencode':
      return {
        configPath: roots.opencode,
        configDir: roots._opencodeDir || path.dirname(roots.opencode),
        hint: 'Edit ~/.config/opencode/opencode.json (or opencode.jsonc in your project).',
      };
    case 'claude':
      return {
        configPath: roots.claude,
        configDir: roots._claudeDir || path.dirname(roots.claude),
        hint: 'Quit and reopen Claude Desktop after changing MCP servers.',
      };
    case 'cursor':
      return {
        configPath: roots.cursor,
        configDir: roots._cursorDir || path.dirname(roots.cursor),
        hint: 'Reload the Cursor window (Developer: Reload Window) after changing MCP servers.',
      };
    default:
      throw new Error(`Unknown MCP client: ${id}`);
  }
}

function safeReadJson(file) {
  let raw;
  try {
    raw = fs.readFileSync(file, 'utf8');
  } catch (error) {
    if (error && error.code === 'ENOENT') return { exists: false, data: {}, empty: true };
    throw error;
  }
  if (!raw.trim()) return { exists: true, data: {}, empty: true };
  // Tolerate JSONC (comments + trailing commas) the way OpenCode configs allow.
  const stripped = raw
    .replace(/^\uFEFF/, '')
    .replace(/("(?:\\.|[^"\\])*")|\/\/[^\n\r]*|\/\*[\s\S]*?\*\//g, (match, string) => string || '')
    .replace(/("(?:\\.|[^"\\])*")|,(\s*[}\]])/g, (match, string, tail) => string || tail);
  const data = JSON.parse(stripped);
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error('config root is not a JSON object');
  }
  return { exists: true, data, empty: false };
}

function writeJsonAtomic(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const temp = `${file}.auralis-${process.pid}.tmp`;
  fs.writeFileSync(temp, `${JSON.stringify(data, null, 2)}\n`, 'utf8');
  fs.renameSync(temp, file);
}

function entryFor(format, spec) {
  if (format === 'opencode') {
    const entry = {
      type: 'local',
      command: [spec.command, ...spec.args],
      enabled: true,
    };
    if (spec.env && Object.keys(spec.env).length) entry.environment = { ...spec.env };
    return entry;
  }
  const entry = { command: spec.command, args: [...spec.args] };
  if (spec.env && Object.keys(spec.env).length) entry.env = { ...spec.env };
  return entry;
}

function containerOf(format, data) {
  if (format === 'opencode') {
    if (!data.mcp || typeof data.mcp !== 'object') data.mcp = {};
    if (!data.mcp.servers || typeof data.mcp.servers !== 'object') data.mcp.servers = {};
    return data.mcp.servers;
  }
  if (!data.mcpServers || typeof data.mcpServers !== 'object') data.mcpServers = {};
  return data.mcpServers;
}

function readEntry(format, data) {
  if (format === 'opencode') return data.mcp && data.mcp.servers ? data.mcp.servers.auralis : undefined;
  return data.mcpServers ? data.mcpServers.auralis : undefined;
}

function sameEntry(entry, desired) {
  if (!entry || typeof entry !== 'object') return false;
  if (Array.isArray(desired.command)) {
    return (
      entry.type === 'local' &&
      Array.isArray(entry.command) &&
      entry.command.length === desired.command.length &&
      entry.command.every((part, index) => part === desired.command[index])
    );
  }
  return (
    entry.command === desired.command &&
    Array.isArray(entry.args) &&
    entry.args.length === desired.args.length &&
    entry.args.every((part, index) => part === desired.args[index])
  );
}

function normalizedSpec(spec) {
  return {
    command: spec.command,
    args: spec.args || [],
    env: spec.env || {},
  };
}

/**
 * @param {string} id
 * @param {{command: string, args: string[], env?: Record<string,string>}} spec
 * @param {{env?: NodeJS.ProcessEnv, home?: string}} [options]
 */
function listClients(id, spec, options = {}) {
  const roots = resolveRoots(options.env || process.env, options.home || os.homedir());
  const ids = id ? [id] : CLIENT_IDS;
  return ids.map((clientId) => {
    const client = CLIENTS[clientId];
    if (!client) throw new Error(`Unknown MCP client: ${clientId}`);
    const defaults = defaultsFor(clientId, roots);
    const desired = entryFor(client.format, normalizedSpec(spec));
    let exists = false;
    let registered = false;
    let pointsHere = false;
    let detail = '';
    try {
      const parsed = safeReadJson(defaults.configPath);
      exists = fs.existsSync(defaults.configDir);
      const entry = readEntry(client.format, parsed.data);
      registered = Boolean(entry);
      pointsHere = sameEntry(entry, desired);
      if (registered && pointsHere) detail = `Connected to this Auralis install. ${defaults.hint}`;
      else if (registered) detail = `An "auralis" entry exists but points to a different install. ${defaults.hint}`;
      else if (exists) detail = `${client.label} found. One click adds Auralis as a local MCP server.`;
      else detail = `${client.label} doesn't look installed on this PC. You can still pre-register it.`;
    } catch (error) {
      detail = `Couldn't read ${defaults.configPath}: ${error.message}`;
    }
    return {
      id: client.id,
      label: client.label,
      configPath: defaults.configPath,
      detected: exists,
      registered,
      pointsHere,
      detail,
    };
  });
}

function registerClient(id, spec, options = {}) {
  const client = CLIENTS[id];
  if (!client) return { ok: false, message: `Unknown MCP client: ${id}` };
  const roots = resolveRoots(options.env || process.env, options.home || os.homedir());
  const defaults = defaultsFor(id, roots);
  try {
    const parsed = safeReadJson(defaults.configPath);
    const data = parsed.data;
    const container = containerOf(client.format, data);
    container.auralis = entryFor(client.format, normalizedSpec(spec));
    writeJsonAtomic(defaults.configPath, data);
    return {
      ok: true,
      message: `Auralis connected to ${client.label}. Restart ${client.label} to pick up the server.`,
      configPath: defaults.configPath,
    };
  } catch (error) {
    return {
      ok: false,
      message: `Couldn't update ${client.label}: ${error.message}`,
      configPath: defaults.configPath,
    };
  }
}

function unregisterClient(id, _spec, options = {}) {
  const client = CLIENTS[id];
  if (!client) return { ok: false, message: `Unknown MCP client: ${id}` };
  const roots = resolveRoots(options.env || process.env, options.home || os.homedir());
  const defaults = defaultsFor(id, roots);
  try {
    const parsed = safeReadJson(defaults.configPath);
    if (!parsed.exists) return { ok: true, message: `${client.label} has no Auralis entry to remove.` };
    const container = client.format === 'opencode' ? parsed.data.mcp && parsed.data.mcp.servers : parsed.data.mcpServers;
    if (!container || !Object.prototype.hasOwnProperty.call(container, 'auralis')) {
      return { ok: true, message: `${client.label} has no Auralis entry to remove.` };
    }
    delete container.auralis;
    writeJsonAtomic(defaults.configPath, parsed.data);
    return { ok: true, message: `Auralis disconnected from ${client.label}. Restart ${client.label} to apply.` };
  } catch (error) {
    return { ok: false, message: `Couldn't update ${client.label}: ${error.message}` };
  }
}

module.exports = {
  CLIENT_IDS,
  CLIENTS,
  resolveRoots,
  listClients,
  registerClient,
  unregisterClient,
};
