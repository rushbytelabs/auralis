"""Runtime discovery so the desktop app, MCP server and browser stay in sync.

A running engine writes ``data/runtime.json`` (pid, port, URL, version). MCP
clients read it in O(1) instead of cold-starting a second engine on a fixed
port, and the engine on a custom port is discovered automatically.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__
from .store import DATA_DIR, ROOT

RUNTIME_FILE = DATA_DIR / "runtime.json"
DEFAULT_PORT = 8000
APP_NAME = "Auralis"


def detect_port(default: int = DEFAULT_PORT) -> int:
    """Port this engine was launched on (env override, --port flag or default)."""
    raw = os.environ.get("AURALIS_PORT")
    if raw and raw.isdigit():
        return int(raw)
    argv = sys.argv[1:]
    for index, token in enumerate(argv):
        if token == "--port" and index + 1 < len(argv) and argv[index + 1].isdigit():
            return int(argv[index + 1])
        if token.startswith("--port=") and token.split("=", 1)[1].isdigit():
            return int(token.split("=", 1)[1])
    return default


def detect_host(default: str = "127.0.0.1") -> str:
    raw = os.environ.get("AURALIS_HOST")
    return raw or default


def write_runtime(port: int | None = None, host: str | None = None) -> dict[str, Any]:
    port = int(port or detect_port())
    host = host or detect_host()
    info: dict[str, Any] = {
        "app": APP_NAME,
        "version": __version__,
        "pid": os.getpid(),
        "host": host,
        "port": port,
        "url": f"http://{host}:{port}",
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        temp = RUNTIME_FILE.with_suffix(".json.tmp")
        temp.write_text(json.dumps(info, indent=2), encoding="utf-8")
        os.replace(temp, RUNTIME_FILE)
    except OSError:
        pass
    return info


def read_runtime() -> dict[str, Any] | None:
    try:
        data = json.loads(RUNTIME_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("url"), str):
            return data
    except Exception:
        pass
    return None


def clear_runtime() -> None:
    try:
        current = read_runtime()
        if current and int(current.get("pid") or 0) not in (0, os.getpid()):
            return
        RUNTIME_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def engine_entry_path() -> Path:
    """Absolute path to the backend folder containing ``app`` and ``run_mcp.py``."""
    return ROOT / "backend"
