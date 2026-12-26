import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Check,
  Copy,
  ExternalLink,
  FolderOpen,
  Plug,
  RefreshCw,
  ShieldCheck,
  SquareTerminal,
  Unplug,
} from 'lucide-react';
import { BrandMark } from './BrandMark';
import {
  APP_VERSION_FALLBACK,
  MCP_TOOLS,
  browserConfigSnippet,
  configSnippet,
  desktop,
  type DesktopInfo,
  type McpClient,
  type McpClientId,
} from '../lib/desktop';
import type { ToastKind } from '../types';

interface ConnectPanelProps {
  notify: (message: string, kind?: ToastKind) => void;
}

type BusyState = { id: McpClientId; action: 'register' | 'unregister' } | null;

export function ConnectPanel({ notify }: ConnectPanelProps) {
  const [info, setInfo] = useState<DesktopInfo | null>(null);
  const [clients, setClients] = useState<McpClient[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<BusyState>(null);
  const [copied, setCopied] = useState<'config' | 'claude' | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    const [nextInfo, nextClients] = await Promise.all([desktop.info(), desktop.mcpClients()]);
    setInfo(nextInfo);
    setClients(nextClients);
    setLoading(false);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const snippet = useMemo(() => (info ? configSnippet(info) : browserConfigSnippet()), [info]);
  const version = info?.appVersion ? `v${info.appVersion}` : `v${APP_VERSION_FALLBACK}`;

  const handleCopy = useCallback(
    async (text: string, key: 'config' | 'claude') => {
      try {
        await desktop.copy(text);
        setCopied(key);
        window.setTimeout(() => setCopied((current) => (current === key ? null : current)), 1800);
        notify(key === 'config' ? 'MCP config copied to clipboard.' : 'Claude Desktop config copied.', 'success');
      } catch {
        notify("Couldn't access the clipboard. Select the text and copy it manually.", 'error');
      }
    },
    [notify],
  );

  const handleRegister = useCallback(
    async (client: McpClient) => {
      setBusy({ id: client.id, action: 'register' });
      const result = await desktop.registerMcp(client.id);
      await refresh();
      setBusy(null);
      notify(result.message, result.ok ? 'success' : 'error');
    },
    [notify, refresh],
  );

  const handleUnregister = useCallback(
    async (client: McpClient) => {
      setBusy({ id: client.id, action: 'unregister' });
      const result = await desktop.unregisterMcp(client.id);
      await refresh();
      setBusy(null);
      notify(result.message, result.ok ? 'success' : 'error');
    },
    [notify, refresh],
  );

  const openFolder = useCallback(
    async (kind: 'data' | 'logs') => {
      const ok = await desktop.openFolder(kind);
      if (!ok) notify("That folder isn't available here.", 'info');
    },
    [notify],
  );

  const isDesktop = Boolean(info);

  return (
    <div className="connect-panel">
      <div className="connect-hero">
        <BrandMark size={46} />
        <div className="connect-hero-copy">
          <div className="connect-hero-title">
            <strong>Auralis</strong>
            <span className="connect-version">{version}</span>
            <span className="connect-channel">{isDesktop ? 'Desktop app' : 'Web studio'}</span>
          </div>
          <p>AI Voice Studio · local engine, studio mastering, private library</p>
        </div>
        {isDesktop && (
          <div className="connect-engine-pill" title={info?.engineUrl}>
            <i className="engine-dot" aria-hidden="true" />
            {info?.engineOwned ? 'Engine running' : 'Connected'}
          </div>
        )}
      </div>

      {isDesktop && info && (
        <div className="connect-actions">
          <button type="button" className="btn-secondary connect-action" onClick={() => void openFolder('data')}>
            <FolderOpen size={15} /> Data folder
          </button>
          <button type="button" className="btn-secondary connect-action" onClick={() => void openFolder('logs')} title={info.logsDir}>
            <SquareTerminal size={15} /> Logs
          </button>
          <span className="connect-meta" title={info.dataDir}>
            {info.engineUrl.replace(/^https?:\/\//, '')} · {info.enginePid ? `pid ${info.enginePid}` : 'external engine'}
          </span>
        </div>
      )}

      <section className="connect-section">
        <div className="connect-section-head">
          <div>
            <h3>
              <Plug size={15} /> Model Context Protocol
            </h3>
            <p>
              Let AI agents in OpenCode, Claude Desktop or Cursor speak through Auralis. The bundled MCP server shares this
              library, reuses the running engine and starts one automatically if it isn&apos;t open.
            </p>
          </div>
        </div>

        <div className="connect-tools" aria-label="MCP tools">
          {MCP_TOOLS.map((tool) => (
            <span key={tool.name} className="connect-tool" title={tool.blurb}>
              <code>{tool.name}</code>
              <em>{tool.blurb}</em>
            </span>
          ))}
        </div>

        <div className="connect-snippet">
          <div className="connect-snippet-head">
            <span>
              <SquareTerminal size={13} /> MCP config
            </span>
            <button
              type="button"
              className="connect-copy"
              onClick={() => void handleCopy(snippet, 'config')}
              aria-label="Copy MCP config"
            >
              {copied === 'config' ? <Check size={13} /> : <Copy size={13} />}
              {copied === 'config' ? 'Copied' : 'Copy JSON'}
            </button>
          </div>
          <pre>{snippet}</pre>
        </div>
      </section>

      <section className="connect-section">
        <div className="connect-section-head">
          <div>
            <h3>
              <ExternalLink size={15} /> MCP clients
            </h3>
            <p>
              {isDesktop
                ? 'One click writes the `auralis` entry into the client config without touching anything else. Restart the client after changes.'
                : 'Install the Auralis desktop app to register clients automatically, or add the entry above to your client config by hand.'}
            </p>
          </div>
          {isDesktop && (
            <button type="button" className="connect-refresh" onClick={() => void refresh()} disabled={loading} title="Rescan configs">
              <RefreshCw size={14} className={loading ? 'spin' : ''} /> Rescan
            </button>
          )}
        </div>

        {isDesktop ? (
          <ul className="connect-clients">
            {clients.map((client) => {
              const isBusy = busy?.id === client.id;
              const canRegister = client.detected || client.registered;
              return (
                <li key={client.id} className="connect-client">
                  <div className="connect-client-main">
                    <div className="connect-client-title">
                      <strong>{client.label}</strong>
                      {client.registered && client.pointsHere && (
                        <span className="connect-tag connect-tag-ok">
                          <Check size={11} /> Connected
                        </span>
                      )}
                      {client.registered && !client.pointsHere && (
                        <span className="connect-tag connect-tag-warn">Points elsewhere</span>
                      )}
                      {!client.registered && client.detected && <span className="connect-tag">Detected</span>}
                      {!client.registered && !client.detected && <span className="connect-tag connect-tag-muted">Not detected</span>}
                    </div>
                    <p>{client.detail}</p>
                    <code className="connect-path">{client.configPath}</code>
                  </div>
                  <div className="connect-client-actions">
                    {client.registered ? (
                      <>
                        {!client.pointsHere && (
                          <button
                            type="button"
                            className="btn-primary connect-btn"
                            onClick={() => void handleRegister(client)}
                            disabled={isBusy || loading}
                          >
                            {isBusy && busy?.action === 'register' ? 'Writing…' : 'Use this install'}
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-quiet connect-btn-quiet"
                          onClick={() => void handleUnregister(client)}
                          disabled={isBusy || loading}
                          title="Remove the auralis entry from this client's config"
                        >
                          <Unplug size={13} /> {isBusy && busy?.action === 'unregister' ? 'Removing…' : 'Disconnect'}
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="btn-primary connect-btn"
                        onClick={() => void handleRegister(client)}
                        disabled={isBusy || loading}
                        title={canRegister ? 'Add Auralis to this client' : 'Config folder not found — the file will be created'}
                      >
                        {isBusy ? 'Writing…' : 'Connect'}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="connect-browser-note">
            <Plug size={15} />
            <span>
              Open this panel inside the Auralis desktop app for one-click registration, folder shortcuts and engine controls.
            </span>
          </div>
        )}
      </section>

      <footer className="connect-foot">
        <ShieldCheck size={15} />
        <span>
          Everything runs on this device. Scripts, renders and library data stay in your local Auralis data folder.
        </span>
      </footer>
    </div>
  );
}
