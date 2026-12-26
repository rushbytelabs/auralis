import { memo, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  Pause,
  Play,
  Search,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import { scrollBehavior, TEMPLATE_CATEGORIES } from '../lib/studio';
import type { Template, VoiceSelection } from '../types';

interface VoiceStripProps {
  templates: Template[];
  activeVoice: VoiceSelection | null;
  onSelect: (template: Template) => void;
  onPreview: (template: Template) => void;
  playingKey: string | null;
  loadingKey: string | null;
  onOpenCatalog: () => void;
}

export const VoiceStrip = memo(function VoiceStrip({
  templates,
  activeVoice,
  onSelect,
  onPreview,
  playingKey,
  loadingKey,
  onOpenCatalog,
}: VoiceStripProps) {
  const [category, setCategory] = useState('All');
  const [query, setQuery] = useState('');
  const [canScroll, setCanScroll] = useState({ left: false, right: false });
  const stripRef = useRef<HTMLDivElement>(null);

  const categories = ['All', ...TEMPLATE_CATEGORIES];

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return templates.filter((template) => {
      if (category !== 'All' && !template.categories.includes(category)) return false;
      if (!needle) return true;
      return [template.name, template.role, template.accent, template.gender, ...template.tags, ...template.categories]
        .join(' ')
        .toLowerCase()
        .includes(needle);
    });
  }, [templates, category, query]);

  const updateScrollState = useCallback(() => {
    const el = stripRef.current;
    if (!el) return;
    const max = el.scrollWidth - el.clientWidth;
    const next = { left: el.scrollLeft > 4, right: max > 4 && el.scrollLeft < max - 4 };
    setCanScroll((prev) => (prev.left === next.left && prev.right === next.right ? prev : next));
  }, []);

  useEffect(() => {
    // A new filter or search starts from the beginning of the strip.
    stripRef.current?.scrollTo({ left: 0 });
  }, [category, query]);

  useEffect(() => {
    const el = stripRef.current;
    if (!el) return;
    updateScrollState();
    el.addEventListener('scroll', updateScrollState, { passive: true });
    let observer: ResizeObserver | undefined;
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(updateScrollState);
      observer.observe(el);
    }
    window.addEventListener('resize', updateScrollState);
    return () => {
      el.removeEventListener('scroll', updateScrollState);
      observer?.disconnect();
      window.removeEventListener('resize', updateScrollState);
    };
  }, [updateScrollState, filtered.length, category, query]);

  const scrollStrip = (direction: -1 | 1) => {
    const el = stripRef.current;
    if (!el) return;
    el.scrollBy({ left: direction * Math.max(260, el.clientWidth * 0.72), behavior: scrollBehavior() });
  };

  const selectedTemplateId = activeVoice && !activeVoice.custom ? activeVoice.templateId : null;

  return (
    <section className="voice-section" aria-labelledby="voice-templates-heading">
      <div className="section-head">
        <div className="section-head-copy">
          <div className="section-title-row">
            <h2 id="voice-templates-heading">Voice templates</h2>
            <span className="count-badge">{templates.length}</span>
          </div>
          <p>Studio-crafted starting points. Pick a voice, then shape every detail.</p>
        </div>
        <div className="voice-tools">
          <label className="search-field">
            <Search size={15} aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Find a voice…"
              aria-label="Search voice templates"
            />
            {query && (
              <button type="button" className="search-clear" onClick={() => setQuery('')} aria-label="Clear voice search">
                <X size={13} />
              </button>
            )}
          </label>
          <button type="button" className="btn-outline-accent" onClick={onOpenCatalog}>
            All voices <ArrowUpRight size={15} />
          </button>
        </div>
      </div>

      <div className="filter-row">
        <div className="chip-row" role="group" aria-label="Filter templates by use case">
          {categories.map((item) => (
            <button
              key={item}
              type="button"
              className={`filter-chip ${category === item ? 'is-active' : ''}`}
              onClick={() => setCategory(item)}
              aria-pressed={category === item}
            >
              {item}
            </button>
          ))}
        </div>
        <div className="strip-nav">
          <button
            type="button"
            className="icon-btn"
            onClick={() => scrollStrip(-1)}
            disabled={!canScroll.left}
            aria-label="Scroll templates left"
          >
            <ChevronLeft size={17} />
          </button>
          <button
            type="button"
            className="icon-btn"
            onClick={() => scrollStrip(1)}
            disabled={!canScroll.right}
            aria-label="Scroll templates right"
          >
            <ChevronRight size={17} />
          </button>
        </div>
      </div>

      {activeVoice?.custom && (
        <div className="custom-voice-banner">
          <span
            className="orb orb-sm"
            style={{ background: `linear-gradient(140deg, ${activeVoice.colors[0]}, ${activeVoice.colors[1]})` }}
            aria-hidden="true"
          >
            {activeVoice.monogram}
          </span>
          <span className="custom-voice-copy">
            <span className="custom-voice-kicker">
              <SlidersHorizontal size={12} /> Custom neural voice
            </span>
            <strong>{activeVoice.name}</strong>
            <span>
              {activeVoice.accent} · {activeVoice.gender}
            </span>
          </span>
          <span className="custom-voice-hint">Adjusted in Studio controls →</span>
        </div>
      )}

      <div className="strip-wrap">
        {filtered.length === 0 ? (
          <div className="strip-empty">
            <p>No templates match “{query || category}”.</p>
            <button
              type="button"
              className="btn-link"
              onClick={() => {
                setQuery('');
                setCategory('All');
              }}
            >
              Clear filters
            </button>
          </div>
        ) : (
          <div className="voice-strip" ref={stripRef}>
            {filtered.map((template, index) => {
              const selected = selectedTemplateId === template.id;
              const key = `template:${template.id}`;
              const playing = playingKey === key;
              const loading = loadingKey === key;
              const style = {
                '--c1': template.colors[0],
                '--c2': template.colors[1],
                '--i': index,
              } as CSSProperties;

              return (
                <article
                  key={template.id}
                  className={`voice-card ${selected ? 'is-selected' : ''} ${playing ? 'is-playing' : ''}`}
                  style={style}
                >
                  <button
                    type="button"
                    className="voice-card-select"
                    onClick={() => onSelect(template)}
                    aria-pressed={selected}
                    aria-label={`Use ${template.name}, ${template.role}. ${template.accent} ${template.gender}.`}
                  >
                    <span className="voice-card-top">
                      <span className="orb" aria-hidden="true">
                        {playing ? (
                          <span className="orb-eq">
                            <i />
                            <i />
                            <i />
                          </span>
                        ) : (
                          <span className="orb-letter">{template.monogram}</span>
                        )}
                      </span>
                    </span>

                    <span className="voice-card-meta">
                      <span className="voice-name">{template.name}</span>
                      <span className="voice-role">{template.role}</span>
                    </span>

                    <span className="voice-card-foot">
                      <span>{template.accent}</span>
                      <i aria-hidden="true" />
                      <span>{template.categories[0]}</span>
                    </span>
                  </button>

                  {selected && (
                    <span className="selected-mark" aria-hidden="true">
                      <Check size={12} strokeWidth={3} />
                    </span>
                  )}

                  <button
                    type="button"
                    className="preview-btn"
                    onClick={() => onPreview(template)}
                    aria-label={playing ? `Pause ${template.name} preview` : `Play ${template.name} preview`}
                    title={playing ? 'Pause preview' : 'Hear a sample'}
                  >
                    {loading ? (
                      <LoaderCircle size={15} className="spin" />
                    ) : playing ? (
                      <Pause size={13} fill="currentColor" />
                    ) : (
                      <Play size={13} fill="currentColor" className="play-nudge" />
                    )}
                  </button>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
});
