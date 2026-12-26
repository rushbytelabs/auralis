import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type MouseEvent } from 'react';
import {
  ArrowUpRight,
  AudioLines,
  Download,
  Pause,
  Play,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import { onPauseOthers, pauseOtherAudio } from '../lib/audioBus';
import {
  clampValue,
  formatBytes,
  formatClock,
  formatDateTime,
  PAUSE_TAG_RE,
  safeError,
} from '../lib/studio';
import type { Generation, ToastKind } from '../types';

interface LibraryViewProps {
  items: Generation[];
  onOpen: (generation: Generation) => void;
  onDownload: (generation: Generation) => void;
  onDeleteRequest: (generation: Generation) => void;
  onGoStudio: () => void;
  notify: (message: string, kind?: ToastKind) => void;
}

const MINI_BARS = 72;

function compactWaveform(source: number[]): number[] {
  const wave = source.length ? source : [0];
  if (wave.length <= MINI_BARS) return wave;
  return Array.from({ length: MINI_BARS }, (_, index) => wave[Math.floor((index * wave.length) / MINI_BARS)]);
}

export function LibraryView({
  items,
  onOpen,
  onDownload,
  onDeleteRequest,
  onGoStudio,
  notify,
}: LibraryViewProps) {
  const [query, setQuery] = useState('');
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const activeIdRef = useRef<string | null>(null);
  const activeUrlRef = useRef('');
  const activeDurationRef = useRef(0);
  const switchingRef = useRef(false);
  const waveRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const currentRefs = useRef<Map<string, HTMLSpanElement>>(new Map());

  const resetCard = useCallback((id: string | null) => {
    if (!id) return;
    waveRefs.current.get(id)?.style.setProperty('--progress', '0');
    const label = currentRefs.current.get(id);
    if (label) label.textContent = '0:00';
  }, []);

  /** Paint the active card's waveform + clock directly, no React re-render needed. */
  const paintActive = useCallback(() => {
    const id = activeIdRef.current;
    const audio = audioRef.current;
    if (!id || !audio) return;
    const wave = waveRefs.current.get(id);
    if (!wave) return;
    const total = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : activeDurationRef.current;
    const time = audio.currentTime || 0;
    const progress = total > 0 ? clampValue(time / total, 0, 1) : 0;
    wave.style.setProperty('--progress', progress.toFixed(5));
    const label = currentRefs.current.get(id);
    if (label) {
      const text = formatClock(time, 'floor');
      if (label.textContent !== text) label.textContent = text;
    }
  }, []);

  useEffect(() => {
    return onPauseOthers('library', () => audioRef.current?.pause());
  }, []);

  useEffect(() => {
    const audio = audioRef.current;
    return () => {
      audio?.pause();
    };
  }, []);

  // Display-refresh loop only while a library render is playing.
  useEffect(() => {
    if (!playingId) return;
    let frame = 0;
    const tick = () => {
      paintActive();
      frame = window.requestAnimationFrame(tick);
    };
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [playingId, paintActive]);

  // If the render that's currently playing gets deleted, stop and release it immediately.
  useEffect(() => {
    const active = activeIdRef.current;
    if (!active) return;
    if (items.some((item) => item.id === active)) return;
    const audio = audioRef.current;
    activeIdRef.current = null;
    activeUrlRef.current = '';
    switchingRef.current = false;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    resetCard(active);
    setPlayingId(null);
  }, [items, resetCard]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return items;
    return items.filter((item) =>
      [item.title, item.text, item.voice.name, item.voice.role, item.voice.accent, item.format]
        .join(' ')
        .toLowerCase()
        .includes(needle),
    );
  }, [items, query]);

  // Stop playback if search/filtering hides the card that is currently sounding.
  useEffect(() => {
    const active = activeIdRef.current;
    if (!active || filtered.some((item) => item.id === active)) return;
    const audio = audioRef.current;
    activeIdRef.current = null;
    activeUrlRef.current = '';
    switchingRef.current = false;
    audio?.pause();
    resetCard(active);
    setPlayingId(null);
  }, [filtered, resetCard]);

  const toggle = async (item: Generation) => {
    const audio = audioRef.current;
    if (!audio) return;

    if (activeIdRef.current === item.id && !audio.paused) {
      audio.pause();
      return;
    }

    pauseOtherAudio('library');
    const previous = activeIdRef.current;
    if (previous && previous !== item.id) resetCard(previous);

    let absolute: string;
    try {
      absolute = new URL(item.audioUrl, window.location.href).href;
    } catch {
      notify("This render's audio address is invalid. Try regenerating it.", 'error');
      return;
    }
    switchingRef.current = true;
    activeIdRef.current = item.id;
    activeUrlRef.current = absolute;
    activeDurationRef.current = item.duration;
    resetCard(item.id);

    try {
      if (audio.src !== absolute) {
        audio.src = item.audioUrl;
        audio.load();
      } else {
        try {
          audio.currentTime = 0;
        } catch {
          // ignore
        }
      }
      await audio.play();
      // A filter change or a newer request may have superseded this play() call.
      if (activeIdRef.current !== item.id) audio.pause();
    } catch (error) {
      switchingRef.current = false;
      if (activeIdRef.current === item.id) {
        activeIdRef.current = null;
        activeUrlRef.current = '';
        resetCard(item.id);
        setPlayingId(null);
        notify(safeError(error, "This render couldn't be played. The file may have moved."), 'error');
      }
    } finally {
      switchingRef.current = false;
    }
  };

  const seek = (event: MouseEvent<HTMLDivElement>, item: Generation) => {
    const audio = audioRef.current;
    if (!audio || playingId !== item.id) return;
    const rect = event.currentTarget.getBoundingClientRect();
    if (rect.width <= 0) return;
    const fraction = clampValue((event.clientX - rect.left) / rect.width, 0, 1);
    const total = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : item.duration;
    try {
      audio.currentTime = fraction * total;
    } catch {
      // ignore seek-before-metadata
    }
    paintActive();
  };

  return (
    <div className="view-shell">
      <header className="view-head">
        <div>
          <span className="eyebrow">Your archive</span>
          <h1>
            Library {items.length > 0 && <span className="count-bubble">{items.length}</span>}
          </h1>
          <p>Every render is saved locally on this machine — audio, script and settings.</p>
        </div>
        <button type="button" className="btn-primary" onClick={onGoStudio}>
          <Plus size={16} /> New render
        </button>
      </header>

      {items.length === 0 ? (
        <section className="empty-panel">
          <div className="empty-visual" aria-hidden="true">
            <span className="empty-ring empty-ring-1" />
            <span className="empty-ring empty-ring-2" />
            <span className="empty-orb empty-orb-lg">
              <AudioLines size={28} />
            </span>
          </div>
          <h2>Your first render is waiting to be heard.</h2>
          <p>Head into the studio, write a line or two, and generate a voice. It will appear here with its script and settings ready to reuse.</p>
          <button type="button" className="btn-primary" onClick={onGoStudio}>
            Open the studio <ArrowUpRight size={16} />
          </button>
        </section>
      ) : (
        <>
          <div className="library-toolbar">
            <label className="search-field library-search">
              <Search size={15} aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search titles, scripts and voices…"
                aria-label="Search library"
              />
              {query && (
                <button type="button" className="search-clear" onClick={() => setQuery('')} aria-label="Clear library search">
                  <X size={13} />
                </button>
              )}
            </label>
            <span className="toolbar-count">
              {query ? `${filtered.length} of ${items.length} renders` : `${items.length} ${items.length === 1 ? 'render' : 'renders'}`}
            </span>
          </div>

          {filtered.length === 0 ? (
            <div className="library-no-match">
              <h3>No renders match “{query}”.</h3>
              <button type="button" className="btn-link" onClick={() => setQuery('')}>
                Clear search
              </button>
            </div>
          ) : (
            <div className="lib-grid">
              {filtered.map((item) => {
                const playing = playingId === item.id;
                const miniWave = compactWaveform(item.waveform);
                const excerpt = item.text.replace(PAUSE_TAG_RE, ' ').replace(/\s+/g, ' ').trim();

                return (
                  <article key={item.id} className={`lib-card ${playing ? 'is-playing' : ''}`}>
                    <header className="lib-head">
                      <div className="lib-title-wrap">
                        <span className="eyebrow">{formatDateTime(item.createdAt)}</span>
                        <h3 title={item.title}>{item.title}</h3>
                      </div>
                      <button
                        type="button"
                        className="icon-btn icon-btn-danger"
                        onClick={() => onDeleteRequest(item)}
                        aria-label={`Delete ${item.title}`}
                        title="Delete render"
                      >
                        <Trash2 size={16} />
                      </button>
                    </header>

                    <div className="lib-voice">
                      <span
                        className="orb orb-xs"
                        style={{ background: `linear-gradient(140deg, ${item.voice.colors[0]}, ${item.voice.colors[1]})` }}
                        aria-hidden="true"
                      >
                        {item.voice.monogram}
                      </span>
                      <div className="lib-voice-copy">
                        <strong>{item.voice.name}</strong>
                        <span>{item.voice.role}</span>
                      </div>
                      <span className="lib-format">{item.format.toUpperCase()}</span>
                    </div>

                    <div className="lib-player">
                      <button
                        type="button"
                        className="lib-play"
                        onClick={() => toggle(item)}
                        aria-label={playing ? `Pause ${item.title}` : `Play ${item.title}`}
                      >
                        {playing ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" className="play-nudge" />}
                      </button>
                      <div className="lib-wave-col">
                        <div
                          ref={(element) => {
                            if (element) waveRefs.current.set(item.id, element);
                            else waveRefs.current.delete(item.id);
                          }}
                          className={`waveform waveform-mini ${playing ? 'is-live' : ''}`}
                          style={{ '--count': miniWave.length } as CSSProperties}
                          onClick={(event) => seek(event, item)}
                          title={playing ? 'Click to seek' : 'Press play, then click to seek'}
                        >
                          {miniWave.map((peak, index) => (
                            <span
                              key={index}
                              className="wave-bar"
                              style={{ '--h': Math.max(0.08, peak), '--i': index } as CSSProperties}
                            />
                          ))}
                        </div>
                        <div className="player-times">
                          <span
                            ref={(element) => {
                              if (element) currentRefs.current.set(item.id, element);
                              else currentRefs.current.delete(item.id);
                            }}
                          >
                            0:00
                          </span>
                          <span>{formatClock(item.duration)}</span>
                        </div>
                      </div>
                    </div>

                    <div className="lib-meta">
                      <span>{item.format === 'mp3' ? `${item.bitrate ?? 192} kbps` : '24-bit PCM'}</span>
                      <i aria-hidden="true" />
                      <span>{item.sampleRate === 44100 ? '44.1' : '48'} kHz</span>
                      <i aria-hidden="true" />
                      <span>{item.channels === 1 ? 'Mono' : 'Stereo'}</span>
                      {item.lufs !== null && (
                        <>
                          <i aria-hidden="true" />
                          <span>{item.lufs.toFixed(1)} LUFS</span>
                        </>
                      )}
                      <i aria-hidden="true" />
                      <span>{formatBytes(item.sizeBytes)}</span>
                    </div>

                    <p className="lib-excerpt">“{excerpt.length > 150 ? `${excerpt.slice(0, 150).trimEnd()}…` : excerpt}”</p>

                    <footer className="lib-actions">
                      <button type="button" className="btn-secondary btn-sm" onClick={() => onOpen(item)}>
                        <ArrowUpRight size={15} /> Open in Studio
                      </button>
                      <button type="button" className="btn-ghost btn-sm" onClick={() => onDownload(item)}>
                        <Download size={14} /> Download
                      </button>
                    </footer>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}

      <audio
        ref={audioRef}
        preload="metadata"
        onPlay={() => {
          const id = activeIdRef.current;
          if (id) setPlayingId(id);
          paintActive();
        }}
        onPause={() => {
          if (switchingRef.current) return;
          if (audioRef.current?.paused) {
            const id = activeIdRef.current;
            activeIdRef.current = null;
            activeUrlRef.current = '';
            resetCard(id);
            setPlayingId(null);
          }
        }}
        onEnded={() => {
          const id = activeIdRef.current;
          activeIdRef.current = null;
          activeUrlRef.current = '';
          resetCard(id);
          setPlayingId(null);
          try {
            if (audioRef.current) audioRef.current.currentTime = 0;
          } catch {
            // ignore
          }
        }}
        onSeeked={() => paintActive()}
        onLoadedMetadata={(event) => {
          const value = event.currentTarget.duration;
          if (
            activeIdRef.current
            && event.currentTarget.src === activeUrlRef.current
            && Number.isFinite(value)
            && value > 0
          ) {
            activeDurationRef.current = value;
            paintActive();
          }
        }}
      />
    </div>
  );
}
