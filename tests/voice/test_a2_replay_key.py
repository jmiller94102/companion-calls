"""voice/testing/replay_call.py sends audio with DEEPGRAM_API_KEY: it never prints the key.

tests/infra/test_secrets_sentinel.py runs this file with planted keys and the network refused."""
import importlib
import json
import os
import traceback
import wave

import httpx
import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url

RESIDENT = fid("a001")
DUMMY = "dummy-value-not-a-key"


def one_second_call(tmp_path):
    wav, speakers = tmp_path / "call.wav", tmp_path / "speakers.json"
    with wave.open(str(wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        out.writeframes(b"\0\0" * 8000)
    speakers.write_text(json.dumps([{"start": 0.0, "end": 1.0, "role": "resident"}]))
    return wav, speakers


def test_a_refused_key_is_not_shown(tmp_path, monkeypatch):
    monkeypatch.setenv("DEEPGRAM_API_KEY", DUMMY)
    module = importlib.import_module("voice.testing.replay_call")
    wav, speakers = one_second_call(tmp_path)
    rejects = httpx.MockTransport(
        lambda request: httpx.Response(401, text=f"bad credentials {request.headers['Authorization']}"))
    with contract.connect(seeded_url()) as conn:
        with pytest.raises(importlib.import_module("voice.stt").STTError) as caught:
            module.replay(conn, RESIDENT, wav=wav, speakers=speakers, transport=rejects)
    assert DUMMY not in "".join(traceback.format_exception(caught.value))


@pytest.mark.live
def test_live_replay_saves_the_call(tmp_path):
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    present = bool(os.environ.get("DEEPGRAM_API_KEY", "").strip())
    assert present, "DEEPGRAM_API_KEY is empty: paste the TEST key into .env"
    module = importlib.import_module("voice.testing.replay_call")
    stt = importlib.import_module("voice.stt")
    wav, speakers = one_second_call(tmp_path)
    failure = None
    with contract.connect(seeded_url(), autocommit=True) as conn:
        try:
            call_id = module.replay(conn, RESIDENT, wav=wav, speakers=speakers)
        except stt.STTError as e:
            failure = str(e)
        assert failure is None, failure
        speakers_saved = [r["speaker"] for r in conn.execute(
            "select speaker from turns where call_id = %s", [call_id]).fetchall()]
        conn.execute("delete from calls where id = %s", [call_id])
    assert speakers_saved == ["resident"]
