import type {
  CatalogVoice,
  Generation,
  PronunciationEntry,
  Settings,
  Template,
  Tone,
  ToneProfile,
  VoiceSelection,
} from '../types';

export const MAX_SCRIPT_CHARS = 5000;
export const MAX_PRONUNCIATION = 20;

export const DEFAULT_SCRIPT = `Every great idea begins as a quiet thought. With the right voice, it becomes impossible to ignore.

Auralis turns your words into studio-grade narration — clear, controlled, and unmistakably human. [pause 0.8s] Your story deserves to be heard.`;

export const SAMPLE_SCRIPTS: { label: string; text: string }[] = [
  { label: 'Brand film', text: DEFAULT_SCRIPT },
  {
    label: 'Product launch',
    text: `Meet the new standard. Thoughtfully designed, effortlessly fast, and made for the way you live today.

[pause 0.6s] One device. A thousand small moments made better. [pause 0.5s] This is what's next — and it's ready when you are.`,
  },
  {
    label: 'Podcast intro',
    text: `Welcome back to The Long Game — the show about the work behind the work.

I'm your host, and today we're talking about the quiet decisions that shape everything: the ones nobody claps for. [pause 0.8s] Let's get into it.`,
  },
];

export const SCRIPT_PAUSE_TAG = '[pause 1s]';
export const SCRIPT_LONG_PAUSE_TAG = '[pause 2s]';

export const PAUSE_TAG_RE = /\[\s*(pause(?:\s*[0-9]+(?:\.[0-9]+)?\s*(?:ms|s))?|short\s+pause|long\s+pause)\s*\]/gi;

export const DEFAULT_TONE: Tone = {
  warmth: 0.6,
  presence: 1.2,
  air: 0.6,
  compression: 18,
  room: 0,
};

export const DEFAULT_SETTINGS: Settings = {
  rate: 0,
  pitch: 0,
  volume: 0,
  paragraphPauseMs: 500,
  profileId: 'natural',
  tone: { ...DEFAULT_TONE },
  normalize: true,
  targetLufs: -16,
  outputLevel: 0,
  format: 'mp3',
  bitrate: 192,
  sampleRate: 44100,
  channels: 2,
  pronunciation: [],
};

// UI ranges (the API accepts slightly wider safety bounds).
export const RANGES = {
  rate: [-30, 40],
  pitch: [-15, 15],
  volume: [-20, 20],
  paragraphPauseMs: [150, 1500],
  warmth: [-6, 6],
  presence: [-6, 6],
  air: [-6, 6],
  compression: [0, 80],
  room: [0, 30],
  outputLevel: [-6, 6],
  targetLufs: [-24, -9],
} as const;

export const LUFS_TARGETS: { value: number; label: string }[] = [
  { value: -12, label: 'Loud' },
  { value: -14, label: 'Streaming' },
  { value: -16, label: 'Podcast' },
  { value: -18, label: 'Cinematic' },
];

export const TEMPLATE_CATEGORIES = ['Commercial', 'Narration', 'Corporate', 'Conversational', 'News', 'Wellness'];

export const CUSTOM_COLORS: [string, string][] = [
  ['#F6B45C', '#C7502B'],
  ['#FF8FA3', '#B03A6B'],
  ['#B79CFF', '#5B3FD1'],
  ['#5EEAD4', '#0F766E'],
  ['#93C5FD', '#1D4ED8'],
  ['#F0ABFC', '#86198F'],
  ['#86EFAC', '#15803D'],
  ['#FDBA74', '#C2410C'],
  ['#FCD34D', '#92400E'],
  ['#A5B4FC', '#3730A3'],
];

const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));
const clampNumber = (value: unknown, min: number, max: number, fallback: number): number => {
  const num = typeof value === 'number' ? value : Number.NaN;
  return Number.isFinite(num) ? clamp(num, min, max) : fallback;
};

export function templateToVoice(template: Template): VoiceSelection {
  return {
    templateId: template.id,
    voiceId: template.voiceId,
    name: template.name,
    role: template.role,
    gender: template.gender,
    accent: template.accent,
    locale: template.locale,
    colors: [...template.colors] as [string, string],
    monogram: template.monogram,
    custom: false,
    sampleText: template.sampleText,
    description: template.description,
    categories: [...template.categories],
    tags: [...template.tags],
  };
}

export function templateToDirection(template: Template): Partial<Settings> {
  const d = template.defaults;
  return {
    rate: d.rate,
    pitch: d.pitch,
    volume: d.volume,
    paragraphPauseMs: d.paragraphPauseMs,
    profileId: d.profileId,
    tone: { ...d.tone },
    normalize: d.normalize,
    targetLufs: d.targetLufs,
    outputLevel: d.outputLevel,
  };
}

export function neutralDirection(profiles: ToneProfile[]): Partial<Settings> {
  const natural = profiles.find((p) => p.id === 'natural')?.values ?? DEFAULT_TONE;
  return {
    rate: 0,
    pitch: 0,
    volume: 0,
    paragraphPauseMs: 500,
    profileId: 'natural',
    tone: { ...natural },
    normalize: true,
    targetLufs: -16,
    outputLevel: 0,
  };
}

export function settingsForTemplate(template: Template, previous?: Settings): Settings {
  return {
    ...(previous ?? DEFAULT_SETTINGS),
    ...templateToDirection(template),
    format: previous?.format ?? DEFAULT_SETTINGS.format,
    bitrate: previous?.bitrate ?? DEFAULT_SETTINGS.bitrate,
    sampleRate: previous?.sampleRate ?? DEFAULT_SETTINGS.sampleRate,
    channels: previous?.channels ?? DEFAULT_SETTINGS.channels,
    pronunciation: previous?.pronunciation ?? [],
  };
}

export function sanitizeSettings(raw: unknown, profiles: ToneProfile[]): Settings {
  const fallback = { ...DEFAULT_SETTINGS, tone: { ...DEFAULT_TONE } };
  if (!raw || typeof raw !== 'object') return fallback;
  const source = raw as Record<string, unknown>;
  const natural = profiles.find((p) => p.id === 'natural')?.values ?? DEFAULT_TONE;

  const toneSource = (source.tone && typeof source.tone === 'object' ? source.tone : {}) as Record<string, unknown>;
  const tone: Tone = {
    warmth: clampNumber(toneSource.warmth, RANGES.warmth[0], RANGES.warmth[1], natural.warmth),
    presence: clampNumber(toneSource.presence, RANGES.presence[0], RANGES.presence[1], natural.presence),
    air: clampNumber(toneSource.air, RANGES.air[0], RANGES.air[1], natural.air),
    compression: clampNumber(toneSource.compression, RANGES.compression[0], RANGES.compression[1], natural.compression),
    room: clampNumber(toneSource.room, RANGES.room[0], RANGES.room[1], natural.room),
  };

  const profileIds = new Set([...profiles.map((p) => p.id), 'custom']);
  const profileId = typeof source.profileId === 'string' && profileIds.has(source.profileId) ? source.profileId : 'custom';

  const formats = ['mp3', 'wav', 'flac'] as const;
  const format = formats.includes(source.format as (typeof formats)[number])
    ? (source.format as Settings['format'])
    : fallback.format;
  const bitrates = [128, 192, 256, 320];
  const bitrate = bitrates.includes(Number(source.bitrate)) ? Number(source.bitrate) : fallback.bitrate;
  const sampleRates = [44100, 48000];
  const sampleRate = sampleRates.includes(Number(source.sampleRate)) ? Number(source.sampleRate) : fallback.sampleRate;
  const channels = Number(source.channels) === 1 ? 1 : 2;

  let pronunciation: PronunciationEntry[] = [];
  if (Array.isArray(source.pronunciation)) {
    const seen = new Set<string>();
    pronunciation = source.pronunciation
      .filter((entry): entry is Record<string, unknown> => !!entry && typeof entry === 'object')
      .map((entry) => ({
        source: String(entry.source ?? '').replace(/\s+/g, ' ').trim().slice(0, 80),
        say: String(entry.say ?? '').replace(/\s+/g, ' ').trim().slice(0, 120),
      }))
      .filter((entry) => {
        if (!entry.source || !entry.say) return false;
        const key = entry.source.toLowerCase();
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      })
      .slice(0, MAX_PRONUNCIATION);
  }

  return {
    rate: clampNumber(source.rate, RANGES.rate[0], RANGES.rate[1], fallback.rate),
    pitch: clampNumber(source.pitch, RANGES.pitch[0], RANGES.pitch[1], fallback.pitch),
    volume: clampNumber(source.volume, RANGES.volume[0], RANGES.volume[1], fallback.volume),
    paragraphPauseMs: clampNumber(
      source.paragraphPauseMs,
      RANGES.paragraphPauseMs[0],
      RANGES.paragraphPauseMs[1],
      fallback.paragraphPauseMs,
    ),
    profileId,
    tone,
    normalize: typeof source.normalize === 'boolean' ? source.normalize : fallback.normalize,
    targetLufs: clampNumber(source.targetLufs, RANGES.targetLufs[0], RANGES.targetLufs[1], fallback.targetLufs),
    outputLevel: clampNumber(source.outputLevel, RANGES.outputLevel[0], RANGES.outputLevel[1], fallback.outputLevel),
    format,
    bitrate,
    sampleRate,
    channels,
    pronunciation,
  };
}

export function sanitizeStoredVoice(raw: unknown, templates: Template[]): VoiceSelection | null {
  if (!raw || typeof raw !== 'object') return null;
  const source = raw as Record<string, unknown>;
  const templateId = typeof source.templateId === 'string' ? source.templateId : null;
  const custom = Boolean(source.custom);
  if (!custom && templateId) {
    const template = templates.find((t) => t.id === templateId);
    if (template) return templateToVoice(template);
  }
  if (typeof source.voiceId !== 'string' || !/^[A-Za-z]{2,3}-[A-Za-z0-9-]{2,48}Neural$/.test(source.voiceId)) {
    return null;
  }
  const name = String(source.name ?? 'Custom voice').slice(0, 60) || 'Custom voice';
  const colors = Array.isArray(source.colors) && source.colors.length === 2 && source.colors.every((c) => typeof c === 'string' && /^#[0-9a-fA-F]{6}$/.test(c))
    ? ([String(source.colors[0]).toUpperCase(), String(source.colors[1]).toUpperCase()] as [string, string])
    : CUSTOM_COLORS[hashString(source.voiceId) % CUSTOM_COLORS.length];
  return {
    templateId: null,
    voiceId: source.voiceId,
    name,
    role: String(source.role ?? 'Custom neural voice').slice(0, 90) || 'Custom neural voice',
    gender: String(source.gender ?? 'Neural').slice(0, 24) || 'Neural',
    accent: String(source.accent ?? source.locale ?? 'Neural').slice(0, 80) || 'Neural',
    locale: String(source.locale ?? 'en-US').slice(0, 24) || 'en-US',
    colors,
    monogram: (String(source.monogram ?? name.charAt(0) ?? 'V').replace(/[^A-Za-z0-9]/g, '').charAt(0) || 'V').toUpperCase(),
    custom: true,
  };
}

export function hashString(value: string): number {
  let hash = 0;
  for (let i = 0; i < value.length; i += 1) {
    hash = (hash * 31 + value.charCodeAt(i)) >>> 0;
  }
  return hash;
}

export function voiceFromCatalog(voice: CatalogVoice): VoiceSelection {
  const colors = CUSTOM_COLORS[hashString(voice.id) % CUSTOM_COLORS.length];
  return {
    templateId: null,
    voiceId: voice.id,
    name: voice.name,
    role: 'Custom neural voice',
    gender: voice.gender,
    accent: localeLabel(voice.locale),
    locale: voice.locale,
    colors: [...colors] as [string, string],
    monogram: (voice.name.replace(/[^A-Za-z0-9]/g, '').charAt(0) || 'V').toUpperCase(),
    custom: true,
  };
}

export function sanitizeVoiceFromGeneration(voice: Generation['voice']): VoiceSelection {
  const colors = voice.colors && voice.colors.length === 2 ? voice.colors : CUSTOM_COLORS[0];
  return {
    templateId: voice.custom ? null : voice.templateId ?? null,
    voiceId: voice.voiceId,
    name: voice.name,
    role: voice.role,
    gender: voice.gender,
    accent: voice.accent,
    locale: voice.locale,
    colors: [...colors] as [string, string],
    monogram: voice.monogram,
    custom: Boolean(voice.custom),
  };
}

export function voicePayload(voice: VoiceSelection): Record<string, unknown> {
  if (!voice.custom && voice.templateId) {
    return {
      templateId: voice.templateId,
      voiceId: voice.voiceId,
      name: voice.name,
      custom: false,
    };
  }
  return {
    voiceId: voice.voiceId,
    name: voice.name,
    role: voice.role,
    gender: voice.gender,
    accent: voice.accent,
    locale: voice.locale,
    colors: voice.colors,
    monogram: voice.monogram,
    custom: true,
  };
}

let regionNames: Intl.DisplayNames | null = null;
let languageNames: Intl.DisplayNames | null = null;
try {
  regionNames = new Intl.DisplayNames(['en'], { type: 'region' });
  languageNames = new Intl.DisplayNames(['en'], { type: 'language' });
} catch {
  regionNames = null;
  languageNames = null;
}

export function languageLabel(code: string): string {
  if (!code) return 'Unknown';
  try {
    const base = code.split('-')[0];
    return languageNames?.of(base) ?? base.toUpperCase();
  } catch {
    return code.split('-')[0].toUpperCase();
  }
}

export function localeLabel(locale: string): string {
  if (!locale) return 'Neural';
  const parts = locale.split('-');
  const base = parts[0];
  // Skip script subtags (e.g. sr-Latn-RS) and regional variants (zh-CN-liaoning)
  // to find the actual region code.
  const region = parts.slice(1).find((part) => /^[A-Za-z]{2}$/.test(part) || /^\d{3}$/.test(part)) ?? '';
  let lang = base.toUpperCase();
  let area = '';
  try {
    lang = languageNames?.of(base) ?? lang;
  } catch {
    // keep code
  }
  if (region) {
    try {
      area = regionNames?.of(region.toUpperCase()) ?? '';
    } catch {
      area = '';
    }
  }
  return area ? `${lang} (${area})` : lang;
}

export function deriveTitle(text: string): string {
  const clean = text.replace(PAUSE_TAG_RE, ' ').replace(/\s+/g, ' ').trim();
  if (!clean) return 'Untitled narration';
  const words = clean.split(' ');
  const head = words.slice(0, 6).join(' ');
  return words.length > 6 ? `${head}…` : head;
}

export interface SpeechStats {
  words: number;
  chars: number;
  seconds: number;
  paragraphs: number;
  inlinePauseMs: number;
}

export function estimateSpeech(text: string, settings: Pick<Settings, 'rate' | 'paragraphPauseMs'>): SpeechStats {
  const chars = text.length;
  let inlinePauseMs = 0;
  let paragraphs = 0;
  let words = 0;

  const tagMatches = text.match(PAUSE_TAG_RE) ?? [];
  for (const raw of tagMatches) {
    const tag = raw.toLowerCase().replace(/\s+/g, ' ').trim();
    if (tag.includes('short pause')) inlinePauseMs += 300;
    else if (tag.includes('long pause')) inlinePauseMs += 1200;
    else {
      const match = tag.match(/pause\s+([0-9]+(?:\.[0-9]+)?)\s*(ms|s)/);
      if (match) inlinePauseMs += clamp((match[2] === 'ms' ? Number(match[1]) : Number(match[1]) * 1000), 50, 5000);
      else inlinePauseMs += 650;
    }
  }

  // Blocks separated by inline pause tags use the tag's beat; line breaks
  // inside each block use the paragraph pause setting.
  const blocks = text.split(PAUSE_TAG_RE);
  let speechSeconds = 0;
  let paragraphBeats = 0;
  for (const block of blocks) {
    const blockParagraphs = block
      .split(/\n+/)
      .map((p) => p.replace(/\s+/g, ' ').trim())
      .filter(Boolean);
    if (!blockParagraphs.length) continue;
    paragraphs += blockParagraphs.length;
    paragraphBeats += Math.max(0, blockParagraphs.length - 1);
    const blockWords = blockParagraphs.reduce((sum, p) => sum + p.split(' ').filter(Boolean).length, 0);
    words += blockWords;
    speechSeconds += blockWords / (150 / 60);
  }
  const rateFactor = clamp(1 + settings.rate / 100, 0.5, 2.2);
  const seconds = speechSeconds / rateFactor + (paragraphBeats * settings.paragraphPauseMs + inlinePauseMs) / 1000;
  return {
    words,
    chars,
    seconds: chars === 0 ? 0 : Math.max(0.6, seconds),
    paragraphs,
    inlinePauseMs,
  };
}

export function formatClock(seconds: number, mode: 'round' | 'floor' = 'round'): string {
  const safe = Number.isFinite(seconds) && seconds > 0 ? seconds : 0;
  const total = mode === 'floor' ? Math.floor(safe) : Math.round(safe);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${String(secs).padStart(2, '0')}`;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 KB';
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function estimateSizeBytes(seconds: number, settings: Pick<Settings, 'format' | 'bitrate' | 'sampleRate' | 'channels'>): number {
  if (!Number.isFinite(seconds) || seconds <= 0) return 0;
  if (settings.format === 'mp3') return (settings.bitrate * 1000 * seconds) / 8 + 4096;
  const bytesPerSample = 3; // 24-bit PCM
  const flacFactor = 0.58;
  return seconds * settings.sampleRate * settings.channels * bytesPerSample * (settings.format === 'flac' ? flacFactor : 1);
}

export function signed(value: number, suffix = '', digits = 0): string {
  const rounded = digits > 0 ? Number(value.toFixed(digits)) : Math.round(value);
  const abs = Math.abs(rounded).toFixed(digits).replace('-', '−');
  if (rounded > 0) return `+${abs}${suffix}`;
  if (rounded < 0) return `−${abs}${suffix}`;
  return `0${suffix}`;
}

export function formatSpec(settings: {
  format: Settings['format'];
  bitrate: number | null;
  sampleRate: number;
  channels: number;
}): string {
  const parts: string[] = [];
  const fmt = settings.format.toUpperCase();
  parts.push(settings.format === 'mp3' ? `${fmt} ${settings.bitrate ?? 192} kbps` : `${fmt} 24-bit`);
  parts.push(`${(settings.sampleRate / 1000).toFixed(settings.sampleRate === 44100 ? 1 : 0)} kHz`);
  parts.push(settings.channels === 1 ? 'Mono' : 'Stereo');
  return parts.join(' · ');
}

export function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const now = new Date();
  const sameYear = date.getFullYear() === now.getFullYear();
  return date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    ...(sameYear ? {} : { year: 'numeric' }),
  });
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function rateDescriptor(value: number): string {
  if (value <= -18) return 'Unhurried';
  if (value <= -7) return 'Measured';
  if (value < 0) return 'Relaxed';
  if (value === 0) return 'Natural';
  if (value <= 7) return 'Engaged';
  if (value <= 18) return 'Energetic';
  return 'Kinetic';
}

export function compressionDescriptor(value: number): string {
  if (value <= 4) return 'Off';
  if (value <= 22) return 'Gentle glue';
  if (value <= 42) return 'Polished';
  if (value <= 62) return 'Dense';
  return 'Maximum control';
}

export function roomDescriptor(value: number): string {
  if (value <= 0.5) return 'Dry studio';
  if (value <= 6) return 'Intimate room';
  if (value <= 14) return 'Warm space';
  if (value <= 22) return 'Hall';
  return 'Cathedral';
}

export function dirDirty(current: Settings, baseline: Partial<Settings>): boolean {
  const keys: (keyof Settings)[] = ['rate', 'pitch', 'volume', 'paragraphPauseMs', 'profileId', 'normalize', 'targetLufs', 'outputLevel'];
  for (const key of keys) {
    if (current[key] !== baseline[key]) return true;
  }
  const baseTone = baseline.tone as Tone | undefined;
  if (baseTone) {
    const toneKeys: (keyof Tone)[] = ['warmth', 'presence', 'air', 'compression', 'room'];
    for (const key of toneKeys) {
      if (Math.abs(current.tone[key] - baseTone[key]) > 0.001) return true;
    }
  }
  return false;
}

export function clampValue(value: number, min: number, max: number): number {
  return clamp(value, min, max);
}

export function downloadBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export function safeError(error: unknown, fallback: string): string {
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function scrollBehavior(): ScrollBehavior {
  return prefersReducedMotion() ? 'auto' : 'smooth';
}

export function scrollToTop(): void {
  window.scrollTo({ top: 0, behavior: scrollBehavior() });
}
