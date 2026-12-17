"""Speaking style line added to the brain's request when SPEAKING_STYLE=natural (JM 2026-12-17).

Off by default (unset or blank): the request's system message is today's text, so the locked
prompt, request-body and fixture checks see no change. The line is added at request time and is
never stored in voice/companion.yaml (F2 pins that file to its five fields). It is short enough
that the whole request stays under the 1500-character cap even with the setting on.
The reply text reaches the voice step as the model wrote it: nothing strips its punctuation.
"""
import os

SETTING = "SPEAKING_STYLE"

# Keep under the request cap headroom (about 210 characters with one short resident turn).
NATURAL = (
    'Speak like a warm friend on the phone: use contractions; short sentences with '
    'periods and ... for pauses; now and then a soft "mm" or "oh"; never more than '
    'one filler in a reply.'
)

OFF = ("", "off", "plain", "default")


def style_line():
    """The speaking-style line for the current setting, or "" when it is off."""
    value = os.environ.get(SETTING, "").strip().lower()
    if value in OFF:
        return ""
    if value == "natural":
        return NATURAL
    raise ValueError(f"unknown {SETTING}: {value!r} (use natural, or leave it unset)")
