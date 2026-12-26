"""Stage the self-contained Auralis engine runtime for the desktop installer.

Layout produced (``build/stage/engine``)::

    python.exe, python310.dll, python310.zip, python310._pth, ...
    Lib/site-packages/...        runtime dependencies (dev-only tools removed)
    backend/                     app package, engine_entry.py, run_mcp.py, .installed
    frontend/dist/               production UI served by FastAPI

Usage::

    backend\\.venv\\Scripts\\python.exe scripts\\build_engine_bundle.py

The embeddable Python 3.10.11 zip is cached under ``%TEMP%\\opencode\\pyembed``.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_VERSION = "3.10.11"
EMBED_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip"
TEMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or ROOT) / "opencode" / "pyembed"
EMBED_ZIP = TEMP / f"python-{PYTHON_VERSION}-embed-amd64.zip"
STAGE = ROOT / "build" / "stage"
ENGINE = STAGE / "engine"

# Dev-only or unused packages never shipped in the runtime.
EXCLUDE_DIRS = {
    "PIL",
    "pip",
    "setuptools",
    "pkg_resources",
    "_distutils_hack",
    "pytest",
    "_pytest",
    "pluggy",
    "iniconfig",
    "pythonwin",
    "win32comext",
    "adodbapi",
    "isapi",
    "pygments",
    "_pytest",
    "fontTools",
}
# dist-info folders for the excluded packages (prefix match, lowercase)
EXCLUDE_DIST_PREFIXES = (
    "pillow",
    "pip-",
    "setuptools",
    "pytest",
    "pluggy",
    "iniconfig",
    "pywin32",
    "pygments",
    "fonttools",
    "wheel",
)
EXCLUDE_FILES = {"PyWin32.chm", "py.py", "distutils-precedence.pth", "pywin32.pth", "pywin32.version.txt"}
# numpy.testing imports numpy._core.tests, so numpy keeps its tests; scipy's
# test-suite (21 MB) is safe to drop.
PRUNE_TEST_DIRS_UNDER = ("scipy", "mcp")


def _download_embed() -> Path:
    if EMBED_ZIP.is_file() and EMBED_ZIP.stat().st_size > 8_000_000:
        return EMBED_ZIP
    TEMP.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {EMBED_URL} ...")
    urllib.request.urlretrieve(EMBED_URL, EMBED_ZIP)
    return EMBED_ZIP


def _copy_site_packages(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for entry in sorted(src.iterdir()):
        name = entry.name
        if name == "__pycache__":
            continue
        if entry.is_dir():
            if name in EXCLUDE_DIRS:
                continue
            if name.endswith(".dist-info"):
                if any(name.lower().startswith(prefix) for prefix in EXCLUDE_DIST_PREFIXES):
                    continue
                shutil.copytree(entry, dst / name)
                continue
            if name in PRUNE_TEST_DIRS_UNDER:
                shutil.copytree(
                    entry,
                    dst / name,
                    ignore=shutil.ignore_patterns("tests", "__pycache__"),
                )
            else:
                shutil.copytree(entry, dst / name)
            copied += 1
        elif entry.is_file():
            if name.lower().endswith(".whl") or name in EXCLUDE_FILES:
                continue
            if name.endswith(".dist-info"):
                continue
            shutil.copy2(entry, dst / name)
            copied += 1
    print(f"  site-packages: copied {copied} top-level entries")


def _write_paths_pth(site_packages: Path) -> None:
    """pywin32 layout: win32 + win32\\lib must be importable (mcp needs pywintypes)."""
    (site_packages / "_auralis_paths.pth").write_text("win32\nwin32\\lib\n", encoding="utf-8", newline="\n")
    print("  _auralis_paths.pth: win32 + win32\\lib")


def _copy_backend(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    shutil.copytree(
        ROOT / "backend" / "app",
        dst / "app",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    for name in ("engine_entry.py", "run_mcp.py"):
        shutil.copy2(ROOT / "backend" / name, dst / name)
    (dst / ".installed").write_text("Auralis desktop bundle\n", encoding="utf-8")
    print("  backend: app + engine_entry.py + run_mcp.py")


def _copy_frontend(dst: Path) -> None:
    src = ROOT / "frontend" / "dist"
    if not (src / "index.html").is_file():
        raise SystemExit("frontend/dist is missing. Run `npm run build` in frontend/ first.")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print("  frontend/dist: copied")


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def main() -> None:
    started = time.time()
    zip_path = _download_embed()
    if STAGE.exists():
        shutil.rmtree(STAGE)
    ENGINE.mkdir(parents=True)

    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(ENGINE)
    # python310._pth controls sys.path for embeddable Python.
    (ENGINE / "python310._pth").write_text(
        "python310.zip\n.\nLib\\site-packages\n\nimport site\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Embeddable Python {PYTHON_VERSION} extracted -> {ENGINE}")

    _copy_site_packages(ROOT / "backend" / ".venv" / "Lib" / "site-packages", ENGINE / "Lib" / "site-packages")
    _write_paths_pth(ENGINE / "Lib" / "site-packages")
    _copy_backend(ENGINE / "backend")
    _copy_frontend(ENGINE / "frontend" / "dist")

    total = _dir_size(ENGINE)
    print(f"Staged engine: {total / 1e6:.1f} MB in {time.time() - started:.1f}s -> {ENGINE}")
    for item in sorted(ENGINE.iterdir()):
        if item.is_dir() and item.name not in ("Lib",):
            print(f"  {item.name:16s} {_dir_size(item) / 1e6:7.1f} MB")


if __name__ == "__main__":
    main()
