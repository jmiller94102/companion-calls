"""A8: demo replay (plan 11.3 demo fallback).

voice/testing/demo_replay.py replay_demo(conn, resident_id, audio=, speakers=, reply=, now=)
saves the recorded call (JM's sanitized two-voice recording in fixtures/golden) as one replayed
call through voice/testing/replay_call.py, with the replay marker in calls.summary (the call
detail page shows it). The replay's words are compared with the recorded transcript (the words
of the call's saved speech-to-text reply): word error rate at most 0.05, the same turn count as
the speakers split, and the marker saved.

Runs offline on this session's fake database; nothing is sent to any service."""
import importlib
import json

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url
from tests.voice.test_a3_latency import require_golden

RESIDENT = fid("a001")
GOLDEN = ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
SPEAKERS = GOLDEN / "sample_call.speakers.json"
REPLY = GOLDEN / "sample_call.deepgram.json"


def demo():
    """The module under test, imported inside the tests so a missing module is a red test."""
    return importlib.import_module("voice.testing.demo_replay")


def merged(segments):
    """Back-to-back segments of one role are one turn, as replay_call.py splits them."""
    out = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if out and out[-1]["role"] == s["role"]:
            out[-1]["end"] = s["end"]
        else:
            out.append(dict(s))
    return out


def saved(conn, call_id):
    call = conn.execute("select * from calls where id = %s", [call_id]).fetchone()
    turns = conn.execute("select * from turns where call_id = %s order by turn_no",
                         [call_id]).fetchall()
    return call, turns


def replay_one():
    """Replay the recorded call into this session's fake database; clean it up afterwards."""
    d = demo()
    with contract.connect(seeded_url(), autocommit=True) as conn:
        before = {r["id"] for r in conn.execute("select id from calls").fetchall()}
        try:
            call_id = d.replay_demo(conn, RESIDENT, audio=AUDIO, speakers=SPEAKERS, reply=REPLY)
            call, turns = saved(conn, call_id)
        finally:
            for r in conn.execute("select id from calls").fetchall():
                if r["id"] not in before:
                    conn.execute("delete from calls where id = %s", [r["id"]])
    return call, turns


def test_the_replayed_words_match_the_recorded_transcript_within_5_percent():
    require_golden(AUDIO, REPLY)
    d = demo()
    recorded = d.recorded_words(REPLY)
    assert len(recorded) >= 50, "the recorded transcript is substantial"
    call, turns = replay_one()

    heard = d.words(" ".join(t["text"] for t in turns))
    wer = d.word_error_rate(heard, recorded)
    assert wer <= 0.05, f"replay word error rate {wer:.4f} over {len(recorded)} recorded words"
    assert call["status"] == contract.CallStatus.COMPLETED
    assert call["end_reason"] == contract.EndReason.GOODBYE
    assert call["data_source"] == contract.DataSource.FAKE


def test_the_replayed_call_has_the_same_turn_count_as_the_speakers_split():
    require_golden(AUDIO, REPLY)
    expected = merged(json.loads(SPEAKERS.read_text()))
    call, turns = replay_one()

    assert len(expected) >= 2, "the recorded call has both voices"
    assert len(turns) == len(expected), f"{len(turns)} turns saved, {len(expected)} recorded"
    assert [t["turn_no"] for t in turns] == list(range(1, len(expected) + 1))
    assert [t["speaker"] for t in turns] == [s["role"] for s in expected]


def test_the_replay_marker_is_saved_on_the_call():
    require_golden(AUDIO, REPLY)
    d = demo()
    assert d.REPLAY_MARKER.strip() and "replay" in d.REPLAY_MARKER.lower()
    call, _ = replay_one()

    assert call["summary"] == d.REPLAY_MARKER, "the replay marker was not saved on the call"
    assert call["summary"].strip() == d.REPLAY_MARKER


def test_a_plain_replay_without_the_marker_has_no_summary():
    require_golden(AUDIO, REPLY)
    d = demo()
    from voice.testing import replay_call
    with contract.connect(seeded_url(), autocommit=True) as conn:
        before = {r["id"] for r in conn.execute("select id from calls").fetchall()}
        try:
            call_id = replay_call.replay(conn, RESIDENT, wav=AUDIO, speakers=SPEAKERS, reply=REPLY)
            call, _ = saved(conn, call_id)
        finally:
            for r in conn.execute("select id from calls").fetchall():
                if r["id"] not in before:
                    conn.execute("delete from calls where id = %s", [r["id"]])
    assert call["summary"] is None, "the marker belongs to the demo replay only"
    assert d.REPLAY_MARKER != (call["summary"] or "")


def test_word_error_rate_counts_edits_over_the_recorded_words():
    d = demo()
    twenty = [f"w{i}" for i in range(20)]
    assert d.word_error_rate(twenty, twenty) == 0.0
    one_wrong = [("other" if i == 7 else w) for i, w in enumerate(twenty)]
    assert d.word_error_rate(one_wrong, twenty) == pytest.approx(0.05)
    nineteen = twenty[:19]
    assert d.word_error_rate(one_wrong[:19], nineteen) == pytest.approx(1 / 19)
    assert d.word_error_rate(one_wrong[:19], nineteen) > 0.05
    assert d.word_error_rate([], twenty) == 1.0
    assert d.word_error_rate(["Hello", "WORLD!"], d.words("hello world")) == 0.0
