import { memo, useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import {
  AlertCircle,
  AudioLines,
  Download,
  Info,
  Pause,
  Play,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { onPauseOthers, pauseOtherAudio } from '../lib/audioBus';
import { clampValue, formatBytes, formatClock, formatSpec } from '../lib/studio';
import type { Generation } from '../types';

interface ResultDockProps {
  result: Generation | null;
  isGenerating: boolean;
  stage: number;
  error: string | null;
  shortcutLabel: string;
  onDownload: (generation: Generation) => void;
  onRetry: () => void;
}

export const GENERATION_STAGES = [
  { title: 'Shaping the performance', detail: 'Directing pace, pitch and breath…' },
  { title: 'Sculpting tone & presence', detail: 'Warmth, clarity and gentle compression…' },
  { title: 'Balancing loudness', detail: 'Matching your LUFS target under a −1 dB ceiling…' },
  { title: 'Encoding your master', detail: 'Polishing the final file for download…' },
];

export const ResultDock = memo(function ResultDock({ result, isGenerating, stage, error, shortcutLabel, onDownload, onRetry }: ResultDockProps) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const waveRef = useRef<HTMLDivElement>(null);
  const currentTimeRef = useRef<HTMLSpanElement>(null);
  const draggingRef = useRef(false);
  const durationRef = useRef(result?.duration ?? 0);
  const lastSecondRef = useRef(-1);
  const [playing, setPlaying] = useState(false);
  const [duration, setDuration] = useState(result?.duration ?? 0);

  const resultId = result?.id ?? null;

  /**
   * Paint playback progress straight to CSS variables and the time label.
   * Running this from requestAnimationFrame keeps the 160-bar waveform at
   * display refresh rate without re-rendering the React tree 60 times a second.
   */
  const paintProgress = useCallback((seconds?: number) => {
    const audio = audioRef.current;
    const knownDuration = audio && Number.isFinite(audio.duration) && audio.duration > 0
      ? audio.duration
      : durationRef.current;
    const total = knownDuration > 0 ? knownDuration : 0;
    const time = seconds !== undefined ? seconds : audio?.currentTime ?? 0;
    const progress = total > 0 ? clampValue(time / total, 0, 1) : 0;
    const wave = waveRef.current;

    if (wave) {
      wave.style.setProperty('--progress', progress.toFixed(5));
      const whole = Math.floor(time);
      if (whole !== lastSecondRef.current) {
        lastSecondRef.current = whole;
        wave.setAttribute('aria-valuenow', String(whole));
        wave.setAttribute('aria-valuetext', `${formatClock(time, 'floor')} of ${formatClock(total)}`);
      }
    }
    if (currentTimeRef.current) {
      currentTimeRef.current.textContent = formatClock(time, 'floor');
    }
  }, []);

  // Reset the transport whenever the render changes or the player leaves the screen.
  useEffect(() => {
    const audio = audioRef.current;
    const initialDuration = result?.duration ?? 0;
    setPlaying(false);
    setDuration(initialDuration);
    durationRef.current = initialDuration;
    lastSecondRef.current = -1;
    if (audio && result) {
      audio.pause();
      try {
        audio.currentTime = 0;
      } catch {
        // Metadata may not be ready yet; the loadedmetadata handler repaints.
      }
      audio.load();
    }
    paintProgress(0);
  }, [resultId, isGenerating, error, paintProgress]);

  useEffect(() => {
    return onPauseOthers('result', () => audioRef.current?.pause());
  }, []);

  // Display-refresh playback loop while the result is playing.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      const audio = audioRef.current;
      if (audio && !draggingRef.current) paintProgress(audio.currentTime);
      frame = window.requestAnimationFrame(tick);
    };
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [playing, paintProgress]);

  const togglePlay = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      pauseOtherAudio('result');
      try {
        await audio.play();
      } catch {
        setPlaying(false);
      }
    } else {
      audio.pause();
    }
  }, []);

  const seekToFraction = useCallback(
    (fraction: number) => {
      const audio = audioRef.current;
      if (!audio) return;
      const audioDuration = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : durationRef.current;
      if (!audioDuration) return;
      const target = clampValue(fraction, 0, 1) * audioDuration;
      try {
        audio.currentTime = target;
      } catch {
        // Seeking can fail before metadata loads; keep the UI responsive anyway.
      }
      paintProgress(target);
    },
    [paintProgress],
  );

  const fractionFromPointer = (clientX: number): number => {
    const el = waveRef.current;
    if (!el) return 0;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0) return 0;
    return clampValue((clientX - rect.left) / rect.width, 0, 1);
  };

  if (isGenerating) {
    const activeStage = GENERATION_STAGES[Math.min(stage, GENERATION_STAGES.length - 1)];
    return (
      <section className="result-card render-loading" aria-live="polite" aria-busy="true">
        <div className="loading-row">
          <div className="loading-eq" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
            <span />
          </div>
          <div className="loading-copy">
            <span className="eyebrow">Neural Studio is working</span>
            <h3>{activeStage.title}</h3>
            <p>{activeStage.detail}</p>
          </div>
          <Sparkles size={20} className="loading-spark" aria-hidden="true" />
        </div>
        <div className="loading-track" aria-hidden="true">
          <span style={{ width: `${((stage + 1) / GENERATION_STAGES.length) * 100}%` }} />
        </div>
      </section>
    );
  }

  if (error) {
    return (
      <section className="result-card result-error" role="alert">
        <span className="result-error-icon" aria-hidden="true">
          <AlertCircle size={22} />
        </span>
        <div className="result-error-copy">
          <span className="eyebrow">Render didn't finish</span>
          <h3>We couldn't generate this take.</h3>
          <p>{error}</p>
        </div>
        <button type="button" className="btn-secondary" onClick={onRetry}>
          <RefreshCw size={15} /> Try again
        </button>
      </section>
    );
  }

  if (!result) {
    return (
      <section className="result-card result-empty">
        <span className="empty-orb" aria-hidden="true">
          <AudioLines size={22} />
        </span>
        <div>
          <h3>Your voice will land here.</h3>
          <p>Write a script, choose a template, and press Generate. Every render is saved to your library automatically.</p>
        </div>
        <span className="empty-shortcut" aria-hidden="true">
          <kbd>{shortcutLabel}</kbd>
        </span>
      </section>
    );
  }

  const totalBars = Math.max(1, result.waveform.length);

  return (
    <section className="result-card result-player" aria-label="Latest render">
      <audio
        ref={audioRef}
        src={result.audioUrl}
        preload="metadata"
        onPlay={() => {
          setPlaying(true);
          paintProgress();
        }}
        onPause={() => {
          setPlaying(false);
          paintProgress();
        }}
        onEnded={() => {
          setPlaying(false);
          const audio = audioRef.current;
          if (audio) {
            try {
              audio.currentTime = 0;
            } catch {
              // ignore
            }
          }
          paintProgress(0);
        }}
        onTimeUpdate={(event) => {
          if (!draggingRef.current) paintProgress(event.currentTarget.currentTime);
        }}
        onSeeked={() => paintProgress()}
        onLoadedMetadata={(event) => {
          const value = event.currentTarget.duration;
          if (Number.isFinite(value) && value > 0) {
            durationRef.current = value;
            setDuration(value);
          }
          paintProgress();
        }}
      />

      <div className="result-head">
        <div className="result-heading">
          <span className="eyebrow">Latest render</span>
          <h3 title={result.title}>{result.title}</h3>
        </div>
        <div className="result-head-actions">
          <span className="format-badge">{result.format.toUpperCase()}</span>
          <button type="button" className="btn-download" onClick={() => onDownload(result)}>
            <Download size={15} />
            <span className="download-long">Download .{result.format}</span>
            <span className="download-short">Download</span>
          </button>
        </div>
      </div>

      <div className="player-row">
        <button
          type="button"
          className="play-btn-lg"
          onClick={togglePlay}
          aria-label={playing ? 'Pause render' : 'Play render'}
        >
          {playing ? <Pause size={20} fill="currentColor" /> : <Play size={20} fill="currentColor" className="play-nudge" />}
        </button>

        <div className="waveform-col">
          <div
            ref={waveRef}
            className="waveform"
            style={{ '--count': totalBars } as CSSProperties}
            role="slider"
            tabIndex={0}
            aria-label="Seek within render"
            aria-valuemin={0}
            aria-valuemax={Math.round(duration)}
            aria-valuenow={0}
            aria-valuetext={`0:00 of ${formatClock(duration)}`}
            onPointerDown={(event) => {
              draggingRef.current = true;
              event.currentTarget.setPointerCapture(event.pointerId);
              seekToFraction(fractionFromPointer(event.clientX));
            }}
            onPointerMove={(event) => {
              if (draggingRef.current) seekToFraction(fractionFromPointer(event.clientX));
            }}
            onPointerUp={(event) => {
              draggingRef.current = false;
              try {
                event.currentTarget.releasePointerCapture(event.pointerId);
              } catch {
                // ignore
              }
            }}
            onPointerCancel={() => {
              draggingRef.current = false;
            }}
            onKeyDown={(event) => {
              if (!durationRef.current) return;
              const audio = audioRef.current;
              const total = Number.isFinite(audio?.duration) && audio!.duration > 0 ? audio!.duration : durationRef.current;
              const currentTime = audio?.currentTime ?? 0;
              if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
                event.preventDefault();
                const delta = (event.key === 'ArrowRight' ? 1 : -1) * Math.min(2, Math.max(0.5, total * 0.03));
                seekToFraction((currentTime + delta) / total);
              } else if (event.key === 'Home') {
                event.preventDefault();
                seekToFraction(0);
              } else if (event.key === 'End') {
                event.preventDefault();
                seekToFraction(1);
              }
            }}
          >
            {result.waveform.map((peak, index) => (
              <span
                key={index}
                className="wave-bar"
                style={{ '--h': Math.max(0.08, peak), '--i': index } as CSSProperties}
              />
            ))}
          </div>
          <div className="player-times">
            <span className="time-current" ref={currentTimeRef}>
              0:00
            </span>
            <span className="time-total">{formatClock(duration)}</span>
          </div>
        </div>
      </div>

      <div className="result-meta">
        <span className="meta-voice">
          <i
            className="meta-orb"
            style={{ background: `linear-gradient(140deg, ${result.voice.colors[0]}, ${result.voice.colors[1]})` }}
            aria-hidden="true"
          />
          <strong>{result.voice.name}</strong>
          <span className="meta-role">{result.voice.role}</span>
        </span>
        <span className="meta-dot" aria-hidden="true" />
        <span>{formatSpec(result)}</span>
        {result.lufs !== null && (
          <>
            <span className="meta-dot" aria-hidden="true" />
            <span>{result.lufs.toFixed(1)} LUFS</span>
          </>
        )}
        <span className="meta-dot" aria-hidden="true" />
        <span>{formatBytes(result.sizeBytes)}</span>
      </div>

      {result.warnings.length > 0 && (
        <div className="result-warning">
          <Info size={14} />
          <span>{result.warnings.join(' ')}</span>
        </div>
      )}
    </section>
  );
});
