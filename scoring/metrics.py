"""Speech metrics for one call, in plain code: no model, no network, no database.

call_metrics() returns the call_speech_metrics columns that her words and their times can
measure. Columns that need a parser, a judge or the audio are left out, so they stay null.
The limits below are this prototype's choices, not validated ones.
"""
import datetime as dt
import json
import math
import pathlib
import re
import statistics

from db import contract
from sim.speech import LONG_PAUSE_MS, PAUSE_MS  # the gaps CONTRACT.md counts on turns

FEATURES_VERSION = "b3-v1"
MATTR_WINDOW = 50
SHORT_ANSWER_WORDS = 3
MIN_CONFIDENCE = 0.80
MIN_TALK_MS = 30_000
REPEAT_OVERLAP = 0.6
REPEAT_MIN_WORDS = 3  # content words in a sentence before it can count as repeated
REPEAT_DAYS = range(3, 11)

HER_WORDS = json.loads((pathlib.Path(__file__).parent / "her_words.json").read_text())
VAGUE_WORDS = set(HER_WORDS["vague"])
MOOD_WORDS = set(HER_WORDS["mood"])
# Asking to hear it again: anywhere in a sentence, or only as the whole sentence.
ASK_AGAIN = re.compile(rf"\b({'|'.join(map(re.escape, HER_WORDS['ask_again']))})\b")
ASK_AGAIN_ALONE = set(HER_WORDS["ask_again_alone"])
COMMON = set(HER_WORDS["common"])  # words that say nothing about what a sentence is about


def normal(word: str) -> str:
    """Lower case, apostrophes kept, other marks dropped."""
    return re.sub(r"[^\w']", "", word.lower().replace("’", "'")).strip("'")


def sentences(text: str) -> list[list[str]]:
    split = ([normal(w) for w in s.split()] for s in re.split(r"[.!?]+", text))
    return [words for words in ([w for w in s if w] for s in split) if words]


def content(sentence: list[str]) -> set[str]:
    return set(sentence) - COMMON


def same_story(a: set[str], b: set[str]) -> bool:
    if min(len(a), len(b)) < REPEAT_MIN_WORDS:
        return False
    return len(a & b) / len(a | b) >= REPEAT_OVERLAP


def hers(turns: list[dict]) -> list[dict]:
    return [t for t in turns if t["speaker"] == contract.Speaker.RESIDENT]


def repeats(mine: list[dict], earlier_sentences: list[set[str]]) -> tuple[int, int]:
    """Her turns that repeat an earlier sentence: (of this call, of the earlier calls)."""
    seen: list[set[str]] = []
    within = across = 0
    for turn in mine:
        again = before = False
        for sentence in sentences(turn["text"]):
            words = content(sentence)
            again = again or any(same_story(words, old) for old in seen)
            before = before or any(same_story(words, old) for old in earlier_sentences)
            seen.append(words)
        within += again
        across += before
    return within, across


def asks_again(text: str) -> bool:
    return any(" ".join(s) in ASK_AGAIN_ALONE or ASK_AGAIN.search(" ".join(s))
               for s in sentences(text))


def mattr(words: list[str]) -> float | None:
    """Mean share of different words over every window of 50."""
    if len(words) < MATTR_WINDOW:
        return None
    return statistics.fmean(len(set(words[i:i + MATTR_WINDOW])) / MATTR_WINDOW
                            for i in range(len(words) - MATTR_WINDOW + 1))


def call_metrics(turns: list[dict], said_on: dt.date,
                 earlier: list[tuple[dt.date, list[dict]]] = ()) -> dict:
    """turns as in the turns table, in order. earlier: her other calls as (date, turns)."""
    mine = hers(turns)
    spoken = []  # per turn of hers: its real words, as (entry, normal form)
    for turn in mine:
        words = [(w, normal(w["word"])) for w in turn["words"] or []]
        words = [(w, n) for w, n in words if n]
        if words:
            spoken.append(words)

    every = [pair for words in spoken for pair in words]
    count = len(every)
    talk_ms = sum(words[-1][0]["end_ms"] - words[0][0]["start_ms"] for words in spoken)
    other_ms = sum(t["ended_ms"] - t["started_ms"] for t in turns
                   if t["speaker"] == contract.Speaker.COMPANION)
    gaps = [later["start_ms"] - earlier["end_ms"]
            for words in spoken for (earlier, _), (later, _) in zip(words, words[1:])]
    pauses = [g for g in gaps if g > PAUSE_MS]
    delays = [t["reply_delay_ms"] for t in mine if t["reply_delay_ms"] is not None]
    vague = sum(n in VAGUE_WORDS for _, n in every) + sum(
        a == "you" and b == "know" for words in spoken for (_, a), (_, b) in zip(words, words[1:]))
    confidence = statistics.fmean(w["conf"] for w, _ in every) if every else None
    within, across = repeats(mine, [
        content(s) for day, call in earlier if (said_on - day).days in REPEAT_DAYS
        for t in hers(call) for s in sentences(t["text"])])

    def per_100(n):
        return 100 * n / count if count else None

    return {
        "features_version": FEATURES_VERSION,
        "quality_ok": (all(t["words"] for t in mine) and confidence is not None
                       and confidence >= MIN_CONFIDENCE and talk_ms >= MIN_TALK_MS),
        "asr_mean_confidence": confidence,
        "user_speech_seconds": talk_ms / 1000,
        "word_count": count,
        "words_per_minute": count * 60_000 / talk_ms if talk_ms else None,
        "pause_count": len(pauses),
        "long_pause_count": sum(g > LONG_PAUSE_MS for g in gaps),
        "pause_ratio": sum(pauses) / talk_ms if talk_ms else None,
        "fillers_per_100w": per_100(sum(w["filler"] for w, _ in every)),
        "reply_delay_ms_median": math.floor(statistics.median(delays) + 0.5) if delays else None,
        "mattr": mattr([n for w, n in every if not w["filler"]]),
        "vague_words_per_100w": per_100(vague),
        "mean_utterance_words": count / len(spoken) if spoken else None,
        "repeats_within_call": within,
        "repeats_across_days": across,
        "mood_words_per_100w": per_100(sum(n in MOOD_WORDS for _, n in every)),
        "clarification_requests": sum(asks_again(t["text"]) for t in mine),
        "talk_share": talk_ms / (talk_ms + other_ms) if talk_ms + other_ms else None,
        "short_answer_ratio": (sum(sum(not w["filler"] for w, _ in words) <= SHORT_ANSWER_WORDS
                                   for words in spoken) / len(spoken)) if spoken else None,
    }
