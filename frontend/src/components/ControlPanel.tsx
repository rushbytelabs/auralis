import {
  AudioWaveform,
  Info,
  Lightbulb,
  LoaderCircle,
  Plus,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react';
import {
  memo,
  useRef,
  useState,
  type CSSProperties,
  type Dispatch,
  type KeyboardEvent as ReactKeyboardEvent,
  type SetStateAction,
} from 'react';
import {
  compressionDescriptor,
  estimateSizeBytes,
  formatBytes,
  formatClock,
  formatSpec,
  LUFS_TARGETS,
  MAX_PRONUNCIATION,
  RANGES,
  rateDescriptor,
  roomDescriptor,
  signed,
} from '../lib/studio';
import type { Settings, Tone, ToneProfile, VoiceSelection } from '../types';

type TabId = 'delivery' | 'master' | 'export';

const TAB_ORDER: TabId[] = ['delivery', 'master', 'export'];

interface ControlPanelProps {
  voice: VoiceSelection;
  settings: Settings;
  setSettings: Dispatch<SetStateAction<Settings>>;
  profiles: ToneProfile[];
  onReset: () => void;
  canReset: boolean;
  onGenerate: () => void;
  isGenerating: boolean;
  estimatedSeconds: number;
  shortcutLabel: string;
}

interface SliderProps {
  label: string;
  hint?: string;
  value: number;
  min: number;
  max: number;
  step: number;
  display: string;
  onChange: (value: number) => void;
  bipolar?: boolean;
}

function RangeSlider({ label, hint, value, min, max, step, display, onChange, bipolar = false }: SliderProps) {
  const ratio = max === min ? 0 : (value - min) / (max - min);
  const pct = Math.min(100, Math.max(0, ratio * 100));
  const low = bipolar ? Math.min(50, pct) : 0;
  const high = bipolar ? Math.max(50, pct) : pct;
  const style = { '--a': `${low}%`, '--b': `${high}%` } as CSSProperties;

  return (
    <div className="slider-block">
      <div className="slider-head">
        <span className="slider-label">{label}</span>
        {hint && <span className="slider-hint">{hint}</span>}
        <output className="slider-value">{display}</output>
      </div>
      <input
        type="range"
        className={`range ${bipolar ? 'range-bipolar' : ''}`}
        style={style}
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-label={label}
        aria-valuetext={`${display}${hint ? `, ${hint}` : ''}`}
      />
    </div>
  );
}

const FORMAT_OPTIONS: { id: Settings['format']; label: string; desc: string }[] = [
  { id: 'mp3', label: 'MP3', desc: 'Universal' },
  { id: 'wav', label: 'WAV', desc: 'Studio master' },
  { id: 'flac', label: 'FLAC', desc: 'Lossless' },
];

const BITRATES = [128, 192, 256, 320];

const SAMPLE_RATES = [
  { value: 44100, label: '44.1 kHz', desc: 'CD · streaming' },
  { value: 48000, label: '48 kHz', desc: 'Broadcast · film' },
];

const CHANNELS = [
  { value: 1 as const, label: 'Mono', desc: 'Voice only' },
  { value: 2 as const, label: 'Stereo', desc: 'Wide ambience' },
];

export const ControlPanel = memo(function ControlPanel({
  voice,
  settings,
  setSettings,
  profiles,
  onReset,
  canReset,
  onGenerate,
  isGenerating,
  estimatedSeconds,
  shortcutLabel,
}: ControlPanelProps) {
  const [tab, setTab] = useState<TabId>('delivery');
  const [word, setWord] = useState('');
  const [say, setSay] = useState('');
  const [pronError, setPronError] = useState<string | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const tabRefs = useRef<Record<TabId, HTMLButtonElement | null>>({ delivery: null, master: null, export: null });

  const tabs: { id: TabId; label: string; icon: typeof SlidersHorizontal }[] = [
    { id: 'delivery', label: 'Delivery', icon: SlidersHorizontal },
    { id: 'master', label: 'Mastering', icon: AudioWaveform },
    { id: 'export', label: 'Export', icon: Sparkles },
  ];

  const switchTab = (next: TabId) => {
    setTab(next);
    bodyRef.current?.scrollTo({ top: 0 });
  };

  const handleTabKeyDown = (event: ReactKeyboardEvent<HTMLButtonElement>, current: TabId) => {
    const index = TAB_ORDER.indexOf(current);
    let next: TabId | null = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = TAB_ORDER[(index + 1) % TAB_ORDER.length];
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = TAB_ORDER[(index - 1 + TAB_ORDER.length) % TAB_ORDER.length];
    else if (event.key === 'Home') next = TAB_ORDER[0];
    else if (event.key === 'End') next = TAB_ORDER[TAB_ORDER.length - 1];
    if (!next) return;
    event.preventDefault();
    switchTab(next);
    window.requestAnimationFrame(() => tabRefs.current[next as TabId]?.focus());
  };

  const activeProfile = profiles.find((profile) => profile.id === settings.profileId);
  const profileNote = activeProfile?.tagline ?? 'Custom curve — shape it your way.';

  const applyProfile = (profile: ToneProfile) => {
    setSettings((prev) => ({ ...prev, profileId: profile.id, tone: { ...profile.values } }));
  };

  const updateTone = (key: keyof Tone, value: number) => {
    setSettings((prev) => ({ ...prev, profileId: 'custom', tone: { ...prev.tone, [key]: value } }));
  };

  const atPronunciationLimit = settings.pronunciation.length >= MAX_PRONUNCIATION;

  const addPronunciation = () => {
    const source = word.replace(/\s+/g, ' ').trim();
    const spoken = say.replace(/\s+/g, ' ').trim();
    if (!source || !spoken) {
      setPronError('Add both the word and how it should sound.');
      return;
    }
    if (source.length > 80 || spoken.length > 120) {
      setPronError('Keep entries under 80 and 120 characters.');
      return;
    }
    const alreadyExists = settings.pronunciation.some((entry) => entry.source.toLowerCase() === source.toLowerCase());
    if (atPronunciationLimit && !alreadyExists) {
      setPronError(`You can keep up to ${MAX_PRONUNCIATION} pronunciation rules.`);
      return;
    }
    setPronError(null);
    setSettings((prev) => {
      const without = prev.pronunciation.filter((entry) => entry.source.toLowerCase() !== source.toLowerCase());
      return { ...prev, pronunciation: [...without, { source, say: spoken }].slice(-MAX_PRONUNCIATION) };
    });
    setWord('');
    setSay('');
  };

  const removePronunciation = (source: string) => {
    setSettings((prev) => ({
      ...prev,
      pronunciation: prev.pronunciation.filter((entry) => entry.source !== source),
    }));
  };

  const targetIsPreset = LUFS_TARGETS.some((target) => target.value === settings.targetLufs);
  const summarySize = estimateSizeBytes(estimatedSeconds, settings);

  return (
    <aside className="control-panel" aria-label="Studio controls">
      <div className="panel-head">
        <h2>Studio controls</h2>
        <button
          type="button"
          className="btn-reset"
          onClick={onReset}
          disabled={!canReset || isGenerating}
          title="Restore this voice's recommended delivery and mastering"
        >
          <RotateCcw size={13} /> Reset direction
        </button>
      </div>

      <div className="panel-tabs" role="tablist" aria-label="Voice control sections">
        {tabs.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              id={`tab-${item.id}`}
              ref={(element) => {
                tabRefs.current[item.id] = element;
              }}
              type="button"
              role="tab"
              aria-selected={active}
              aria-controls="studio-panel-body"
              tabIndex={active ? 0 : -1}
              className={`panel-tab ${active ? 'is-active' : ''}`}
              onClick={() => switchTab(item.id)}
              onKeyDown={(event) => handleTabKeyDown(event, item.id)}
            >
              <Icon size={15} />
              {item.label}
            </button>
          );
        })}
      </div>

      <div
        className="panel-body"
        id="studio-panel-body"
        role="tabpanel"
        aria-labelledby={`tab-${tab}`}
        ref={bodyRef}
      >
        {tab === 'delivery' && (
          <>
            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Performance</h3>
                <span>How the voice moves through your words.</span>
              </div>
              <RangeSlider
                label="Pace"
                hint={rateDescriptor(settings.rate)}
                value={settings.rate}
                min={RANGES.rate[0]}
                max={RANGES.rate[1]}
                step={1}
                display={signed(settings.rate, '%')}
                onChange={(value) => setSettings((prev) => ({ ...prev, rate: value }))}
              />
              <RangeSlider
                label="Pitch"
                hint="Tune the timbre"
                value={settings.pitch}
                min={RANGES.pitch[0]}
                max={RANGES.pitch[1]}
                step={1}
                display={signed(settings.pitch, ' Hz')}
                onChange={(value) => setSettings((prev) => ({ ...prev, pitch: value }))}
              />
              <RangeSlider
                label="Level"
                hint="Source loudness trim"
                value={settings.volume}
                min={RANGES.volume[0]}
                max={RANGES.volume[1]}
                step={1}
                display={signed(settings.volume, '%')}
                onChange={(value) => setSettings((prev) => ({ ...prev, volume: value }))}
              />
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Timing</h3>
                <span>Give your ideas room to land.</span>
              </div>
              <RangeSlider
                label="Paragraph pause"
                hint="Beat between line breaks"
                value={settings.paragraphPauseMs}
                min={RANGES.paragraphPauseMs[0]}
                max={RANGES.paragraphPauseMs[1]}
                step={10}
                display={`${Math.round(settings.paragraphPauseMs)} ms`}
                onChange={(value) => setSettings((prev) => ({ ...prev, paragraphPauseMs: value }))}
              />
              <div className="tip-card">
                <Lightbulb size={15} aria-hidden="true" />
                <p>
                  <strong>Precise beats:</strong> type <code>[pause 1.5s]</code> or <code>[long pause]</code> anywhere in
                  your script to direct an exact pause.
                </p>
              </div>
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Pronunciation</h3>
                <span>Teach the voice your names and jargon.</span>
              </div>
              {settings.pronunciation.length > 0 && (
                <ul className="pron-list">
                  {settings.pronunciation.map((entry) => (
                    <li key={entry.source} className="pron-row">
                      <span className="pron-source">{entry.source}</span>
                      <span className="pron-arrow" aria-hidden="true">
                        →
                      </span>
                      <span className="pron-say">{entry.say}</span>
                      <button
                        type="button"
                        className="pron-remove"
                        onClick={() => removePronunciation(entry.source)}
                        aria-label={`Remove pronunciation for ${entry.source}`}
                      >
                        <X size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="pron-form">
                <input
                  type="text"
                  className="text-input"
                  placeholder="Word, e.g. NVIDIA"
                  value={word}
                  onChange={(event) => {
                    setWord(event.target.value);
                    if (pronError) setPronError(null);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      addPronunciation();
                    }
                  }}
                  aria-label="Word to respell"
                  maxLength={80}
                  disabled={atPronunciationLimit && !settings.pronunciation.some((e) => e.source.toLowerCase() === word.trim().toLowerCase())}
                />
                <input
                  type="text"
                  className="text-input"
                  placeholder="Say it as, e.g. en-vid-ee-uh"
                  value={say}
                  onChange={(event) => {
                    setSay(event.target.value);
                    if (pronError) setPronError(null);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      addPronunciation();
                    }
                  }}
                  aria-label="Phonetic spelling"
                  maxLength={120}
                  disabled={atPronunciationLimit && !settings.pronunciation.some((e) => e.source.toLowerCase() === word.trim().toLowerCase())}
                />
                <button type="button" className="btn-add-pron" onClick={addPronunciation} aria-label="Add pronunciation rule">
                  <Plus size={16} />
                </button>
              </div>
              {pronError && <p className="field-error">{pronError}</p>}
              {atPronunciationLimit && !pronError && (
                <p className="field-note">You've reached {MAX_PRONUNCIATION} rules. Remove one to add another.</p>
              )}
            </div>
          </>
        )}

        {tab === 'master' && (
          <>
            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Tone profile</h3>
                <span>Instant mastering curves, tuned for voice.</span>
              </div>
              <div className="profile-grid" role="group" aria-label="Tone profiles">
                {profiles.map((profile) => {
                  const active = settings.profileId === profile.id;
                  return (
                    <button
                      key={profile.id}
                      type="button"
                      className={`profile-chip ${active ? 'is-active' : ''}`}
                      onClick={() => applyProfile(profile)}
                      aria-pressed={active}
                    >
                      {profile.name}
                    </button>
                  );
                })}
              </div>
              <p className="profile-note">
                {settings.profileId === 'custom' && <span className="custom-dot" aria-hidden="true" />}
                {profileNote}
              </p>
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Tone shaping</h3>
                <span>Fine-tune the character of the mix.</span>
              </div>
              <RangeSlider
                label="Warmth"
                hint="Low-end body · 175 Hz"
                value={settings.tone.warmth}
                min={RANGES.warmth[0]}
                max={RANGES.warmth[1]}
                step={0.1}
                display={signed(settings.tone.warmth, ' dB', 1)}
                onChange={(value) => updateTone('warmth', value)}
                bipolar
              />
              <RangeSlider
                label="Presence"
                hint="Intelligibility · 3.2 kHz"
                value={settings.tone.presence}
                min={RANGES.presence[0]}
                max={RANGES.presence[1]}
                step={0.1}
                display={signed(settings.tone.presence, ' dB', 1)}
                onChange={(value) => updateTone('presence', value)}
                bipolar
              />
              <RangeSlider
                label="Air"
                hint="Top-end sheen · 7.2 kHz"
                value={settings.tone.air}
                min={RANGES.air[0]}
                max={RANGES.air[1]}
                step={0.1}
                display={signed(settings.tone.air, ' dB', 1)}
                onChange={(value) => updateTone('air', value)}
                bipolar
              />
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Dynamics &amp; space</h3>
                <span>Glue the voice together and place it in a room.</span>
              </div>
              <RangeSlider
                label="Compression"
                hint={compressionDescriptor(settings.tone.compression)}
                value={settings.tone.compression}
                min={RANGES.compression[0]}
                max={RANGES.compression[1]}
                step={1}
                display={`${Math.round(settings.tone.compression)}%`}
                onChange={(value) => updateTone('compression', value)}
              />
              <RangeSlider
                label="Room ambience"
                hint={roomDescriptor(settings.tone.room)}
                value={settings.tone.room}
                min={RANGES.room[0]}
                max={RANGES.room[1]}
                step={1}
                display={`${Math.round(settings.tone.room)}%`}
                onChange={(value) => updateTone('room', value)}
              />
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Loudness</h3>
                <span>Consistent level, every single render.</span>
              </div>
              <div className="toggle-row">
                <div className="toggle-copy">
                  <strong>Normalize loudness</strong>
                  <span>Hit a target LUFS so every take sits at the same level.</span>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={settings.normalize}
                  aria-label="Normalize loudness"
                  className={`toggle ${settings.normalize ? 'is-on' : ''}`}
                  onClick={() => setSettings((prev) => ({ ...prev, normalize: !prev.normalize }))}
                >
                  <span />
                </button>
              </div>

              {settings.normalize ? (
                <>
                  <div className="target-grid" role="group" aria-label="Target loudness in LUFS">
                    {LUFS_TARGETS.map((target) => {
                      const active = Math.abs(settings.targetLufs - target.value) < 0.01;
                      return (
                        <button
                          key={target.value}
                          type="button"
                          className={`target-chip ${active ? 'is-active' : ''}`}
                          onClick={() => setSettings((prev) => ({ ...prev, targetLufs: target.value }))}
                          aria-pressed={active}
                        >
                          <strong>{target.value}</strong>
                          <span>LUFS</span>
                          <em>{target.label}</em>
                        </button>
                      );
                    })}
                  </div>
                  {!targetIsPreset && <p className="field-note">Custom target · {settings.targetLufs.toFixed(1)} LUFS</p>}
                </>
              ) : (
                <RangeSlider
                  label="Output trim"
                  hint="Manual gain"
                  value={settings.outputLevel}
                  min={RANGES.outputLevel[0]}
                  max={RANGES.outputLevel[1]}
                  step={0.5}
                  display={signed(settings.outputLevel, ' dB', 1)}
                  onChange={(value) => setSettings((prev) => ({ ...prev, outputLevel: value }))}
                />
              )}
              <div className="ceiling-note">
                <ShieldCheck size={14} aria-hidden="true" /> Peak ceiling of −1 dBFS is always applied.
              </div>
            </div>
          </>
        )}

        {tab === 'export' && (
          <>
            <div className="panel-section">
              <div className="panel-section-title">
                <h3>File format</h3>
                <span>Choose how your master leaves the studio.</span>
              </div>
              <div className="format-grid" role="group" aria-label="Audio format">
                {FORMAT_OPTIONS.map((option) => {
                  const active = settings.format === option.id;
                  return (
                    <button
                      key={option.id}
                      type="button"
                      className={`format-card ${active ? 'is-active' : ''}`}
                      onClick={() => setSettings((prev) => ({ ...prev, format: option.id }))}
                      aria-pressed={active}
                    >
                      <strong>{option.label}</strong>
                      <span>{option.desc}</span>
                    </button>
                  );
                })}
              </div>

              {settings.format === 'mp3' ? (
                <div className="sub-control">
                  <span className="sub-label">Bitrate</span>
                  <div className="segmented" role="group" aria-label="MP3 bitrate">
                    {BITRATES.map((rate) => (
                      <button
                        key={rate}
                        type="button"
                        className={settings.bitrate === rate ? 'is-active' : ''}
                        onClick={() => setSettings((prev) => ({ ...prev, bitrate: rate }))}
                        aria-pressed={settings.bitrate === rate}
                      >
                        {rate}
                        <small>k</small>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <p className="lossless-note">
                  <Info size={14} aria-hidden="true" />
                  {settings.format === 'wav'
                    ? '24-bit PCM WAV — uncompressed, ideal for further editing.'
                    : '24-bit FLAC — lossless quality at roughly half the size of WAV.'}
                </p>
              )}
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Sample rate</h3>
                <span>Match your destination.</span>
              </div>
              <div className="option-grid" role="group" aria-label="Sample rate">
                {SAMPLE_RATES.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    className={`option-card ${settings.sampleRate === option.value ? 'is-active' : ''}`}
                    onClick={() => setSettings((prev) => ({ ...prev, sampleRate: option.value }))}
                    aria-pressed={settings.sampleRate === option.value}
                  >
                    <strong>{option.label}</strong>
                    <span>{option.desc}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="panel-section">
              <div className="panel-section-title">
                <h3>Channels</h3>
                <span>Mono keeps the voice centred; stereo lets ambience breathe.</span>
              </div>
              <div className="option-grid" role="group" aria-label="Audio channels">
                {CHANNELS.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    className={`option-card ${settings.channels === option.value ? 'is-active' : ''}`}
                    onClick={() => setSettings((prev) => ({ ...prev, channels: option.value }))}
                    aria-pressed={settings.channels === option.value}
                  >
                    <strong>{option.label}</strong>
                    <span>{option.desc}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="export-summary">
              <div className="export-summary-head">
                <span>Export summary</span>
                <span className="summary-badge">{estimateSizeBytes(estimatedSeconds, settings) > 0 ? `≈ ${formatBytes(summarySize)}` : ''}</span>
              </div>
              <strong>{formatSpec(settings)}</strong>
              <p>
                {estimatedSeconds > 0
                  ? `About ${formatClock(estimatedSeconds)} of audio · mastered at 24-bit precision · −1 dB peak ceiling`
                  : 'Write a script to see an estimated file size.'}
              </p>
            </div>
          </>
        )}
      </div>

      <div className="panel-generate">
        <button type="button" className="btn-generate" onClick={onGenerate} disabled={isGenerating} aria-busy={isGenerating}>
          {isGenerating ? (
            <>
              <LoaderCircle size={18} className="spin" /> Generating your voice…
            </>
          ) : (
            <>
              <Sparkles size={18} /> Generate voice
              <kbd>{shortcutLabel}</kbd>
            </>
          )}
        </button>
        <p className="generate-meta">
          <span>{voice.name}</span>
          <i aria-hidden="true" />
          <span>≈ {formatClock(estimatedSeconds)}</span>
          <i aria-hidden="true" />
          <span>
            {settings.format.toUpperCase()}
            {settings.format === 'mp3' ? ` ${settings.bitrate}` : ''}
          </span>
        </p>
      </div>
    </aside>
  );
});
