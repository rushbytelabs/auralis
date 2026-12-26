export type View = 'studio' | 'library' | 'voices';

export interface Tone {
  warmth: number;
  presence: number;
  air: number;
  compression: number;
  room: number;
}

export interface ToneProfile {
  id: string;
  name: string;
  tagline: string;
  values: Tone;
}

export interface TemplateDefaults {
  rate: number;
  pitch: number;
  volume: number;
  paragraphPauseMs: number;
  profileId: string;
  tone: Tone;
  normalize: boolean;
  targetLufs: number;
  outputLevel: number;
}

export interface Template {
  id: string;
  name: string;
  role: string;
  description: string;
  voiceId: string;
  gender: string;
  accent: string;
  locale: string;
  language: string;
  profileId: string;
  colors: [string, string];
  monogram: string;
  categories: string[];
  tags: string[];
  sampleText: string;
  featured: boolean;
  defaults: TemplateDefaults;
}

export interface CatalogVoice {
  id: string;
  name: string;
  gender: string;
  locale: string;
  language: string;
  personalities: string[];
  categories: string[];
  multilingual: boolean;
}

export interface VoiceSelection {
  templateId: string | null;
  voiceId: string;
  name: string;
  role: string;
  gender: string;
  accent: string;
  locale: string;
  colors: [string, string];
  monogram: string;
  custom: boolean;
  sampleText?: string;
  description?: string;
  categories?: string[];
  tags?: string[];
}

export interface PronunciationEntry {
  source: string;
  say: string;
}

export type AudioFormat = 'mp3' | 'wav' | 'flac';

export interface Settings {
  rate: number;
  pitch: number;
  volume: number;
  paragraphPauseMs: number;
  profileId: string;
  tone: Tone;
  normalize: boolean;
  targetLufs: number;
  outputLevel: number;
  format: AudioFormat;
  bitrate: number;
  sampleRate: number;
  channels: 1 | 2;
  pronunciation: PronunciationEntry[];
}

export interface GenerationVoice {
  templateId: string | null;
  voiceId: string;
  name: string;
  role: string;
  gender: string;
  accent: string;
  locale: string;
  colors: [string, string];
  monogram: string;
  custom: boolean;
}

export interface Generation {
  id: string;
  title: string;
  text: string;
  voice: GenerationVoice;
  settings: Settings;
  audioUrl: string;
  fileName: string;
  format: AudioFormat;
  mime: string;
  bitrate: number | null;
  sampleRate: number;
  channels: number;
  duration: number;
  sizeBytes: number;
  lufs: number | null;
  peakDb: number;
  waveform: number[];
  warnings: string[];
  createdAt: string;
}

export interface TemplatesResponse {
  templates: Template[];
  toneProfiles: ToneProfile[];
  defaultPreviewText: string;
}

export interface LibraryResponse {
  items: Generation[];
  count: number;
}

export interface PreviewPayload {
  templateId?: string;
  voice?: Partial<VoiceSelection>;
}

export type ToastKind = 'success' | 'error' | 'info';

export interface ToastItem {
  id: number;
  message: string;
  kind: ToastKind;
}
