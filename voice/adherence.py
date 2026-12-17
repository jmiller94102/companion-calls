"""Conversation scorecard in plain code: how the companion talked, measured from the turns.

score(turns) -> dict of numbers; grade(metrics) -> bands anchored on the good sample
(fixtures/golden/sample_call.txt, Resident_Sample.mp3). No model, no network, no clock, no
random, inputs not changed. The judge scorecard (scoring/, B-sim's B5) covers the qualitative
side; these numbers are the facts it is given (product rule: numbers come from plain code).

turns: contract-shaped dicts with speaker ("resident"/"companion") and text, and optionally
started_ms/ended_ms. For the good sample the transcript has no timings; time_share_from_segments
computes her share of speaking time from fixtures/golden/sample_call.speakers.json instead.

Metrics (good sample in brackets, from the sample analysis 2026-12-17):
  resident_time_share        her speaking time / (her + companion turn time)   [0.656]
  resident_word_share        her words / all words                             [0.580]
  companion_words_per_turn   mean and max words in a companion turn            [19.1 / 53]
  questions_per_companion_turn  share of companion turns with a question       [0.71]
  echo_share                 share of companion replies repeating at least one of her
                             distinctive content words from the turn before       [0.38]
  echo_after_long_turn       same, after her turns over LONG_TURN_WORDS words   [0.0 in seed]
  question_after_comfort     companion turns that ask a question right after a turn that
                             sounds low or worried (voice/director.py COMFORT)    [0]
"""
import re

from db import contract
from voice import director

LONG_TURN_WORDS = 30
STOP = set(
    "a an the and or but so to of in on at for with from by as is are was were be been am i "
    "you he she it we they my your his her its our their me him them this that these those do "
    "does did have has had will would can could should may might not no yes well oh um uh just "
    "very really quite too also then than there here what who how when where why which about "
    "into over out up down if because like".split())
GENERIC = set(
    "good great nice lovely wonderful special beautiful fun right fine interesting thoughtful "
    "valuable meaningful".split())
# Bands: the sample is the anchor for "strong"; 0.70 is the stretch target (JM).
TIME_BANDS = ((0.70, "excellent"), (0.656, "strong"), (0.60, "good"), (0.50, "fair"), (0.0, "poor"))


def content_words(text):
    """Distinctive words of a turn: no stop words, no generic praise words, length over 2."""
    return {w for w in re.findall(r"[a-z']+", str(text).lower())
            if w not in STOP and w not in GENERIC and len(w) > 2}


def _role(turn):
    return str(turn.get("speaker", ""))


HER, THEM = str(contract.Speaker.RESIDENT), str(contract.Speaker.COMPANION)


def time_share_from_segments(segments):
    """Her share of speaking time from [{start, end, role}] segments (seconds), or None."""
    total = {HER: 0.0, THEM: 0.0}
    for segment in segments:
        role = str(segment.get("role", ""))
        if role in total:
            total[role] += max(0.0, float(segment["end"]) - float(segment["start"]))
    both = total[HER] + total[THEM]
    return total[HER] / both if both else None


def score(turns):
    """The scorecard numbers for one call's turns, in order."""
    turns = list(turns or [])
    mine = [t for t in turns if _role(t) == HER]
    theirs = [t for t in turns if _role(t) == THEM]
    her_words = sum(len(str(t.get("text", "")).split()) for t in mine)
    comp_words = sum(len(str(t.get("text", "")).split()) for t in theirs)
    total_words = her_words + comp_words
    her_ms = sum(max(0, int(t.get("ended_ms", 0)) - int(t.get("started_ms", 0))) for t in mine)
    comp_ms = sum(max(0, int(t.get("ended_ms", 0)) - int(t.get("started_ms", 0))) for t in theirs)
    replies = []  # (companion turn, her previous turn)
    previous = None
    for turn in turns:
        if _role(turn) == HER:
            previous = turn
        elif _role(turn) == THEM and previous is not None:
            replies.append((turn, previous))
    echoes, after_long, question_after_comfort = [], [], 0
    for reply, her in replies:
        shared = bool(content_words(reply.get("text", "")) & content_words(her.get("text", "")))
        echoes.append(shared)
        if len(str(her.get("text", "")).split()) > LONG_TURN_WORDS:
            after_long.append(shared)
        if director.COMFORT.search(str(her.get("text", ""))) and "?" in str(reply.get("text", "")):
            question_after_comfort += 1
    questions = sum(1 for t in theirs if "?" in str(t.get("text", "")))
    lengths = [len(str(t.get("text", "")).split()) for t in theirs]
    return {
        "resident_turns": len(mine),
        "companion_turns": len(theirs),
        "resident_time_share": her_ms / (her_ms + comp_ms) if her_ms + comp_ms else None,
        "resident_word_share": her_words / total_words if total_words else None,
        "companion_words_per_turn_mean": sum(lengths) / len(lengths) if lengths else None,
        "companion_words_per_turn_max": max(lengths) if lengths else None,
        "questions_per_companion_turn": questions / len(theirs) if theirs else None,
        "echo_share": sum(echoes) / len(echoes) if echoes else None,
        "echo_after_long_turn_share": sum(after_long) / len(after_long) if after_long else None,
        "long_turns": len(after_long),
        "question_after_comfort": question_after_comfort,
    }


def grade(metrics):
    """Bands for the two headline numbers: resident time share and echo share."""
    share = metrics.get("resident_time_share")
    echo = metrics.get("echo_share")
    return {
        "talk_share": next((name for floor, name in TIME_BANDS
                            if share is not None and share >= floor), None),
        "echo": ("strong" if echo is not None and echo >= 0.35 else
                 "some" if echo is not None and echo >= 0.15 else
                 "weak" if echo is not None else None),
    }
