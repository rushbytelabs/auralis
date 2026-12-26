"""Lightweight script rules shared by the API layer and the audio engine.

Kept dependency-free (standard library only) so request validation and the
preview cache can answer instantly without importing the NumPy/SciPy audio
stack. ``app.engine`` re-exports these names for backwards compatibility.
"""

from __future__ import annotations

import re
from typing import Any

PAUSE_TAG_RE = re.compile(
    r"\[\s*(pause(?:\s*[0-9]+(?:\.[0-9]+)?\s*(?:ms|s))?|short\s+pause|long\s+pause)\s*\]",
    re.IGNORECASE,
)


def has_speakable_text(text: str) -> bool:
    """True when the script contains at least one letter or digit outside directions."""
    without_tags = PAUSE_TAG_RE.sub(" ", text)
    return any(character.isalnum() for character in without_tags)


def apply_pronunciation(text: str, entries: list[Any]) -> str:
    """Apply user pronunciation rules, longest source phrase first."""
    if not entries:
        return text
    ordered = sorted(
        ((getattr(e, "source", ""), getattr(e, "say", "")) for e in entries),
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
    result = text
    for source, say in ordered:
        source = source.strip()
        if not source:
            continue
        pattern = re.compile(r"(?<!\w)" + re.escape(source) + r"(?!\w)", re.IGNORECASE)
        result = pattern.sub(lambda _m, value=say: value, result)
    return result
