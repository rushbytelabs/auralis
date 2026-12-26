import { memo } from 'react';
import { AudioLines, ChevronRight, LibraryBig, MicVocal, Plug, Radio, Waves } from 'lucide-react';
import { BrandMark } from './BrandMark';
import { formatClock } from '../lib/studio';
import type { Generation, View } from '../types';

interface SidebarProps {
  view: View;
  onNavigate: (view: View) => void;
  recent: Generation[];
  libraryCount: number;
  onOpenRecent: (generation: Generation) => void;
  onOpenConnect: () => void;
  voiceCount: number | null;
}

const NAV: { id: View; label: string; icon: typeof MicVocal }[] = [
  { id: 'studio', label: 'Studio', icon: MicVocal },
  { id: 'library', label: 'Library', icon: LibraryBig },
  { id: 'voices', label: 'Voices', icon: AudioLines },
];

export const Sidebar = memo(function Sidebar({
  view,
  onNavigate,
  recent,
  libraryCount,
  onOpenRecent,
  onOpenConnect,
  voiceCount,
}: SidebarProps) {
  return (
    <aside className="sidebar">
      <button type="button" className="brand" onClick={() => onNavigate('studio')} aria-label="Auralis Studio home">
        <BrandMark size={34} />
        <span className="brand-wordmark">auralis</span>
        <span className="brand-badge">STUDIO</span>
      </button>

      <nav className="side-nav" aria-label="Primary">
        <p className="nav-label">Workspace</p>
        {NAV.map((item) => {
          const Icon = item.icon;
          const active = view === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${active ? 'is-active' : ''}`}
              onClick={() => onNavigate(item.id)}
              aria-current={active ? 'page' : undefined}
            >
              <Icon size={18} strokeWidth={1.9} />
              <span className="nav-item-label">{item.label}</span>
              {item.id === 'library' && libraryCount > 0 && <span className="nav-count">{libraryCount}</span>}
              {active && <span className="nav-active-dot" aria-hidden="true" />}
            </button>
          );
        })}
      </nav>

      <div className="side-recent">
        <p className="nav-label">Recent renders</p>
        {recent.length === 0 ? (
          <p className="side-recent-empty">Nothing here yet. Your first render will appear in this list.</p>
        ) : (
          <ul className="recent-list">
            {recent.map((item) => (
              <li key={item.id}>
                <button type="button" className="recent-item" onClick={() => onOpenRecent(item)} title={`Open “${item.title}” in the studio`}>
                  <span
                    className="recent-orb"
                    style={{ background: `linear-gradient(140deg, ${item.voice.colors[0]}, ${item.voice.colors[1]})` }}
                    aria-hidden="true"
                  >
                    {item.voice.monogram}
                  </span>
                  <span className="recent-text">
                    <span className="recent-title">{item.title}</span>
                    <span className="recent-meta">
                      {item.voice.name} · {formatClock(item.duration)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="side-foot">
        <button
          type="button"
          className="side-connect"
          onClick={onOpenConnect}
          title="Connect Auralis to OpenCode, Claude Desktop or Cursor over MCP"
        >
          <span className="side-connect-icon">
            <Plug size={15} />
          </span>
          <span className="side-connect-text">
            <strong>Connect AI</strong>
            <span>MCP server · desktop tools</span>
          </span>
          <ChevronRight size={14} className="side-connect-chev" aria-hidden="true" />
        </button>
        <div className="engine-card">
          <span className="engine-icon">
            <Radio size={16} />
          </span>
          <span className="engine-text">
            <strong>AI Voice Studio</strong>
            <span>
              <i className="engine-dot" aria-hidden="true" />
              {voiceCount && voiceCount > 20 ? `${voiceCount} voices online` : 'Voice engine online'}
            </span>
          </span>
          <Waves size={18} className="engine-waves" aria-hidden="true" />
        </div>
        <p className="side-version">v1.0.0 · Saved locally on this device</p>
      </div>
    </aside>
  );
});
