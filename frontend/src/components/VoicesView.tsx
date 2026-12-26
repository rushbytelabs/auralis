import { useMemo } from 'react';
import { ArrowRight, Check, LoaderCircle, Pause, Play, Sparkles } from 'lucide-react';
import { CatalogBrowser } from './CatalogBrowser';
import type { CatalogVoice, Template, ToneProfile, VoiceSelection } from '../types';

interface VoicesViewProps {
  templates: Template[];
  profiles: ToneProfile[];
  activeVoice: VoiceSelection | null;
  catalog: CatalogVoice[];
  catalogLoading: boolean;
  catalogError: string | null;
  onRetryCatalog: () => void;
  onUseTemplate: (template: Template) => void;
  onPreviewTemplate: (template: Template) => void;
  onUseCatalog: (voice: CatalogVoice) => void;
  onPreviewCatalog: (voice: CatalogVoice) => void;
  playingKey: string | null;
  loadingKey: string | null;
}

export function VoicesView({
  templates,
  profiles,
  activeVoice,
  catalog,
  catalogLoading,
  catalogError,
  onRetryCatalog,
  onUseTemplate,
  onPreviewTemplate,
  onUseCatalog,
  onPreviewCatalog,
  playingKey,
  loadingKey,
}: VoicesViewProps) {
  const featuredVoiceIds = useMemo(() => templates.map((template) => template.voiceId), [templates]);
  const profileNames = useMemo(() => new Map(profiles.map((profile) => [profile.id, profile.name])), [profiles]);

  return (
    <div className="view-shell">
      <header className="view-head">
        <div>
          <span className="eyebrow">Voice library</span>
          <h1>Find the right voice.</h1>
          <p>Fourteen studio-crafted templates, plus the full neural catalog for any language, accent or style.</p>
        </div>
        <div className="view-head-stat" aria-hidden="true">
          <Sparkles size={15} />
          <span>Every voice masters to broadcast-ready loudness</span>
        </div>
      </header>

      <section className="voices-section" aria-labelledby="curated-heading">
        <div className="sub-head">
          <div>
            <h2 id="curated-heading">Curated templates</h2>
            <p>Distinct personalities with recommended delivery and mastering already dialed in.</p>
          </div>
          <span className="count-badge">{templates.length} templates</span>
        </div>

        <div className="tpl-gallery">
          {templates.map((template) => {
            const key = `template:${template.id}`;
            const playing = playingKey === key;
            const loading = loadingKey === key;
            const selected = !!activeVoice && !activeVoice.custom && activeVoice.templateId === template.id;
            return (
              <article
                key={template.id}
                className={`tpl-card ${selected ? 'is-selected' : ''}`}
                style={{ ['--c1' as string]: template.colors[0], ['--c2' as string]: template.colors[1] }}
              >
                <div className="tpl-top">
                  <span className="orb orb-lg" aria-hidden="true">
                    {template.monogram}
                  </span>
                  <div className="tpl-id">
                    <h3>{template.name}</h3>
                    <p>{template.role}</p>
                  </div>
                  <button
                    type="button"
                    className="preview-circle"
                    onClick={() => onPreviewTemplate(template)}
                    aria-label={playing ? `Pause ${template.name} preview` : `Play ${template.name} preview`}
                    title={playing ? 'Pause preview' : 'Hear a sample'}
                  >
                    {loading ? (
                      <LoaderCircle size={15} className="spin" />
                    ) : playing ? (
                      <Pause size={13} fill="currentColor" />
                    ) : (
                      <Play size={14} fill="currentColor" className="play-nudge" />
                    )}
                  </button>
                </div>

                <p className="tpl-desc">{template.description}</p>

                <div className="tpl-tags">
                  <span className="tpl-tag tpl-tag-accent">{template.accent}</span>
                  <span className="tpl-tag">{template.gender}</span>
                  {template.tags.map((tag) => (
                    <span key={tag} className="tpl-tag">
                      {tag}
                    </span>
                  ))}
                </div>

                <div className="tpl-foot">
                  <span className="tpl-spec">
                    {profileNames.get(template.profileId) ?? 'Natural'} profile
                    <i aria-hidden="true" />
                    {template.defaults.targetLufs} LUFS
                  </span>
                  <button
                    type="button"
                    className={`btn-use-template ${selected ? 'is-selected' : ''}`}
                    onClick={() => onUseTemplate(template)}
                  >
                    {selected ? (
                      <>
                        <Check size={14} /> In studio
                      </>
                    ) : (
                      <>
                        Use voice <ArrowRight size={14} />
                      </>
                    )}
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      <section className="voices-section" aria-labelledby="catalog-heading">
        <div className="sub-head">
          <div>
            <h2 id="catalog-heading">Neural voice catalog</h2>
            <p>Pick any voice as a custom template. Preview it first, then shape the delivery in the studio.</p>
          </div>
        </div>
        <div className="catalog-shell">
          <CatalogBrowser
            voices={catalog}
            loading={catalogLoading}
            error={catalogError}
            onRetry={onRetryCatalog}
            onUse={onUseCatalog}
            onPreview={onPreviewCatalog}
            playingKey={playingKey}
            loadingKey={loadingKey}
            featuredVoiceIds={featuredVoiceIds}
          />
        </div>
      </section>
    </div>
  );
}
