import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ChevronDown, Clock3, FileText, Sparkles, Trash2 } from 'lucide-react';
import {
  formatClock,
  MAX_SCRIPT_CHARS,
  SAMPLE_SCRIPTS,
  SCRIPT_LONG_PAUSE_TAG,
  SCRIPT_PAUSE_TAG,
  type SpeechStats,
} from '../lib/studio';

interface ScriptEditorProps {
  text: string;
  onChange: (text: string) => void;
  stats: SpeechStats;
}

export function ScriptEditor({ text, onChange, stats }: ScriptEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const sampleMenuRef = useRef<HTMLDivElement>(null);
  const [sampleOpen, setSampleOpen] = useState(false);

  // Grow with the script so short and medium scripts never sit behind a tiny
  // inner scrollbar; long scripts are capped and become scrollable again.
  const resizeTextarea = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    const styles = window.getComputedStyle(el);
    const minHeight = parseFloat(styles.minHeight) || 0;
    const maxHeight = parseFloat(styles.maxHeight) || Number.POSITIVE_INFINITY;
    const nextHeight = Math.min(maxHeight, Math.max(minHeight, el.scrollHeight));
    el.style.height = `${nextHeight}px`;
    el.style.overflowY = el.scrollHeight > maxHeight + 1 ? 'auto' : 'hidden';
  }, []);

  useLayoutEffect(() => {
    resizeTextarea();
  }, [text, resizeTextarea]);

  useEffect(() => {
    window.addEventListener('resize', resizeTextarea);
    return () => window.removeEventListener('resize', resizeTextarea);
  }, [resizeTextarea]);

  useEffect(() => {
    if (!sampleOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!sampleMenuRef.current?.contains(event.target as Node)) setSampleOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setSampleOpen(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [sampleOpen]);

  const insertSnippet = (snippet: string) => {
    const el = textareaRef.current;
    if (!el) {
      onChange(`${text}${text.endsWith(' ') || !text ? '' : ' '}${snippet} `);
      return;
    }
    const start = el.selectionStart ?? text.length;
    const end = el.selectionEnd ?? text.length;
    const before = text.slice(0, start);
    const after = text.slice(end);
    const needsBefore = before.length > 0 && !/\s$/.test(before) ? ' ' : '';
    const needsAfter = after.length > 0 && !/^\s/.test(after) ? ' ' : after.length === 0 ? ' ' : '';
    const next = `${before}${needsBefore}${snippet}${needsAfter}${after}`;
    if (next.length > MAX_SCRIPT_CHARS) return;
    onChange(next);
    const cursor = (before + needsBefore + snippet + needsAfter).length;
    window.requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(cursor, cursor);
    });
  };

  const loadSample = (sample: string) => {
    onChange(sample);
    setSampleOpen(false);
    window.requestAnimationFrame(() => {
      textareaRef.current?.focus();
      textareaRef.current?.setSelectionRange(sample.length, sample.length);
    });
  };

  const clear = () => {
    onChange('');
    window.requestAnimationFrame(() => textareaRef.current?.focus());
  };

  const nearLimit = stats.chars >= MAX_SCRIPT_CHARS - 250;

  return (
    <section className="script-card" aria-labelledby="script-heading">
      <header className="script-head">
        <div className="script-head-left">
          <h2 id="script-heading">Script</h2>
          <span className={`char-count ${nearLimit ? 'is-near' : ''}`}>
            {stats.chars.toLocaleString()} <span>/ {MAX_SCRIPT_CHARS.toLocaleString()}</span>
          </span>
        </div>
        <div className="script-head-right">
          <span className="estimate-badge" title="Estimated runtime based on your pace and pause settings">
            <Clock3 size={13} /> ≈ {formatClock(stats.seconds)}
          </span>
          <div className="sample-wrap" ref={sampleMenuRef}>
            <button
              type="button"
              className="btn-text"
              onClick={() => setSampleOpen((open) => !open)}
              aria-haspopup="menu"
              aria-expanded={sampleOpen}
            >
              <FileText size={13} /> Samples <ChevronDown size={12} className={sampleOpen ? 'flip' : ''} />
            </button>
            {sampleOpen && (
              <div className="sample-menu" role="menu">
                <p>Load a starting script</p>
                {SAMPLE_SCRIPTS.map((sample) => (
                  <button
                    key={sample.label}
                    type="button"
                    role="menuitem"
                    onClick={() => loadSample(sample.text)}
                  >
                    <span>{sample.label}</span>
                    <Sparkles size={12} />
                  </button>
                ))}
              </div>
            )}
          </div>
          <button type="button" className="btn-text btn-text-muted" onClick={clear} disabled={!text}>
            <Trash2 size={13} /> Clear
          </button>
        </div>
      </header>

      <textarea
        ref={textareaRef}
        className="script-input"
        value={text}
        onChange={(event) => onChange(event.target.value.slice(0, MAX_SCRIPT_CHARS))}
        placeholder={'Start typing, or paste your script here…\n\nUse line breaks for natural beats, and [pause 1.5s] for exact timing.'}
        maxLength={MAX_SCRIPT_CHARS}
        spellCheck
        aria-label="Voice script"
      />

      <footer className="script-foot">
        <div className="script-inserts">
          <button type="button" className="insert-btn" onClick={() => insertSnippet(SCRIPT_PAUSE_TAG)} title="Insert a one-second beat at the cursor">
            <Clock3 size={13} /> Insert pause
          </button>
          <button type="button" className="insert-btn" onClick={() => insertSnippet(SCRIPT_LONG_PAUSE_TAG)} title="Insert a two-second beat at the cursor">
            <Clock3 size={13} /> Long pause
          </button>
          <span className="script-tip">
            or type <code>[pause 1.5s]</code>
          </span>
        </div>
        <span className="word-count">
          {stats.words} {stats.words === 1 ? 'word' : 'words'}
        </span>
      </footer>
    </section>
  );
}
