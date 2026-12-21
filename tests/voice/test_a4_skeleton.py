"""A4: the file-driven skeleton.

voice/testing/file_caller.py:
  play_clips(conn, resident_id, clips=CLIPS, ears=None, stt_key_name=None, brain_key_name=None)
      -> call ids: each clip of resident/clips.json (the first 4) goes through the real
      voice/pipeline.py respond() at real speed, the companion answering; one call is saved per
      clip, with her turn (words and times) and the companion's turn.
  load_recording() reads tests/voice/recorded/a4_run.json, made once by the live run
      (python -m tests.voice.record_a4): per clip, what speech-to-text heard while the pipeline
      listened ("stream": [[seconds of audio, text], ...]) and what the brain said
      ("brain": [{"user": what she said, "said": the reply}, ...]).
  replay_ears(recording) -> ears(clip): speech-to-text as recorded.  RecordedBrain(entries): a
      local server answering as recorded; the test points pipeline.BRAIN_URL at its .url.

Every test here runs offline: a guard fails any connection that leaves this Mac, so Groq and
Deepgram are never called and the recording is replayed. Voice activity, the turn model, the
brain's request and Kokoro are the real ones."""
import json
import socket

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url
from tests.voice.test_a3_latency import require_golden
from voice import pipeline
from voice.testing import file_caller

RESIDENT = fid("a001")
STT, BRAIN, TOKEN = "A4_TEST_STT_TOKEN", "A4_TEST_BRAIN_TOKEN", "not-a-key-only-for-this-test"
SAID = "Oh, how lovely. What did you see there?"
SAVED = ROOT / "fixtures/golden/sample_call.deepgram.json"


@pytest.fixture
def offline(monkeypatch):
    """Nothing may leave this Mac."""
    real = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a connection to {address[0]} was tried: the replay must stay local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setenv(STT, TOKEN)
    monkeypatch.setenv(BRAIN, TOKEN)
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())


@pytest.fixture
def conn():
    """This session's seeded fake database. Calls added by a test are removed after it."""
    with contract.connect(seeded_url(), autocommit=True) as c:
        before = {r["id"] for r in c.execute("select id from calls").fetchall()}
        try:
            yield c
        finally:
            for r in c.execute("select id from calls").fetchall():
                if r["id"] not in before:
                    c.execute("delete from calls where id = %s", [r["id"]])


def play(conn, monkeypatch, recording, clips):
    """The recording replayed through the pipeline. Returns (call ids, requests the brain got)."""
    brain = file_caller.RecordedBrain([e for c in recording["clips"] for e in c["brain"]])
    monkeypatch.setattr(pipeline, "BRAIN_URL", brain.url)
    try:
        ids = file_caller.play_clips(conn, RESIDENT, clips=clips, ears=file_caller.replay_ears(recording),
                                     stt_key_name=STT, brain_key_name=BRAIN)
    finally:
        brain.stop()
    return ids, brain.requests


def saved_calls(conn, ids):
    out = []
    for call_id in ids:
        call = conn.execute("select * from calls where id = %s", [call_id]).fetchone()
        turns = conn.execute("select * from turns where call_id = %s order by turn_no", [call_id]).fetchall()
        out.append((call, turns))
    return out


def check_calls(conn, ids, clips, said):
    """Every saved call and turn against the contract and the clip it came from."""
    assert len(ids) == len(clips), "one call per clip"
    resident_turns = companion_turns = 0
    for (call, turns), clip in zip(saved_calls(conn, ids), clips, strict=True):
        assert call["data_source"] == contract.DataSource.FAKE
        assert str(call["resident_id"]) == RESIDENT
        assert call["status"] == contract.CallStatus.COMPLETED
        assert [t["turn_no"] for t in turns] == list(range(1, len(turns) + 1))
        assert [t["speaker"] for t in turns] == ["resident", "companion"], clip["file"]
        for turn in turns:
            assert set(turn) == set(contract.TABLES["turns"])
            contract.TurnFinal.model_validate(turn)
        mine, hers = turns
        resident_turns += 1
        words = mine["words"]
        assert words and len(words) == len(mine["text"].split()), f"{clip['file']}: no words on her turn"
        for w in words:
            contract.Word.model_validate(w, strict=True)
            assert 0 <= w["start_ms"] < w["end_ms"] <= mine["ended_ms"] + 500, w
        assert [w["start_ms"] for w in words] == sorted(w["start_ms"] for w in words)
        assert mine["started_ms"] == 0 and mine["ended_ms"] > words[0]["end_ms"]
        companion_turns += 1
        assert hers["text"] in said and hers["text"] != pipeline.FALLBACK
        assert hers["words"] is None and hers["started_ms"] >= mine["ended_ms"]
        assert hers["ended_ms"] > hers["started_ms"]
    return resident_turns, companion_turns


def test_the_recording_is_the_four_clips_and_one_live_run_of_about_20_requests():
    recording = file_caller.load_recording()
    assert [c["file"] for c in recording["clips"]] == ["sample_01.wav", "sample_02.wav",
                                                       "sample_03.wav", "sample_04.wav"]
    assert pipeline.BRAIN_MODEL == "groq/openai/gpt-oss-20b"
    assert recording["brain_model"] in (pipeline.BRAIN_MODEL, "fireworks_ai/nexus-auto")
    assert recording["brain_requests"] >= 4, "the live run was budgeted at about 20 requests"
    if recording["brain_model"] == pipeline.BRAIN_MODEL:
        assert recording["brain_requests"] <= 20, "a Groq live run was budgeted at about 20 requests"
    for clip in recording["clips"]:
        assert clip["stream"] and clip["brain"], f"{clip['file']}: nothing recorded"
        assert all(entry["user"].strip() and entry["said"].strip() for entry in clip["brain"])


def test_the_four_clips_are_played_and_saved_from_the_recording(conn, offline, monkeypatch):
    require_golden(SAVED)
    recording = file_caller.load_recording()
    ids, requests = play(conn, monkeypatch, recording, file_caller.CLIPS)

    said = {e["said"] for c in recording["clips"] for e in c["brain"]}
    resident, companion = check_calls(conn, ids, file_caller.CLIPS, said)
    assert resident >= 2 and companion >= 2, "at least 2 turns per speaker over the whole run"
    assert requests, "the brain was never asked"
    assert len(requests) <= 3 * recording["brain_requests"], "the replay asked far more than the live run"


def tiny_recording():
    """One clip, made here: she is heard once, near the end, and the brain says SAID."""
    clip = file_caller.CLIPS[0]
    saved = json.loads(SAVED.read_text())["results"]["channels"][0]["alternatives"][0]["words"]
    inside = [w for w in saved if clip["start"] <= w["start"] and w["end"] <= clip["end"]]
    text = " ".join(w["punctuated_word"] for w in inside)
    return {"clips": [{"file": clip["file"], "stream": [[clip["end"] - clip["start"] + 0.3, text]],
                       "brain": [{"user": text, "said": SAID}]}]}, text


def test_one_clip_is_played_answered_and_saved_whatever_the_recording_holds(conn, offline, monkeypatch):
    require_golden(SAVED)
    recording, text = tiny_recording()
    clips = file_caller.CLIPS[:1]

    ids, requests = play(conn, monkeypatch, recording, clips)

    assert check_calls(conn, ids, clips, {SAID}) == (1, 1)
    (_, (mine, hers)), = saved_calls(conn, ids)
    assert hers["text"] == SAID
    assert requests and set(requests) <= {text}, "the brain was asked about something she did not say"


def test_a_brain_that_fails_saves_no_call(conn, offline, monkeypatch):
    require_golden(SAVED)
    recording, _ = tiny_recording()
    monkeypatch.setattr(pipeline, "BRAIN_URL", "http://127.0.0.1:9/openai/v1")  # nothing listens
    ids = file_caller.play_clips(conn, RESIDENT, clips=file_caller.CLIPS[:1],
                                 ears=file_caller.replay_ears(recording),
                                 stt_key_name=STT, brain_key_name=BRAIN)
    assert ids == [], "the fallback was saved as the companion's answer"
