"""A2: turns saved in the contract's shape.

voice/testing/replay_call.py:
  replay(conn, resident_id, wav=..., speakers=..., transport=None, key_name=...) -> call id
  python -m voice.testing.replay_call [--reply saved_speech_to_text_reply.json]
The speaker of every turn comes from the speakers file, never from speech-to-text.

Only the network is faked. The recording's test replays the saved Deepgram reply in
fixtures/golden; turn counts and roles are read from the files, so JM's corrections still apply."""
import datetime as dt
import hashlib
import importlib
import json
import re
import subprocess
import sys
import traceback
import uuid
import wave

import httpx
import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url
from tests.voice.test_a3_latency import require_golden

GOLDEN = ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
SPEAKERS = GOLDEN / "sample_call.speakers.json"
REPLY = GOLDEN / "sample_call.deepgram.json"
RESIDENT = fid("a001")
DUMMY_NAME, DUMMY = "A2_DUMMY_KEY", "dummy-value-not-a-key"
RESIDENT_ONLY = ("words", "asr_confidence", "filler_count", "pause_count", "long_pause_count",
                 "reply_delay_ms")


def replay_call():
    """Imported per test, so the check collects and fails before the code exists."""
    return importlib.import_module("voice.testing.replay_call")


@pytest.fixture
def conn(monkeypatch):
    """This session's seeded fake database. Calls added by a test are removed after it."""
    monkeypatch.setenv(DUMMY_NAME, DUMMY)
    with contract.connect(seeded_url(), autocommit=True) as c:
        before = call_ids(c)
        try:
            yield c
        finally:
            for new in call_ids(c) - before:
                c.execute("delete from calls where id = %s", [new])


def call_ids(c):
    return {r["id"] for r in c.execute("select id from calls").fetchall()}


def counts(c):
    return c.execute("select (select count(*) from calls) calls, "
                     "(select count(*) from turns) turns").fetchone()


def serve(body, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json=body)

    return httpx.MockTransport(handler)


def saved(c, call_id):
    call = c.execute("select * from calls where id = %s", [call_id]).fetchone()
    turns = c.execute("select * from turns where call_id = %s order by turn_no", [call_id]).fetchall()
    return call, turns


def validate(table, row):
    """One saved row against db/contract.py."""
    assert set(row) == set(contract.TABLES[table])
    for column, value in row.items():
        enum = contract.ENUM_COLUMNS.get((table, column))
        if enum and value is not None:
            enum(value)
    if table == "turns":
        contract.TurnFinal.model_validate(row)
        for word in row["words"] or []:
            assert set(word) == set(contract.Word.model_fields)
            contract.Word.model_validate(word, strict=True)


def merged(segments):
    """Back-to-back segments of one role are one turn."""
    out = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if out and out[-1]["role"] == s["role"]:
            out[-1]["end"] = s["end"]
        else:
            out.append(dict(s))
    return out


def test_the_whole_recording_is_one_call_with_the_split_turns(conn):
    require_golden(AUDIO, REPLY)
    reply = json.loads(REPLY.read_text())
    expected = merged(json.loads(SPEAKERS.read_text()))
    before, seen = counts(conn), []

    call_id = replay_call().replay(conn, RESIDENT, transport=serve(reply, seen), key_name=DUMMY_NAME)

    assert len(seen) == 1, "one call, one transcription of the whole recording"
    assert hashlib.sha256(seen[0].content).hexdigest() == hashlib.sha256(AUDIO.read_bytes()).hexdigest()
    assert seen[0].url.params["filler_words"] == "true"
    after = counts(conn)
    assert after["calls"] == before["calls"] + 1
    assert after["turns"] == before["turns"] + len(expected)

    call, turns = saved(conn, call_id)
    validate("calls", call)
    assert str(call["resident_id"]) == RESIDENT
    assert call["data_source"] == contract.DataSource.FAKE
    assert call["status"] == contract.CallStatus.COMPLETED
    assert call["end_reason"] == contract.EndReason.GOODBYE
    with wave.open(str(AUDIO)) as audio:
        assert call["duration_s"] == round(audio.getnframes() / audio.getframerate())
    assert call["ended_at"] - call["started_at"] == dt.timedelta(seconds=call["duration_s"])

    assert len(turns) == len(expected)
    assert [t["turn_no"] for t in turns] == list(range(1, len(expected) + 1))
    assert [t["speaker"] for t in turns] == [s["role"] for s in expected]
    assert [(t["started_ms"], t["ended_ms"]) for t in turns] == \
        [(round(s["start"] * 1000), round(s["end"] * 1000)) for s in expected]
    heard = reply["results"]["channels"][0]["alternatives"][0]["words"]
    assert " ".join(t["text"] for t in turns if t["text"]).split() == \
        [w["punctuated_word"] for w in heard], "a word was lost, added or moved"
    for turn in turns:
        validate("turns", turn)
        if turn["speaker"] == contract.Speaker.COMPANION:
            assert [turn[k] for k in RESIDENT_ONLY] == [None] * len(RESIDENT_ONLY)
            continue
        assert len(turn["words"]) == len(turn["text"].split())
        for word in turn["words"]:
            middle = (word["start_ms"] + word["end_ms"]) / 2
            assert turn["started_ms"] - 500 <= middle <= turn["ended_ms"] + 500
    if turns[0]["speaker"] == contract.Speaker.RESIDENT:
        assert turns[0]["reply_delay_ms"] is None


def word(text, start, end, conf=0.9):
    # Every word says speaker 0: the role must come from the speakers file.
    return {"word": re.sub(r"[^a-z]", "", text.lower()), "punctuated_word": text, "start": start,
            "end": end, "confidence": conf, "speaker": 0}


SMALL_WORDS = [
    word("Hello", 0.1, 0.5), word("there.", 0.6, 0.9),
    word("Um,", 1.6, 1.8, 0.5),
    word("I", 2.05, 2.2),                 # gap 250 ms: not a pause
    word("went", 2.451, 2.6),             # gap 251 ms: a pause
    word("home", 4.6, 4.8),               # gap 2000 ms: a pause, not a long one
    word("now.", 6.801, 7.0, 0.8),        # gap 2001 ms: a long pause
    word("Nice.", 8.6, 9.0),
    word("Yes", 9.8, 9.9),                # outside every segment: nearest is hers
    word("okay.", 10.2, 10.4),
]
SMALL_SPEAKERS = [
    {"start": 0.0, "end": 1.0, "role": "companion"},
    {"start": 1.5, "end": 3.0, "role": "resident"},
    {"start": 3.0, "end": 8.0, "role": "resident"},      # back-to-back: one turn
    {"start": 8.5, "end": 9.5, "role": "companion"},
    {"start": 10.0, "end": 11.0, "role": "resident"},
]


def small_call(tmp_path):
    wav, speakers, reply = tmp_path / "call.wav", tmp_path / "speakers.json", tmp_path / "reply.json"
    with wave.open(str(wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        out.writeframes(b"\0\0" * 8000 * 12)
    speakers.write_text(json.dumps(SMALL_SPEAKERS))
    body = {"results": {"channels": [{"alternatives": [
        {"transcript": " ".join(w["punctuated_word"] for w in SMALL_WORDS), "words": SMALL_WORDS}]}]}}
    reply.write_text(json.dumps(body))
    return wav, speakers, reply, body


def test_turn_values_are_computed_from_the_words(conn, tmp_path):
    wav, speakers, _, body = small_call(tmp_path)

    call_id = replay_call().replay(conn, RESIDENT, wav=wav, speakers=speakers,
                                   transport=serve(body), key_name=DUMMY_NAME)

    call, turns = saved(conn, call_id)
    assert call["duration_s"] == 12
    for turn in turns:
        validate("turns", turn)
    assert [(t["turn_no"], t["speaker"], t["text"], t["started_ms"], t["ended_ms"]) for t in turns] == [
        (1, "companion", "Hello there.", 0, 1000),
        (2, "resident", "Um, I went home now.", 1500, 8000),
        (3, "companion", "Nice.", 8500, 9500),
        (4, "resident", "Yes okay.", 10000, 11000),
    ]
    assert [[t[k] for k in RESIDENT_ONLY[2:]] for t in turns] == [
        [None, None, None, None],
        [1, 3, 1, 600],       # fillers, pauses over 250 ms, over 2 s, delay after the companion
        [None, None, None, None],
        [0, 1, 0, 300],
    ]
    assert turns[1]["asr_confidence"] == pytest.approx(0.8)
    assert turns[3]["asr_confidence"] == pytest.approx(0.9)
    assert [(w["word"], w["start_ms"], w["end_ms"], w["filler"]) for w in turns[1]["words"]] == [
        ("Um", 1600, 1800, True), ("I", 2050, 2200, False), ("went", 2451, 2600, False),
        ("home", 4600, 4800, False), ("now", 6801, 7000, False)]
    assert turns[0]["words"] is None and turns[2]["words"] is None
    assert not any(t["interrupted"] or t["private"] for t in turns)


def test_a_speech_to_text_failure_saves_nothing(conn):
    require_golden(AUDIO, REPLY)
    module, before = replay_call(), counts(conn)
    broken = httpx.MockTransport(lambda request: httpx.Response(500, text=request.headers["Authorization"]))
    with pytest.raises(importlib.import_module("voice.stt").STTError) as caught:
        module.replay(conn, RESIDENT, transport=broken, key_name=DUMMY_NAME)
    assert DUMMY not in "".join(traceback.format_exception(caught.value))
    assert counts(conn) == before


def test_an_unknown_resident_is_refused_before_anything_is_sent(conn):
    module, before, seen = replay_call(), counts(conn), []
    with pytest.raises(ValueError):
        module.replay(conn, str(uuid.UUID(int=1)), transport=serve({}, seen), key_name=DUMMY_NAME)
    assert seen == [] and counts(conn) == before


def test_the_command_checks_the_data_mode_then_saves_from_a_saved_reply(conn, tmp_path):
    wav, speakers, reply, _ = small_call(tmp_path)
    before = call_ids(conn)

    run = subprocess.run(
        [sys.executable, "-m", "voice.testing.replay_call", "--audio", str(wav),
         "--speakers", str(speakers), "--reply", str(reply)],
        cwd=ROOT, capture_output=True, text=True, timeout=60)

    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout.splitlines()[0].startswith("DATA_MODE=fake db=companion_fake")
    new = call_ids(conn) - before
    assert len(new) == 1
    call, turns = saved(conn, new.pop())
    assert str(call["id"]) in run.stdout and str(call["resident_id"]) == RESIDENT
    assert [t["speaker"] for t in turns] == ["companion", "resident", "companion", "resident"]
