/**
 * Tiny global audio bus so only one player is ever sounding at a time:
 * previews, the studio result and the library player all cooperate.
 */
export type AudioSource = 'preview' | 'result' | 'library';

const EVENT_NAME = 'auralis:pause-audio';

export function pauseOtherAudio(source: AudioSource): void {
  window.dispatchEvent(new CustomEvent<AudioSource>(EVENT_NAME, { detail: source }));
}

export function onPauseOthers(source: AudioSource, pause: () => void): () => void {
  const handler = (event: Event) => {
    const detail = (event as CustomEvent<AudioSource>).detail;
    if (detail !== source) pause();
  };
  window.addEventListener(EVENT_NAME, handler);
  return () => window.removeEventListener(EVENT_NAME, handler);
}
