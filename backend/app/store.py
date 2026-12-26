"""Local JSON-backed library storage for Auralis."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

_SOURCE_ROOT = Path(__file__).resolve().parents[2]
_INSTALLED_MARKER = Path(__file__).resolve().parents[1] / ".installed"


def resolve_data_dir() -> Path:
    """Where the library, previews and audio live.

    * ``AURALIS_DATA_DIR`` wins (desktop shell, MCP launcher, tests).
    * Installed builds keep user data in ``%LOCALAPPDATA%\\Auralis\\data`` so
      it survives updates and never needs admin rights to write.
    * Running from source keeps the familiar ``./data`` folder.
    """
    override = os.environ.get("AURALIS_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if _INSTALLED_MARKER.exists() or getattr(sys, "frozen", False):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "Auralis" / "data"
    return _SOURCE_ROOT / "data"


ROOT = _SOURCE_ROOT
DATA_DIR = resolve_data_dir()
AUDIO_DIR = DATA_DIR / "audio"
PREVIEW_DIR = DATA_DIR / "previews"
LIBRARY_FILE = DATA_DIR / "library.json"

_LOCK = threading.RLock()
_RECORD_CACHE: dict[str, Any] = {"stamp": None, "data": None}


def init_storage() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    if not LIBRARY_FILE.exists():
        _write_library({"version": 1, "generations": []})


def _file_stamp() -> tuple[int, int, int] | None:
    try:
        stat = LIBRARY_FILE.stat()
        return (stat.st_mtime_ns, stat.st_size, id(LIBRARY_FILE))
    except OSError:
        return None


def _cached_library() -> dict[str, Any]:
    """Parse library.json once per file change instead of on every request."""
    stamp = _file_stamp()
    if stamp is not None and _RECORD_CACHE["stamp"] == stamp and _RECORD_CACHE["data"] is not None:
        return _RECORD_CACHE["data"]
    data = _raw_read_library()
    if stamp is not None:
        _RECORD_CACHE["stamp"] = stamp
        _RECORD_CACHE["data"] = data
    return data


def _invalidate_cache() -> None:
    _RECORD_CACHE["stamp"] = None
    _RECORD_CACHE["data"] = None


def _raw_read_library() -> dict[str, Any]:
    try:
        with LIBRARY_FILE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict) and isinstance(data.get("generations"), list):
            return data
    except FileNotFoundError:
        return {"version": 1, "generations": []}
    except Exception as exc:  # corrupted file → keep a copy, start clean
        print(f"[store] could not read library.json: {exc!r}")
        try:
            backup = LIBRARY_FILE.with_name(f"library.corrupt.{int(time.time())}.json")
            LIBRARY_FILE.replace(backup)
        except OSError:
            pass
    return {"version": 1, "generations": []}


def _write_library(data: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = LIBRARY_FILE.with_suffix(".json.tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(temp_path, LIBRARY_FILE)
    _invalidate_cache()


def public_record(record: dict[str, Any]) -> dict[str, Any]:
    """Strip internal-only fields before sending a record to the browser."""
    return {k: v for k, v in record.items() if k != "audioFile"}


def list_generations() -> list[dict[str, Any]]:
    with _LOCK:
        data = _cached_library()
        generations = [g for g in data["generations"] if isinstance(g, dict) and g.get("id")]
        # Drop records whose audio file has been removed by hand.
        generations = [g for g in generations if (AUDIO_DIR / str(g.get("audioFile", ""))).is_file()]
        generations.sort(key=lambda g: g.get("createdAt", ""), reverse=True)
        return [public_record(g) for g in generations]


def add_generation(record: dict[str, Any]) -> None:
    with _LOCK:
        data = _raw_read_library()
        data["generations"] = [g for g in data["generations"] if g.get("id") != record["id"]]
        data["generations"].insert(0, record)
        _write_library(data)


def delete_generation(gen_id: str) -> dict[str, Any] | None:
    with _LOCK:
        data = _raw_read_library()
        removed = None
        remaining = []
        for item in data["generations"]:
            if item.get("id") == gen_id and removed is None:
                removed = item
            else:
                remaining.append(item)
        if removed is not None:
            data["generations"] = remaining
            _write_library(data)
        return removed
