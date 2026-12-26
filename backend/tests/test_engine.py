"""Offline unit tests for Auralis' script planner and mastering DSP."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.engine import (  # noqa: E402
    SRC_SR,
    _add_space,
    _finish_levels,
    _master_tone,
    _resample,
    apply_pronunciation,
    build_events,
    has_speakable_text,
    has_speech,
    pause_ms_from_tag,
    split_long_text,
    _normalise_words,
    _waveform,
)
from app.models import PronunciationEntry, Settings, Tone  # noqa: E402
from app.voices import (  # noqa: E402
    TEMPLATES,
    TONE_PROFILES_BY_ID,
    VOICE_FALLBACKS,
    preview_text_for_locale,
)


def test_pause_tags():
    assert pause_ms_from_tag("pause") == 650
    assert pause_ms_from_tag("short pause") == 300
    assert pause_ms_from_tag("long pause") == 1200
    assert pause_ms_from_tag("pause 1.5s") == 1500
    assert pause_ms_from_tag("pause 250ms") == 250
    assert pause_ms_from_tag("pause 99s") == 5000
    assert pause_ms_from_tag("pause 1ms") == 50


def test_build_events_paragraphs_and_pauses():
    events = build_events("First line.\nSecond line. [pause 2s]\nThird line.", 500)
    assert events == [
        ("speech", "First line."),
        ("silence", 500),
        ("speech", "Second line."),
        ("silence", 2000),
        ("speech", "Third line."),
    ]


def test_build_events_merges_consecutive_pauses():
    events = build_events("Hello [pause 1s] [pause 500ms] world", 500)
    assert events == [("speech", "Hello"), ("silence", 1500), ("speech", "world")]


def test_pause_only_has_no_speech():
    events = build_events("[pause 2s]", 500)
    assert not has_speech(events)
    assert not has_speakable_text("[pause 2s]")
    assert not has_speakable_text("... !!! 😀😀")
    assert has_speakable_text("Hello [pause 1s] world")
    assert has_speakable_text("こんにちは")


def test_curated_templates_are_consistent():
    assert len(TEMPLATES) == 14
    ids = [t["id"] for t in TEMPLATES]
    voices = [t["voiceId"] for t in TEMPLATES]
    assert len(ids) == len(set(ids))
    assert len(voices) == len(set(voices))
    for template in TEMPLATES:
        profile = TONE_PROFILES_BY_ID[template["profileId"]]
        assert template["defaults"]["profileId"] == profile["id"]
        assert template["defaults"]["tone"] == profile["values"]
        assert -20 <= template["defaults"]["targetLufs"] <= -12
        assert len(template["colors"]) == 2
        assert template["sampleText"].strip()
        assert template["monogram"]
    # Every curated voice has a reliable sibling for fallback.
    for voice_id in voices:
        assert voice_id in VOICE_FALLBACKS or "Multilingual" not in voice_id


def test_preview_text_matches_voice_language():
    assert preview_text_for_locale("en-US").startswith("Clarity")
    assert preview_text_for_locale("de-DE").startswith("Klarheit")
    assert preview_text_for_locale("de-AT") == preview_text_for_locale("de-DE")
    assert preview_text_for_locale("xx-XX") == preview_text_for_locale("en-US")


def test_split_long_text_keeps_all_words():
    sentence = "This is a complete sentence with a reasonable number of words in it. "
    text = (sentence * 40).strip()
    chunks = split_long_text(text, 400)
    assert len(chunks) > 1
    assert all(len(c) <= 400 for c in chunks)
    rebuilt = " ".join(chunks)
    assert " ".join(text.split()) == rebuilt


def test_pronunciation_longest_first_and_word_boundaries():
    entries = [
        PronunciationEntry(source="API", say="A P I"),
        PronunciationEntry(source="API key", say="A P I key"),
    ]
    out = apply_pronunciation("The API key and the API are ready. RAPID stays.", entries)
    assert out == "The A P I key and the A P I are ready. RAPID stays."


def test_mastering_chain_outputs_expected_shape_and_loudness():
    sr = SRC_SR
    t = np.linspace(0, 3.0, int(sr * 3.0), endpoint=False)
    # Speech-like test signal: 140 Hz fundamental with formants and amplitude envelope.
    rng = np.random.default_rng(7)
    voice = 0.2 * np.sin(2 * np.pi * 140 * t) + 0.08 * np.sin(2 * np.pi * 280 * t)
    voice += 0.05 * np.sin(2 * np.pi * 700 * t) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))
    voice *= 0.6 + 0.4 * np.sin(2 * np.pi * 2.2 * t) ** 2
    voice = voice.astype(np.float32)

    tone = Tone(warmth=2.0, presence=2.0, air=1.5, compression=35, room=0)
    mastered = _master_tone(voice, sr, tone)
    assert np.isfinite(mastered).all()
    up = _resample(mastered, sr, 48000)
    assert len(up) == round(len(mastered) * 2)
    stereo = _add_space(up, 48000, 10, 2)
    assert stereo.ndim == 2 and stereo.shape[1] == 2
    assert len(stereo) > len(up)

    settings = Settings(normalize=True, targetLufs=-16.0, outputLevel=0)
    final, lufs, peak_db = _finish_levels(stereo, 48000, settings)
    assert np.isfinite(final).all()
    assert float(np.max(np.abs(final))) <= 0.892
    assert lufs is not None and -20 < lufs < -12
    assert peak_db <= -0.99
    wave = _waveform(final, 160)
    assert len(wave) == 160 and 0.9 <= max(wave) <= 1.0 and min(wave) >= 0.0


def test_word_timings_are_rebased_to_trimmed_clip():
    raw = [
        {"text": "Before", "offset_sec": 0.02, "duration_sec": 0.02},  # ends before trim point
        {"text": "Clarity", "offset_sec": 0.10, "duration_sec": 0.35},
        {"text": "is", "offset_sec": 0.45, "duration_sec": 0.12},
        {"text": "late", "offset_sec": 1.95, "duration_sec": 0.30},  # clamped to clip end
        {"text": "", "offset_sec": 0.5, "duration_sec": 0.1},
    ]
    words = _normalise_words(raw, trim_start_sec=0.05, clip_duration=2.05)
    assert words == [
        {"start": 0.05, "end": 0.4, "text": "Clarity"},
        {"start": 0.4, "end": 0.52, "text": "is"},
        {"start": 1.9, "end": 2.05, "text": "late"},
    ]
    # Non-positive or non-numeric durations never break the timeline.
    assert _normalise_words([{"text": "Oops", "offset_sec": "bad", "duration_sec": 1}], 0.0, 1.0) == []
    assert _normalise_words([], 0.0, 1.0) == []


def test_room_stays_quiet_and_mono():
    sr = 48000
    rng = np.random.default_rng(1)
    x = rng.standard_normal(sr) * 0.1
    out = _add_space(x, sr, 0, 1)
    assert out.ndim == 1 and len(out) == len(x)
    wet = _add_space(x, sr, 12, 1)
    assert wet.ndim == 1 and len(wet) > len(x)
    # Dry level preserved at the start; wet adds subtle ambience only.
    assert 0.05 < float(np.sqrt(np.mean(wet[:sr] ** 2))) < 0.2
