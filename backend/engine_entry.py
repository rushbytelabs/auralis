"""Unified entry point for the packaged Auralis engine executable.

One binary serves every role:

    AuralisEngine.exe               MCP stdio server (what MCP clients launch)
    AuralisEngine.exe --mcp         same, explicit
    AuralisEngine.exe --engine      local REST + UI engine (used by the Electron shell)
    AuralisEngine.exe --engine --port 8011

Environment overrides: ``AURALIS_PORT``, ``AURALIS_HOST``, ``AURALIS_DATA_DIR``.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _parse_port(argv: list[str]) -> int | None:
    for index, token in enumerate(argv):
        if token == "--port" and index + 1 < len(argv) and argv[index + 1].isdigit():
            return int(argv[index + 1])
        if token.startswith("--port=") and token.split("=", 1)[1].isdigit():
            return int(token.split("=", 1)[1])
    return None


def _ensure_streams() -> None:
    """Windowed (no-console) builds have no stdio streams; give logging a sink."""
    devnull = None
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            if devnull is None:
                devnull = open(os.devnull, "w", encoding="utf-8")
            setattr(sys, name, devnull)


def _configure_logging() -> None:
    try:
        from app.store import DATA_DIR

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        handlers: list[logging.Handler] = [logging.FileHandler(DATA_DIR / "engine.log", encoding="utf-8")]
    except Exception:
        handlers = [logging.StreamHandler(sys.stderr)]
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def run_engine(port: int | None = None) -> None:
    _ensure_streams()
    _configure_logging()
    import uvicorn

    from app.main import app

    port = port or int(os.environ.get("AURALIS_PORT") or 8000)
    host = os.environ.get("AURALIS_HOST") or "127.0.0.1"
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_config=None,
        log_level="warning",
        access_log=False,
        server_header=False,
        timeout_keep_alive=15,
    )


def run_mcp() -> None:
    _ensure_streams()
    from app.mcp_server import main as mcp_main

    mcp_main()


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--engine" in args or "--serve" in args:
        run_engine(_parse_port(args))
    else:
        run_mcp()


if __name__ == "__main__":
    main()
