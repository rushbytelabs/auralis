<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg">
  <img src="docs/assets/banner-light.svg" alt="Auralis — AI Voice Studio: studio-grade AI voiceovers from a plain script" width="100%">
</picture>

<p align="center">
  <img src="brand/auralis-icon-1024.png" alt="Auralis app icon" width="84" />
</p>

<p align="center">
  <a href="https://github.com/rushbytelabs/auralis/releases/latest"><img src="https://img.shields.io/github/v/release/rushbytelabs/auralis?style=flat-square&label=release&color=4d7c0f" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4d7c0f?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0d9488?style=flat-square&logo=windows11&logoColor=white" alt="Platform: Windows 10/11 x64">
  <img src="https://img.shields.io/badge/Electron-45-47848f?style=flat-square&logo=electron&logoColor=white" alt="Electron 45">
  <img src="https://img.shields.io/badge/React-19-61dafb?style=flat-square&logo=react&logoColor=white" alt="React 19">
  <img src="https://img.shields.io/badge/TypeScript-5.9-3178c6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript 5.9">
  <img src="https://img.shields.io/badge/Python-3.10-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10">
  <img src="https://img.shields.io/badge/MCP-10%20tools-0d9488?style=flat-square" alt="MCP server with 10 tools">
</p>

**Auralis — AI Voice Studio** turns a plain script into a studio-grade voiceover. Fourteen fully directed voice templates and a 300+ neural voice catalog, a real DSP mastering chain, ITU-R BS.1770 loudness normalisation, and MP3 / WAV / FLAC export — wrapped in a fast Electron desktop app with a bundled Python engine and a built-in MCP server that lets AI agents render voiceovers for you.

<p align="center"><b>Windows 10 (1809+) / 11 · x64 · free and open source (MIT)</b></p>

- **Desktop app** — `Auralis.exe`: Electron shell + bundled Python engine, nothing to install separately.
- **Installer** — `Auralis-Setup-1.0.0.exe`: Inno Setup, per-user, no admin prompt, custom Auralis branding throughout.
- **AI-ready** — a 10-tool Model Context Protocol (MCP) server so OpenCode, Claude Desktop, Cursor or any MCP client can render voiceovers for you.
- **Private by design** — no accounts, no API keys, no telemetry. Scripts, renders and library stay on your machine.

> **Internet connection required for voice synthesis.** Neural voices come from the Edge TTS service. Mastering, encoding, library storage and previews all happen on your machine.

---

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/01-studio.png" alt="Auralis Studio with voice templates, script editor, mastering controls and the latest render waveform" width="100%"></td>
    <td width="50%"><img src="docs/screenshots/02-library.png" alt="Auralis Library with saved renders, waveforms, format metadata and script previews" width="100%"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/03-voices.png" alt="Auralis Voices view with the 14 curated voice templates, tags and sample playback" width="100%"></td>
    <td width="50%"><img src="docs/screenshots/04-connect-ai.png" alt="Connect AI panel showing the MCP configuration snippet and one-click client registration" width="100%"></td>
  </tr>
</table>

<p align="center"><sub><b>Studio</b> · <b>Library</b> · <b>Voices</b> · <b>Connect AI</b> — the four surfaces of the app at 1440 × 900.</sub></p>

---

## Install

1. Download **`Auralis-Setup-1.0.0.exe`** from the [latest release](https://github.com/rushbytelabs/auralis/releases/latest).
2. Run the installer. Pick where to install (default: `%LOCALAPPDATA%\Programs\Auralis`, no administrator rights needed) and finish the wizard.
3. Auralis starts automatically. Keep the **Start Menu → Auralis** shortcut (and optional desktop shortcut) for next time.

**Uninstall:** Windows Settings → Apps → **Auralis — AI Voice Studio** → Uninstall.
Installing a newer version over an older one keeps your library. Uninstalling leaves your library in `%LOCALAPPDATA%\Auralis\data` so nothing you made is lost — delete that folder yourself if you want a clean slate.

### What launch looks like

A branded splash appears within a second while the bundled engine wakes up (2–3 seconds on a warm machine), then the studio window opens with your library and templates already loaded — about 4 seconds from double-click to an interactive studio on a warm launch. The very first launch after installing can take around 20 seconds while caches initialize. The engine keeps running as a child process of the app and stops when you close it. If Auralis is already running, launching again focuses the existing window.

---

## Features

### Voice templates
Fourteen fully directed voices, each with its own neural voice, pace, pitch, pause rhythm and mastering profile. Pick one and you are ready to generate; or use it as a starting point and make it yours.

| Template | Personality | Voice | Accent | Profile |
|---|---|---|---|---|
| **Atlas** | The trusted narrator | Andrew | American · Male | Cinematic |
| **Nova** | The signature presenter | Ava | American · Female | Crisp |
| **Muse** | The warm storyteller | Emma | American · Female | Intimate |
| **Orion** | The late-night confidant | Brian | American · Male | Natural |
| **Sable** | The newsroom anchor | Aria | American · Female | Broadcast |
| **Ledger** | The boardroom voice | Christopher | American · Male | Broadcast |
| **Quill** | The British narrator | Ryan | British · Male | Cinematic |
| **Wren** | The British editor | Sonia | British · Female | Crisp |
| **Coast** | The sunlit optimist | Natasha | Australian · Female | Natural |
| **Solace** | The calm guide | Jenny | American · Female | Intimate |
| **Spark** | The product hype | Michelle | American · Female | Crisp |
| **Vector** | The tech explainer | Steffan | American · Male | Natural |
| **Maple** | The friendly support voice | Clara | Canadian · Female | Natural |
| **Indigo** | The global storyteller | Neerja | Indian · Female | Natural |

Every card has a **live sample** button. **All voices** opens the neural catalog — 300+ voices across dozens of languages, each previewed in its native language.

### Script editor
- Up to **5,000 characters** per render, with live word count and runtime estimate.
- Three built-in sample scripts (*Brand film*, *Product launch*, *Podcast intro*).
- **Line breaks become natural pauses**, tuned by the *Paragraph pause* control.
- **Inline pause directions** for exact timing anywhere:
  - `[pause]` → 650 ms
  - `[short pause]` → 300 ms
  - `[long pause]` → 1200 ms
  - `[pause 1.5s]` or `[pause 750ms]` → any beat from 50 ms to 5 s
- `Insert pause` and `Long pause` buttons drop a beat in at your cursor.

### Studio controls — advanced options
Three tabs, every control wired to real audio processing:

**Delivery**
- **Pace** — −30% to +40% (unhurried → kinetic)
- **Pitch** — −15 Hz to +15 Hz
- **Level** — source loudness trim
- **Paragraph pause** — 150 ms to 1.5 s beats between lines
- **Pronunciation studio** — up to 20 custom respellings per render (e.g. `NVIDIA → en-vid-ee-uh`, `Auralis → aw-RAH-lis`). Whole-word, case-insensitive, and longer phrases win.

**Mastering**
- **Tone profiles** — Natural, Broadcast, Cinematic, Crisp, Intimate — or roll your own.
- **Warmth** (low shelf @ 175 Hz), **Presence** (peak @ 3.2 kHz), **Air** (high shelf @ 7.2 kHz): −6 to +6 dB each.
- **Compression** — 0–80% gentle voice levelling with smoothed RMS detection.
- **Room ambience** — 0–30% of a generated, decorrelated stereo room for depth and air.
- **Loudness normalisation** — ITU-R BS.1770 loudness targeting at **−12 / −14 / −16 / −18 LUFS**, or manual output trim when normalisation is off.
- **Peak ceiling** of −1 dBFS is always enforced.

**Export**
- **MP3** at 128 / 192 / 256 / 320 kbps via LAME
- **WAV** 24-bit PCM (studio master)
- **FLAC** 24-bit lossless
- **44.1 kHz** or **48 kHz** sample rate
- **Mono** or **Stereo** (stereo lets room ambience breathe; dry stereo is dual-mono)

### Player & library
- Real waveform display with click / drag / arrow-key scrubbing, play-pause, elapsed and total time.
- One-click download with a clean, title-based filename.
- Every render is saved automatically to the **Library** with its script, voice, settings, format details, measured LUFS, file size and waveform.
- Play, seek, download, delete, or **Open in Studio** — which restores the script, voice, settings and audio exactly as they were rendered.
- The Studio draft (script, title, selected voice, all settings, latest render) is saved automatically and restored after a launch.
- Recent renders appear in the sidebar for quick access.

### Neural voice catalog
- 300+ voices in one searchable browser — filter by language and gender.
- Search spans **every language**; language filter and gender filter narrow the list.
- Previews play in the voice's native language for major locales.
- Any catalog voice can be used as a **custom neural voice**, with all delivery and mastering controls available.

---

## Use Auralis from AI agents (MCP)

Auralis ships a **Model Context Protocol server** so AI clients can generate voiceovers directly as a tool — using the exact same engine, templates, mastering and library as the studio.

### One-click setup (desktop app)

Open the desktop app → sidebar → **Connect AI**.

- Auralis detects **OpenCode**, **Claude Desktop** and **Cursor** on this machine and shows whether each one already points at this installation.
- **Connect** registers the `auralis` server (to the bundled engine runtime inside the install folder).
- **Disconnect** removes it. **Rescan** re-checks configs.
- For any other MCP client, copy the JSON snippet shown in the panel.

Registered entries point at the installed runtime, e.g.:

```jsonc
// OpenCode (~/.config/opencode/opencode.json)
"mcp": {
  "servers": {
    "auralis": {
      "type": "local",
      "command": [
        "C:\\Users\\<you>\\AppData\\Local\\Programs\\Auralis\\resources\\engine\\python.exe",
        "C:\\Users\\<you>\\AppData\\Local\\Programs\\Auralis\\resources\\engine\\backend\\run_mcp.py"
      ],
      "enabled": true
    }
  }
}
```

```jsonc
// Claude Desktop / Cursor (mcpServers)
"mcpServers": {
  "auralis": {
    "command": "C:\\Users\\<you>\\AppData\\Local\\Programs\\Auralis\\resources\\engine\\python.exe",
    "args": [
      "C:\\Users\\<you>\\AppData\\Local\\Programs\\Auralis\\resources\\engine\\backend\\run_mcp.py"
    ]
  }
}
```

### Command line (installed app)

```powershell
& "$env:LOCALAPPDATA\Programs\Auralis\Auralis.exe" --mcp-status
& "$env:LOCALAPPDATA\Programs\Auralis\Auralis.exe" --mcp-register opencode
& "$env:LOCALAPPDATA\Programs\Auralis\Auralis.exe" --mcp-unregister claude
```

The command prints JSON and exits without opening the studio.

### How the engine is shared

- The MCP server reads the same data folder as the desktop app (`%LOCALAPPDATA%\Auralis\data`).
- If the studio is open, MCP tools reuse its running engine — no second process, no port juggling.
- If nothing is running, the first `preview_voice` / `generate_voice` call starts the bundled engine automatically in the background (normally on `127.0.0.1:8000`, or the first free port in 8000–8011) and keeps using it.
- The studio and the MCP server coordinate through `runtime.json` in the data folder, so both always find the same engine.

### MCP tools

| Tool | What it does |
|---|---|
| `list_presets` | 10 ready-made directions: `profile_intro`, `podcast_intro`, `documentary`, `audiobook`, `explainer`, `ad_read`, `social_hook`, `calm_guide`, `corporate_update`, `british_narrator` |
| `list_voice_templates` | Search/filter the 14 curated templates |
| `list_voices` | Search the 300+ neural catalog by text, language code and gender |
| `preview_voice` | Save a short MP3 sample of a template or catalog voice |
| `generate_voice` | Render + master a script using a preset/voice and optional overrides |
| `regenerate` | New take from an existing render with optional new script/overrides |
| `get_generation` / `list_generations` | Read saved renders and metadata |
| `delete_generation` | Remove a library render |
| `studio_status` | Check or start the local engine |

**Ask things like:**

```text
Use Auralis to generate a 15-second podcast intro in the Orion voice and save it in ./audio.
Use Auralis preset profile_intro, voice Atlas, WAV 48 kHz mono, for this script: "..."
Make a calmer take of the last render with 30% room ambience and tell me where the file is.
```

- **Outputs:** renders are saved in the Auralis library and copied to `<output_dir>/<slug>-<id>.<ext>` (default `./auralis-audio/` under the client's working directory). Use `audio_path` from the tool result in your project.
- **Every tool** returns JSON with `ok`; failures include `error.code`, `error.message`, `error.retryable` and a hint (`INVALID_INPUT` / `INVALID_OVERRIDES` for bad values, `GENERATION_NOT_FOUND` or `VOICE_NOT_FOUND` for missing items, `ENGINE_UNAVAILABLE` when the studio can't be reached, `RATE_LIMITED` when the speech service throttles). Pass `request_id` for idempotent retries.
- **Quicker starts:** the first render when no engine is running takes ~5–15 s (engine boot + audio stack); later renders take 2–8 s.

---

## Where your files live

| What | Default location |
|---|---|
| App install | `%LOCALAPPDATA%\Programs\Auralis\` (override in the installer) |
| Bundled engine | `<install>\resources\engine\` (Python 3.10 runtime, backend, frontend) |
| Library, audio, previews, catalog cache | `%LOCALAPPDATA%\Auralis\data\` |
| Engine log | `%LOCALAPPDATA%\Auralis\data\engine.log` |
| Desktop logs + window state | `%LOCALAPPDATA%\Auralis\logs\` · `%APPDATA%\Auralis\` |

Environment overrides (desktop app and engine): `AURALIS_DATA_DIR`, `AURALIS_LOGS_DIR`, `AURALIS_URL` (attach to a specific engine URL). The **Connect AI** panel has buttons that open the data and logs folders for you.

---

## Audio pipeline

1. **Plan** — script is parsed into paragraphs, sentence-safe chunks (max ~850 chars) and pause/silence events.
2. **Synthesize** — Edge neural TTS renders each chunk at 24 kHz with your pace/pitch/level, up to 3 chunks in parallel, with automatic retries and a safe fallback voice for known-flaky multilingual IDs.
3. **Clean** — outer padding is trimmed per chunk while preserving intentional beats.
4. **Shape** — 68 Hz high-pass, then warmth/presence/air shelves and RMS-based levelling compression at the native rate.
5. **Upsample** — high-quality polyphase resampling to 44.1 or 48 kHz.
6. **Space** — optional stereo convolution ambience using a synthesised small-room impulse response.
7. **Master** — LUFS measurement/normalisation to target, −1 dBFS peak ceiling, micro fades.
8. **Encode** — LAME MP3 (via bundled FFmpeg) or 24-bit WAV/FLAC (via libsndfile). Mastering and encoding run off the event loop so the interface stays responsive.
9. **Store** — audio lands in `<data>\audio\`, metadata in `<data>\library.json`, waveform peaks in the record.

---

## Project structure

```
auralis/
├─ desktop/                     Electron shell (Auralis.exe)
│  ├─ main.js                   lifecycle, splash → window, menus, IPC, MCP CLI, single instance
│  ├─ preload.js                window.auralis bridge (info, folders, MCP clients, clipboard)
│  ├─ splash.html / splash-preload.js   instant branded splash window
│  ├─ lib/layout.js             packaged vs dev paths, data/log folders, launch specs
│  ├─ lib/engine.js             engine reuse / spawn / health polling / shutdown
│  ├─ lib/mcp-clients.js        OpenCode · Claude Desktop · Cursor MCP registration
│  ├─ assets/                   bundled UI fonts for the splash
│  └─ build/icon.ico|png        app icon (window, taskbar, exe)
├─ installer/
│  ├─ auralis.iss               Inno Setup script → release\Auralis-Setup-1.0.0.exe
│  └─ assets/                   app .ico + custom wizard BMPs (7 sizes each, large + small)
├─ backend/
│  ├─ app/
│  │  ├─ main.py                FastAPI routes, validation, preview cache, static hosting
│  │  ├─ engine.py              script planner, Edge synthesis, DSP mastering, encoding
│  │  ├─ voices.py              templates, tone profiles, catalog cache, localized previews
│  │  ├─ store.py               data dir resolution + local JSON library
│  │  ├─ runtime.py             runtime.json discovery for studio ⇄ MCP ⇄ engine
│  │  ├─ text_rules.py          pause tags + pronunciation rules
│  │  ├─ models.py              Pydantic request models and limits
│  │  └─ mcp_server.py          10 MCP tools (auto-start + engine reuse)
│  ├─ engine_entry.py           one entry point: --engine [--port N] or MCP stdio
│  ├─ run_mcp.py                cwd-independent MCP stdio launcher
│  ├─ tests/                    offline unit tests (24 total)
│  ├─ requirements.txt
│  └─ requirements-dev.txt
├─ frontend/
│  ├─ src/                      React 19 + TypeScript + Vite interface
│  ├─ public/                   favicons, manifest, app icons
│  └─ dist/                     production interface served by the engine (generated)
├─ brand/                       canonical logo SVG + icon PNG
├─ docs/
│  ├─ assets/                   animated title banners (light + dark SVG)
│  └─ screenshots/              real captures of the current app
├─ scripts/
│  ├─ build_brand_assets.py     regenerates logo, icons, favicons and wizard BMPs
│  ├─ build_engine_bundle.py    stages build\stage\engine (embeddable Python + deps + app)
│  ├─ package_desktop.mjs       @electron/packager → build\app\Auralis
│  ├─ build_installer.ps1       one-command release build (web, engine, app, installer)
│  └─ verify_bundle.py          end-to-end engine + MCP verification
├─ data/                        dev library (source-mode runs; runtime files are git-ignored)
├─ start.bat                    dev launcher: browser studio on http://127.0.0.1:8000
└─ .github/workflows/ci.yml     tests + typecheck on every push and pull request
```

Build intermediates (`build/`), installer output (`release/`), dependencies and runtime data are git-ignored and rebuilt by the scripts above.

---

## Development

Requires **Python 3.10 x64** and **Node.js 22+** (developed on Node 24). Windows 10/11.

### Run the browser studio from source

```powershell
start.bat
```

or manually:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. `start.bat` sets everything up on first run and opens the browser for you.

### Run the desktop shell in dev mode

```powershell
cd desktop
npm install
npm start
```

The dev shell reuses an engine on port 8000 if one is running; otherwise it spawns the workspace `backend\.venv` engine on the first free port. Data defaults to `%LOCALAPPDATA%\Auralis\data` unless `AURALIS_DATA_DIR` is set.

### Hot-reload frontend

```powershell
# Terminal 1 — API on :8000
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2 — Vite dev server on :5173 (proxies /api and /media)
cd frontend
npm install
npm run dev
```

### Tests

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

24 offline tests: engine / DSP (13) and MCP tools (11). They need no network and no running engine.

### Build the installer (full release)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1
```

This builds the frontend (`npm run build`), stages the embedded Python engine (`build_engine_bundle.py`), packages the Electron shell (`package_desktop.mjs` → `build\app\Auralis`), and compiles `installer\auralis.iss` with Inno Setup 6 (`ISCC.exe`) into `release\Auralis-Setup-1.0.0.exe`.

Requirements: Python 3.10 x64 (venv in `backend\.venv`), Node.js 22+, Inno Setup 6.7+ at `C:\Program Files (x86)\Inno Setup 6`.

Verify a staged or installed bundle end to end:

```powershell
backend\.venv\Scripts\python.exe scripts\verify_bundle.py --label stage
backend\.venv\Scripts\python.exe scripts\verify_bundle.py --engine-dir "$env:LOCALAPPDATA\Programs\Auralis\resources\engine" --label installed
```

### API at a glance

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service status, app name, version, library count |
| `GET` | `/api/templates` | 14 templates, 5 tone profiles, preview text |
| `GET` | `/api/catalog` | Full neural voice catalog (disk-cached) |
| `POST` | `/api/preview` | Generate/cache a voice sample (template or custom voice) |
| `POST` | `/api/generate` | Render, master, encode and save a generation |
| `GET` | `/api/library` | Saved generations, newest first |
| `DELETE` | `/api/library/{id}` | Remove a generation and its audio file |
| `GET` | `/media/audio/{file}` | Stream/download rendered audio |

Interactive API docs are available at **http://127.0.0.1:8000/docs** while the engine runs.

---

## Notes, limits & troubleshooting

- **Voices need the network.** If the neural service is slow or unreachable, Auralis retries automatically and then shows a clear error without losing your script. Known-flaky multilingual voices fall back to a stable studio sibling and note it on the render.
- **Privacy:** your script text is sent to the Edge neural TTS service to produce audio. Your library, drafts and files never leave your machine. There is no telemetry.
- **Limits:** 5,000 characters per script · 20 pronunciation rules in the UI (40 in the API) · maximum 30 s of total pauses per script · 5 s max for a single `[pause …]` direction.
- **Port already in use?** The desktop app tries 8000 then the next free port up to 8011 automatically. For manual runs, pass `--port 8001` and open that address.
- **Auralis starts slowly or shows "Engine didn't wake up"?** Open the logs folder from the splash error screen or the Connect AI panel (`%LOCALAPPDATA%\Auralis\data\engine.log` and `%LOCALAPPDATA%\Auralis\logs\`). A firewall or security tool blocking `python.exe` from listening on localhost is the usual cause.
- **Reset the studio data:** close Auralis, then delete `%LOCALAPPDATA%\Auralis\data\audio\*`, `previews\*` and `library.json`. In source mode the same files live in `data\`. They are recreated on the next start.
- **Rebuild the interface:** `cd frontend && npm run build` (in source mode the engine serves the rebuilt `frontend\dist` after a restart; the installed app bundles its own copy inside `resources\engine`).
- **Fonts** are bundled locally via `@fontsource` (Instrument Sans, Instrument Serif, JetBrains Mono), so the interface renders consistently offline.

---

## Contributing

Contributions are welcome — bug reports, template ideas, DSP improvements and documentation fixes alike. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the dev setup, coding style and pull-request checklist, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for the community ground rules.

- **Found a bug or have an idea?** [Open an issue](https://github.com/rushbytelabs/auralis/issues).
- **Got a fix?** Fork, branch, make the change, run the tests, open a pull request.

## Security

Please report vulnerabilities privately — see [SECURITY.md](SECURITY.md) for supported versions and the disclosure process. Do not open public issues for security problems.

## Support

Questions, setup help and troubleshooting live in [SUPPORT.md](SUPPORT.md) and the [issues](https://github.com/rushbytelabs/auralis/issues) tracker.

## License

Auralis is released under the [MIT License](LICENSE) © 2026 RushByte Labs.

Built for storytellers, founders, editors and anyone who wants their words to sound inevitable.
