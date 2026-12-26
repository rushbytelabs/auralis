"""Offline tests for the Auralis MCP tool layer (no network calls)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

pytest.importorskip("mcp", reason="Install the MCP extra: pip install -r backend/requirements.txt")

from app import mcp_server as m  # noqa: E402
from app.voices import TEMPLATES, TONE_PROFILES  # noqa: E402


def templates_response():
    return {"templates": TEMPLATES, "toneProfiles": TONE_PROFILES}


def test_tool_catalog_schema():
    tools = asyncio.run(m.mcp.list_tools())
    names = {tool.name for tool in tools}
    assert names == {
        "list_presets",
        "list_voice_templates",
        "list_voices",
        "preview_voice",
        "generate_voice",
        "regenerate",
        "get_generation",
        "list_generations",
        "delete_generation",
        "studio_status",
    }
    generate = next(tool for tool in tools if tool.name == "generate_voice")
    assert generate.input_schema["required"] == ["script"]
    assert {"script", "voice", "preset", "overrides", "output_dir", "request_id"} <= set(generate.input_schema["properties"])
    delete = next(tool for tool in tools if tool.name == "delete_generation")
    assert delete.annotations is not None and delete.annotations.destructive_hint is True


def test_presets_are_complete():
    result = m.list_presets()
    assert result["ok"] is True
    assert len(result["presets"]) == 10
    ids = {preset["preset"] for preset in result["presets"]}
    assert {"profile_intro", "podcast_intro", "documentary", "calm_guide"} <= ids
    template_ids = {t["id"] for t in TEMPLATES}
    for entry in result["presets"]:
        assert entry["template"] in template_ids
        assert entry["description"]


def test_safe_tool_turns_errors_into_envelopes():
    @m.safe_tool
    def broken() -> dict:
        raise m.AuralisError("SCRIPT_EMPTY", "Nothing to say.", retryable=False, hint="Add words.")

    result = broken()
    assert result == {
        "ok": False,
        "error": {"code": "SCRIPT_EMPTY", "message": "Nothing to say.", "retryable": False, "hint": "Add words."},
    }


def test_validate_script_cases():
    assert m._validate_script("  Hello [pause 1s] world  ") == "Hello [pause 1s] world"
    for script, code in [
        ("   ", "SCRIPT_EMPTY"),
        ("... !!!", "SCRIPT_NOT_SPEAKABLE"),
        ("[pause 2s] [long pause]", "SCRIPT_NOT_SPEAKABLE"),
        ("a" * 5001, "TEXT_TOO_LONG"),
    ]:
        with pytest.raises(m.AuralisError) as info:
            m._validate_script(script)
        assert info.value.code == code
    assert m._validate_script("こんにちは") == "こんにちは"


def test_override_normalisation_and_aliases():
    raw = {
        "tone_profile": "Crisp",
        "paragraph_pause_ms": 420,
        "target_lufs": -14,
        "sample_rate": 48000,
        "bitrate_kbps": 320,
        "room": 8,
    }
    parsed = m._normalise_overrides(raw)
    assert parsed == {
        "profile": "Crisp",
        "paragraphPauseMs": 420,
        "targetLufs": -14,
        "sampleRate": 48000,
        "bitrate": 320,
        "room": 8,
    }
    with pytest.raises(m.AuralisError) as info:
        m._normalise_overrides({"bogus": 1})
    assert info.value.code == "INVALID_OVERRIDES"
    assert m._normalise_overrides(None) == {}


def test_apply_style_profile_tone_and_bounds():
    profiles = {p["id"]: p for p in TONE_PROFILES}
    settings = m._base_settings(profiles)

    m._apply_style(
        settings,
        {"profile": "Broadcast", "rate": -2, "presence": 3.5, "pronunciation": [{"source": "SQL", "say": "sequel"}]},
        profiles,
    )
    assert settings["profileId"] == "custom"
    assert settings["tone"]["presence"] == 3.5
    assert settings["tone"]["warmth"] == profiles["broadcast"]["values"]["warmth"]
    assert settings["rate"] == -2
    assert settings["pronunciation"] == [{"source": "SQL", "say": "sequel"}]

    for bad in ({"rate": 500}, {"format": "ogg"}, {"bitrate": 100}, {"channels": 5}, {"normalize": "yes"}, {"profile": "nope"}):
        with pytest.raises(m.AuralisError):
            m._apply_style(m._base_settings(profiles), bad, profiles)


def test_resolve_generation_settings_template_preset_and_voice_override():
    response = templates_response()

    payload, settings, _, preset = m._resolve_generation_settings(response, voice=None, preset="profile_intro", overrides={"targetLufs": -14})
    assert payload["templateId"] == "atlas"
    assert preset == "profile_intro"
    assert settings["profileId"] == "broadcast"
    assert settings["rate"] == -2
    assert settings["targetLufs"] == -14.0
    assert settings["format"] == "mp3"

    # Explicit voice keeps the preset's directional style.
    payload, settings, _, _ = m._resolve_generation_settings(response, voice="nova", preset="podcast_intro", overrides=None)
    assert payload["templateId"] == "nova"
    assert settings["profileId"] == "natural"

    # No preset/voice defaults to atlas with its own defaults.
    payload, settings, _, _ = m._resolve_generation_settings(response, voice=None, preset=None, overrides=None)
    assert payload["templateId"] == "atlas"
    assert settings["profileId"] == "cinematic"

    with pytest.raises(m.AuralisError) as info:
        m._resolve_generation_settings(response, voice="missing", preset=None, overrides=None)
    assert info.value.code == "VOICE_NOT_FOUND"
    with pytest.raises(m.AuralisError) as info:
        m._resolve_generation_settings(response, voice=None, preset="missing", overrides=None)
    assert info.value.code == "PRESET_NOT_FOUND"


def test_resolve_generation_settings_accepts_catalog_voice_ids():
    response = templates_response()
    payload, settings, meta, _ = m._resolve_generation_settings(
        response, voice="en-US-BrianNeural", preset=None, overrides=None
    )
    assert payload == {"voiceId": "en-US-BrianNeural", "name": "en-US-BrianNeural", "custom": True}
    assert meta["template"]["id"] == "en-US-BrianNeural"
    assert settings["format"] == "mp3"

    # Templates still win over the catalog pattern.
    payload, _, _, _ = m._resolve_generation_settings(response, voice="orion", preset=None, overrides=None)
    assert payload["templateId"] == "orion" and payload["custom"] is False

    with pytest.raises(m.AuralisError) as info:
        m._resolve_generation_settings(response, voice="not-a-voice", preset=None, overrides=None)
    assert info.value.code == "VOICE_NOT_FOUND"


def test_idempotency_cache_and_conflicts():
    m._IDEMPOTENCY.clear()
    fp1 = m._fingerprint({"script": "Hello"})
    fp2 = m._fingerprint({"script": "Different"})
    assert m._idempotent_lookup("req-1", fp1) is None
    stored = {"ok": True, "generation_id": "abc123", "audio_path": "x.mp3"}
    m._idempotent_store("req-1", fp1, stored)

    replay = m._idempotent_lookup("req-1", fp1)
    assert replay is not None and replay["idempotent_replay"] is True
    assert replay["generation_id"] == "abc123"
    # Mutating the replay must not touch the cached copy.
    replay["generation_id"] = "mutated"
    assert m._idempotent_lookup("req-1", fp1)["generation_id"] == "abc123"

    with pytest.raises(m.AuralisError) as info:
        m._idempotent_lookup("req-1", fp2)
    assert info.value.code == "REQUEST_ID_CONFLICT"
    m._IDEMPOTENCY.clear()


def test_voice_search_and_language_filters():
    voices = [
        {"id": "en-GB-HollieNeural", "name": "Hollie", "gender": "Female", "locale": "en-GB", "language": "en", "personalities": ["Friendly"], "categories": ["General"], "multilingual": False},
        {"id": "en-US-RyanNeural", "name": "Ryan", "gender": "Male", "locale": "en-US", "language": "en", "personalities": ["Conversational"], "categories": ["Conversation"], "multilingual": False},
        {"id": "de-DE-KatjaNeural", "name": "Katja", "gender": "Female", "locale": "de-DE", "language": "de", "personalities": ["Friendly"], "categories": ["General"], "multilingual": False},
        {"id": "en-US-AvaMultilingualNeural", "name": "Ava", "gender": "Female", "locale": "en-US", "language": "en", "personalities": ["Positive"], "categories": ["General"], "multilingual": True},
    ]
    # The "Neural" suffix must not leak into search (it would make "ra" match every voice).
    assert "ryan" in m._voice_haystack(voices[1])
    assert "ryan" not in m._voice_haystack(voices[0])
    assert "neur" not in m._voice_haystack(voices[0])
    assert "multilingual" in m._voice_haystack(voices[3])
    # The id prefix is treated as words, separate from the display name.
    assert m._voice_haystack(voices[0]).startswith("en gb hollie hollie ")

    assert m._language_matches(voices[0], "")
    assert m._language_matches(voices[0], "en-gb")
    assert not m._language_matches(voices[1], "en-gb")
    assert m._language_matches(voices[1], "en")
    assert m._language_matches(voices[2], "de")
    assert not m._language_matches(voices[2], "de-AT")


def test_list_voices_search_is_relevant(monkeypatch):
    class FakeClient:
        def ensure_running(self):
            return {"status": "ok"}

        def api(self, method, path, timeout=30):
            assert method == "GET" and path == "/api/catalog"
            return {
                "voices": [
                    {"id": "en-GB-HollieNeural", "name": "Hollie", "gender": "Female", "locale": "en-GB", "language": "en", "personalities": ["Friendly"], "categories": ["General"]},
                    {"id": "en-US-AriaNeural", "name": "Aria", "gender": "Female", "locale": "en-US", "language": "en", "personalities": ["Confident"], "categories": ["News"]},
                    {"id": "ta-MY-SuryaNeural", "name": "Surya", "gender": "Male", "locale": "ta-MY", "language": "ta", "personalities": ["Friendly"], "categories": ["General"]},
                ]
            }

    monkeypatch.setattr(m, "client", FakeClient())
    found = m.list_voices(language="en-GB")
    assert found["ok"] is True and found["total_matches"] == 1
    assert [v["name"] for v in found["voices"]] == ["Hollie"]

    none = m.list_voices(query="Ryan")
    assert none["ok"] is True and none["total_matches"] == 0

    english = m.list_voices(language="en", gender="male")
    assert english["ok"] is True and english["total_matches"] == 0

    bad = m.list_voices(gender="robot")
    assert bad["ok"] is False and bad["error"]["code"] == "INVALID_FILTER"


def test_number_rejects_booleans():
    for bad in (True, False, "yes", None):
        with pytest.raises(m.AuralisError) as info:
            m._number("rate", bad)
        assert info.value.code == "INVALID_OVERRIDES"
    assert m._number("rate", "3") == 3.0
    assert m._number("bitrate", 192.4, integer=True) == 192


def test_title_and_slug_helpers():
    assert m._slugify("Hello, World! 2026") == "hello-world-2026"
    assert m._slugify("", "fallback") == "fallback"
    assert m._derive_title("Every great idea begins as a quiet thought.") == "Every great idea begins as a…"
    assert m._format_clock(16.25) == "0:16"
    assert m._format_clock(61.6) == "1:02"
