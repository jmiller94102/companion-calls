"""Speaking style and pause markers for the companion's reply (JM 2026-12-17).

SPEAKING_STYLE=natural adds one short line to the brain's request (off by default: unset,
blank, off, plain or default returns ""). The line asks for short spoken sentences with
contractions, [pause] where a person would pause and [long pause] after something heavy, at
most two pauses per reply, and at most one soft "mm" or "oh" per reply. The line is added at
request time and is never stored in voice/companion.yaml (F2 pins that file to its five fields).

Markers are never spoken. clean() is the text people read (transcript, family updates, judge,
the assistant context): [pause] reads as a comma and [long pause] as a period. The voice gets
its own form from voice/providers.py prepare_speech() (ElevenLabs break tags, Kokoro
punctuation, or the markers stripped). Without markers every function returns the text as it
came, so nothing changes while the style is off."""
import os
import re

SETTING = "SPEAKING_STYLE"

# Trimmed with the shortened warm-reply example so the whole request stays under the
# 1500-character cap with SPEAKING_STYLE=natural on (JM chose "shorten it", 2026-12-17).
NATURAL = (
    'Short spoken sentences with contractions. [pause] where a person would pause, '
    '[long pause] after something heavy; at most two pauses, one "mm" or "oh".'
)

OFF = ("", "off", "plain", "default")

MARKER = re.compile(r"\s*\[\s*(long\s+pause|pause)\s*\]\s*", re.IGNORECASE)


def style_line():
    """The speaking-style line for the current setting, or "" when it is off."""
    value = os.environ.get(SETTING, "").strip().lower()
    if value in OFF:
        return ""
    if value == "natural":
        return NATURAL
    raise ValueError(f"unknown {SETTING}: {value!r} (use natural, or leave it unset)")


def _tidy(text):
    """Collapse the spacing and doubled punctuation a replaced marker leaves behind.
    An ellipsis the companion wrote ("...") is left as it is."""
    text = re.sub(r"\s+([.,!?;:])", r"\1", text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r",\s*\.", ".", text)
    text = re.sub(r"\.\s*,", ".", text)
    text = re.sub(r"(?<!\.)\.(?:\s*\.(?!\.))+", ".", text)
    text = re.sub(r"^[.,]\s*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _is_long(match):
    return match.group(1).lower().startswith("long")


def clean(text):
    """The words as spoken, without markers: [pause] reads as a comma, [long pause] as a period.
    Plain text (no markers) comes back exactly as it was."""
    if not MARKER.search(text):
        return text
    text = MARKER.sub(lambda m: ". " if _is_long(m) else ", ", text)
    return _tidy(text)


def strip_markers(text):
    """The words without the markers at all (for a voice that has no pause of its own)."""
    if not MARKER.search(text):
        return text
    return _tidy(MARKER.sub(" ", text))


def with_breaks(text, pause_s, long_pause_s):
    """The words with ElevenLabs break tags in place of the markers, in seconds."""
    if not MARKER.search(text):
        return text

    def tag(match):
        seconds = long_pause_s if _is_long(match) else pause_s
        return f' <break time="{_seconds_text(seconds)}s" /> '

    return _tidy(MARKER.sub(tag, text))


def _seconds_text(seconds):
    return f"{seconds:.1f}" if float(seconds).is_integer() else f"{seconds:g}"
