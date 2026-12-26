"""Auralis MCP server — exposes the voice studio as tools for AI agents.

Runs over MCP stdio (OpenCode, Claude Desktop, Cursor, or any MCP client) and
talks to the local Auralis REST API. If the engine is not running, the first
tool that needs it starts it in the background automatically.

Every tool returns a JSON object with an ``ok`` flag. Failures use:
    {"ok": false, "error": {"code", "message", "retryable", "hint"}}

Generated audio is copied into the calling project's ``auralis-audio/`` folder
by default (or ``output_dir``), while the render also remains in the Auralis
library.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable
from urllib import error, parse, request

from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ToolAnnotations

from . import __version__
from .runtime import read_runtime
from .store import DATA_DIR

logger = logging.getLogger("auralis.mcp")

SERVER_NAME = "auralis"
DEFAULT_URL = "http://127.0.0.1:8000"
MAX_TEXT = 5000
PAUSE_TAG_RE = re.compile(
    r"\[\s*(pause(?:\s*[0-9]+(?:\.[0-9]+)?\s*(?:ms|s))?|short\s+pause|long\s+pause)\s*\]",
    re.IGNORECASE,
)
CATALOG_VOICE_RE = re.compile(r"^[A-Za-z]{2,3}-[A-Za-z0-9-]{2,48}Neural$")

# ---------------------------------------------------------------------------
# Presets — the small vocabulary an AI should use instead of raw knobs
# ---------------------------------------------------------------------------

PRESETS: dict[str, dict[str, Any]] = {
    "profile_intro": {
        "template": "atlas",
        "description": "Polished spoken introduction for a GitHub profile, portfolio or personal site.",
        "style": {"profile": "broadcast", "rate": -2, "paragraphPauseMs": 520, "targetLufs": -16},
    },
    "podcast_intro": {
        "template": "orion",
        "description": "Relaxed, magnetic host voice for podcast intros, outros and YouTube openings.",
        "style": {"profile": "natural", "rate": -1, "paragraphPauseMs": 450, "targetLufs": -16},
    },
    "documentary": {
        "template": "atlas",
        "description": "Grounded cinematic narration for documentaries, brand films and trailers.",
        "style": {"profile": "cinematic", "rate": -4, "paragraphPauseMs": 560, "targetLufs": -16},
    },
    "audiobook": {
        "template": "muse",
        "description": "Warm, unhurried storytelling for audiobooks, essays and long-form narration.",
        "style": {"profile": "intimate", "rate": -6, "paragraphPauseMs": 600, "targetLufs": -16},
    },
    "explainer": {
        "template": "vector",
        "description": "Clear, logical product and technical explainer for tutorials and demos.",
        "style": {"profile": "natural", "rate": 2, "paragraphPauseMs": 420, "targetLufs": -16},
    },
    "ad_read": {
        "template": "nova",
        "description": "Polished commercial read with streaming-ready loudness.",
        "style": {"profile": "crisp", "rate": 2, "paragraphPauseMs": 420, "targetLufs": -14},
    },
    "social_hook": {
        "template": "spark",
        "description": "Bright, fast short-form hook for Reels, Shorts and TikTok.",
        "style": {"profile": "crisp", "rate": 6, "paragraphPauseMs": 320, "targetLufs": -14},
    },
    "calm_guide": {
        "template": "solace",
        "description": "Soft, spacious meditation and wellness guide with long, quiet pauses.",
        "style": {"profile": "intimate", "rate": -12, "paragraphPauseMs": 850, "targetLufs": -18},
    },
    "corporate_update": {
        "template": "ledger",
        "description": "Credible, measured voice for investor updates, training and internal comms.",
        "style": {"profile": "broadcast", "rate": -3, "paragraphPauseMs": 500, "targetLufs": -16},
    },
    "british_narrator": {
        "template": "quill",
        "description": "Poised British narration with dry wit — premium brand films and documentaries.",
        "style": {"profile": "cinematic", "rate": -4, "paragraphPauseMs": 600, "targetLufs": -16},
    },
}

OVERRIDE_ALIASES = {
    "toneProfile": "profile",
    "tone_profile": "profile",
    "paragraph_pause_ms": "paragraphPauseMs",
    "target_lufs": "targetLufs",
    "output_level": "outputLevel",
    "sample_rate": "sampleRate",
    "bitrate_kbps": "bitrate",
}
STYLE_NUMERIC_KEYS = ("rate", "pitch", "volume", "paragraphPauseMs", "targetLufs", "outputLevel")
STYLE_TONE_KEYS = ("warmth", "presence", "air", "compression", "room")
STYLE_EXPORT_KEYS = ("format", "bitrate", "sampleRate", "channels")
ALLOWED_OVERRIDES = {
    "profile",
    "pronunciation",
    "normalize",
    *STYLE_NUMERIC_KEYS,
    *STYLE_TONE_KEYS,
    *STYLE_EXPORT_KEYS,
}
RANGE_CHECKS: dict[str, tuple[float, float]] = {
    "rate": (-50, 100),
    "pitch": (-30, 30),
    "volume": (-50, 50),
    "paragraphPauseMs": (0, 3000),
    "warmth": (-6, 6),
    "presence": (-6, 6),
    "air": (-6, 6),
    "compression": (0, 100),
    "room": (0, 40),
    "targetLufs": (-24, -9),
    "outputLevel": (-12, 12),
}


# ---------------------------------------------------------------------------
# Errors + envelope
# ---------------------------------------------------------------------------

class AuralisError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        hint: str | None = None,
        extra: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.hint = hint
        self.extra = extra or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message, "retryable": self.retryable}
        # Every failure envelope carries a hint so agents always get a next step.
        payload["hint"] = self.hint or ("Try again in a moment." if self.retryable else "Check the arguments and try again.")
        for key, value in self.extra.items():
            if value is not None:
                payload[key] = value
        return payload


def safe_tool(fn: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
    """Turn domain errors into structured tool results instead of raw stack traces."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            return fn(*args, **kwargs)
        except AuralisError as exc:
            return {"ok": False, "error": exc.to_dict()}
        except Exception as exc:  # unexpected bug → still structured
            logger.exception("Unhandled MCP tool error in %s", fn.__name__)
            return {
                "ok": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": f"{type(exc).__name__}: {exc}"[:400],
                    "retryable": False,
                    "hint": "Check the Auralis log in the data folder, or restart the MCP server in your AI client.",
                },
            }

    return wrapper


# ---------------------------------------------------------------------------
# HTTP client + lazy engine startup
# ---------------------------------------------------------------------------

_ENGINE_LOCK = threading.Lock()
_ENGINE_PROC: subprocess.Popen[bytes] | None = None


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _slugify(value: str, fallback: str = "auralis-audio") -> str:
    normalised = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalised).strip("-").lower()
    return (slug or fallback)[:48].rstrip("-")


def _format_clock(seconds: float) -> str:
    total = max(0, int(round(float(seconds or 0))))
    return f"{total // 60}:{total % 60:02d}"


def _derive_title(script: str) -> str:
    clean = PAUSE_TAG_RE.sub(" ", script)
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return "Auralis render"
    words = clean.split(" ")[:6]
    return " ".join(words) + ("…" if len(clean.split(" ")) > 6 else "")


def _clean_title(value: Any, fallback: str) -> str:
    title = re.sub(r"\s+", " ", str(value or "")).strip()
    return (title or fallback)[:120]


class AuralisClient:
    def __init__(self) -> None:
        explicit = (os.environ.get("AURALIS_URL") or "").strip().rstrip("/")
        self.explicit_url = explicit or None
        self.base = explicit or DEFAULT_URL
        # Bypass system proxies for localhost engine calls.
        self._opener = request.build_opener(request.ProxyHandler({}))

    # -- low level ---------------------------------------------------------
    def _open(self, method: str, url: str, payload: Any = None, timeout: int = 60, raw_body: bool = False):
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = request.Request(url, data=data, headers=headers, method=method)
        try:
            return self._opener.open(req, timeout=timeout)
        except error.HTTPError as exc:
            detail = f"HTTP {exc.code}"
            parsed: Any = None
            try:
                body = exc.read().decode("utf-8", "replace")
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = None
                if isinstance(parsed, dict):
                    raw_detail = parsed.get("detail") or parsed.get("message") or parsed.get("error")
                    if isinstance(raw_detail, list):  # FastAPI validation error list
                        parts = []
                        for item in raw_detail[:4]:
                            if isinstance(item, dict):
                                loc = ".".join(str(p) for p in (item.get("loc") or []) if p not in ("body", "query", "path"))
                                msg = item.get("msg") or item.get("message") or ""
                                parts.append(f"{loc}: {msg}" if loc else str(msg))
                            else:
                                parts.append(str(item))
                        detail = "; ".join(parts) or body[:400]
                    elif raw_detail:
                        detail = str(raw_detail)
                    elif parsed.get("ok") is False:
                        err = parsed.get("error")
                        detail = str(err.get("message") if isinstance(err, dict) else err or "Request failed")
                    else:
                        detail = body[:400]
                elif body.strip():
                    detail = body[:400]
            except Exception:
                pass
            detail_text = str(detail)
            code = {
                400: "INVALID_REQUEST",
                404: "NOT_FOUND",
                409: "CONFLICT",
                422: "INVALID_INPUT",
                429: "RATE_LIMITED",
                502: "ENGINE_UNAVAILABLE",
                503: "ENGINE_UNAVAILABLE",
            }.get(exc.code, "ENGINE_ERROR")
            retryable = exc.code == 429 or exc.code >= 500
            hint = "Fix the request and try again." if exc.code in (400, 404, 422) else "Try again in a moment."
            if exc.code == 422:
                retryable = False
                hint = "Check the arguments against the tool schema (or call list_voice_templates for valid ids) and try again."
            raise AuralisError(code, detail_text, retryable=retryable, hint=hint) from exc
        except (error.URLError, TimeoutError, OSError, socket.timeout) as exc:
            reason = getattr(exc, "reason", exc)
            raise AuralisError(
                "ENGINE_UNAVAILABLE",
                f"Can't reach Auralis at {self.base}: {reason}",
                retryable=True,
                hint="The engine auto-starts on the next render call; if that fails, open the Auralis desktop app or check the engine log.",
            ) from exc

    def api(self, method: str, path: str, payload: Any = None, timeout: int = 60) -> Any:
        with self._open(method, self.base + path, payload, timeout) as response:
            body = response.read().decode("utf-8", "replace")
        try:
            return json.loads(body) if body else {}
        except json.JSONDecodeError as exc:
            raise AuralisError("BAD_ENGINE_RESPONSE", "Auralis returned a response that wasn't JSON.") from exc

    def download(self, url: str, timeout: int = 120) -> bytes:
        full = url if re.match(r"^https?://", url) else self.base + "/" + url.lstrip("/")
        with self._open("GET", full, None, timeout) as response:
            return response.read()

    def post_bytes(self, path: str, payload: Any, timeout: int = 120) -> bytes:
        with self._open("POST", self.base + path, payload, timeout) as response:
            return response.read()

    def health(self, timeout: float = 2.0) -> dict[str, Any] | None:
        try:
            with self._open("GET", self.base + "/api/health", None, timeout) as response:
                data = json.loads(response.read().decode("utf-8", "replace"))
            if data.get("service") == "auralis" and data.get("status") == "ok":
                return data
        except Exception:
            return None
        return None

    # -- engine lifecycle --------------------------------------------------
    def _health_at(self, base: str, timeout: float = 1.0) -> dict[str, Any] | None:
        if base.rstrip("/") == self.base:
            return self.health(timeout)
        try:
            opener = self._opener
            with opener.open(base.rstrip("/") + "/api/health", timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("service") == "auralis":
                return data
        except Exception:
            pass
        return None

    def _adopt_running_engine(self) -> dict[str, Any] | None:
        """Follow the engine recorded in data/runtime.json (desktop app, custom port)."""
        if self.explicit_url:
            return None
        runtime = read_runtime()
        if not runtime or not isinstance(runtime.get("url"), str):
            return None
        candidate = runtime["url"].rstrip("/")
        health = self._health_at(candidate, 0.8)
        if health:
            self.base = candidate
            return health
        return None

    def probe(self) -> dict[str, Any] | None:
        """Check the configured URL, then adopt the engine recorded in runtime.json."""
        return self.health(2.0) or self._adopt_running_engine()

    def ensure_running(self) -> dict[str, Any]:
        health = self.health(1.5)
        if health:
            return health
        adopted = self._adopt_running_engine()
        if adopted:
            return adopted
        with _ENGINE_LOCK:
            health = self.health(1.5)
            if health:
                return health
            adopted = self._adopt_running_engine()
            if adopted:
                return adopted
            return self._start_local_engine()

    def _launch_spec(self, host: str, port: int) -> tuple[list[str], Path, dict[str, str]]:
        """Command, working directory and extra env for the background engine."""
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["AURALIS_PORT"] = str(port)
        env["AURALIS_HOST"] = host
        env["AURALIS_DATA_DIR"] = str(DATA_DIR)
        if getattr(sys, "frozen", False):
            # Installed Auralis.exe doubles as the engine host.
            command = [sys.executable, "--engine", "--port", str(port)]
            cwd = Path(sys.executable).resolve().parent
            return command, cwd, env
        backend_dir = Path(__file__).resolve().parents[1]  # .../backend
        entry = Path(__file__).resolve().parent.parent / "engine_entry.py"
        if entry.is_file():
            # Bundled runtime and dev repo both ship engine_entry.py: one
            # windows-friendly launcher that logs to data/engine.log.
            return [sys.executable, str(entry), "--engine", "--port", str(port)], backend_dir, env
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            str(backend_dir),
            "--host",
            host,
            "--port",
            str(port),
            "--log-level",
            "warning",
            "--no-access-log",
        ]
        return command, backend_dir, env

    def _start_local_engine(self) -> dict[str, Any]:
        global _ENGINE_PROC
        if self.explicit_url:
            # AURALIS_URL means "attach to this engine" — never spawn a different one.
            raise AuralisError(
                "ENGINE_UNAVAILABLE",
                f"Can't reach the Auralis engine at {self.explicit_url}.",
                retryable=True,
                hint="Start the engine at that URL, fix AURALIS_URL, or unset it so Auralis can auto-start the bundled engine.",
            )
        parsed = parse.urlparse(self.base)
        if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise AuralisError(
                "ENGINE_OFFLINE",
                f"Can't reach the Auralis engine at {self.base}.",
                retryable=True,
                hint="Start Auralis or point AURALIS_URL at a running instance.",
            )
        host = "127.0.0.1" if parsed.hostname in ("127.0.0.1", "localhost") else "::1"
        preferred = parsed.port or 8000
        data_dir = DATA_DIR
        data_dir.mkdir(parents=True, exist_ok=True)
        log_path = data_dir / "mcp_engine.log"

        # Pick the preferred port, or the next free one when another program holds it.
        ports = list(range(preferred, preferred + 12))
        port = 0
        for candidate in ports:
            try:
                with socket.create_connection((host, candidate), timeout=0.25):
                    continue  # something is listening there
            except OSError:
                port = candidate
                break
        if not port:
            raise AuralisError(
                "ENGINE_PORT_IN_USE",
                f"Port {preferred} is in use, but it isn't answering as Auralis.",
                hint="Free that port or set AURALIS_URL to another address.",
            )

        command, cwd, env = self._launch_spec(host, port)
        try:
            log_handle: Any = open(log_path, "ab", buffering=0)
            log_handle.write(f"\n--- starting Auralis engine {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n".encode("utf-8"))
        except OSError:
            log_handle = subprocess.DEVNULL
        kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": log_handle,
            "env": env,
            "close_fds": True,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        try:
            _ENGINE_PROC = subprocess.Popen(command, **kwargs)
        except OSError as exc:
            raise AuralisError(
                "ENGINE_START_FAILED",
                f"Couldn't start the Auralis engine: {exc}",
                hint="Open the Auralis desktop app, then try again.",
            ) from exc
        finally:
            if log_handle is not subprocess.DEVNULL:
                try:
                    log_handle.close()  # type: ignore[union-attr]
                except OSError:
                    pass

        self.base = f"http://{host}:{port}"
        deadline = time.time() + 30
        while time.time() < deadline:
            time.sleep(0.12)
            health = self.health(1.0)
            if health:
                logger.info("Auto-started Auralis engine on %s", self.base)
                return health
            if _ENGINE_PROC.poll() is not None:
                break
        tail = ""
        try:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-400:]
        except OSError:
            pass
        raise AuralisError(
            "ENGINE_START_FAILED",
            "The Auralis engine didn't come up in time." + (f" Log tail: {tail}" if tail else ""),
            retryable=True,
            hint="Open the Auralis desktop app, or check the engine log in the Auralis data folder.",
        )


client = AuralisClient()


# ---------------------------------------------------------------------------
# Validation + settings resolution
# ---------------------------------------------------------------------------

def _validate_script(script: Any) -> str:
    if not isinstance(script, str):
        raise AuralisError("INVALID_SCRIPT", "script must be a string.")
    text = script.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise AuralisError("SCRIPT_EMPTY", "The script is empty. Provide at least one sentence.")
    if len(text) > MAX_TEXT:
        raise AuralisError(
            "TEXT_TOO_LONG",
            f"The script is {len(text):,} characters; the limit is {MAX_TEXT:,}.",
            hint="Split it into multiple generate_voice calls.",
        )
    without_tags = PAUSE_TAG_RE.sub(" ", text)
    if not any(ch.isalnum() for ch in without_tags):
        raise AuralisError(
            "SCRIPT_NOT_SPEAKABLE",
            "The script has no words to speak — punctuation, symbols and pause tags can't be voiced alone.",
        )
    return text


def _normalise_overrides(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise AuralisError("INVALID_OVERRIDES", "overrides must be a JSON object.")
    result: dict[str, Any] = {}
    for key, value in raw.items():
        if not isinstance(key, str):
            raise AuralisError("INVALID_OVERRIDES", "Override keys must be strings.")
        canonical = OVERRIDE_ALIASES.get(key, key)
        if canonical not in ALLOWED_OVERRIDES:
            allowed = ", ".join(sorted(ALLOWED_OVERRIDES))
            raise AuralisError(
                "INVALID_OVERRIDES",
                f"Unknown override '{key}'. Allowed keys: {allowed}.",
                hint="Use list_presets / list_voice_templates and only override what you need.",
            )
        if value is not None:
            result[canonical] = value
    return result


def _number(name: str, value: Any, *, integer: bool = False) -> float | int:
    if isinstance(value, bool):
        raise AuralisError("INVALID_OVERRIDES", f"'{name}' must be a number.")
    if not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError) as exc:
            raise AuralisError("INVALID_OVERRIDES", f"'{name}' must be a number.") from exc
    if name in RANGE_CHECKS:
        low, high = RANGE_CHECKS[name]
        if not (low <= float(value) <= high):
            raise AuralisError(
                "INVALID_OVERRIDES",
                f"'{name}' must be between {low:g} and {high:g} (got {value}).",
            )
    return int(round(value)) if integer else float(value)


def _base_settings(profiles: dict[str, dict[str, Any]]) -> dict[str, Any]:
    natural = profiles.get("natural") or next(iter(profiles.values()))
    return {
        "rate": 0,
        "pitch": 0,
        "volume": 0,
        "paragraphPauseMs": 500,
        "profileId": natural["id"],
        "tone": dict(natural["values"]),
        "normalize": True,
        "targetLufs": -16.0,
        "outputLevel": 0.0,
        "format": "mp3",
        "bitrate": 192,
        "sampleRate": 44100,
        "channels": 2,
        "pronunciation": [],
    }


def _voice_haystack(voice: dict[str, Any]) -> str:
    """Searchable text for one catalog voice.

    Catalog ids always end in ``Neural`` (e.g. ``en-US-AriaNeural``); the
    suffix is stripped so common fragments like "ra" or "al" don't match
    every voice in the catalog.
    """
    voice_id = str(voice.get("id") or "")
    if voice_id.lower().endswith("neural"):
        voice_id = voice_id[:-6]
    parts = [
        re.sub(r"[-_]+", " ", voice_id),
        voice.get("name", ""),
        voice.get("locale", ""),
        voice.get("language", ""),
        *voice.get("personalities", []),
        *voice.get("categories", []),
    ]
    if voice.get("multilingual"):
        parts.append("multilingual")
    return " ".join(str(part) for part in parts).lower()


def _language_matches(voice: dict[str, Any], wanted: str) -> bool:
    """Match a language search term against a voice.

    A bare language ("en", "de") matches every region for that language. A
    regional code ("en-GB", "pt-BR") narrows to that locale instead of
    matching every voice that shares the language.
    """
    if not wanted:
        return True
    language = str(voice.get("language") or "").lower()
    locale = str(voice.get("locale") or "").lower()
    if "-" in wanted:
        return locale == wanted or locale.startswith(wanted + "-") or language == wanted
    return language == wanted or locale.split("-")[0] == wanted


def _find_template(templates: list[dict[str, Any]], key: str) -> dict[str, Any]:
    needle = str(key or "").strip().lower()
    for template in templates:
        if str(template.get("id", "")).lower() == needle or str(template.get("name", "")).lower() == needle:
            return template
    ids = ", ".join(t["id"] for t in templates)
    raise AuralisError(
        "VOICE_NOT_FOUND",
        f"Unknown voice template '{key}'. Available templates: {ids}.",
        hint="Call list_voice_templates to see voices with descriptions.",
    )


def _find_profile(profiles: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
    needle = str(key or "").strip().lower()
    for profile in profiles.values():
        if str(profile.get("id", "")).lower() == needle or str(profile.get("name", "")).lower() == needle:
            return profile
    names = ", ".join(profiles.keys())
    raise AuralisError("PROFILE_NOT_FOUND", f"Unknown tone profile '{key}'. Available profiles: {names}.")


def _clean_pronunciation(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        raise AuralisError("INVALID_OVERRIDES", "'pronunciation' must be a list of {source, say} objects.")
    entries: list[dict[str, str]] = []
    for item in raw[:40]:
        if not isinstance(item, dict):
            raise AuralisError("INVALID_OVERRIDES", "Each pronunciation entry must look like {\"source\": \"SQL\", \"say\": \"sequel\"}.")
        source = _clean_text(item.get("source") or item.get("word"))
        say = _clean_text(item.get("say") or item.get("spoken") or item.get("replace"))
        if not source or not say:
            raise AuralisError(
                "INVALID_OVERRIDES",
                "Each pronunciation entry needs both 'source' and 'say', e.g. {\"source\": \"SQL\", \"say\": \"sequel\"}.",
            )
        entries.append({"source": source[:80], "say": say[:120]})
    return entries


def _apply_style(settings: dict[str, Any], raw_style: Any, profiles: dict[str, dict[str, Any]]) -> dict[str, Any]:
    style = _normalise_overrides(raw_style)
    if "profile" in style:
        profile = _find_profile(profiles, str(style["profile"]))
        settings["profileId"] = profile["id"]
        settings["tone"] = dict(profile["values"])

    for key in ("rate", "pitch", "volume", "paragraphPauseMs", "warmth", "presence", "air", "compression", "room"):
        if key in style:
            value = _number(key, style[key], integer=key in ("rate", "pitch", "volume", "paragraphPauseMs"))
            if key in STYLE_TONE_KEYS:
                settings["tone"][key] = value
            else:
                settings[key] = value

    if any(key in style for key in STYLE_TONE_KEYS):
        settings["profileId"] = "custom"

    if "targetLufs" in style:
        settings["targetLufs"] = _number("targetLufs", style["targetLufs"])
    if "outputLevel" in style:
        settings["outputLevel"] = _number("outputLevel", style["outputLevel"])
    if "normalize" in style:
        if not isinstance(style["normalize"], bool):
            raise AuralisError("INVALID_OVERRIDES", "'normalize' must be true or false.")
        settings["normalize"] = style["normalize"]

    if "format" in style:
        fmt = str(style["format"]).lower().strip()
        if fmt not in ("mp3", "wav", "flac"):
            raise AuralisError("INVALID_OVERRIDES", "'format' must be mp3, wav or flac.")
        settings["format"] = fmt
    if "bitrate" in style:
        bitrate = _number("bitrate", style["bitrate"], integer=True)
        if bitrate not in (128, 192, 256, 320):
            raise AuralisError("INVALID_OVERRIDES", "'bitrate' must be 128, 192, 256 or 320 kbps.")
        settings["bitrate"] = bitrate
    if "sampleRate" in style:
        rate = _number("sampleRate", style["sampleRate"], integer=True)
        if rate not in (44100, 48000):
            raise AuralisError("INVALID_OVERRIDES", "'sampleRate' must be 44100 or 48000.")
        settings["sampleRate"] = rate
    if "channels" in style:
        channels = _number("channels", style["channels"], integer=True)
        if channels not in (1, 2):
            raise AuralisError("INVALID_OVERRIDES", "'channels' must be 1 (mono) or 2 (stereo).")
        settings["channels"] = channels
    if "pronunciation" in style:
        settings["pronunciation"] = _clean_pronunciation(style["pronunciation"])
    return settings


def _template_voice(template: dict[str, Any]) -> dict[str, Any]:
    return {
        "templateId": template["id"],
        "voiceId": template["voiceId"],
        "name": template["name"],
        "role": template["role"],
        "gender": template["gender"],
        "accent": template["accent"],
        "locale": template["locale"],
        "custom": False,
    }


def _resolve_generation_settings(
    templates_response: dict[str, Any],
    *,
    voice: str | None,
    preset: str | None,
    overrides: Any,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str | None]:
    templates: list[dict[str, Any]] = templates_response.get("templates") or []
    profiles: dict[str, dict[str, Any]] = {p["id"]: p for p in templates_response.get("toneProfiles") or []}
    if not templates or not profiles:
        raise AuralisError("ENGINE_ERROR", "Auralis returned no voice templates.")

    preset_id = str(preset).strip().lower() if preset else None
    preset_def: dict[str, Any] | None = None
    if preset_id:
        preset_def = PRESETS.get(preset_id)
        if preset_def is None:
            raise AuralisError(
                "PRESET_NOT_FOUND",
                f"Unknown preset '{preset}'. Available presets: {', '.join(PRESETS)}.",
                hint="Call list_presets for descriptions, or omit preset and pass voice='atlas'.",
            )

    voice_key = str(voice or (preset_def["template"] if preset_def else "atlas")).strip()
    custom_catalog = False
    try:
        template: dict[str, Any] | None = _find_template(templates, voice_key)
    except AuralisError:
        # Any catalog voice from list_voices (e.g. en-US-BrianNeural) is allowed
        # directly alongside the 14 curated templates.
        if not CATALOG_VOICE_RE.match(voice_key):
            raise
        template = None
        custom_catalog = True
    settings = _base_settings(profiles)

    defaults = (template.get("defaults") or {}) if template is not None else {}
    for key in ("rate", "pitch", "volume", "paragraphPauseMs", "normalize", "targetLufs", "outputLevel", "profileId"):
        if key in defaults:
            settings[key] = defaults[key]
    if isinstance(defaults.get("tone"), dict):
        settings["tone"] = dict(defaults["tone"])

    if preset_def:
        _apply_style(settings, preset_def["style"], profiles)
    _apply_style(settings, overrides, profiles)
    if custom_catalog:
        voice_payload = {"voiceId": voice_key, "name": voice_key, "custom": True}
        template_info: dict[str, Any] = {"id": voice_key, "name": voice_key, "voiceId": voice_key}
    else:
        assert template is not None
        voice_payload = _template_voice(template)
        template_info = template
    return voice_payload, settings, {"template": template_info, "profiles": profiles}, preset_id


# ---------------------------------------------------------------------------
# Output handling + idempotency
# ---------------------------------------------------------------------------

_IDEMPOTENCY_LOCK = threading.Lock()
_IDEMPOTENCY: dict[str, tuple[str, dict[str, Any]]] = {}
_IDEMPOTENCY_LIMIT = 200


def _fingerprint(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)


def _idempotent_lookup(request_id: str | None, fingerprint: str) -> dict[str, Any] | None:
    if not request_id:
        return None
    key = request_id.strip()
    if not key or len(key) > 120:
        raise AuralisError("INVALID_REQUEST_ID", "request_id must be 1–120 characters.")
    with _IDEMPOTENCY_LOCK:
        cached = _IDEMPOTENCY.get(key)
        if not cached:
            return None
        stored_fp, response = cached
        if stored_fp != fingerprint:
            raise AuralisError(
                "REQUEST_ID_CONFLICT",
                f"request_id '{key}' was already used for a different render request.",
                hint="Use a new request_id for different inputs.",
            )
        replay = copy.deepcopy(response)
        replay["idempotent_replay"] = True
        return replay


def _idempotent_store(request_id: str | None, fingerprint: str, response: dict[str, Any]) -> None:
    if not request_id:
        return
    key = request_id.strip()
    with _IDEMPOTENCY_LOCK:
        if len(_IDEMPOTENCY) >= _IDEMPOTENCY_LIMIT and key not in _IDEMPOTENCY:
            # Evict the oldest entry (dicts preserve insertion order).
            _IDEMPOTENCY.pop(next(iter(_IDEMPOTENCY)))
        _IDEMPOTENCY[key] = (fingerprint, copy.deepcopy(response))


def _resolve_output_dir(output_dir: str | None) -> Path:
    if output_dir:
        candidate = Path(str(output_dir)).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
    else:
        configured = os.environ.get("AURALIS_OUTPUT_DIR")
        candidate = Path(configured).expanduser() if configured else Path.cwd() / "auralis-audio"
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
    try:
        candidate = candidate.resolve()
        candidate.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AuralisError("OUTPUT_DIR_ERROR", f"Couldn't create output folder '{candidate}': {exc}") from exc
    return candidate


def _library_audio_path(record: dict[str, Any]) -> str | None:
    ext = record.get("format") or "mp3"
    path = DATA_DIR / "audio" / f"{record.get('id')}.{ext}"
    return str(path.resolve()) if path.is_file() else None


def _compact_generation(record: dict[str, Any]) -> dict[str, Any]:
    voice = record.get("voice") or {}
    return {
        "generation_id": record.get("id"),
        "title": record.get("title"),
        "voice": {
            "template_id": voice.get("templateId"),
            "name": voice.get("name"),
            "voice_id": voice.get("voiceId"),
            "custom": bool(voice.get("custom")),
        },
        "format": record.get("format"),
        "bitrate_kbps": record.get("bitrate"),
        "sample_rate_hz": record.get("sampleRate"),
        "channels": record.get("channels"),
        "duration_sec": record.get("duration"),
        "lufs": record.get("lufs"),
        "peak_dbfs": record.get("peakDb"),
        "size_bytes": record.get("sizeBytes"),
        "warnings": record.get("warnings") or [],
        "created_at": record.get("createdAt"),
        "library_audio_path": _library_audio_path(record),
        "audio_url": client.base + str(record.get("audioUrl") or ""),
    }


def _render_and_save(
    *,
    script: str,
    title: str,
    voice_payload: dict[str, Any],
    settings: dict[str, Any],
    output_dir: str | None,
) -> dict[str, Any]:
    result = client.api(
        "POST",
        "/api/generate",
        {"text": script, "title": title, "voice": voice_payload, "settings": settings},
        timeout=300,
    )
    audio_url = result.get("audioUrl")
    if not audio_url:
        raise AuralisError("BAD_ENGINE_RESPONSE", "Auralis returned a render without an audio URL.")
    audio_bytes = client.download(str(audio_url), timeout=120)
    if len(audio_bytes) < 500:
        raise AuralisError("EMPTY_AUDIO", "Auralis returned an empty audio file. Try again.", retryable=True)

    out_dir = _resolve_output_dir(output_dir)
    ext = str(result.get("format") or settings.get("format") or "mp3").lower()
    gen_id = str(result.get("id") or uuid.uuid4().hex[:12])
    filename = f"{_slugify(title)}-{gen_id[:6]}.{ext}"
    target = out_dir / filename
    try:
        target.write_bytes(audio_bytes)
    except OSError as exc:
        raise AuralisError("OUTPUT_WRITE_FAILED", f"Couldn't write audio to {target}: {exc}") from exc

    compact = _compact_generation(result)
    compact.update(
        {
            "ok": True,
            "audio_path": str(target),
            "filename": filename,
            "duration_label": _format_clock(float(result.get("duration") or 0)),
            "word_count": len(result.get("words") or []),
        }
    )
    return compact


# ---------------------------------------------------------------------------
# MCP server + tools
# ---------------------------------------------------------------------------

mcp = MCPServer(
    name=SERVER_NAME,
    version=__version__,
    title="Auralis — AI Voice Studio",
    description="Auralis v" + __version__ + " — studio-mastered text-to-speech with 14 directed voice templates, 300+ neural voices, tone mastering and MP3/WAV/FLAC export.",
    instructions=(
        "Auralis (v" + __version__ + ") is a local text-to-speech studio with 14 directed voice templates, 300+ neural "
        "catalog voices, tone mastering, loudness normalization and MP3/WAV/FLAC export.\n"
        "- Pick a voice with list_voice_templates and a direction with list_presets. For most jobs, call "
        "generate_voice(script, preset=..., voice optional). Use preview_voice to sample a voice first.\n"
        "- Scripts are plain text up to 5000 characters. Line breaks become pauses; inline directions "
        "[pause 1.5s], [short pause], [long pause] and [pause 250ms] add exact beats.\n"
        "- Prefer preset + a few overrides over knobs. Only override when the request needs it "
        "(rate, pitch, profile, targetLufs, format, bitrate, sampleRate, channels, pronunciation, tone).\n"
        "- Generated audio is saved in the working directory under auralis-audio/ (or output_dir) and returned "
        "as audio_path — use that file in the project. Renders also stay in the Auralis library.\n"
        "- The local Auralis engine auto-starts on the first render/preview call if it isn't running, and reuses a "
        "running Auralis desktop app or studio on any port automatically.\n"
        "- Every tool returns JSON with ok=true/false. On ok=false, read error.code/message/hint and fix the "
        "call; don't retry non-retryable errors unchanged. Use request_id for safe retries, regenerate() to "
        "make a new take of an existing render, and only delete generations when the user asks."
    ),
)


@mcp.tool(
    title="List Auralis presets",
    description="List ready-made direction presets (template + pacing + loudness + tone) for generate_voice.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def list_presets() -> dict[str, Any]:
    return {
        "ok": True,
        "presets": [
            {
                "preset": preset_id,
                "template": data["template"],
                "description": data["description"],
                "style": dict(data["style"]),
            }
            for preset_id, data in PRESETS.items()
        ],
        "usage": "Call generate_voice(script=..., preset='podcast_intro'). Pass voice='nova' to keep the preset's style on another template.",
    }


@mcp.tool(
    title="List Auralis voice templates",
    description=(
        "List the 14 curated voice templates with descriptions, accents, categories and tags. "
        "Optionally filter by search query or category (Commercial, Narration, Corporate, Conversational, News, Wellness)."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def list_voice_templates(query: str | None = None, category: str | None = None) -> dict[str, Any]:
    client.ensure_running()
    response = client.api("GET", "/api/templates", timeout=30)
    needle = str(query or "").strip().lower()
    wanted_category = str(category or "").strip().lower()

    items: list[dict[str, Any]] = []
    for template in response.get("templates") or []:
        categories = template.get("categories") or []
        if wanted_category and wanted_category not in [str(c).lower() for c in categories]:
            continue
        haystack = " ".join(
            [template.get("name", ""), template.get("role", ""), template.get("description", ""), template.get("accent", ""), *template.get("tags", []), *categories]
        ).lower()
        if needle and needle not in haystack:
            continue
        items.append(
            {
                "id": template["id"],
                "name": template["name"],
                "role": template["role"],
                "gender": template["gender"],
                "accent": template["accent"],
                "categories": categories,
                "tags": template.get("tags") or [],
                "description": template["description"],
                "profile": template["profileId"],
                "target_lufs": template["defaults"]["targetLufs"],
                "sample_line": template["sampleText"],
            }
        )
    return {
        "ok": True,
        "count": len(items),
        "templates": items,
        "hint": "Use generate_voice(script, voice=<id>, preset optional) or preview_voice(template_id=<id>).",
    }


@mcp.tool(
    title="Search Auralis neural voice catalog",
    description=(
        "Search the 300+ neural voice catalog for custom voices. language accepts a BCP-47 code or prefix "
        "(e.g. 'de', 'de-DE', 'en-GB'); gender is All, Female or Male. Returns compact voice entries."
    ),
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def list_voices(
    query: str | None = None,
    language: str | None = None,
    gender: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict[str, Any]:
    client.ensure_running()
    catalog = client.api("GET", "/api/catalog", timeout=30)
    voices: list[dict[str, Any]] = catalog.get("voices") or []
    needle = str(query or "").strip().lower()
    wanted_lang = str(language or "").strip().lower()
    wanted_gender = str(gender or "all").strip().lower()
    if wanted_gender not in ("all", "female", "male"):
        raise AuralisError("INVALID_FILTER", "gender must be All, Female or Male.")

    matches: list[dict[str, Any]] = []
    for voice in voices:
        if wanted_gender != "all" and str(voice.get("gender", "")).lower() != wanted_gender:
            continue
        if not _language_matches(voice, wanted_lang):
            continue
        if needle and needle not in _voice_haystack(voice):
            continue
        matches.append(voice)

    limit = max(1, min(int(limit or 25), 100))
    offset = max(0, int(offset or 0))
    sliced = matches[offset : offset + limit]
    return {
        "ok": True,
        "total_matches": len(matches),
        "returned": len(sliced),
        "offset": offset,
        "voices": [
            {
                "id": v["id"],
                "name": v["name"],
                "gender": v["gender"],
                "locale": v["locale"],
                "personalities": (v.get("personalities") or [])[:4],
                "multilingual": bool(v.get("multilingual")),
            }
            for v in sliced
        ],
        "hint": "Use preview_voice(voice_id=<id>) to hear a custom catalog voice, or pass its id to generate_voice(voice=<id>).",
    }


@mcp.tool(
    title="Preview an Auralis voice",
    description=(
        "Generate and save a short MP3 sample of a template (template_id) or catalog voice (voice_id). "
        "Custom voices can take optional sample text (max 600 chars); templates use their curated sample line."
    ),
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False),
)
@safe_tool
def preview_voice(
    template_id: str | None = None,
    voice_id: str | None = None,
    text: str | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    if bool(template_id) == bool(voice_id):
        raise AuralisError("INVALID_INPUT", "Provide exactly one of template_id or voice_id.")
    client.ensure_running()
    voice_key: str | None = None

    if template_id:
        response = client.api("GET", "/api/templates", timeout=30)
        template = _find_template(response.get("templates") or [], template_id)
        payload: dict[str, Any] = {"templateId": template["id"]}
        label = f"{template['name']} ({template['voiceId']})"
        key = f"template-{template['id']}"
    else:
        voice_key = str(voice_id).strip()
        if not CATALOG_VOICE_RE.match(voice_key):
            raise AuralisError(
                "VOICE_NOT_FOUND",
                f"Unknown catalog voice '{voice_key}'. Catalog ids look like 'en-US-AriaNeural'.",
                hint="Call list_voices to search the 300+ catalog voices.",
            )
        catalog = client.api("GET", "/api/catalog", timeout=30)
        known_ids = {str(v.get("id", "")) for v in (catalog.get("voices") or [])}
        if voice_key not in known_ids:
            raise AuralisError(
                "VOICE_NOT_FOUND",
                f"Unknown catalog voice '{voice_key}'.",
                hint="Call list_voices to search the 300+ catalog voices.",
            )
        if text is not None:
            sample = str(text).strip()
            if not sample:
                raise AuralisError("SCRIPT_EMPTY", "Preview text is empty.")
            if len(sample) > 600:
                raise AuralisError("TEXT_TOO_LONG", "Preview text is limited to 600 characters.")
            if not any(ch.isalnum() for ch in PAUSE_TAG_RE.sub(" ", sample)):
                raise AuralisError("SCRIPT_NOT_SPEAKABLE", "Preview text needs words to speak.")
        else:
            sample = None
        payload = {"voice": {"voiceId": voice_key, "custom": True}}
        if sample is not None:
            payload["text"] = sample
        label = voice_key
        key = f"voice-{_slugify(label, 'custom')}"

    audio = client.post_bytes("/api/preview", payload, timeout=150)
    if len(audio) < 500:
        raise AuralisError("EMPTY_AUDIO", "The preview came back empty. Try again.", retryable=True)

    out_dir = _resolve_output_dir(output_dir)
    target = out_dir / f"preview-{key}.mp3"
    try:
        target.write_bytes(audio)
    except OSError as exc:
        raise AuralisError("OUTPUT_WRITE_FAILED", f"Couldn't write preview to {target}: {exc}") from exc

    return {
        "ok": True,
        "audio_path": str(target),
        "voice": label,
        "template_id": template_id if template_id else None,
        "voice_id": voice_key,
        "size_bytes": len(audio),
        "format": "mp3",
        "hint": "Play the preview, then call generate_voice with the chosen voice.",
    }


@mcp.tool(
    title="Generate a voiceover with Auralis",
    description=(
        "Render, master and save a voiceover from a script. Use preset for ready-made direction "
        "(profile_intro, podcast_intro, documentary, audiobook, explainer, ad_read, social_hook, calm_guide, "
        "corporate_update, british_narrator) and voice for a template id/name OR any catalog voice id from "
        "list_voices (e.g. en-US-BrianNeural). Default atlas; voice overrides the preset's template. "
        "overrides is an optional object supporting: profile, rate, pitch, volume, "
        "paragraphPauseMs, warmth, presence, air, compression, room, normalize, targetLufs, outputLevel, "
        "format (mp3/wav/flac), bitrate, sampleRate, channels, pronunciation ([{source, say}]). "
        "Scripts accept pause directions like [pause 1.5s]. Returns the saved audio_path in your project."
    ),
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
@safe_tool
def generate_voice(
    script: str,
    voice: str | None = None,
    preset: str | None = None,
    overrides: dict[str, Any] | None = None,
    title: str | None = None,
    output_dir: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    text = _validate_script(script)
    fingerprint = _fingerprint(
        {"kind": "generate", "script": text, "voice": voice, "preset": preset, "overrides": overrides, "title": title, "output_dir": output_dir}
    )
    replay = _idempotent_lookup(request_id, fingerprint)
    if replay is not None:
        return replay

    client.ensure_running()
    templates_response = client.api("GET", "/api/templates", timeout=30)
    voice_payload, settings, _, preset_id = _resolve_generation_settings(
        templates_response, voice=voice, preset=preset, overrides=overrides
    )
    final_title = _clean_title(title, _derive_title(text))
    response = _render_and_save(
        script=text,
        title=final_title,
        voice_payload=voice_payload,
        settings=settings,
        output_dir=output_dir,
    )
    response["preset"] = preset_id
    response["style"] = {
        "profile": settings["profileId"],
        "format": settings["format"],
        "bitrate_kbps": settings["bitrate"] if settings["format"] == "mp3" else None,
        "sample_rate_hz": settings["sampleRate"],
        "channels": settings["channels"],
        "target_lufs": settings["targetLufs"],
    }
    _idempotent_store(request_id, fingerprint, response)
    return response


@mcp.tool(
    title="Regenerate an Auralis voiceover",
    description=(
        "Create a new take from an existing generation, reusing its voice, title and all settings. "
        "Optionally pass a new script and/or style overrides. The new file is saved to audio_path."
    ),
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
@safe_tool
def regenerate(
    generation_id: str,
    script: str | None = None,
    overrides: dict[str, Any] | None = None,
    output_dir: str | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    generation_id = str(generation_id or "").strip().lower()
    fingerprint = _fingerprint(
        {"kind": "regenerate", "generation_id": generation_id, "script": script, "overrides": overrides, "output_dir": output_dir}
    )
    replay = _idempotent_lookup(request_id, fingerprint)
    if replay is not None:
        return replay

    client.ensure_running()
    library = client.api("GET", "/api/library", timeout=30)
    record = next((item for item in library.get("items") or [] if item.get("id") == generation_id), None)
    if record is None:
        raise AuralisError("GENERATION_NOT_FOUND", f"No generation with id '{generation_id}' exists.", hint="Call list_generations to see saved ids.")

    text = _validate_script(script) if script is not None else str(record.get("text") or "")
    if not text:
        raise AuralisError("SCRIPT_EMPTY", "The original render has no stored script; pass script explicitly.")

    templates_response = client.api("GET", "/api/templates", timeout=30)
    profiles: dict[str, dict[str, Any]] = {p["id"]: p for p in templates_response.get("toneProfiles") or []}
    settings = copy.deepcopy(record.get("settings") or _base_settings(profiles))
    if overrides:
        _apply_style(settings, overrides, profiles)

    source_voice = record.get("voice") or {}
    if source_voice.get("custom"):
        voice_payload = {
            "voiceId": source_voice.get("voiceId"),
            "name": source_voice.get("name"),
            "role": source_voice.get("role"),
            "gender": source_voice.get("gender"),
            "accent": source_voice.get("accent"),
            "locale": source_voice.get("locale"),
            "colors": source_voice.get("colors"),
            "monogram": source_voice.get("monogram"),
            "custom": True,
        }
    else:
        voice_payload = {"templateId": source_voice.get("templateId"), "voiceId": source_voice.get("voiceId"), "name": source_voice.get("name"), "custom": False}

    title = _clean_title(record.get("title"), _derive_title(text))
    response = _render_and_save(
        script=text,
        title=title,
        voice_payload=voice_payload,
        settings=settings,
        output_dir=output_dir,
    )
    response["source_generation_id"] = generation_id
    _idempotent_store(request_id, fingerprint, response)
    return response


@mcp.tool(
    title="Get an Auralis generation",
    description="Fetch one saved generation from the Auralis library by generation_id, including its script, settings metadata and audio file paths.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def get_generation(generation_id: str) -> dict[str, Any]:
    generation_id = str(generation_id or "").strip().lower()
    client.ensure_running()
    library = client.api("GET", "/api/library", timeout=30)
    record = next((item for item in library.get("items") or [] if item.get("id") == generation_id), None)
    if record is None:
        raise AuralisError("GENERATION_NOT_FOUND", f"No generation with id '{generation_id}' exists.", hint="Call list_generations to see saved ids.")
    compact = _compact_generation(record)
    compact["settings"] = record.get("settings")
    compact["text"] = record.get("text")
    compact["words"] = record.get("words") or []
    return {"ok": True, "generation": compact}


@mcp.tool(
    title="List Auralis generations",
    description="List recent generations saved in the Auralis library, newest first (compact metadata and file paths).",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def list_generations(limit: int = 10) -> dict[str, Any]:
    client.ensure_running()
    library = client.api("GET", "/api/library", timeout=30)
    items = library.get("items") or []
    limit = max(1, min(int(limit or 10), 50))
    return {
        "ok": True,
        "total": len(items),
        "generations": [
            {
                "generation_id": item.get("id"),
                "title": item.get("title"),
                "voice_name": (item.get("voice") or {}).get("name"),
                "format": item.get("format"),
                "duration_sec": item.get("duration"),
                "created_at": item.get("createdAt"),
                "library_audio_path": _library_audio_path(item),
            }
            for item in items[:limit]
        ],
    }


@mcp.tool(
    title="Delete an Auralis generation",
    description="Delete a generation from the Auralis library and remove its library audio file. Copies previously saved in project output folders are not touched.",
    annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
@safe_tool
def delete_generation(generation_id: str) -> dict[str, Any]:
    generation_id = str(generation_id or "").strip().lower()
    if not re.match(r"^[a-f0-9]{6,32}$", generation_id):
        raise AuralisError("GENERATION_NOT_FOUND", f"No generation with id '{generation_id}' exists.")
    client.ensure_running()
    try:
        client.api("DELETE", f"/api/library/{generation_id}", timeout=30)
    except AuralisError as exc:
        if exc.code == "NOT_FOUND":
            raise AuralisError(
                "GENERATION_NOT_FOUND",
                f"No generation with id '{generation_id}' exists.",
                hint="Call list_generations to see saved ids.",
            ) from exc
        raise
    return {
        "ok": True,
        "deleted": True,
        "generation_id": generation_id,
        "note": "Files already copied to auralis-audio/ or custom output folders were left in place.",
    }


@mcp.tool(
    title="Auralis studio status",
    description="Check whether the local Auralis engine is running. Set start_if_needed=true to launch it automatically.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
@safe_tool
def studio_status(start_if_needed: bool = False) -> dict[str, Any]:
    if start_if_needed:
        client.ensure_running()
    health = client.probe() if hasattr(client, "probe") else client.health(2.0)
    if health:
        return {
            "ok": True,
            "running": True,
            "app": "Auralis",
            "url": client.base,
            "version": health.get("version"),
            "engine": health.get("engine"),
            "library_count": health.get("libraryCount"),
        }
    return {
        "ok": True,
        "running": False,
        "app": "Auralis",
        "url": client.base,
        "hint": (
            "Start the engine at that URL, or unset AURALIS_URL so Auralis can auto-start the bundled engine."
            if getattr(client, "explicit_url", None)
            else "Call any render/preview tool and the engine will auto-start, or open the Auralis desktop app."
        ),
    }




def main() -> None:
    """Entry point used by run_mcp.py / OpenCode."""
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr, format="[auralis-mcp] %(levelname)s %(message)s")
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
