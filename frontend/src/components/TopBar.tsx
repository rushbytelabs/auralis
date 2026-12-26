import { LoaderCircle, Plus } from 'lucide-react';

interface TopBarProps {
  title: string;
  onTitleChange: (title: string) => void;
  onNewProject: () => void;
  generating: boolean;
}

export function TopBar({ title, onTitleChange, onNewProject, generating }: TopBarProps) {
  const widthCh = Math.min(50, Math.max(14, title.length + 3));
  return (
    <header className="topbar">
      <div className="topbar-title">
        <span className="topbar-kicker">Studio</span>
        <span className="topbar-slash" aria-hidden="true">
          /
        </span>
        <input
          className="project-title"
          value={title}
          onChange={(event) => onTitleChange(event.target.value)}
          aria-label="Project title"
          placeholder="Untitled narration"
          maxLength={120}
          spellCheck={false}
          style={{ width: `${widthCh}ch` }}
          title="Click to rename this project"
        />
      </div>

      <div className="topbar-actions">
        <button
          type="button"
          className="btn-quiet"
          onClick={onNewProject}
          disabled={generating}
          title={generating ? 'Rendering in progress — finish this take first' : 'Start a fresh project'}
        >
          <Plus size={16} />
          <span className="new-label-full">New project</span>
          <span className="new-label-short">New</span>
        </button>
        <div className={`status-pill ${generating ? 'is-busy' : ''}`} role="status">
          {generating ? <LoaderCircle size={13} className="spin" /> : <span className="status-dot" aria-hidden="true" />}
          <span>Neural Studio</span>
          <span className="status-sep" aria-hidden="true" />
          <span className="status-state">{generating ? 'Rendering' : 'Ready'}</span>
        </div>
      </div>
    </header>
  );
}
