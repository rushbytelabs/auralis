import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { onPauseOthers, pauseOtherAudio } from '../lib/audioBus';
import { safeError } from '../lib/studio';
import type { PreviewPayload, ToastKind } from '../types';

type Notify = (message: string, kind?: ToastKind) => void;

/**
 * Owns the single preview <audio> element. Clips are fetched once, cached as
 * object URLs and stopped automatically whenever another player starts.
 */
export function usePreviewPlayer(notify: Notify) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlsRef = useRef<Map<string, string>>(new Map());
  const keyRef = useRef<string | null>(null);
  const loadingRef = useRef<string | null>(null);
  const [playingKey, setPlayingKey] = useState<string | null>(null);
  const [loadingKey, setLoadingKey] = useState<string | null>(null);

  useEffect(() => {
    return onPauseOthers('preview', () => {
      audioRef.current?.pause();
    });
  }, []);

  useEffect(() => {
    const urls = urlsRef.current;
    return () => {
      audioRef.current?.pause();
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls.clear();
    };
  }, []);

  const toggle = useCallback(
    async (key: string, payload: PreviewPayload) => {
      const audio = audioRef.current ?? new Audio();
      audio.preload = 'auto';
      audioRef.current = audio;

      if (keyRef.current === key && playingKey === key) {
        audio.pause();
        return;
      }
      if (loadingRef.current) return;

      // Stop whatever was playing the moment a new preview is requested, so
      // an old clip never keeps talking while the next one is being fetched.
      if (keyRef.current) {
        keyRef.current = null;
        audio.pause();
        setPlayingKey(null);
      }
      pauseOtherAudio('preview');

      loadingRef.current = key;
      setLoadingKey(key);
      try {
        let url = urlsRef.current.get(key);
        if (!url) {
          const blob = await api.preview(payload);
          url = URL.createObjectURL(blob);
          urlsRef.current.set(key, url);
        }

        keyRef.current = key;
        audio.onended = () => {
          if (keyRef.current === key) {
            keyRef.current = null;
            setPlayingKey(null);
          }
        };
        audio.onpause = () => {
          if (keyRef.current === key) {
            keyRef.current = null;
            setPlayingKey(null);
          }
        };
        audio.onerror = () => {
          if (keyRef.current === key) {
            keyRef.current = null;
            setPlayingKey(null);
            notify("That preview couldn't be played. Please try again.", 'error');
          }
        };
        audio.src = url;
        try {
          audio.currentTime = 0;
        } catch {
          // Some browsers disallow seeking before metadata; harmless.
        }
        await audio.play();
        setPlayingKey(key);
      } catch (error) {
        if (keyRef.current === key) {
          keyRef.current = null;
          setPlayingKey(null);
        }
        notify(safeError(error, "That preview couldn't be generated. Please try again."), 'error');
      } finally {
        if (loadingRef.current === key) loadingRef.current = null;
        setLoadingKey((current) => (current === key ? null : current));
      }
    },
    [notify, playingKey],
  );

  const stop = useCallback(() => {
    audioRef.current?.pause();
  }, []);

  return { toggle, stop, playingKey, loadingKey };
}
