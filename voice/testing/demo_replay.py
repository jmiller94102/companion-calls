"""Demo replay (milestone A8, plan 11.3 demo fallback): replay a recorded call, marked as a replay.

    replay_demo(conn, resident_id, audio=AUDIO, speakers=SPEAKERS, reply=REPLY, now=None)
        -> call id

The recorded call is saved as a fake call through voice/testing/replay_call.py from its audio,
its speakers split and its saved speech-to-text reply, with the replay marker saved in
calls.summary (REPLAY_MARKER). The call detail page shows calls.summary, so a person sees the
call is a replay. word_error_rate(heard, recorded) is the plain-code word error rate of the
replayed words against the recorded transcript; the check requires 0.05 or less.

The recorded call now is JM's sanitized two-voice recording in fixtures/golden (sample_call.wav,
sample_call.speakers.json, sample_call.deepgram.json). Its recorded transcript is the transcript
Deepgram saved for that call (the reply's words). A later live demo call at
fixtures/demo/good_call.wav can be passed in. Offline: no key, no network, no model."""
import json
import pathlib
import re

from db import contract
from voice.testing import replay_call

GOLDEN = contract.ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
SPEAKERS = GOLDEN / "sample_call.speakers.json"
REPLY = GOLDEN / "sample_call.deepgram.json"
# Saved in calls.summary; the call detail page shows it. Kept short and plain.
REPLAY_MARKER = "Replay of a recorded call."
MAX_WORD_ERROR_RATE = 0.05
WORD = re.compile(r"[a-z0-9]+")


def words(text):
    """Words as written for comparison: lowercase a-z0-9 words, punctuation dropped."""
    return WORD.findall(str(text).lower())


def recorded_words(reply=REPLY):
    """The recorded transcript: the words of the call's saved speech-to-text reply."""
    body = json.loads(pathlib.Path(reply).read_text())
    best = body["results"]["channels"][0]["alternatives"][0]
    return words(" ".join(w.get("punctuated_word", w["word"]) for w in best["words"]))


def word_error_rate(heard, recorded):
    """Edit distance (substitutions, insertions, deletions) over the recorded word count.
    Both word lists are compared as words() writes them: lowercase a-z0-9 words, no punctuation."""
    heard = [w for item in heard for w in words(item)]
    recorded = [w for item in recorded for w in words(item)]
    if not recorded:
        return 0.0 if not heard else 1.0
    previous = list(range(len(heard) + 1))
    for i, ref in enumerate(recorded, start=1):
        current = [i]
        for j, word in enumerate(heard, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (word != ref)))
        previous = current
    return previous[-1] / len(recorded)


def replay_demo(conn, resident_id, audio=AUDIO, speakers=SPEAKERS, reply=REPLY, now=None):
    """Saves the recorded call as one replayed call, marked in calls.summary. Returns its id."""
    return replay_call.replay(
        conn, resident_id, wav=audio, speakers=speakers, reply=reply, now=now,
        summary=REPLAY_MARKER,
    )
