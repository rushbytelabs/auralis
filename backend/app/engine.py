"""Speech synthesis + studio mastering pipeline for Auralis.

Signal chain:
  script → pause/paragraph planner → Edge neural TTS (24 kHz) → segment
  trimming → tonal EQ → compression → high-quality resample → stereo room
  ambience (optional) → LUFS loudness normalisation + peak ceiling → encode.
"""

from __future__ import annotations

import asyncio
import io
import math
import re
import subprocess
import tempfile
import os
from dataclasses import dataclass, field
from typing import Any

import imageio_ffmpeg
import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import uniform_filter1d

from .models import Settings, Tone
from .text_rules import PAUSE_TAG_RE, apply_pronunciation, has_speakable_text
from .voices import VOICE_FALLBACKS

try:  # Optional at import time; listed in requirements.txt
    import pyloudnorm
except Exception:  # pragma: no cover
    pyloudnorm = None

SRC_SR = 24000
MAX_CHUNK_CHARS = 850
MAX_TOTAL_PAUSE_MS = 30_000
PEAK_CEILING = 0.891  # -1 dBFS
DEFAULT_PREVIEW_TEXT = (
    "Clarity isn't just about sound. It's about making every word feel inevitable."
)


class EngineError(Exception):
    """An error that is safe and useful to show to the person using the studio."""

    def __init__(self, message: str, code: str = "engine_error"):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class RenderResult:
    audio: bytes
    ext: str
    mime: str
    duration: float
    lufs: float | None
    peak_db: float
    waveform: list[float]
    warnings: list[str] = field(default_factory=list)
    words: list[dict[str, Any]] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Script planning: paragraphs, chunking, inline [pause ...] directions
# ---------------------------------------------------------------------------

def pause_ms_from_tag(tag: str) -> int:
    value = re.sub(r"\s+", " ", tag.strip().lower())
    if value == "short pause":
        return 300
    if value == "long pause":
        return 1200
    if value == "pause":
        return 650
    match = re.match(r"pause\s+([0-9]+(?:\.[0-9]+)?)\s*(ms|s)$", value)
    if not match:
        return 650
    amount = float(match.group(1))
    ms = amount if match.group(2) == "ms" else amount * 1000.0
    return int(max(50, min(5000, round(ms))))


def _pack_parts(parts: list[str], joiner: str, limit: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if len(part) > limit:
            # A single enormous run of text: split by words first.
            if current:
                chunks.append(current)
                current = ""
            words = part.split()
            word_cur = ""
            for word in words:
                while len(word) > limit:
                    if word_cur:
                        chunks.append(word_cur)
                        word_cur = ""
                    chunks.append(word[:limit])
                    word = word[limit:]
                if not word:
                    continue
                if not word_cur:
                    word_cur = word
                elif len(word_cur) + 1 + len(word) <= limit:
                    word_cur += " " + word
                else:
                    chunks.append(word_cur)
                    word_cur = word
            if word_cur:
                current = word_cur
            continue

        if not current:
            current = part
        elif len(current) + len(joiner) + len(part) <= limit:
            current += joiner + part
        else:
            chunks.append(current)
            current = part
    if current:
        chunks.append(current)
    return chunks


def split_long_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    """Split a paragraph at sentence boundaries into service-friendly chunks."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    if not sentences:
        sentences = [text]
    return _pack_parts(sentences, " ", limit)


def build_events(text: str, paragraph_pause_ms: int) -> list[tuple[str, Any]]:
    """Turn raw script text into ordered speech and silence events."""
    events: list[tuple[str, Any]] = []
    total_pause = 0

    def add_silence(ms: int) -> None:
        nonlocal total_pause
        ms = int(round(ms))
        if ms <= 0 or total_pause >= MAX_TOTAL_PAUSE_MS:
            return
        ms = min(ms, MAX_TOTAL_PAUSE_MS - total_pause)
        total_pause += ms
        if events and events[-1][0] == "silence":
            events[-1] = ("silence", events[-1][1] + ms)
        else:
            events.append(("silence", ms))

    def add_speech(chunk: str) -> None:
        chunk = chunk.strip()
        if chunk:
            events.append(("speech", chunk))

    parts = PAUSE_TAG_RE.split(text)
    for index, part in enumerate(parts):
        if index % 2 == 1:
            add_silence(pause_ms_from_tag(part))
            continue
        paragraphs = [p.strip() for p in re.split(r"\n+", part) if p.strip()]
        for p_index, paragraph in enumerate(paragraphs):
            if p_index > 0:
                add_silence(paragraph_pause_ms)
            chunks = split_long_text(paragraph)
            for c_index, chunk in enumerate(chunks):
                if c_index > 0:
                    # Continuity beat when a very long paragraph had to be split.
                    add_silence(160)
                add_speech(chunk)
    return events


def has_speech(events: list[tuple[str, Any]]) -> bool:
    return any(kind == "speech" for kind, _ in events)


# ---------------------------------------------------------------------------
# Neural synthesis (Edge TTS)
# ---------------------------------------------------------------------------

def _signed(value: int, suffix: str) -> str:
    return f"{value:+d}{suffix}"


def _trim_silence(audio: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
    """Trim Edge's outer padding and return (trimmed_audio, trim_start_samples)."""
    if audio.size == 0:
        return audio, 0
    peak = float(np.max(np.abs(audio)))
    if peak < 1e-5:
        return audio, 0
    threshold = max(0.002, peak * 0.015)
    loud = np.flatnonzero(np.abs(audio) > threshold)
    if loud.size == 0:
        return audio, 0
    pad_start = int(0.018 * sr)
    pad_end = int(0.035 * sr)
    start = max(0, int(loud[0]) - pad_start)
    end = min(len(audio), int(loud[-1]) + pad_end)
    return audio[start:end], start


def _normalise_words(raw_words: list[dict[str, Any]], trim_start_sec: float, clip_duration: float) -> list[dict[str, Any]]:
    """Convert Edge WordBoundary offsets into clip-relative word timings."""
    words: list[dict[str, Any]] = []
    for item in raw_words:
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        try:
            offset = float(item.get("offset_sec", 0.0))
            duration = float(item.get("duration_sec", 0.0))
        except (TypeError, ValueError):
            continue
        start = max(0.0, offset - trim_start_sec)
        end = offset + max(0.0, duration) - trim_start_sec
        if end <= 0.0 or start >= clip_duration:
            continue
        start = min(start, clip_duration)
        end = min(max(end, start + 0.01), clip_duration)
        words.append({"start": round(start, 3), "end": round(end, 3), "text": text})
    return words


def _fade_edges(audio: np.ndarray, sr: int, seconds: float = 0.004) -> np.ndarray:
    n = min(len(audio) // 2, int(sr * seconds))
    if n <= 1:
        return audio
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float64) ** 0.7
    out = audio.astype(np.float64)
    if out.ndim > 1:
        ramp = ramp[:, None]
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def _decode_mp3_bytes(data: bytes) -> tuple[np.ndarray, int]:
    try:
        audio, sr = sf.read(io.BytesIO(data), dtype="float32")
    except Exception:
        # Rare codec quirk: fall back to a temporary file on disk.
        path = ""
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp.write(data)
                path = tmp.name
            audio, sr = sf.read(path, dtype="float32")
        finally:
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass
    return audio, sr


async def _synth_once(text: str, voice: str, rate: int, pitch: int, volume: int) -> tuple[np.ndarray, list[dict[str, Any]]]:
    import edge_tts  # lazy: keeps engine import light and tests offline

    communicate = edge_tts.Communicate(
        text,
        voice,
        rate=_signed(rate, "%"),
        pitch=_signed(pitch, "Hz"),
        volume=_signed(volume, "%"),
        boundary="WordBoundary",
    )
    buffer = bytearray()
    raw_words: list[dict[str, Any]] = []
    async for chunk in communicate.stream():
        kind = chunk.get("type")
        if kind == "audio":
            buffer.extend(chunk["data"])
        elif kind == "WordBoundary":
            # Edge reports offsets and durations in 100-nanosecond ticks.
            raw_words.append(
                {
                    "text": chunk.get("text", ""),
                    "offset_sec": float(chunk.get("offset", 0)) / 10_000_000.0,
                    "duration_sec": float(chunk.get("duration", 0)) / 10_000_000.0,
                }
            )
    if len(buffer) < 600:
        raise RuntimeError("The voice service returned no audio.")
    audio, sr = _decode_mp3_bytes(bytes(buffer))
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != SRC_SR:
        g = math.gcd(SRC_SR, sr)
        audio = signal.resample_poly(audio, SRC_SR // g, sr // g).astype(np.float32)
    if audio.size < int(0.04 * SRC_SR):
        raise RuntimeError("The voice service returned an empty clip.")
    audio, trim_start = _trim_silence(audio.astype(np.float32), SRC_SR)
    clip_duration = len(audio) / SRC_SR
    words = _normalise_words(raw_words, trim_start / SRC_SR, clip_duration)
    return audio, words


async def _synth_with_retries(text: str, voice: str, rate: int, pitch: int, volume: int, attempts: int = 3) -> tuple[np.ndarray, list[dict[str, Any]]]:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return await asyncio.wait_for(_synth_once(text, voice, rate, pitch, volume), timeout=45)
        except Exception as exc:  # network hiccup, empty response, timeout
            last_error = exc
            if attempt < attempts - 1:
                await asyncio.sleep(0.5 + attempt * 0.6)
    raise RuntimeError(f"Neural synthesis failed: {last_error!r}")


async def synthesize_events(
    events: list[tuple[str, Any]],
    voice: str,
    settings: Settings,
    attempts: int = 3,
) -> tuple[np.ndarray, list[str], list[dict[str, Any]]]:
    """Synthesize every speech chunk (bounded concurrency) and assemble the timeline."""
    speech_positions = [i for i, (kind, _) in enumerate(events) if kind == "speech"]
    if not speech_positions:
        return np.zeros(0, dtype=np.float32), [], []

    semaphore = asyncio.Semaphore(3)
    fallback = VOICE_FALLBACKS.get(voice)
    outputs: dict[int, tuple[np.ndarray, list[dict[str, Any]]]] = {}
    used_fallback = False
    errors: list[Exception] = []
    fallback_lock = asyncio.Lock()

    async def run(position: int, text: str) -> None:
        nonlocal used_fallback
        async with semaphore:
            try:
                audio = await _synth_with_retries(
                    text, voice, settings.rate, settings.pitch, settings.volume, attempts
                )
                outputs[position] = audio
                return
            except Exception as primary_error:
                errors.append(primary_error)
            if fallback:
                try:
                    audio = await _synth_with_retries(
                        text, fallback, settings.rate, settings.pitch, settings.volume, 2
                    )
                    outputs[position] = audio
                    async with fallback_lock:
                        used_fallback = True
                    return
                except Exception as fallback_error:
                    errors.append(fallback_error)

    await asyncio.gather(*(run(pos, events[pos][1]) for pos in speech_positions))

    if len(outputs) != len(speech_positions):
        raise EngineError(
            "The neural voice service didn't respond. Check your internet connection and try again — your script is safe.",
            code="voice_service_unavailable",
        )

    parts: list[np.ndarray] = []
    timeline_words: list[dict[str, Any]] = []
    cursor = 0.0
    for index, (kind, value) in enumerate(events):
        if kind == "speech":
            clip_audio, clip_words = outputs[index]
            faded = _fade_edges(clip_audio, SRC_SR, 0.004).astype(np.float32)
            parts.append(faded)
            for word in clip_words:
                timeline_words.append(
                    {
                        "start": round(cursor + float(word["start"]), 3),
                        "end": round(cursor + float(word["end"]), 3),
                        "text": word["text"],
                    }
                )
            cursor += len(faded) / SRC_SR
        else:
            samples = int(round(SRC_SR * float(value) / 1000.0))
            if samples > 0:
                parts.append(np.zeros(samples, dtype=np.float32))
                cursor += samples / SRC_SR
    timeline = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    warnings: list[str] = []
    if used_fallback and fallback:
        warnings.append(
            f"The selected voice was briefly unavailable, so this render used its studio sibling ({fallback})."
        )
    return timeline, warnings, timeline_words


# ---------------------------------------------------------------------------
# Mastering DSP
# ---------------------------------------------------------------------------

def _biquad(kind: str, sr: int, f0: float, gain_db: float = 0.0, q: float = 0.707, slope: float = 0.8):
    """RBJ cookbook biquad coefficients. Returns (b, a) normalised by a0."""
    f0 = float(max(20.0, min(f0, sr * 0.45)))
    w0 = 2.0 * math.pi * f0 / sr
    cos_w0 = math.cos(w0)
    sin_w0 = math.sin(w0)

    if kind == "highpass":
        alpha = sin_w0 / (2.0 * q)
        b0 = (1.0 + cos_w0) / 2.0
        b1 = -(1.0 + cos_w0)
        b2 = (1.0 + cos_w0) / 2.0
        a0 = 1.0 + alpha
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha
    elif kind == "peaking":
        a_amp = 10.0 ** (gain_db / 40.0)
        alpha = sin_w0 / (2.0 * q)
        b0 = 1.0 + alpha * a_amp
        b1 = -2.0 * cos_w0
        b2 = 1.0 - alpha * a_amp
        a0 = 1.0 + alpha / a_amp
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha / a_amp
    elif kind == "lowshelf":
        a_amp = 10.0 ** (gain_db / 40.0)
        alpha = (sin_w0 / 2.0) * math.sqrt((a_amp + 1.0 / a_amp) * (1.0 / slope - 1.0) + 2.0)
        sqrt_a = math.sqrt(a_amp)
        b0 = a_amp * ((a_amp + 1) - (a_amp - 1) * cos_w0 + 2 * sqrt_a * alpha)
        b1 = 2 * a_amp * ((a_amp - 1) - (a_amp + 1) * cos_w0)
        b2 = a_amp * ((a_amp + 1) - (a_amp - 1) * cos_w0 - 2 * sqrt_a * alpha)
        a0 = (a_amp + 1) + (a_amp - 1) * cos_w0 + 2 * sqrt_a * alpha
        a1 = -2 * ((a_amp - 1) + (a_amp + 1) * cos_w0)
        a2 = (a_amp + 1) + (a_amp - 1) * cos_w0 - 2 * sqrt_a * alpha
    elif kind == "highshelf":
        a_amp = 10.0 ** (gain_db / 40.0)
        alpha = (sin_w0 / 2.0) * math.sqrt((a_amp + 1.0 / a_amp) * (1.0 / slope - 1.0) + 2.0)
        sqrt_a = math.sqrt(a_amp)
        b0 = a_amp * ((a_amp + 1) + (a_amp - 1) * cos_w0 + 2 * sqrt_a * alpha)
        b1 = -2 * a_amp * ((a_amp - 1) + (a_amp + 1) * cos_w0)
        b2 = a_amp * ((a_amp + 1) + (a_amp - 1) * cos_w0 - 2 * sqrt_a * alpha)
        a0 = (a_amp + 1) - (a_amp - 1) * cos_w0 + 2 * sqrt_a * alpha
        a1 = 2 * ((a_amp - 1) - (a_amp + 1) * cos_w0)
        a2 = (a_amp + 1) - (a_amp - 1) * cos_w0 - 2 * sqrt_a * alpha
    else:
        raise ValueError(f"Unknown filter kind: {kind}")

    return (
        np.array([b0 / a0, b1 / a0, b2 / a0], dtype=np.float64),
        np.array([1.0, a1 / a0, a2 / a0], dtype=np.float64),
    )


def _apply_filter(x: np.ndarray, sr: int, kind: str, f0: float, gain_db: float = 0.0, q: float = 0.707, slope: float = 0.8) -> np.ndarray:
    b, a = _biquad(kind, sr, f0, gain_db, q, slope)
    return signal.lfilter(b, a, x)


def _compress(x: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """Gentle voice levelling compressor driven by a short RMS envelope."""
    amount = float(np.clip(amount / 100.0, 0.0, 1.0))
    if amount < 0.01:
        return x
    ratio = 1.0 + amount * 2.6  # up to 3.6 : 1
    threshold_db = -22.0
    win = max(3, int(0.012 * sr))
    power = uniform_filter1d(x * x, size=win, mode="nearest")
    env_db = 10.0 * np.log10(power + 1e-10)
    over = np.maximum(env_db - threshold_db, 0.0)
    gain_db = -over * (1.0 - 1.0 / ratio)
    smoothing = max(5, int(0.055 * sr)) | 1
    window = np.hanning(smoothing)
    window /= window.sum()
    gain_db = signal.fftconvolve(gain_db, window, mode="same")
    makeup_db = -threshold_db * (1.0 - 1.0 / ratio) * 0.45
    return x * (10.0 ** ((gain_db + makeup_db) / 20.0))


def _master_tone(x: np.ndarray, sr: int, tone: Tone) -> np.ndarray:
    out = x.astype(np.float64)
    # Always remove sub-vocal rumble so warmth stays clean.
    out = _apply_filter(out, sr, "highpass", 68.0, q=0.707)
    if abs(tone.warmth) >= 0.05:
        out = _apply_filter(out, sr, "lowshelf", 175.0, gain_db=tone.warmth, slope=0.8)
    if abs(tone.presence) >= 0.05:
        out = _apply_filter(out, sr, "peaking", 3200.0, gain_db=tone.presence, q=0.9)
    if abs(tone.air) >= 0.05:
        out = _apply_filter(out, sr, "highshelf", 7200.0, gain_db=tone.air, slope=0.7)
    if tone.compression >= 0.5:
        out = _compress(out, sr, tone.compression)
    return out


def _resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return x
    gcd = math.gcd(sr_to, sr_from)
    up = sr_to // gcd
    down = sr_from // gcd
    return signal.resample_poly(x, up, down).astype(np.float64)


def _make_room_ir(sr: int, seed: int, rt60: float = 0.52, predelay_ms: float = 14.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    length = max(1, int(sr * rt60))
    noise = rng.standard_normal(length)
    low = signal.butter(2, min(3800.0, sr * 0.42) / (sr / 2.0), btype="low", output="sos")
    noise = signal.sosfilt(low, noise)
    high = signal.butter(1, 180.0 / (sr / 2.0), btype="high", output="sos")
    noise = signal.sosfilt(high, noise)
    t = np.arange(length) / sr
    env = np.exp(-6.9078 * t / rt60)
    attack = max(1, int(0.008 * sr))
    env[:attack] *= np.linspace(0.0, 1.0, attack)
    ir = noise * env
    predelay = int(predelay_ms / 1000.0 * sr)
    ir = np.concatenate([np.zeros(predelay), ir])
    energy = math.sqrt(float(np.sum(ir * ir)))
    if energy > 0:
        ir /= energy
    return ir


def _add_space(dry: np.ndarray, sr: int, room_pct: float, channels: int) -> np.ndarray:
    room_pct = float(np.clip(room_pct, 0.0, 40.0))
    if room_pct < 0.05:
        if channels == 1:
            return dry
        return np.stack([dry, dry], axis=1)
    wet_amount = (room_pct / 100.0) * 0.85
    ir_l = _make_room_ir(sr, 4201)
    ir_r = _make_room_ir(sr, 9137, predelay_ms=17.0)
    wet_l = signal.fftconvolve(dry, ir_l, mode="full")
    wet_r = signal.fftconvolve(dry, ir_r, mode="full")
    total = max(len(wet_l), len(wet_r))
    if len(wet_l) < total:
        wet_l = np.pad(wet_l, (0, total - len(wet_l)))
    if len(wet_r) < total:
        wet_r = np.pad(wet_r, (0, total - len(wet_r)))
    dry_pad = np.concatenate([dry, np.zeros(total - len(dry))])
    if channels == 2:
        return np.stack([dry_pad + wet_amount * wet_l, dry_pad + wet_amount * wet_r], axis=1)
    return dry_pad + wet_amount * 0.5 * (wet_l + wet_r)


def _measure_lufs(x: np.ndarray, sr: int) -> float | None:
    if len(x) < int(0.45 * sr):
        return None
    if pyloudnorm is not None:
        try:
            meter = pyloudnorm.Meter(sr)
            value = float(meter.integrated_loudness(np.asarray(x, dtype=np.float64)))
            if math.isfinite(value):
                return value
        except Exception:
            pass
    # Conservative fallback for very short clips.
    rms = float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0
    if rms <= 1e-9:
        return None
    return 20.0 * math.log10(rms) - 0.5


def _finish_levels(x: np.ndarray, sr: int, settings: Settings) -> tuple[np.ndarray, float | None, float]:
    out = np.asarray(x, dtype=np.float64)
    if settings.normalize:
        current = _measure_lufs(out, sr)
        if current is None:
            current = -23.0
        gain = 10.0 ** ((float(settings.targetLufs) - current) / 20.0)
    else:
        gain = 10.0 ** (float(settings.outputLevel) / 20.0)
    out = out * gain
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > PEAK_CEILING:
        out *= PEAK_CEILING / peak
    # Tiny head/tail fades eliminate codec clicks.
    out = _fade_edges(out, sr, 0.008)
    final_peak = float(np.max(np.abs(out))) if out.size else 0.0
    peak_db = 20.0 * math.log10(final_peak) if final_peak > 1e-9 else -120.0
    lufs = _measure_lufs(out, sr)
    return out, lufs, peak_db


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------

def _encode_mp3(data: np.ndarray, sr: int, channels: int, bitrate: int) -> bytes:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    pcm = np.ascontiguousarray(data, dtype="<f4").tobytes()
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "f32le",
        "-ar",
        str(sr),
        "-ac",
        str(channels),
        "-i",
        "pipe:0",
        "-codec:a",
        "libmp3lame",
        "-b:a",
        f"{int(bitrate)}k",
        "-f",
        "mp3",
        "pipe:1",
    ]
    proc = subprocess.run(command, input=pcm, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    if proc.returncode != 0 or len(proc.stdout) < 100:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()[:300]
        raise EngineError(f"Audio encoding failed: {detail or 'unknown encoder error'}", code="encode_failed")
    return proc.stdout


def _encode_lossless(data: np.ndarray, sr: int, fmt: str) -> bytes:
    buffer = io.BytesIO()
    try:
        sf.write(buffer, data, sr, format=fmt.upper(), subtype="PCM_24")
    except Exception as exc:
        raise EngineError(f"Audio encoding failed: {exc}", code="encode_failed") from exc
    return buffer.getvalue()


def _waveform(data: np.ndarray, buckets: int = 160) -> list[float]:
    mono = data.mean(axis=1) if data.ndim > 1 else data
    if mono.size == 0:
        return [0.0] * buckets
    edges = np.linspace(0, len(mono), buckets + 1).astype(int)
    values: list[float] = []
    for i in range(buckets):
        a, b = edges[i], max(edges[i] + 1, edges[i + 1])
        seg = mono[a:b]
        values.append(float(np.sqrt(np.mean(np.square(seg)))) if seg.size else 0.0)
    arr = np.array(values)
    ceiling = float(np.percentile(arr, 97))
    if ceiling <= 1e-9:
        ceiling = float(arr.max()) or 1.0
    shaped = np.clip((arr / (ceiling * 1.04)) ** 0.75, 0.0, 1.0)
    return [round(float(v), 3) for v in shaped]


MIME_TYPES = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac"}


# ---------------------------------------------------------------------------
# Public pipeline
# ---------------------------------------------------------------------------

async def render_speech(
    text: str,
    voice_id: str,
    settings: Settings,
    *,
    attempts: int = 3,
) -> RenderResult:
    """Render a full studio master from script text."""
    events = build_events(text, settings.paragraphPauseMs)
    if not has_speech(events):
        raise EngineError("Add a few words to your script so there's something to say.", code="empty_script")

    timeline, warnings, words = await synthesize_events(events, voice_id, settings, attempts=attempts)
    if timeline.size < int(0.08 * SRC_SR):
        raise EngineError("The voice came back too short to master. Try adding a few more words.", code="too_short")

    # Mastering is CPU-bound NumPy/SciPy + FFmpeg: run it in a worker thread so
    # the API loop keeps serving previews, health checks and UI requests.
    mastered = await asyncio.to_thread(_master_and_encode, timeline, settings)
    return RenderResult(
        audio=mastered["audio"],
        ext=settings.format,
        mime=MIME_TYPES[settings.format],
        duration=mastered["duration"],
        lufs=mastered["lufs"],
        peak_db=mastered["peak_db"],
        waveform=mastered["waveform"],
        warnings=warnings,
        words=words,
    )


def _master_and_encode(timeline: np.ndarray, settings: Settings) -> dict[str, Any]:
    """Mastering at the native 24 kHz rate, resample the finished tone, encode."""
    target_sr = int(settings.sampleRate)
    channels = int(settings.channels)
    mastered = _master_tone(timeline, SRC_SR, settings.tone)
    mastered = _resample(mastered, SRC_SR, target_sr)
    spaced = _add_space(mastered, target_sr, settings.tone.room, channels)
    final, lufs, peak_db = _finish_levels(spaced, target_sr, settings)
    if settings.format == "mp3":
        audio_bytes = _encode_mp3(final, target_sr, channels, int(settings.bitrate))
    else:
        audio_bytes = _encode_lossless(final, target_sr, settings.format)
    return {
        "audio": audio_bytes,
        "duration": round(len(final) / target_sr, 3),
        "lufs": round(lufs, 1) if lufs is not None else None,
        "peak_db": round(peak_db, 2),
        "waveform": _waveform(final),
    }
