import { useDeferredValue, useEffect, useMemo, useState } from 'react';
import { Globe2, LoaderCircle, Pause, Play, Plus, Search, X } from 'lucide-react';
import {
  CUSTOM_COLORS,
  hashString,
  languageLabel,
  localeLabel,
} from '../lib/studio';
import type { CatalogVoice } from '../types';

interface CatalogBrowserProps {
  voices: CatalogVoice[];
  loading: boolean;
  error: string | null;
  onRetry?: () => void;
  onUse: (voice: CatalogVoice) => void;
  onPreview: (voice: CatalogVoice) => void;
  playingKey: string | null;
  loadingKey: string | null;
  featuredVoiceIds?: string[];
}

const GENDERS = ['All', 'Female', 'Male'];

export function CatalogBrowser({
  voices,
  loading,
  error,
  onRetry,
  onUse,
  onPreview,
  playingKey,
  loadingKey,
  featuredVoiceIds = [],
}: CatalogBrowserProps) {
  const [query, setQuery] = useState('');
  const [language, setLanguage] = useState('en');
  const [gender, setGender] = useState('All');
  // Keep the search input itself instant even when filtering 300+ rows.
  const deferredQuery = useDeferredValue(query);

  const languageOptions = useMemo(() => {
    const counts = new Map<string, number>();
    for (const voice of voices) counts.set(voice.language, (counts.get(voice.language) ?? 0) + 1);
    return [...counts.entries()]
      .map(([code, count]) => ({ code, label: languageLabel(code), count }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [voices]);

  useEffect(() => {
    if (voices.length === 0) return;
    if (language !== 'all' && !voices.some((voice) => voice.language === language)) {
      setLanguage(voices.some((voice) => voice.language === 'en') ? 'en' : 'all');
    }
  }, [voices, language]);

  const pinnedIndex = useMemo(() => {
    const map = new Map<string, number>();
    featuredVoiceIds.forEach((id, index) => map.set(id, index));
    return map;
  }, [featuredVoiceIds]);

  const filtered = useMemo(() => {
    const needle = deferredQuery.trim().toLowerCase();
    const searching = needle.length > 0;
    const list = voices.filter((voice) => {
      if (gender !== 'All' && voice.gender !== gender) return false;
      if (!searching && language !== 'all' && voice.language !== language) return false;
      if (!needle) return true;
      return [
        voice.name,
        voice.id,
        voice.locale,
        localeLabel(voice.locale),
        languageLabel(voice.language),
        voice.gender,
        ...voice.personalities,
        ...voice.categories,
      ]
        .join(' ')
        .toLowerCase()
        .includes(needle);
    });
    return list.sort((a, b) => {
      const pa = pinnedIndex.get(a.id);
      const pb = pinnedIndex.get(b.id);
      if (pa !== undefined && pb !== undefined) return pa - pb;
      if (pa !== undefined) return -1;
      if (pb !== undefined) return 1;
      const localeCmp = localeLabel(a.locale).localeCompare(localeLabel(b.locale));
      return localeCmp !== 0 ? localeCmp : a.name.localeCompare(b.name);
    });
  }, [voices, deferredQuery, language, gender, pinnedIndex]);

  const queryActive = deferredQuery.trim().length > 0;

  return (
    <div className="catalog-browser">
      <div className="catalog-toolbar">
        <label className="search-field catalog-search">
          <Search size={15} aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={voices.length ? `Search ${voices.length} neural voices…` : 'Search neural voices…'}
            aria-label="Search neural voices"
          />
          {query && (
            <button type="button" className="search-clear" onClick={() => setQuery('')} aria-label="Clear catalog search">
              <X size={13} />
            </button>
          )}
        </label>

        <label className="select-field">
          <Globe2 size={15} aria-hidden="true" />
          <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label="Filter by language">
            <option value="all">All languages ({voices.length})</option>
            {languageOptions.map((option) => (
              <option key={option.code} value={option.code}>
                {option.label} ({option.count})
              </option>
            ))}
          </select>
        </label>

        <div className="segmented gender-segmented" role="group" aria-label="Filter by gender">
          {GENDERS.map((item) => (
            <button
              key={item}
              type="button"
              className={gender === item ? 'is-active' : ''}
              onClick={() => setGender(item)}
              aria-pressed={gender === item}
            >
              {item}
            </button>
          ))}
        </div>
      </div>

      <div className="catalog-status">
        {loading ? (
          <span>
            <LoaderCircle size={13} className="spin" /> Loading the full neural catalog…
          </span>
        ) : (
          <span>
            Showing <strong>{filtered.length}</strong> of {voices.length} voices
            {queryActive && language !== 'all' ? ' · searching every language' : ''}
          </span>
        )}
      </div>

      {error && !loading && voices.length === 0 && (
        <div className="catalog-error">
          <p>{error}</p>
          {onRetry && (
            <button type="button" className="btn-secondary" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      )}

      {loading && voices.length === 0 ? (
        <div className="catalog-skeleton" aria-hidden="true">
          {Array.from({ length: 7 }).map((_, index) => (
            <div key={index} className="skeleton-row">
              <span className="skeleton skeleton-orb" />
              <span className="skeleton skeleton-line" />
              <span className="skeleton skeleton-chip" />
              <span className="skeleton skeleton-btn" />
            </div>
          ))}
        </div>
      ) : filtered.length === 0 && !loading ? (
        <div className="catalog-empty">
          <span className="catalog-empty-orb" aria-hidden="true">
            <Search size={20} />
          </span>
          <h3>No voices match those filters.</h3>
          <p>Try a different spelling, widen the language filter, or clear your search.</p>
          <button
            type="button"
            className="btn-link"
            onClick={() => {
              setQuery('');
              setGender('All');
              setLanguage('all');
            }}
          >
            Reset catalog filters
          </button>
        </div>
      ) : (
        <div className="catalog-list" role="list">
          {filtered.map((voice) => {
            const key = `custom:${voice.id}`;
            const playing = playingKey === key;
            const loadingPreview = loadingKey === key;
            const colors = CUSTOM_COLORS[hashString(voice.id) % CUSTOM_COLORS.length];
            const initials = (voice.name.replace(/[^A-Za-z0-9]/g, '').charAt(0) || 'V').toUpperCase();
            const featured = pinnedIndex.has(voice.id);
            return (
              <div key={voice.id} className={`catalog-row ${playing ? 'is-playing' : ''}`} role="listitem">
                <span
                  className="cat-orb"
                  style={{ background: `linear-gradient(140deg, ${colors[0]}, ${colors[1]})` }}
                  aria-hidden="true"
                >
                  {initials}
                </span>
                <div className="cat-main">
                  <div className="cat-name-line">
                    <strong>{voice.name}</strong>
                    {voice.multilingual && <span className="cat-badge cat-badge-multi">Multilingual</span>}
                    {featured && <span className="cat-badge cat-badge-featured">Studio pick</span>}
                  </div>
                  <span className="cat-sub">
                    {localeLabel(voice.locale)} <i aria-hidden="true">·</i> {voice.gender}
                  </span>
                </div>
                <div className="cat-personalities" aria-hidden="true">
                  {voice.personalities.slice(0, 2).map((trait) => (
                    <span key={trait}>{trait}</span>
                  ))}
                </div>
                <button
                  type="button"
                  className="preview-btn cat-preview"
                  onClick={() => onPreview(voice)}
                  aria-label={playing ? `Pause ${voice.name} preview` : `Play ${voice.name} preview`}
                  title={playing ? 'Pause preview' : 'Hear a sample'}
                >
                  {loadingPreview ? (
                    <LoaderCircle size={15} className="spin" />
                  ) : playing ? (
                    <Pause size={13} fill="currentColor" />
                  ) : (
                    <Play size={13} fill="currentColor" className="play-nudge" />
                  )}
                </button>
                <button type="button" className="btn-use" onClick={() => onUse(voice)}>
                  <Plus size={14} /> Use voice
                </button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
