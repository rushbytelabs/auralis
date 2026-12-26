# Getting Help

## Documentation

- Start with the [README](README.md): install steps, feature tour, MCP setup for AI agents, where your files live, the API at a glance, development and troubleshooting.

## Where to ask

- **Bug reports and feature requests:** [GitHub Issues](https://github.com/rushbytelabs/auralis/issues) — search existing issues first.
- **Security issues:** report them privately, never in public issues — see [SECURITY.md](SECURITY.md).
- **Contributions:** see [CONTRIBUTING.md](CONTRIBUTING.md) for setup and the pull request checklist.

## What to include in a bug report

- Auralis version (shown in the sidebar footer and on the splash screen) and how it was installed (installer or source).
- Windows version, and whether you use the desktop app, the browser studio (`start.bat`) or MCP.
- Exact steps to reproduce, expected behaviour and actual behaviour.
- Relevant log excerpts:
  - engine log: `%LOCALAPPDATA%\Auralis\data\engine.log`
  - desktop logs: `%LOCALAPPDATA%\Auralis\logs\`
- Screenshots or a screen recording when the issue is visual — **remove secrets and personal data first**, including any script text you do not want public.

## Common fixes

- **Voice generation fails or times out:** voice synthesis needs an internet connection to the Edge neural TTS service; check the connection and retry — your script is kept.
- **Engine does not wake up:** open the logs from the splash screen error view and check that a security tool is not blocking `python.exe` on localhost.
- **Port 8000 is busy:** the desktop app picks the next free port automatically (8000–8011); for manual runs pass `--port 8001`.
- **Start from a clean library:** close Auralis, then delete `%LOCALAPPDATA%\Auralis\data\audio\*`, `previews\*` and `library.json`.

## What is not supported

- Modified forks or unsupported installation methods.
- Third-party voice or TTS service outages.
- Support is best-effort and volunteer-based: no guaranteed response time or SLA.

## Commercial support

None is offered.
