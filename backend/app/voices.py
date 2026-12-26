"""Curated voice templates, tone profiles and the neural voice catalog."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Any

from .models import VOICE_ID_RE
from .store import DATA_DIR

DEFAULT_PREVIEW_TEXT = (
    "Clarity isn't just about sound. It's about making every word feel inevitable."
)

# A native-language preview line for each major catalog language, so every
# voice gets to show off its real accent and rhythm.
PREVIEW_TEXTS: dict[str, str] = {
    "en": DEFAULT_PREVIEW_TEXT,
    "de": "Klarheit ist mehr als nur Klang. Es geht darum, dass jedes Wort unvermeidlich wirkt.",
    "es": "La claridad no es solo cuestión de sonido. Se trata de que cada palabra se sienta inevitable.",
    "fr": "La clarté ne tient pas qu'au son. Elle tient au fait que chaque mot semble inévitable.",
    "it": "La chiarezza non è solo una questione di suono. È far sì che ogni parola sembri inevitabile.",
    "pt": "A clareza não é só uma questão de som. É fazer com que cada palavra pareça inevitável.",
    "nl": "Helderheid gaat niet alleen over geluid. Het gaat erom dat elk woord onvermijdelijk voelt.",
    "pl": "Przejrzystość to nie tylko kwestia dźwięku. Chodzi o to, by każde słowo brzmiało naturalnie i pewnie.",
    "ru": "Ясность — это не только звучание. Это ощущение, что каждое слово неизбежно.",
    "uk": "Ясність — це не лише звучання. Це відчуття, що кожне слово звучить переконливо.",
    "tr": "Netlik sadece sesle ilgili değildir. Her kelimenin kaçınılmaz hissettirmesiyle ilgilidir.",
    "ar": "الوضوح ليس مجرد صوت. إنه أن تبدو كل كلمة وكأنها لا مفر منها.",
    "he": "בהירות היא לא רק עניין של צליל. זה לגרום לכל מילה להרגיש בלתי נמנעת.",
    "hi": "स्पष्टता केवल आवाज़ की बात नहीं है। यह हर शब्द को अपरिहार्य बनाने की बात है।",
    "ja": "明瞭さは、音だけの話ではありません。すべての言葉が自然に心に届くことです。",
    "zh": "清晰不只是声音本身。它关乎让每一个字都掷地有声。",
    "ko": "명료함은 단순히 소리의 문제가 아닙니다. 모든 단어가 자연스럽게 와닿게 하는 일입니다.",
    "id": "Kejelasan bukan hanya soal suara. Ini tentang membuat setiap kata terasa meyakinkan.",
    "ms": "Kejelasan bukan sekadar soal bunyi. Ia tentang membuat setiap perkataan terasa pasti.",
    "vi": "Sự rõ ràng không chỉ nằm ở âm thanh. Mà ở việc khiến mỗi từ đều trở nên thuyết phục.",
    "th": "ความชัดเจนไม่ได้อยู่ที่เสียงเพียงอย่างเดียว แต่อยู่ที่ทำให้ทุกคำน่าเชื่อถือ",
    "sv": "Tydlighet handlar inte bara om ljud. Det handlar om att varje ord känns oundvikligt.",
    "da": "Klarhed handler ikke kun om lyd. Det handler om at få hvert ord til at føles uundgåeligt.",
    "nb": "Klarhet handler ikke bare om lyd. Det handler om å få hvert ord til å føles uunngåelig.",
    "fi": "Selkeys ei ole vain ääntä. Se on sitä, että jokainen sana tuntuu väistämättömältä.",
    "cs": "Srozumitelnost není jen o zvuku. Je o tom, aby každé slovo působilo nevyhnutelně.",
    "sk": "Zrozumiteľnosť nie je len o zvuku. Je o tom, aby každé slovo pôsobilo nevyhnutne.",
    "hu": "A tisztaság nem csak a hangról szól. Arról szól, hogy minden szó elkerülhetetlennek tűnjön.",
    "ro": "Claritatea nu înseamnă doar sunet. Înseamnă ca fiecare cuvânt să pară inevitabil.",
    "bg": "Яснотата не е само въпрос на звук. Тя е всяка дума да звучи убедително.",
    "el": "Η σαφήνεια δεν είναι μόνο θέμα ήχου. Είναι κάθε λέξη να ακούγεται αναπόφευκτη.",
    "ca": "La claredat no és només una qüestió de so. Es tracta que cada paraula sembli inevitable.",
    "ta": "தெளிவு என்பது ஒலி மட்டுமல்ல. ஒவ்வொரு வார்த்தையும் இயல்பாக ஒலிப்பதே தெளிவு.",
    "te": "స్పష్టత కేవలం శబ్దం గురించి కాదు. ప్రతి పదం సహజంగా అనిపించడమే స్పష్టత.",
    "mr": "स्पष्टता केवळ आवाजाची गोष्ट नाही. प्रत्येक शब्द सहज वाटणे हीच खरी स्पष्टता.",
    "ur": "وضاحت صرف آواز کا معاملہ نہیں۔ یہ ہر لفظ کو ناگزیر محسوس کرانے کی بات ہے۔",
}


def preview_text_for_locale(locale: str) -> str:
    """Pick a native-language preview line for a locale like 'de-DE' or 'zh-CN'."""
    language = (locale or "en").split("-")[0].lower()
    return PREVIEW_TEXTS.get(language, DEFAULT_PREVIEW_TEXT)

# ---------------------------------------------------------------------------
# Tone profiles (mastering presets)
# ---------------------------------------------------------------------------

TONE_PROFILES: list[dict[str, Any]] = [
    {
        "id": "natural",
        "name": "Natural",
        "tagline": "Clean and true to the voice.",
        "values": {"warmth": 0.6, "presence": 1.2, "air": 0.6, "compression": 18, "room": 0},
    },
    {
        "id": "broadcast",
        "name": "Broadcast",
        "tagline": "Warm authority with studio presence.",
        "values": {"warmth": 1.8, "presence": 2.4, "air": 1.0, "compression": 34, "room": 0},
    },
    {
        "id": "cinematic",
        "name": "Cinematic",
        "tagline": "Deep, wide and larger than life.",
        "values": {"warmth": 2.8, "presence": 1.5, "air": 1.8, "compression": 28, "room": 10},
    },
    {
        "id": "crisp",
        "name": "Crisp",
        "tagline": "Forward, bright and articulate.",
        "values": {"warmth": 0.2, "presence": 2.8, "air": 2.0, "compression": 30, "room": 0},
    },
    {
        "id": "intimate",
        "name": "Intimate",
        "tagline": "Close, soft and quietly confident.",
        "values": {"warmth": 2.6, "presence": 1.2, "air": 0.4, "compression": 30, "room": 5},
    },
]
TONE_PROFILES_BY_ID = {p["id"]: p for p in TONE_PROFILES}


def _template(
    *,
    id: str,
    name: str,
    role: str,
    description: str,
    voice_id: str,
    gender: str,
    accent: str,
    locale: str,
    profile: str,
    rate: int,
    pitch: int,
    volume: int,
    paragraph_pause_ms: int,
    target_lufs: float,
    colors: list[str],
    monogram: str,
    categories: list[str],
    tags: list[str],
    sample_text: str,
    featured: bool = False,
) -> dict[str, Any]:
    tone = dict(TONE_PROFILES_BY_ID[profile]["values"])
    return {
        "id": id,
        "name": name,
        "role": role,
        "description": description,
        "voiceId": voice_id,
        "gender": gender,
        "accent": accent,
        "locale": locale,
        "language": "English",
        "profileId": profile,
        "colors": colors,
        "monogram": monogram,
        "categories": categories,
        "tags": tags,
        "sampleText": sample_text,
        "featured": featured,
        "defaults": {
            "rate": rate,
            "pitch": pitch,
            "volume": volume,
            "paragraphPauseMs": paragraph_pause_ms,
            "profileId": profile,
            "tone": tone,
            "normalize": True,
            "targetLufs": target_lufs,
            "outputLevel": 0,
        },
    }


TEMPLATES: list[dict[str, Any]] = [
    _template(
        id="atlas",
        name="Atlas",
        role="The trusted narrator",
        description="Grounded and cinematic. Built for documentaries, brand films and stories that need gravity.",
        voice_id="en-US-AndrewNeural",
        gender="Male",
        accent="American",
        locale="en-US",
        profile="cinematic",
        rate=-4,
        pitch=-2,
        volume=0,
        paragraph_pause_ms=550,
        target_lufs=-16,
        colors=["#F6B45C", "#C7502B"],
        monogram="A",
        categories=["Narration", "Corporate"],
        tags=["Warm", "Confident", "Documentary"],
        sample_text="Some stories aren't told. They're built — one honest sentence at a time. This is where yours begins.",
        featured=True,
    ),
    _template(
        id="nova",
        name="Nova",
        role="The signature presenter",
        description="Polished and persuasive without trying too hard. A modern voice for commercials, launches and brand anthems.",
        voice_id="en-US-AvaNeural",
        gender="Female",
        accent="American",
        locale="en-US",
        profile="crisp",
        rate=2,
        pitch=0,
        volume=0,
        paragraph_pause_ms=420,
        target_lufs=-14,
        colors=["#FF8FA3", "#B03A6B"],
        monogram="N",
        categories=["Commercial", "Conversational"],
        tags=["Expressive", "Modern", "Polished"],
        sample_text="Meet the new standard. Thoughtfully designed, effortlessly fast, and made for the way you live today.",
        featured=True,
    ),
    _template(
        id="muse",
        name="Muse",
        role="The warm storyteller",
        description="Warm, literate and unhurried. For audiobooks, essays and long-form stories that feel written just for you.",
        voice_id="en-US-EmmaNeural",
        gender="Female",
        accent="American",
        locale="en-US",
        profile="intimate",
        rate=-6,
        pitch=0,
        volume=0,
        paragraph_pause_ms=600,
        target_lufs=-16,
        colors=["#B79CFF", "#5B3FD1"],
        monogram="M",
        categories=["Narration"],
        tags=["Warm", "Clear", "Audiobook"],
        sample_text="Chapter one. The house had been empty for years, but somehow, it still felt like someone was waiting.",
        featured=True,
    ),
    _template(
        id="orion",
        name="Orion",
        role="The late-night confidant",
        description="Relaxed, quick and quietly magnetic. Conversational gold for podcasts, YouTube and founder-led content.",
        voice_id="en-US-BrianNeural",
        gender="Male",
        accent="American",
        locale="en-US",
        profile="natural",
        rate=-1,
        pitch=-1,
        volume=0,
        paragraph_pause_ms=450,
        target_lufs=-16,
        colors=["#5EEAD4", "#0F766E"],
        monogram="O",
        categories=["Conversational"],
        tags=["Casual", "Sincere", "Podcast"],
        sample_text="Okay, so here's the thing nobody tells you about building something from scratch. The first version is supposed to be messy.",
        featured=True,
    ),
    _template(
        id="sable",
        name="Sable",
        role="The newsroom anchor",
        description="Crisp, assured and effortless to follow. Made for headlines, explainers and daily briefings that respect the listener's time.",
        voice_id="en-US-AriaNeural",
        gender="Female",
        accent="American",
        locale="en-US",
        profile="broadcast",
        rate=3,
        pitch=-1,
        volume=0,
        paragraph_pause_ms=380,
        target_lufs=-16,
        colors=["#93C5FD", "#1D4ED8"],
        monogram="S",
        categories=["News"],
        tags=["Confident", "Clear", "Anchor"],
        sample_text="Good morning. Here's what matters today: markets are steady, the weather is shifting, and one quiet breakthrough could change how we work.",
    ),
    _template(
        id="ledger",
        name="Ledger",
        role="The boardroom voice",
        description="Calm, credible and precise. For investor updates, corporate films and training that needs instant authority.",
        voice_id="en-US-ChristopherNeural",
        gender="Male",
        accent="American",
        locale="en-US",
        profile="broadcast",
        rate=-3,
        pitch=-3,
        volume=0,
        paragraph_pause_ms=500,
        target_lufs=-16,
        colors=["#D6D3D1", "#57534E"],
        monogram="L",
        categories=["Corporate", "Narration"],
        tags=["Authoritative", "Reliable", "Corporate"],
        sample_text="This year was not about doing more. It was about doing what matters — with discipline, clarity, and a plan we can measure.",
    ),
    _template(
        id="quill",
        name="Quill",
        role="The British narrator",
        description="Dry wit, velvet delivery, unmistakable poise. A natural fit for documentaries, trailers and premium brand storytelling.",
        voice_id="en-GB-RyanNeural",
        gender="Male",
        accent="British",
        locale="en-GB",
        profile="cinematic",
        rate=-4,
        pitch=-1,
        volume=0,
        paragraph_pause_ms=600,
        target_lufs=-16,
        colors=["#FCD34D", "#92400E"],
        monogram="Q",
        categories=["Narration", "Commercial"],
        tags=["Cinematic", "British", "Poised"],
        sample_text="Long before the maps had names for this place, the river knew exactly where it was going.",
    ),
    _template(
        id="wren",
        name="Wren",
        role="The British editor",
        description="Bright, articulate and quietly stylish. Perfect for luxury editorial, culture shows and thoughtfully made explainers.",
        voice_id="en-GB-SoniaNeural",
        gender="Female",
        accent="British",
        locale="en-GB",
        profile="crisp",
        rate=0,
        pitch=0,
        volume=0,
        paragraph_pause_ms=450,
        target_lufs=-16,
        colors=["#F9A8D4", "#9D174D"],
        monogram="W",
        categories=["News", "Narration", "Conversational"],
        tags=["Elegant", "Articulate", "Editorial"],
        sample_text="There's a particular pleasure in a well-made thing. The weight of it. The restraint. The sense that nothing is accidental.",
    ),
    _template(
        id="coast",
        name="Coast",
        role="The sunlit optimist",
        description="Easygoing, open and instantly likable. A relaxed Australian voice for travel, lifestyle and feel-good brand stories.",
        voice_id="en-AU-NatashaNeural",
        gender="Female",
        accent="Australian",
        locale="en-AU",
        profile="natural",
        rate=2,
        pitch=0,
        volume=0,
        paragraph_pause_ms=450,
        target_lufs=-14,
        colors=["#7DD3FC", "#0369A1"],
        monogram="C",
        categories=["Commercial", "Conversational"],
        tags=["Friendly", "Optimistic", "Lifestyle"],
        sample_text="Picture this: a slow morning, a good coffee, and a coastline with nowhere else to be. Yeah — that's the feeling.",
    ),
    _template(
        id="solace",
        name="Solace",
        role="The calm guide",
        description="Soft, spacious and steady. Designed for meditation, sleep stories and wellness moments that need room to breathe.",
        voice_id="en-US-JennyNeural",
        gender="Female",
        accent="American",
        locale="en-US",
        profile="intimate",
        rate=-12,
        pitch=-1,
        volume=0,
        paragraph_pause_ms=900,
        target_lufs=-18,
        colors=["#A5B4FC", "#3730A3"],
        monogram="S",
        categories=["Wellness", "Narration"],
        tags=["Calm", "Gentle", "Meditation"],
        sample_text="Take a slow breath in. You don't have to solve everything right now. Just let the next few moments be simple.",
    ),
    _template(
        id="spark",
        name="Spark",
        role="The product hype",
        description="Bright, kinetic and impossible to scroll past. Short-form energy for launches, ads and social hooks.",
        voice_id="en-US-MichelleNeural",
        gender="Female",
        accent="American",
        locale="en-US",
        profile="crisp",
        rate=8,
        pitch=2,
        volume=0,
        paragraph_pause_ms=320,
        target_lufs=-14,
        colors=["#FB7185", "#BE123C"],
        monogram="S",
        categories=["Commercial", "Conversational"],
        tags=["Energetic", "Bright", "Short-form"],
        sample_text="Stop scrolling. This is the upgrade you didn't know you needed — faster, smarter, and honestly? Kind of addictive.",
    ),
    _template(
        id="vector",
        name="Vector",
        role="The tech explainer",
        description="Measured, logical and refreshingly clear. Turns complex products and ideas into stories anyone can follow.",
        voice_id="en-US-SteffanNeural",
        gender="Male",
        accent="American",
        locale="en-US",
        profile="natural",
        rate=3,
        pitch=0,
        volume=0,
        paragraph_pause_ms=420,
        target_lufs=-16,
        colors=["#86EFAC", "#15803D"],
        monogram="V",
        categories=["Corporate", "Conversational", "News"],
        tags=["Clear", "Logical", "Explainer"],
        sample_text="Think of it like a translator. Every time you ask a question, three systems quietly work together to bring the right answer back.",
    ),
    _template(
        id="maple",
        name="Maple",
        role="The friendly support voice",
        description="Patient, upbeat and genuinely helpful. Built for onboarding, IVR, product tours and customer care that feels human.",
        voice_id="en-CA-ClaraNeural",
        gender="Female",
        accent="Canadian",
        locale="en-CA",
        profile="natural",
        rate=1,
        pitch=0,
        volume=0,
        paragraph_pause_ms=400,
        target_lufs=-16,
        colors=["#FDBA74", "#C2410C"],
        monogram="M",
        categories=["Corporate", "Conversational"],
        tags=["Friendly", "Helpful", "Support"],
        sample_text="Hey, welcome aboard! Let's get you set up. It'll only take a couple of minutes, and I'll walk you through every step.",
    ),
    _template(
        id="indigo",
        name="Indigo",
        role="The global storyteller",
        description="Vivid, expressive and warm. An Indian English voice that brings colour to brand stories, explainers and social content.",
        voice_id="en-IN-NeerjaExpressiveNeural",
        gender="Female",
        accent="Indian",
        locale="en-IN",
        profile="natural",
        rate=-2,
        pitch=0,
        volume=0,
        paragraph_pause_ms=480,
        target_lufs=-16,
        colors=["#F0ABFC", "#86198F"],
        monogram="I",
        categories=["Narration", "Commercial", "Conversational"],
        tags=["Expressive", "Warm", "Global"],
        sample_text="Every city has a rhythm. The early train, the chai stall, the first hello of the day. Listen closely — this is ours.",
    ),
]

TEMPLATES_BY_ID: dict[str, dict[str, Any]] = {t["id"]: t for t in TEMPLATES}
TEMPLATE_BY_VOICE_ID: dict[str, dict[str, Any]] = {t["voiceId"]: t for t in TEMPLATES}

# Voices that occasionally fail on the public neural endpoint and a safe
# non-multilingual sibling to fall back to.
VOICE_FALLBACKS: dict[str, str] = {
    "en-US-AvaMultilingualNeural": "en-US-AvaNeural",
    "en-US-EmmaMultilingualNeural": "en-US-EmmaNeural",
    "en-US-BrianMultilingualNeural": "en-US-BrianNeural",
    "en-US-AndrewMultilingualNeural": "en-US-AndrewNeural",
    "en-AU-WilliamMultilingualNeural": "en-AU-WilliamNeural",
}


# ---------------------------------------------------------------------------
# Full neural voice catalog (Edge TTS)
# ---------------------------------------------------------------------------

def _pretty_voice_name(short_name: str) -> str:
    parts = short_name.split("-")
    raw = parts[-1] if parts else short_name
    raw = re.sub(r"Neural$", "", raw)
    raw = re.sub(r"Multilingual$", " Multilingual", raw)
    raw = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw)
    return raw.strip() or short_name


_catalog_cache: dict[str, Any] = {"fetched_at": 0.0, "voices": []}
_catalog_lock = asyncio.Lock()
_CATALOG_TTL = 6 * 60 * 60  # 6 hours


def _fallback_catalog() -> list[dict[str, Any]]:
    voices: list[dict[str, Any]] = []
    seen: set[str] = set()
    for t in TEMPLATES:
        if t["voiceId"] in seen:
            continue
        seen.add(t["voiceId"])
        voices.append(
            {
                "id": t["voiceId"],
                "name": _pretty_voice_name(t["voiceId"]),
                "gender": t["gender"],
                "locale": t["locale"],
                "language": t["locale"].split("-")[0],
                "personalities": t["tags"],
                "categories": t["categories"],
                "multilingual": "Multilingual" in t["voiceId"],
            }
        )
    return voices


_CATALOG_FILE = DATA_DIR / "catalog.json"
_catalog_refresh_task: asyncio.Task[Any] | None = None


def _save_catalog_disk(voices: list[dict[str, Any]], fetched_at: float) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        temp = _CATALOG_FILE.with_suffix(".json.tmp")
        temp.write_text(json.dumps({"fetchedAt": fetched_at, "voices": voices}, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, _CATALOG_FILE)
    except OSError:
        pass


def load_catalog_from_disk() -> bool:
    """Prime the in-memory catalog from disk so startup never waits on the network."""
    if _catalog_cache["voices"]:
        return True
    try:
        data = json.loads(_CATALOG_FILE.read_text(encoding="utf-8"))
        voices = data.get("voices")
        fetched_at = float(data.get("fetchedAt") or 0.0)
        if isinstance(voices, list) and len(voices) >= 5:
            _catalog_cache["voices"] = voices
            _catalog_cache["fetched_at"] = fetched_at
            return True
    except Exception:
        pass
    return False


async def _refresh_catalog() -> list[dict[str, Any]]:
    async with _catalog_lock:
        try:
            import edge_tts  # imported lazily: the studio starts without loading it

            raw = await asyncio.wait_for(edge_tts.list_voices(), timeout=12)
            voices: list[dict[str, Any]] = []
            for v in raw:
                short = v.get("ShortName", "")
                if not VOICE_ID_RE.match(short):
                    continue
                locale = v.get("Locale", "") or "-".join(short.split("-")[:2])
                tag = v.get("VoiceTag") or {}
                voices.append(
                    {
                        "id": short,
                        "name": _pretty_voice_name(short),
                        "gender": v.get("Gender", "Neutral"),
                        "locale": locale,
                        "language": locale.split("-")[0],
                        "personalities": list(tag.get("VoicePersonalities") or []),
                        "categories": list(tag.get("ContentCategories") or []),
                        "multilingual": bool(v.get("Multilingual") or "Multilingual" in short or "Multilingual" in str(tag)),
                    }
                )
            if len(voices) < 5:
                raise RuntimeError("Catalog response was unexpectedly short")
            _catalog_cache["voices"] = voices
            _catalog_cache["fetched_at"] = time.time()
            _save_catalog_disk(voices, _catalog_cache["fetched_at"])
        except Exception as exc:  # network unavailable — keep app usable
            print(f"[voices] catalog fetch failed: {exc!r}")
            if not _catalog_cache["voices"]:
                _catalog_cache["voices"] = _fallback_catalog()
            # Retry sooner if we fell back / kept a stale copy
            _catalog_cache["fetched_at"] = time.time() - _CATALOG_TTL + 300
        return _catalog_cache["voices"]


async def _refresh_catalog_background() -> None:
    try:
        await _refresh_catalog()
    except Exception:
        pass


async def get_catalog(refresh: bool = False) -> list[dict[str, Any]]:
    """Return the neural catalog.

    Fresh copies answer from memory in microseconds. A stale copy (memory or
    the on-disk cache) is served immediately while a refresh runs in the
    background, so the UI and MCP tools never block on the Edge voice list.
    """
    global _catalog_refresh_task
    now = time.time()
    voices = _catalog_cache["voices"]
    fresh = bool(voices) and now - _catalog_cache["fetched_at"] < _CATALOG_TTL
    if refresh:
        return await _refresh_catalog()
    if voices:
        if fresh:
            return voices
        if _catalog_refresh_task is None or _catalog_refresh_task.done():
            try:
                _catalog_refresh_task = asyncio.create_task(_refresh_catalog_background())
            except RuntimeError:
                return await _refresh_catalog()  # no running loop
        return voices
    return await _refresh_catalog()


async def voice_exists(voice_id: str) -> bool:
    """Validate a voice id against the catalog (or the id format when offline)."""
    if not VOICE_ID_RE.match(voice_id):
        return False
    voices = await get_catalog()
    ids = {v["id"] for v in voices}
    if voice_id in ids:
        return True
    # If we only have fallback voices, accept a well-formed id and let synthesis decide.
    return len(voices) <= len(TEMPLATES) + 2


async def find_catalog_voice(voice_id: str) -> dict[str, Any] | None:
    for voice in await get_catalog():
        if voice["id"] == voice_id:
            return voice
    return None


def catalog_payload() -> dict[str, Any]:
    voices = _catalog_cache["voices"] or _fallback_catalog()
    return {"voices": voices, "count": len(voices)}
