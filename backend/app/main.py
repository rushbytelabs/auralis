"""Auralis — AI Voice Studio — FastAPI application."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import sys
import unicodedata
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .models import GenerateRequest, PreviewRequest, Settings, Tone, VoiceInput
from .runtime import APP_NAME, clear_runtime, write_runtime
from .text_rules import apply_pronunciation, has_speakable_text
from .store import (
    AUDIO_DIR,
    DATA_DIR,
    PREVIEW_DIR,
    ROOT,
    add_generation,
    delete_generation,
    init_storage,
    list_generations,
    public_record,
)
from .voices import (
    DEFAULT_PREVIEW_TEXT,
    TEMPLATES,
    TEMPLATES_BY_ID,
    TONE_PROFILES,
    TONE_PROFILES_BY_ID,
    catalog_payload,
    find_catalog_voice,
    get_catalog,
    load_catalog_from_disk,
    preview_text_for_locale,
    voice_exists,
)

LOGGER = logging.getLogger("auralis.api")


def _resolve_frontend_dist() -> Path:
    if getattr(sys, "frozen", False):
        bundle = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        for candidate in (bundle / "frontend_dist", bundle / "frontend" / "dist", Path(sys.executable).parent / "frontend_dist"):
            if (candidate / "index.html").is_file():
                return candidate
    return ROOT / "frontend" / "dist"


FRONTEND_DIST = _resolve_frontend_dist()

_ENGINE_MODULE = None


def _engine_module():
    """Import the NumPy/SciPy audio stack on first use so the API boots instantly."""
    global _ENGINE_MODULE
    if _ENGINE_MODULE is None:
        from . import engine as module

        _ENGINE_MODULE = module
    return _ENGINE_MODULE


async def _render_speech(text: str, voice_id: str, settings: Settings, *, attempts: int = 3):
    return await _engine_module().render_speech(text, voice_id, settings, attempts=attempts)
COLOR_PALETTE = [
    ["#F6B45C", "#C7502B"],
    ["#FF8FA3", "#B03A6B"],
    ["#B79CFF", "#5B3FD1"],
    ["#5EEAD4", "#0F766E"],
    ["#93C5FD", "#1D4ED8"],
    ["#F0ABFC", "#86198F"],
    ["#86EFAC", "#15803D"],
    ["#FDBA74", "#C2410C"],
    ["#FCD34D", "#92400E"],
    ["#A5B4FC", "#3730A3"],
]
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){1,3}$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_storage()
    load_catalog_from_disk()
    write_runtime()
    # Refresh the catalog in the background; a fresh disk copy serves instantly.
    warm_task = asyncio.create_task(get_catalog())
    try:
        yield
    finally:
        if not warm_task.done():
            warm_task.cancel()
        clear_runtime()


app = FastAPI(
    title="Auralis — AI Voice Studio",
    version=__version__,
    description="Local-first neural voice generation with studio mastering.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    path = request.url.path
    if path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif path.startswith("/media/audio/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif response.headers.get("content-type", "").startswith("text/html"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    errors = exc.errors()
    if errors:
        first = errors[0]
        field = ".".join(str(part) for part in first.get("loc", []) if part not in ("body", "query", "path"))
        message = str(first.get("msg", "Invalid request"))
        message = re.sub(r"^Value error,\s*", "", message)
        detail = f"{field}: {message}" if field else message
    else:
        detail = "The request could not be validated."
    return JSONResponse(status_code=422, content={"detail": detail})


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def clean_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def clean_title(value: str, fallback: str = "Untitled narration") -> str:
    title = re.sub(r"\s+", " ", value or "").strip()
    return (title or fallback)[:120]


def slugify(value: str) -> str:
    normalised = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalised).strip("-").lower()
    return (slug or "auralis-voice")[:48].rstrip("-")


def _settings_from_template(template: dict[str, Any]) -> Settings:
    defaults = template["defaults"]
    return Settings(
        rate=defaults["rate"],
        pitch=defaults["pitch"],
        volume=defaults["volume"],
        paragraphPauseMs=defaults["paragraphPauseMs"],
        profileId=defaults["profileId"],
        tone=Tone(**defaults["tone"]),
        normalize=defaults["normalize"],
        targetLufs=defaults["targetLufs"],
        outputLevel=defaults["outputLevel"],
        format="mp3",
        bitrate=192,
        sampleRate=44100,
        channels=2,
    )


def _neutral_preview_settings() -> Settings:
    return Settings(
        rate=0,
        pitch=0,
        volume=0,
        paragraphPauseMs=420,
        profileId="natural",
        tone=Tone(**TONE_PROFILES_BY_ID["natural"]["values"]),
        normalize=True,
        targetLufs=-16.0,
        outputLevel=0,
        format="mp3",
        bitrate=192,
        sampleRate=44100,
        channels=2,
    )


def _palette_for(voice_id: str) -> list[str]:
    index = int(hashlib.sha1(voice_id.encode("utf-8")).hexdigest()[:8], 16) % len(COLOR_PALETTE)
    return list(COLOR_PALETTE[index])


def _safe_colors(colors: list[str] | None, voice_id: str) -> list[str]:
    if isinstance(colors, list) and len(colors) == 2 and all(isinstance(c, str) and HEX_COLOR_RE.match(c) for c in colors):
        return [colors[0].upper(), colors[1].upper()]
    return _palette_for(voice_id)


async def _resolve_custom_voice(voice: VoiceInput) -> dict[str, Any]:
    voice_id = (voice.voiceId or "").strip()
    if not voice_id:
        raise HTTPException(status_code=422, detail="Choose a neural voice before generating.")
    if not await voice_exists(voice_id):
        raise HTTPException(status_code=422, detail="That neural voice isn't available in the catalog. Pick another voice.")
    catalog_voice = await find_catalog_voice(voice_id)
    if catalog_voice is None:
        catalog_voice = {
            "id": voice_id,
            "name": re.sub(r"Neural$", "", voice_id.split("-")[-1]),
            "gender": voice.gender or "Neural",
            "locale": voice.locale or "-".join(voice_id.split("-")[:2]),
        }
    voice_locale = voice.locale if voice.locale and LOCALE_RE.match(voice.locale) else catalog_voice["locale"]
    name = clean_title(voice.name or catalog_voice["name"], catalog_voice["name"])[:60]
    accent = clean_title(voice.accent or voice_locale, voice_locale)[:80]
    gender = clean_title(voice.gender or catalog_voice.get("gender", "Neural"), "Neural")[:24]
    role = clean_title(voice.role or "Custom neural voice", "Custom neural voice")[:90]
    monogram_raw = re.sub(r"[^A-Za-z0-9]", "", voice.monogram or "") or re.sub(r"[^A-Za-z0-9]", "", name) or "V"
    return {
        "templateId": None,
        "voiceId": voice_id,
        "name": name,
        "role": role,
        "gender": gender,
        "accent": accent,
        "locale": voice_locale,
        "colors": _safe_colors(voice.colors, voice_id),
        "monogram": monogram_raw[0].upper(),
        "custom": True,
    }


def _resolve_template_voice(template_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    template = TEMPLATES_BY_ID.get(template_id)
    if template is None:
        raise HTTPException(status_code=422, detail="That voice template no longer exists. Pick another voice.")
    voice = {
        "templateId": template["id"],
        "voiceId": template["voiceId"],
        "name": template["name"],
        "role": template["role"],
        "gender": template["gender"],
        "accent": template["accent"],
        "locale": template["locale"],
        "colors": list(template["colors"]),
        "monogram": template["monogram"],
        "custom": False,
    }
    return template, voice


async def _resolve_generation_voice(voice: VoiceInput) -> dict[str, Any]:
    if voice.templateId and not voice.custom:
        _, resolved = _resolve_template_voice(voice.templateId)
        return resolved
    return await _resolve_custom_voice(voice)


def _preview_cache_path(key: str) -> Path:
    return PREVIEW_DIR / f"{key}.mp3"


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex[:6]}.tmp")
    temp.write_bytes(data)
    temp.replace(path)


def _prune_preview_cache(keep: int = 400) -> None:
    """Keep the preview cache bounded so it never grows without limit."""
    try:
        files = sorted(PREVIEW_DIR.glob("*.mp3"), key=lambda item: item.stat().st_mtime, reverse=True)
        for stale in files[keep:]:
            stale.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "auralis",
        "app": APP_NAME,
        "version": __version__,
        "engine": "neural-studio",
        "libraryCount": len(list_generations()),
    }


@app.get("/api/templates")
async def templates() -> dict[str, Any]:
    return {
        "templates": TEMPLATES,
        "toneProfiles": TONE_PROFILES,
        "defaultPreviewText": DEFAULT_PREVIEW_TEXT,
        "engine": {"name": "Neural Studio", "voiceCount": len(catalog_payload()["voices"])},
    }


@app.get("/api/catalog")
async def catalog(refresh: bool = Query(False)) -> dict[str, Any]:
    await get_catalog(refresh=refresh)
    return catalog_payload()


@app.post("/api/preview")
async def preview(req: PreviewRequest):
    if req.templateId:
        template, voice = _resolve_template_voice(req.templateId)
        text = clean_text(template["sampleText"])
        settings = _settings_from_template(template)
        voice_id = voice["voiceId"]
    else:
        custom_input = req.voice or VoiceInput(voiceId=req.voiceId, custom=True)
        if not custom_input.voiceId and req.voiceId:
            custom_input.voiceId = req.voiceId
        voice = await _resolve_custom_voice(custom_input)
        voice_id = voice["voiceId"]
        text = clean_text(req.text or preview_text_for_locale(voice["locale"]))[:600]
        settings = _neutral_preview_settings()

    if not text:
        raise HTTPException(status_code=422, detail="There's no text to preview.")
    if not has_speakable_text(text):
        raise HTTPException(status_code=422, detail="That preview needs words to speak — punctuation and symbols can't be voiced on their own.")
    if len(text) > 600:
        text = text[:600].rsplit(" ", 1)[0] if " " in text[:600] else text[:600]

    cache_key = hashlib.sha1(
        json.dumps(
            {"v": 4, "voice": voice_id, "text": text, "settings": settings.model_dump()},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    cached = _preview_cache_path(cache_key)
    if cached.is_file() and cached.stat().st_size > 500:
        return FileResponse(str(cached), media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400", "X-Auralis-Preview": "hit"})

    engine = _engine_module()
    try:
        result = await engine.render_speech(text, voice_id, settings, attempts=2)
    except engine.EngineError as exc:
        status = 422 if exc.code in ("empty_script", "too_short") else 502
        raise HTTPException(status_code=status, detail=exc.message) from exc
    except Exception as exc:  # unexpected engine bug
        LOGGER.warning("preview render failed: %r", exc)
        raise HTTPException(status_code=502, detail="The preview couldn't be generated right now. Please try again.") from exc

    try:
        _write_atomic(cached, result.audio)
        _prune_preview_cache()
    except OSError:
        # Still return audio even if the preview cache directory is unwritable.
        from fastapi import Response

        return Response(content=result.audio, media_type="audio/mpeg", headers={"X-Auralis-Preview": "bypass"})
    return FileResponse(
        str(cached),
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400", "X-Auralis-Preview": "miss"},
    )


@app.post("/api/generate")
async def generate(req: GenerateRequest):
    text = clean_text(req.text)
    if not text:
        raise HTTPException(status_code=422, detail="Write a few words in the script before generating.")
    if len(text) > 5000:
        raise HTTPException(status_code=422, detail="Scripts are limited to 5,000 characters.")
    if not has_speakable_text(text):
        raise HTTPException(
            status_code=422,
            detail="Your script needs words to speak — punctuation and symbols can't be voiced on their own.",
        )

    voice = await _resolve_generation_voice(req.voice)
    settings = req.settings
    spoken_text = apply_pronunciation(text, settings.pronunciation)
    title = clean_title(req.title)

    engine = _engine_module()
    try:
        result = await engine.render_speech(spoken_text, voice["voiceId"], settings, attempts=3)
    except engine.EngineError as exc:
        status = 422 if exc.code in ("empty_script", "too_short") else 502
        raise HTTPException(status_code=status, detail=exc.message) from exc
    except Exception as exc:
        LOGGER.warning("generate render failed: %r", exc)
        raise HTTPException(status_code=500, detail="Something went wrong while mastering this render. Your script is safe — please try again.") from exc

    gen_id = uuid.uuid4().hex[:12]
    ext = result.ext
    audio_file = f"{gen_id}.{ext}"
    target = AUDIO_DIR / audio_file
    try:
        target.write_bytes(result.audio)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="The audio was generated but couldn't be saved to disk.") from exc

    record: dict[str, Any] = {
        "id": gen_id,
        "title": title,
        "text": text,
        "voice": voice,
        "settings": settings.model_dump(),
        "audioFile": audio_file,
        "audioUrl": f"/media/audio/{audio_file}",
        "fileName": f"{slugify(title)}-{gen_id[:6]}.{ext}",
        "format": ext,
        "mime": result.mime,
        "bitrate": settings.bitrate if ext == "mp3" else None,
        "sampleRate": int(settings.sampleRate),
        "channels": int(settings.channels),
        "duration": result.duration,
        "sizeBytes": len(result.audio),
        "lufs": result.lufs,
        "peakDb": result.peak_db,
        "waveform": result.waveform,
        "words": result.words,
        "warnings": result.warnings,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    if req.library:
        try:
            add_generation(record)
        except Exception as exc:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            LOGGER.warning("library write failed: %r", exc)
            raise HTTPException(status_code=500, detail="The audio rendered, but the library couldn't save it. Check disk permissions and try again.") from exc

    return public_record(record)


@app.get("/api/library")
async def library() -> dict[str, Any]:
    items = list_generations()
    return {"items": items, "count": len(items)}


@app.delete("/api/library/{gen_id}")
async def remove_from_library(gen_id: str) -> dict[str, Any]:
    if not re.match(r"^[a-f0-9]{6,32}$", gen_id):
        raise HTTPException(status_code=404, detail="Render not found.")
    removed = delete_generation(gen_id)
    if removed is None:
        raise HTTPException(status_code=404, detail="That render has already been removed.")
    audio_file = removed.get("audioFile")
    if isinstance(audio_file, str) and re.match(r"^[a-f0-9]+\.[a-z0-9]+$", audio_file):
        try:
            (AUDIO_DIR / audio_file).unlink(missing_ok=True)
        except OSError:
            pass
    return {"deleted": True, "id": gen_id}


# ---------------------------------------------------------------------------
# Static media + built frontend (production)
# ---------------------------------------------------------------------------

DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media/audio", StaticFiles(directory=str(AUDIO_DIR)), name="audio")

if (FRONTEND_DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:
    @app.get("/")
    async def dev_root() -> dict[str, Any]:
        return {
            "service": "Auralis — AI Voice Studio API",
            "app": APP_NAME,
            "version": __version__,
            "hint": "Run the Vite dev server in ./frontend or build it with `npm run build`.",
            "docs": "/docs",
        }
