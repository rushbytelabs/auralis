/**
 * Bridge to the Auralis desktop shell (Electron preload → `window.auralis`).
 * Every call has a safe browser fallback so the same UI also works when the
 * studio is opened at http://127.0.0.1:8000 from a regular browser.
 */

export type McpClientId = 'opencode' | 'claude' | 'cursor';

export interface DesktopInfo {
  appName: string;
  appVersion: string;
  electron: string;
  chrome: string;
  node: string;
  platform: string;
  arch: string;
  isPackaged: boolean;
  engineUrl: string;
  engineOwned: boolean;
  enginePid: number | null;
  dataDir: string;
  logsDir: string;
  mcp: {
    command: string;
    args: string[];
    env: Record<string, string>;
  };
}

export interface McpClient {
  id: McpClientId;
  label: string;
  configPath: string;
  detected: boolean;
  registered: boolean;
  pointsHere: boolean;
  detail: string;
}

export interface McpMutationResult {
  ok: boolean;
  message: string;
}

interface AuralisBridge {
  info(): Promise<DesktopInfo>;
  openFolder(kind: 'data' | 'logs' | 'app'): Promise<boolean>;
  openExternal(url: string): Promise<void>;
  mcpClients(): Promise<McpClient[]>;
  registerMcp(id: McpClientId): Promise<McpMutationResult>;
  unregisterMcp(id: McpClientId): Promise<McpMutationResult>;
  copy(text: string): Promise<void>;
}

declare global {
  interface Window {
    auralis?: AuralisBridge;
  }
}

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && Boolean(window.auralis);
}

const APP_VERSION = '1.0.0';

export const MCP_TOOLS: { name: string; blurb: string }[] = [
  { name: 'list_voice_templates', blurb: '14 directed templates' },
  { name: 'list_presets', blurb: 'Ready-made direction presets' },
  { name: 'list_voices', blurb: 'Search 300+ neural voices' },
  { name: 'preview_voice', blurb: 'Quick audition clip' },
  { name: 'generate_voice', blurb: 'Studio-mastered render' },
  { name: 'regenerate', blurb: 'New take, same settings' },
  { name: 'get_generation', blurb: 'One saved render' },
  { name: 'list_generations', blurb: 'Recent library' },
  { name: 'delete_generation', blurb: 'Remove a render' },
  { name: 'studio_status', blurb: 'Engine health check' },
];

export function browserConfigSnippet(): string {
  return JSON.stringify(
    {
      mcp: {
        servers: {
          auralis: {
            type: 'local',
            command: ['<Auralis install>\\resources\\engine\\python.exe', '<Auralis install>\\resources\\engine\\backend\\run_mcp.py'],
            enabled: true,
          },
        },
      },
    },
    null,
    2,
  );
}

export function configSnippet(info: DesktopInfo): string {
  return JSON.stringify(
    {
      mcp: {
        servers: {
          auralis: {
            type: 'local',
            command: [info.mcp.command, ...info.mcp.args],
            enabled: true,
          },
        },
      },
    },
    null,
    2,
  );
}

export function claudeSnippet(info: DesktopInfo): string {
  return JSON.stringify(
    {
      mcpServers: {
        auralis: {
          command: info.mcp.command,
          args: info.mcp.args,
        },
      },
    },
    null,
    2,
  );
}

async function copyWithFallback(text: string): Promise<void> {
  const bridge = window.auralis;
  if (bridge) {
    await bridge.copy(text);
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  }
}

export const desktop = {
  isDesktop,

  async info(): Promise<DesktopInfo | null> {
    const bridge = window.auralis;
    if (!bridge) return null;
    try {
      return await bridge.info();
    } catch {
      return null;
    }
  },

  async mcpClients(): Promise<McpClient[]> {
    const bridge = window.auralis;
    if (!bridge) return [];
    try {
      return await bridge.mcpClients();
    } catch {
      return [];
    }
  },

  async registerMcp(id: McpClientId): Promise<McpMutationResult> {
    const bridge = window.auralis;
    if (!bridge) return { ok: false, message: 'One-click registration is available in the Auralis desktop app.' };
    try {
      return await bridge.registerMcp(id);
    } catch (error) {
      return { ok: false, message: error instanceof Error ? error.message : 'Registration failed.' };
    }
  },

  async unregisterMcp(id: McpClientId): Promise<McpMutationResult> {
    const bridge = window.auralis;
    if (!bridge) return { ok: false, message: 'One-click removal is available in the Auralis desktop app.' };
    try {
      return await bridge.unregisterMcp(id);
    } catch (error) {
      return { ok: false, message: error instanceof Error ? error.message : 'Could not update the config.' };
    }
  },

  async openFolder(kind: 'data' | 'logs' | 'app'): Promise<boolean> {
    const bridge = window.auralis;
    if (!bridge) return false;
    try {
      return await bridge.openFolder(kind);
    } catch {
      return false;
    }
  },

  async openExternal(url: string): Promise<void> {
    const bridge = window.auralis;
    if (bridge) {
      await bridge.openExternal(url);
      return;
    }
    window.open(url, '_blank', 'noopener,noreferrer');
  },

  async copy(text: string): Promise<void> {
    await copyWithFallback(text);
  },
};

export const APP_VERSION_FALLBACK = APP_VERSION;
