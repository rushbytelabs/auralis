import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from 'react';
import { api } from './api';
import { BootScreen } from './components/BootScreen';
import { CatalogBrowser } from './components/CatalogBrowser';
import { ConnectPanel } from './components/ConnectPanel';
import { ControlPanel } from './components/ControlPanel';
import { LibraryView } from './components/LibraryView';
import { ConfirmDialog, Modal } from './components/Modal';
import { GENERATION_STAGES, ResultDock } from './components/ResultDock';
import { ScriptEditor } from './components/ScriptEditor';
import { Sidebar } from './components/Sidebar';
import { ToastStack } from './components/Toasts';
import { TopBar } from './components/TopBar';
import { VoiceStrip } from './components/VoiceStrip';
import { VoicesView } from './components/VoicesView';
import { usePreviewPlayer } from './hooks/usePreviewPlayer';
import {
  DEFAULT_SCRIPT,
  DEFAULT_SETTINGS,
  DEFAULT_TONE,
  deriveTitle,
  dirDirty,
  downloadBlob,
  estimateSpeech,
  localeLabel,
  MAX_SCRIPT_CHARS,
  neutralDirection,
  PAUSE_TAG_RE,
  safeError,
  sanitizeSettings,
  scrollToTop,
  sanitizeStoredVoice,
  sanitizeVoiceFromGeneration,
  settingsForTemplate,
  templateToDirection,
  templateToVoice,
  voiceFromCatalog,
  voicePayload,
} from './lib/studio';
import type {
  CatalogVoice,
  Generation,
  Settings,
  Template,
  ToastItem,
  ToastKind,
  ToneProfile,
  View,
  VoiceSelection,
} from './types';

const DRAFT_KEY = 'auralis.studio.draft.v2';
const IS_MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || '');
const SHORTCUT_LABEL = IS_MAC ? '⌘↵' : 'Ctrl↵';

interface Draft {
  text: string;
  title: string;
  titleTouched: boolean;
  activeVoice: VoiceSelection;
  settings: Settings;
  resultId: string | null;
}

interface ConfirmState {
  title: string;
  body: ReactNode;
  confirmLabel: string;
  tone?: 'danger' | 'accent';
  run: () => Promise<boolean> | boolean;
}

function freshSettings(template: Template, profiles: ToneProfile[]): Settings {
  return sanitizeSettings(settingsForTemplate(template), profiles);
}

export default function App() {
  const [view, setView] = useState<View>('studio');
  const [templates, setTemplates] = useState<Template[]>([]);
  const [profiles, setProfiles] = useState<ToneProfile[]>([]);
  const [library, setLibrary] = useState<Generation[]>([]);
  const [activeVoice, setActiveVoice] = useState<VoiceSelection | null>(null);
  const [text, setText] = useState(DEFAULT_SCRIPT);
  const [title, setTitle] = useState('Untitled narration');
  const [titleTouched, setTitleTouched] = useState(false);
  const [settings, setSettings] = useState<Settings>({ ...DEFAULT_SETTINGS, tone: { ...DEFAULT_TONE } });
  const [result, setResult] = useState<Generation | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [stage, setStage] = useState(0);
  const [genError, setGenError] = useState<string | null>(null);

  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState<string | null>(null);

  const [catalog, setCatalog] = useState<CatalogVoice[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [catalogModalOpen, setCatalogModalOpen] = useState(false);
  const [connectOpen, setConnectOpen] = useState(false);

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastIdRef = useRef(0);
  const readyRef = useRef(false);
  const generatingRef = useRef(false);

  const [confirm, setConfirm] = useState<ConfirmState | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);

  const notify = useCallback((message: string, kind: ToastKind = 'info') => {
    const id = (toastIdRef.current += 1);
    setToasts((prev) => [...prev.slice(-2), { id, message, kind }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((toast) => toast.id !== id));
    }, kind === 'error' ? 5400 : 3800);
  }, []);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((toast) => toast.id !== id));
  }, []);

  const { toggle: togglePreview, playingKey, loadingKey, stop: stopPreview } = usePreviewPlayer(notify);

  // ---------------------------------------------------------------------
  // Boot: templates + library + restored draft
  // ---------------------------------------------------------------------
  const loadStudio = useCallback(async () => {
    setBooting(true);
    setBootError(null);
    try {
      const [templateResponse, libraryResponse] = await Promise.all([
        api.templates(),
        api.library().catch(() => ({ items: [] as Generation[], count: 0 })),
      ]);
      if (!templateResponse.templates.length) {
        throw new Error('No voice templates were returned. Check that the backend is running correctly.');
      }
      const loadedTemplates = templateResponse.templates;
      const loadedProfiles = templateResponse.toneProfiles;
      const loadedLibrary = libraryResponse.items ?? [];
      setTemplates(loadedTemplates);
      setProfiles(loadedProfiles);
      setLibrary(loadedLibrary);

      let restored = false;
      try {
        const raw = localStorage.getItem(DRAFT_KEY);
        if (raw) {
          const draft = JSON.parse(raw) as Partial<Draft>;
          const storedVoice = sanitizeStoredVoice(draft.activeVoice, loadedTemplates);
          if (storedVoice) {
            const storedText = typeof draft.text === 'string' ? draft.text.slice(0, MAX_SCRIPT_CHARS) : DEFAULT_SCRIPT;
            setActiveVoice(storedVoice);
            setSettings(sanitizeSettings(draft.settings, loadedProfiles));
            setText(storedText);
            if (typeof draft.title === 'string' && draft.title.trim()) {
              setTitle(draft.title.slice(0, 120));
              setTitleTouched(Boolean(draft.titleTouched));
            } else {
              setTitle(deriveTitle(storedText));
              setTitleTouched(false);
            }
            if (typeof draft.resultId === 'string') {
              const saved = loadedLibrary.find((item) => item.id === draft.resultId);
              if (saved) setResult(saved);
            }
            restored = true;
          }
        }
      } catch {
        // Ignore a corrupt draft and fall back to the default studio state.
      }

      if (!restored) {
        const first = loadedTemplates[0];
        setActiveVoice(templateToVoice(first));
        setSettings(sanitizeSettings(settingsForTemplate(first), loadedProfiles));
        setText(DEFAULT_SCRIPT);
        setTitle(deriveTitle(DEFAULT_SCRIPT));
        setTitleTouched(false);
        setResult(null);
      }
      readyRef.current = true;
      setBooting(false);
    } catch (error) {
      readyRef.current = false;
      setBootError(safeError(error, "The studio couldn't connect to its engine. Make sure the backend is running, then try again."));
      setBooting(false);
    }
  }, []);

  useEffect(() => {
    void loadStudio();
  }, [loadStudio]);

  const loadCatalog = useCallback(async () => {
    setCatalogLoading(true);
    setCatalogError(null);
    try {
      const voices = await api.catalog();
      setCatalog(voices);
    } catch (error) {
      setCatalogError(safeError(error, "The full voice catalog couldn't be loaded. Check your connection and try again."));
    } finally {
      setCatalogLoading(false);
    }
  }, []);

  useEffect(() => {
    if (booting || bootError) return;
    void loadCatalog();
  }, [booting, bootError, loadCatalog]);

  // ---------------------------------------------------------------------
  // Draft persistence
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (booting || bootError || !readyRef.current || !activeVoice) return;
    const timer = window.setTimeout(() => {
      try {
        const draft: Draft = {
          text,
          title,
          titleTouched,
          activeVoice,
          settings,
          resultId: result?.id ?? null,
        };
        localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
      } catch {
        // Storage can be full or blocked; the studio still works in-memory.
      }
    }, 350);
    return () => window.clearTimeout(timer);
  }, [booting, bootError, activeVoice, text, title, titleTouched, settings, result]);

  // ---------------------------------------------------------------------
  // Generation progress
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!isGenerating) {
      setStage(0);
      return;
    }
    setStage(0);
    const timer = window.setInterval(() => {
      setStage((current) => Math.min(current + 1, GENERATION_STAGES.length - 1));
    }, 2500);
    return () => window.clearInterval(timer);
  }, [isGenerating]);

  // ---------------------------------------------------------------------
  // Studio actions
  // ---------------------------------------------------------------------
  const stats = useMemo(
    () => estimateSpeech(text, { rate: settings.rate, paragraphPauseMs: settings.paragraphPauseMs }),
    [text, settings.rate, settings.paragraphPauseMs],
  );

  const updateSettings: Dispatch<SetStateAction<Settings>> = useCallback((action) => {
    setSettings(action);
    setGenError(null);
  }, []);

  const handleTextChange = useCallback(
    (next: string) => {
      setText(next);
      if (!titleTouched) setTitle(deriveTitle(next));
      if (genError) setGenError(null);
    },
    [genError, titleTouched],
  );

  const handleTitleChange = useCallback((next: string) => {
    setTitle(next.slice(0, 120));
    setTitleTouched(true);
  }, []);

  const selectTemplate = useCallback(
    (template: Template, options?: { switchView?: boolean }) => {
      setActiveVoice(templateToVoice(template));
      setSettings((prev) => settingsForTemplate(template, prev));
      setGenError(null);
      if (options?.switchView) {
        stopPreview();
        setView('studio');
        scrollToTop();
        notify(`${template.name} is ready in the studio.`, 'success');
      }
    },
    [notify, stopPreview],
  );

  const handleUseCatalogVoice = useCallback(
    (voice: CatalogVoice) => {
      stopPreview();
      const selection = voiceFromCatalog(voice);
      setActiveVoice(selection);
      setSettings((prev) => ({ ...prev, ...neutralDirection(profiles) }));
      setGenError(null);
      setCatalogModalOpen(false);
      setView('studio');
      scrollToTop();
      notify(`${selection.name} loaded as a custom voice. Shape it in Studio controls.`, 'success');
    },
    [notify, profiles, stopPreview],
  );

  const handlePreviewTemplate = useCallback(
    (template: Template) => {
      void togglePreview(`template:${template.id}`, { templateId: template.id });
    },
    [togglePreview],
  );

  const handlePreviewCatalog = useCallback(
    (voice: CatalogVoice) => {
      const selection = voiceFromCatalog(voice);
      void togglePreview(`custom:${voice.id}`, {
        voice: {
          voiceId: voice.id,
          name: voice.name,
          role: 'Custom neural voice',
          gender: voice.gender,
          accent: localeLabel(voice.locale),
          locale: voice.locale,
          colors: selection.colors,
          monogram: selection.monogram,
          custom: true,
        },
      });
    },
    [togglePreview],
  );

  const handleGenerate = useCallback(async () => {
    // The ref closes the tiny window where a double click or held shortcut
    // fires twice before React has applied the disabled state.
    if (generatingRef.current || !activeVoice) return;
    const clean = text.trim();
    if (!clean) {
      const message = 'Write a few words in the script before generating.';
      setGenError(message);
      notify('Your script is empty — add a few words first.', 'info');
      return;
    }
    if (!/[\p{L}\p{N}]/u.test(clean.replace(PAUSE_TAG_RE, ' '))) {
      const message = "Your script needs words to speak — punctuation and symbols can't be voiced on their own.";
      setGenError(message);
      notify(message, 'info');
      return;
    }
    const finalTitle = title.trim() || deriveTitle(clean);
    const payloadSettings = sanitizeSettings(settings, profiles);

    generatingRef.current = true;
    setIsGenerating(true);
    setStage(0);
    setGenError(null);
    stopPreview();
    if (finalTitle !== title) {
      setTitle(finalTitle);
      setTitleTouched(true);
    }

    try {
      const generation = await api.generate({
        text: clean,
        title: finalTitle,
        voice: voicePayload(activeVoice),
        settings: payloadSettings,
      });
      setResult(generation);
      setLibrary((prev) => [generation, ...prev.filter((item) => item.id !== generation.id)]);
      setTitle(generation.title);
      setTitleTouched(true);
      notify('Voice generated — saved to your library.', 'success');
      generation.warnings.forEach((warning) => notify(warning, 'info'));
    } catch (error) {
      const message = safeError(error, "The voice couldn't be generated right now. Please try again.");
      setGenError(message);
      notify(message, 'error');
    } finally {
      generatingRef.current = false;
      setIsGenerating(false);
    }
  }, [activeVoice, notify, profiles, settings, stopPreview, text, title]);

  const handleResetDirection = useCallback(() => {
    if (!activeVoice) return;
    const template = activeVoice.custom ? undefined : templates.find((item) => item.id === activeVoice.templateId);
    const baseline = template ? templateToDirection(template) : neutralDirection(profiles);
    setSettings((prev) => ({ ...prev, ...baseline }));
    setGenError(null);
    notify('Direction reset to the voice defaults.', 'info');
  }, [activeVoice, notify, profiles, templates]);

  const activeTemplate = activeVoice && !activeVoice.custom
    ? templates.find((item) => item.id === activeVoice.templateId) ?? null
    : null;
  const baselineDirection = activeVoice
    ? activeTemplate
      ? templateToDirection(activeTemplate)
      : neutralDirection(profiles)
    : {};
  const canResetDirection = activeVoice ? dirDirty(settings, baselineDirection) : false;

  // ---------------------------------------------------------------------
  // Library, navigation and downloads
  // ---------------------------------------------------------------------
  const handleDownload = useCallback(
    async (generation: Generation) => {
      try {
        const response = await fetch(generation.audioUrl);
        if (!response.ok) throw new Error(`Download failed (${response.status})`);
        const blob = await response.blob();
        downloadBlob(blob, generation.fileName);
        notify(`Downloaded ${generation.fileName}`, 'success');
      } catch {
        notify("The download couldn't start. Check that the audio file is still available and try again.", 'error');
      }
    },
    [notify],
  );

  const handleOpenGeneration = useCallback(
    (generation: Generation) => {
      stopPreview();
      const restoredVoice = sanitizeVoiceFromGeneration(generation.voice);
      // Prefer fresh template metadata when the render came from a curated template.
      const template = !restoredVoice.custom && restoredVoice.templateId
        ? templates.find((item) => item.id === restoredVoice.templateId)
        : undefined;
      setActiveVoice(template ? templateToVoice(template) : restoredVoice);
      setSettings(sanitizeSettings(generation.settings, profiles));
      setText(generation.text.slice(0, MAX_SCRIPT_CHARS));
      setTitle(generation.title);
      setTitleTouched(true);
      setResult(generation);
      setGenError(null);
      setView('studio');
      scrollToTop();
      notify(`Loaded “${generation.title}” into the studio.`, 'info');
    },
    [notify, profiles, stopPreview, templates],
  );

  const requestDelete = useCallback(
    (generation: Generation) => {
      setConfirm({
        title: 'Delete this render?',
        tone: 'danger',
        confirmLabel: 'Delete render',
        body: (
          <p>
            <strong>“{generation.title}”</strong> will be removed from your library along with its audio file. This can't be
            undone.
          </p>
        ),
        run: async () => {
          try {
            await api.deleteGeneration(generation.id);
            setLibrary((prev) => prev.filter((item) => item.id !== generation.id));
            setResult((prev) => (prev?.id === generation.id ? null : prev));
            notify('Render deleted.', 'success');
            return true;
          } catch (error) {
            notify(safeError(error, "That render couldn't be deleted. Please try again."), 'error');
            return false;
          }
        },
      });
    },
    [notify],
  );

  const startFreshProject = useCallback(() => {
    const first = templates[0];
    if (!first) return;
    stopPreview();
    setText('');
    setTitle('Untitled narration');
    setTitleTouched(false);
    setActiveVoice(templateToVoice(first));
    setSettings(freshSettings(first, profiles));
    setResult(null);
    setGenError(null);
    setView('studio');
    scrollToTop();
    notify('Fresh project started.', 'success');
  }, [notify, profiles, stopPreview, templates]);

  const requestNewProject = useCallback(() => {
    if (isGenerating) {
      notify('Hold on — the current render is still finishing.', 'info');
      return;
    }
    if (!text.trim() && !result) {
      startFreshProject();
      return;
    }
    setConfirm({
      title: 'Start a new project?',
      tone: 'accent',
      confirmLabel: 'Start new project',
      body: (
        <p>
          This clears the current script, voice direction and render preview. Your saved library stays untouched.
        </p>
      ),
      run: () => {
        startFreshProject();
        return true;
      },
    });
  }, [isGenerating, notify, result, startFreshProject, text]);

  const handleConfirm = useCallback(async () => {
    if (!confirm || confirmBusy) return;
    setConfirmBusy(true);
    try {
      const shouldClose = await confirm.run();
      if (shouldClose) setConfirm(null);
    } finally {
      setConfirmBusy(false);
    }
  }, [confirm, confirmBusy]);

  const closeConfirm = useCallback(() => {
    if (!confirmBusy) setConfirm(null);
  }, [confirmBusy]);

  const closeCatalogModal = useCallback(() => {
    stopPreview();
    setCatalogModalOpen(false);
  }, [stopPreview]);

  const openCatalogModal = useCallback(() => setCatalogModalOpen(true), []);
  const openConnect = useCallback(() => setConnectOpen(true), []);
  const closeConnect = useCallback(() => setConnectOpen(false), []);
  const recent = useMemo(() => library.slice(0, 3), [library]);
  const estimatedSeconds = useMemo(() => Math.max(1, Math.round(stats.seconds)), [stats.seconds]);
  const runGenerate = useCallback(() => {
    void handleGenerate();
  }, [handleGenerate]);

  const handleNavigate = useCallback(
    (next: View) => {
      stopPreview();
      setCatalogModalOpen(false);
      setConnectOpen(false);
      setView(next);
    },
    [stopPreview],
  );

  // Global generate shortcut (⌘/Ctrl + Enter)
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.key !== 'Enter') return;
      if (view !== 'studio' || catalogModalOpen || connectOpen || confirm || booting || bootError) return;
      event.preventDefault();
      void handleGenerate();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [view, catalogModalOpen, connectOpen, confirm, booting, bootError, handleGenerate]);

  // ---------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------
  if (booting || bootError) {
    return <BootScreen error={bootError} onRetry={() => void loadStudio()} />;
  }

  if (!activeVoice) {
    return <BootScreen error="The studio couldn't load a voice to start with." onRetry={() => void loadStudio()} />;
  }

  const featuredVoiceIds = templates.map((template) => template.voiceId);

  return (
    <div className="app-shell">
      <Sidebar
        view={view}
        onNavigate={handleNavigate}
        recent={recent}
        libraryCount={library.length}
        onOpenRecent={handleOpenGeneration}
        onOpenConnect={openConnect}
        voiceCount={catalog.length > 0 ? catalog.length : null}
      />

      <main className="app-main">
        {view === 'studio' && (
          <div className="studio-view">
            <TopBar
              title={title}
              onTitleChange={handleTitleChange}
              onNewProject={requestNewProject}
              generating={isGenerating}
            />

            <VoiceStrip
              templates={templates}
              activeVoice={activeVoice}
              onSelect={selectTemplate}
              onPreview={handlePreviewTemplate}
              playingKey={playingKey}
              loadingKey={loadingKey}
              onOpenCatalog={openCatalogModal}
            />

            <div className="studio-grid">
              <div className="studio-left">
                <ScriptEditor text={text} onChange={handleTextChange} stats={stats} />
                <ResultDock
                  result={result}
                  isGenerating={isGenerating}
                  stage={stage}
                  error={genError}
                  shortcutLabel={SHORTCUT_LABEL}
                  onDownload={handleDownload}
                  onRetry={runGenerate}
                />
              </div>

              <ControlPanel
                voice={activeVoice}
                settings={settings}
                setSettings={updateSettings}
                profiles={profiles}
                onReset={handleResetDirection}
                canReset={canResetDirection}
                onGenerate={runGenerate}
                isGenerating={isGenerating}
                estimatedSeconds={estimatedSeconds}
                shortcutLabel={SHORTCUT_LABEL}
              />
            </div>
          </div>
        )}

        {view === 'library' && (
          <LibraryView
            items={library}
            onOpen={handleOpenGeneration}
            onDownload={handleDownload}
            onDeleteRequest={requestDelete}
            onGoStudio={() => handleNavigate('studio')}
            notify={notify}
          />
        )}

        {view === 'voices' && (
          <VoicesView
            templates={templates}
            profiles={profiles}
            activeVoice={activeVoice}
            catalog={catalog}
            catalogLoading={catalogLoading}
            catalogError={catalogError}
            onRetryCatalog={() => void loadCatalog()}
            onUseTemplate={(template) => selectTemplate(template, { switchView: true })}
            onPreviewTemplate={handlePreviewTemplate}
            onUseCatalog={handleUseCatalogVoice}
            onPreviewCatalog={handlePreviewCatalog}
            playingKey={playingKey}
            loadingKey={loadingKey}
          />
        )}
      </main>

      <Modal
        open={catalogModalOpen}
        onClose={closeCatalogModal}
        title="Neural voice catalog"
        subtitle="Every voice in the neural engine. Search any language, preview a line, then make it yours."
        size="lg"
      >
        <CatalogBrowser
          voices={catalog}
          loading={catalogLoading}
          error={catalogError}
          onRetry={() => void loadCatalog()}
          onUse={handleUseCatalogVoice}
          onPreview={handlePreviewCatalog}
          playingKey={playingKey}
          loadingKey={loadingKey}
          featuredVoiceIds={featuredVoiceIds}
        />
      </Modal>

      <Modal
        open={connectOpen}
        onClose={closeConnect}
        title="Connect Auralis"
        subtitle="Use the studio from your desktop, or let AI agents call it directly over MCP."
        size="lg"
      >
        <ConnectPanel notify={notify} />
      </Modal>

      <ConfirmDialog
        open={!!confirm}
        title={confirm?.title ?? ''}
        body={confirm?.body}
        confirmLabel={confirm?.confirmLabel ?? 'Confirm'}
        tone={confirm?.tone}
        busy={confirmBusy}
        onConfirm={() => void handleConfirm()}
        onClose={closeConfirm}
      />

      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
