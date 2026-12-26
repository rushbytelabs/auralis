"""Request / response models for the Auralis API."""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


VOICE_ID_RE = re.compile(r"^[A-Za-z]{2,3}-[A-Za-z0-9-]{2,48}Neural$")


class Tone(BaseModel):
    """Mastering controls. All values are audible and applied in the DSP chain."""

    warmth: float = Field(0.0, ge=-6, le=6)
    presence: float = Field(0.0, ge=-6, le=6)
    air: float = Field(0.0, ge=-6, le=6)
    compression: float = Field(15.0, ge=0, le=100)
    room: float = Field(0.0, ge=0, le=40)


class PronunciationEntry(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    say: str = Field(min_length=1, max_length=120)

    @field_validator("source", "say")
    @classmethod
    def _clean(cls, value: str) -> str:
        cleaned = re.sub(r"\s+", " ", value).strip()
        if not cleaned:
            raise ValueError("Pronunciation entries cannot be empty.")
        return cleaned


class Settings(BaseModel):
    # Performance (Edge neural SSML prosody)
    rate: int = Field(0, ge=-50, le=100)
    pitch: int = Field(0, ge=-30, le=30)
    volume: int = Field(0, ge=-50, le=50)
    paragraphPauseMs: int = Field(500, ge=0, le=3000)

    # Mastering
    profileId: str = Field("natural", max_length=32)
    tone: Tone = Field(default_factory=Tone)
    normalize: bool = True
    targetLufs: float = Field(-16.0, ge=-24, le=-9)
    outputLevel: float = Field(0.0, ge=-12, le=12)

    # Export
    format: Literal["mp3", "wav", "flac"] = "mp3"
    bitrate: Literal[128, 192, 256, 320] = 192
    sampleRate: Literal[44100, 48000] = 44100
    channels: Literal[1, 2] = 2

    # Script helpers
    pronunciation: list[PronunciationEntry] = Field(default_factory=list, max_length=40)


class VoiceInput(BaseModel):
    templateId: Optional[str] = Field(None, max_length=48)
    voiceId: Optional[str] = Field(None, max_length=80)
    name: Optional[str] = Field(None, max_length=60)
    role: Optional[str] = Field(None, max_length=90)
    gender: Optional[str] = Field(None, max_length=24)
    accent: Optional[str] = Field(None, max_length=80)
    locale: Optional[str] = Field(None, max_length=24)
    colors: Optional[list[str]] = None
    monogram: Optional[str] = Field(None, max_length=4)
    custom: bool = False

    @field_validator("voiceId")
    @classmethod
    def _valid_voice_id(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not VOICE_ID_RE.match(value):
            raise ValueError("That voice identifier is not valid.")
        return value


class GenerateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    title: str = Field("Untitled narration", max_length=120)
    voice: VoiceInput
    settings: Settings = Field(default_factory=Settings)
    # When False the render is returned normally but not recorded in the Audio
    # Library (for callers that only want the audio file).
    library: bool = True


class PreviewRequest(BaseModel):
    templateId: Optional[str] = Field(None, max_length=48)
    voiceId: Optional[str] = Field(None, max_length=80)
    text: Optional[str] = Field(None, max_length=600)
    voice: Optional[VoiceInput] = None
