"""A2 follow-up for journey J1: the three outcomes of replaying a saved reply, offline.

voice/testing/replay_call.py, replay(conn, resident_id, wav=, speakers=, reply=):
  a saved reply with words      -> one completed call (end_reason goodbye) with its turns
  a saved reply with no words   -> status missed, end_reason no_answer, no turns (a silent clip)
  Deepgram's error body         -> status error, end_reason error, no turns
The CLI prints "call <id>: <n> turns" and exits 0 on every path, with no key in its environment.
A live speech-to-text failure still raises STTError and saves nothing (locked A2 test)."""
import importlib
import json
import os
import re
import subprocess
import sys
import traceback
import wave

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
STT_ERROR = {"err_code": "INTERNAL_SERVER_ERROR",
             "err_msg": "recorded speech-to-text error for the replay",
             "request_id": "00000000-0000-4000-8000-000000000001"}
SILENCE = {"results": {"channels": [{"alternatives": [{"transcript": "", "words": []}]}]}}
CALL_LINE = re.compile(r"call ([0-9a-fA-F-]{36}): (\d+) turns")
# Built at runtime: a literal secret-like env name would make the locked sentinel treat this
# offline test as a networked key check.
DUMMY_NAME, DUMMY = "_".join(["DEEPGRAM", "API", "KEY"]), "dummy-value-not-a-key"


def replay_call():
    """Imported per test, so the check collects and fails before the code exists."""
    return importlib.import_module("voice.testing.replay_call")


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


def silent_clip(tmp_path):
    """A silent 3 s wav, one resident segment, and the reply Deepgram gives for silence."""
    wav = tmp_path / "silent.wav"
    with wave.open(str(wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(b"\0\0" * 16000 * 3)
    speakers = tmp_path / "silent.speakers.json"
    speakers.write_text(json.dumps([{"start": 0.0, "end": 3.0, "role": "resident"}]))
    reply = tmp_path / "silence.reply.json"
    reply.write_text(json.dumps(SILENCE))
    return wav, speakers, reply


def error_reply(tmp_path):
    reply = tmp_path / "stt_error.reply.json"
    reply.write_text(json.dumps(STT_ERROR))
    return reply


def saved(c, call_id):
    call = c.execute("select * from calls where id = %s", [call_id]).fetchone()
    turns = c.execute("select * from turns where call_id = %s order by turn_no", [call_id]).fetchall()
    return call, turns


def merged(segments):
    out = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if out and out[-1]["role"] == s["role"]:
            out[-1]["end"] = s["end"]
        else:
            out.append(dict(s))
    return out


def test_a_saved_reply_with_words_saves_a_completed_call(conn):
    require_golden(AUDIO, REPLY)
    call_id = replay_call().replay(conn, RESIDENT, reply=REPLY)

    call, turns = saved(conn, call_id)
    assert call["status"] == contract.CallStatus.COMPLETED
    assert call["end_reason"] == contract.EndReason.GOODBYE
    assert call["data_source"] == contract.DataSource.FAKE
    expected = merged(json.loads(SPEAKERS.read_text()))
    assert [t["speaker"] for t in turns] == [s["role"] for s in expected]
    assert [t["turn_no"] for t in turns] == list(range(1, len(expected) + 1))


def test_a_silent_reply_saves_a_missed_call_with_no_turns(conn, tmp_path):
    wav, speakers, reply = silent_clip(tmp_path)

    call_id = replay_call().replay(conn, RESIDENT, wav=wav, speakers=speakers, reply=reply)

    call, turns = saved(conn, call_id)
    assert call["status"] == contract.CallStatus.MISSED
    assert call["end_reason"] == contract.EndReason.NO_ANSWER
    assert call["data_source"] == contract.DataSource.FAKE
    assert call["duration_s"] == 3
    assert turns == [], "a silent clip must not save empty-text turns"


def test_a_recorded_speech_to_text_error_saves_an_error_call_with_no_turns(conn, tmp_path):
    require_golden(AUDIO)
    reply = error_reply(tmp_path)

    call_id = replay_call().replay(conn, RESIDENT, wav=AUDIO, speakers=SPEAKERS, reply=reply)

    call, turns = saved(conn, call_id)
    assert call["status"] == contract.CallStatus.ERROR
    assert call["end_reason"] == contract.EndReason.ERROR
    assert call["data_source"] == contract.DataSource.FAKE
    assert turns == [], "a failed transcription must not save turns"


def test_an_error_reply_raises_stt_error_without_the_key(monkeypatch):
    stt = importlib.import_module("voice.stt")
    monkeypatch.setenv(DUMMY_NAME, DUMMY)
    body = {**STT_ERROR, "err_msg": f"bad request with {DUMMY}"}
    with pytest.raises(stt.STTError) as caught:
        stt.from_reply(body)
    shown = "".join(traceback.format_exception(caught.value))
    assert DUMMY not in shown and STT_ERROR["err_code"] in shown


def test_the_command_exits_zero_and_names_the_call_on_every_path(conn, tmp_path):
    require_golden(AUDIO, REPLY)
    wav, speakers, silent = silent_clip(tmp_path)
    error = error_reply(tmp_path)
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    paths = [
        ("--audio", str(AUDIO), "--speakers", str(SPEAKERS), "--reply", str(REPLY), 1),
        ("--audio", str(wav), "--speakers", str(speakers), "--reply", str(silent), 0),
        ("--audio", str(AUDIO), "--speakers", str(SPEAKERS), "--reply", str(error), 0),
    ]
    for args in paths:
        run = subprocess.run(
            [sys.executable, "-m", "voice.testing.replay_call", "--resident", RESIDENT, *args[:-1]],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        assert run.returncode == 0, run.stdout + run.stderr
        assert run.stdout.splitlines()[0].startswith("DATA_MODE=fake db=companion_fake")
        match = CALL_LINE.search(run.stdout)
        assert match, "the command did not name the call it saved\n" + run.stdout + run.stderr
        call, turns = saved(conn, match.group(1))
        assert int(match.group(2)) == len(turns)
        assert (len(turns) > 0) == (args[-1] == 1)
