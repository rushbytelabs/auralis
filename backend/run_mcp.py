"""Workspace-independent launcher for the Auralis MCP stdio server.

OpenCode (or any MCP client) can launch this file from any project directory:

    backend\\.venv\\Scripts\\python.exe backend\\run_mcp.py

The launcher adds the backend folder to sys.path, so `app` imports work no
matter what the current working directory is. Generated audio therefore lands
in the caller's project folder (./auralis-audio by default).

Nothing here prints to stdout: stdout is reserved for the MCP JSON-RPC stream.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()
