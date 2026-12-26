# Contributing to Auralis

Thanks for your interest in improving Auralis. Contributions of every size are welcome — bug reports, template ideas, DSP improvements, documentation fixes and focused pull requests.

## Ways to contribute

- Report bugs and request features through [Issues](https://github.com/rushbytelabs/auralis/issues).
- Improve documentation or fix a bug with a pull request.
- Report security issues privately — see [SECURITY.md](SECURITY.md).

## Development setup

Requirements: **Python 3.10 x64**, **Node.js 22+** (developed on Node 24) on Windows 10/11.

### 1. Python engine (backend)

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
```

Run the API and studio at **http://127.0.0.1:8000**:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

`start.bat` does the same thing and opens the browser for you.

### 2. Frontend (React + TypeScript + Vite)

```powershell
cd frontend
npm install
npm run dev        # hot-reload dev server on :5173 (proxies /api and /media)
npm run build      # typecheck + production build into frontend/dist
```

### 3. Desktop shell (Electron)

```powershell
cd desktop
npm install
npm start          # launches the shell; reuses an engine on :8000 or spawns backend\.venv
```

### Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

The test suite is offline: no network, no running engine. Add tests for new engine / DSP behaviour in `backend/tests/test_engine.py` and for MCP tool behaviour in `backend/tests/test_mcp_tools.py`.

### Full installer build

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1
```

Needs Python 3.10 x64, Node.js 22+ and Inno Setup 6.7+ (`C:\Program Files (x86)\Inno Setup 6`). Output: `release\Auralis-Setup-<version>.exe`.

## Workflow

1. Fork the repository and create a branch from `main`: `git checkout -b feat/short-description`
2. Make one focused change — keep unrelated refactors in separate pull requests.
3. Run the test suite (`pytest`) and the frontend build (`npm run build`) when either side is touched.
4. Update documentation and add an entry under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) when behaviour changes.
5. Commit with clear conventional messages: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`.
6. Open a pull request describing what changed and how it was verified.

## Pull request checklist

- [ ] Tests pass locally (or the PR explains why they could not be run).
- [ ] New or changed behaviour is covered by tests.
- [ ] `frontend` typechecks (`npm run build`) when frontend code changed.
- [ ] README or other docs are updated when user-facing behaviour changed.
- [ ] `CHANGELOG.md` has an `[Unreleased]` entry for user-visible changes.
- [ ] Screenshots are attached for UI changes.
- [ ] No secrets, credentials, or personal data in code, logs, or fixtures.

## Code style

- Python: 4-space indentation, type hints on public functions, `from __future__ import annotations`, docstrings on modules and public helpers. Keep the engine free of network calls in import paths.
- TypeScript / React: 2-space indentation, function components, typed props; keep styling in `frontend/src/styles.css` using the existing design tokens.
- MCP tools: return JSON envelopes (`ok`, `error.code`, `error.message`, `error.retryable`) and never raise raw exceptions across the tool boundary.
- Follow `.editorconfig` and keep changes small and reviewable.

## Review process

A maintainer reviews every pull request for correctness, security, tests and maintainability. Feedback is given constructively and respectfully — see [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## License

By contributing, you agree that your contributions are licensed under the MIT License — see [LICENSE](LICENSE).
