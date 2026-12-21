"""Brain variety for the gentle style (JM 2026-12-21, live-call finding).

On JM's live calls almost every reply opened with a stock lead-in ("It sounds like",
"I wonder") and ended in a question. The gentle style line had asked for exactly that, so
the line is rewritten (voice/style.py) and this module adds one short, plain-code line to
each brain request after the first, telling it how its own recent replies began and whether
a question is allowed this time. Plain code only: no model, no network, no clock, no random;
the turn's messages (its own earlier replies are in them) are read and never changed.

Questions are the exception by construction: plain code allows one only when neither of the
companion's last two replies asked a question, so at most one reply in three can end with
one, and never two in a row. The brain is only told the result; it never counts.

The line rides the existing SPEAKING_STYLE=gentle setting (the live calls run gentle), so
nothing changes while the style is off or natural. BRAIN_VARIETY=off turns the line off
(default: on); a value that is neither on nor off is refused naming the setting only, like
the other settings in voice/pipeline.py.
"""
import os
import re

SETTING = "BRAIN_VARIETY"
ON = ("", "on")
OFF = ("off",)

OPENER_WORDS = 3  # how many leading words of a reply count as its opener
RECENT_OPENERS = 3  # how many of its own openers the brain is reminded of
QUIET_REPLIES = 2  # replies without a question that must come before another is allowed
MARKER = re.compile(r"\[\s*(?:long\s+)?pause\s*\]", re.IGNORECASE)
QUESTION = re.compile(r"\?[\s\"'\u201d\u2019)\]]*$")

NO_QUESTION = (" End with a plain, warm sentence. No question this time: a question was "
               "already asked recently.")
MAY_ASK = (" You may end with one gentle question if it truly fits; otherwise end with a "
           "plain, warm sentence.")


def enabled():
    """Whether the variety line is added (BRAIN_VARIETY, default on). A bad value is refused
    naming the setting only, never echoing what was written."""
    value = os.environ.get(SETTING, "").strip().lower()
    if value in ON:
        return True
    if value in OFF:
        return False
    raise ValueError(f"unknown {SETTING}: {value!r} (use on, off, or leave it unset)")


def _clean(text):
    """A reply without the pause markers (the context already holds clean text)."""
    return MARKER.sub(" ", text)


def opener(text, words=OPENER_WORDS):
    """The first `words` words of a reply, lowercased: what counts as its opener."""
    return " ".join(re.findall(r"[a-z']+", _clean(text).lower())[:words])


def asks_question(text):
    """Whether a reply ends in a question (a trailing quote or bracket still counts)."""
    return bool(QUESTION.search(_clean(text).rstrip()))


def replies(messages):
    """The companion's own replies in the turn's messages, oldest first (read only)."""
    return [str(m.get("content", "")).strip() for m in (messages or ())
            if m.get("role") == "assistant" and str(m.get("content", "")).strip()]


def recent_openers(messages, count=RECENT_OPENERS):
    """The openers of the companion's last `count` distinct replies, most recent first."""
    found = []
    for text in reversed(replies(messages)):
        first = opener(text)
        if first and first not in found:
            found.append(first)
        if len(found) >= count:
            break
    return found


def question_allowed(messages):
    """Whether this reply may end with a question: only when neither of the companion's
    last QUIET_REPLIES replies asked one (and always on the first reply of a call)."""
    mine = replies(messages)
    return not any(asks_question(text) for text in mine[-QUIET_REPLIES:])


def nudge(messages):
    """The variety line for this brain request, or "" on the first reply of a call."""
    openers = recent_openers(messages)
    if not openers:
        return ""
    lead = "You have already begun replies with: " + \
        "; ".join(f'"{first}"' for first in openers) + "."
    return lead + (MAY_ASK if question_allowed(messages) else NO_QUESTION)
