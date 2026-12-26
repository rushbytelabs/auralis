# Changelog

All notable changes to Auralis are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository baseline: animated README banner, real screenshots, MIT license, contributing / security / support / code-of-conduct guides, editorconfig, gitattributes and CI workflow.

## [1.0.0] - 2026-12-26

### Added

- **Auralis desktop app** (Windows 10/11 x64): Electron shell with branded splash, single-instance window, trait menus and a bundled Python engine — nothing to install separately.
- **14 curated voice templates** — Atlas, Nova, Muse, Orion, Sable, Ledger, Quill, Wren, Coast, Solace, Spark, Vector, Maple and Indigo — each with its own neural voice, delivery rhythm and mastering profile.
- **Neural voice catalog** — 309 Edge TTS voices across dozens of languages, searchable, filterable by language and gender, with native-language live previews cached on disk.
- **Script editor** — 5,000-character scripts, three sample scripts, inline pause directions (`[pause]`, `[short pause]`, `[long pause]`, `[pause 1.5s]`), paragraph-pause control and live duration estimate.
- **Delivery controls** — pace, pitch, source level, paragraph pause and a pronunciation studio with up to 20 whole-word respellings.
- **Mastering chain** — Natural / Broadcast / Cinematic / Crisp / Intimate tone profiles, warmth / presence / air shelves, RMS levelling compression, decorrelated stereo room ambience, ITU-R BS.1770 loudness normalisation (−12 to −18 LUFS) and a −1 dBFS peak ceiling.
- **Export formats** — MP3 128–320 kbps, 24-bit WAV, 24-bit FLAC, 44.1 / 48 kHz, mono or stereo.
- **Studio player & library** — waveform scrubbing, one-click download, local JSON library with full render metadata, restore-from-library, automatic draft persistence and recent renders.
- **Model Context Protocol server** — 10 tools (`list_presets`, `list_voice_templates`, `list_voices`, `preview_voice`, `generate_voice`, `regenerate`, `get_generation`, `list_generations`, `delete_generation`, `studio_status`), one-click registration for OpenCode, Claude Desktop and Cursor, engine reuse/auto-start, and idempotent retries via `request_id`.
- **Windows installer** — per-user Inno Setup installer (`Auralis-Setup-1.0.0.exe`), no admin prompt, branded wizard art, custom install path and clean uninstall that preserves the library.
- **Release tooling** — brand asset generator, engine bundler, desktop packager, one-command installer build and end-to-end bundle verification script.
- **Tests** — 24 offline unit tests covering the engine / DSP and MCP tools.

[Unreleased]: https://github.com/rushbytelabs/auralis/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/rushbytelabs/auralis/releases/tag/v1.0.0
