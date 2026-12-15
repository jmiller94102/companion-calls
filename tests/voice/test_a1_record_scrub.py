"""A1: tests/voice/record_a1.py sends the Deepgram key and must never print it.

Each test runs record_a1.main() on a tmp copy of its folders, so no real recording is touched.
The offline tests replace the network and plant fake keys. The live test sends 0.1 s of silence,
so tests/infra/test_secrets_sentinel.py can run the script's real request with no network."""
import io
import json
import os
import pathlib
import traceback
import wave

import httpx
import pytest

from tests.voice import record_a1

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLANTED = "planted-dummy-deepgram-value"
OTHER = "planted-dummy-other-value"


def silent_clip(tmp_path, monkeypatch):
    """Points the script at a tmp tree holding one silent clip. Returns where it records."""
    audio = io.BytesIO()
    with wave.open(audio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(3200))
    (tmp_path / "fixtures/golden/scripts").mkdir(parents=True)
    (tmp_path / "tests/voice").mkdir(parents=True)
    (tmp_path / "fixtures/golden/silence.wav").write_bytes(audio.getvalue())
    (tmp_path / "fixtures/golden/scripts/fallback.json").write_text(
        json.dumps({"clips": [{"file": "silence.wav"}]}))
    monkeypatch.setattr(record_a1, "ROOT", tmp_path)
    monkeypatch.setattr(record_a1, "assert_data_mode", lambda: None)  # no database needed here
    return tmp_path / "tests/voice/recorded"


def fail_with(message, tmp_path, monkeypatch):
    """Runs the script while the network raises `message`. Returns what would be printed."""
    out, sent = silent_clip(tmp_path, monkeypatch), []

    def handler(request):
        sent.append(request.headers["Authorization"])
        raise httpx.ConnectError(message)

    def post(url, **kwargs):
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return client.post(url, **kwargs)

    monkeypatch.setattr(httpx, "post", post)
    # The spaces check that the value is stripped before it is sent and before it is scrubbed.
    monkeypatch.setenv("DEEPGRAM_API_KEY", f"  {PLANTED}  ")
    monkeypatch.setenv("OTHER_API_KEY", OTHER)
    with pytest.raises(SystemExit) as caught:
        record_a1.main()
    assert sent == [f"Token {PLANTED}"], "the script did not send the planted key"
    assert list(out.iterdir()) == [], "a failed request was recorded"
    return str(caught.value), "".join(traceback.format_exception(caught.value))


def test_every_key_in_an_error_is_scrubbed(tmp_path, monkeypatch):
    message, shown = fail_with(f"sent Token {PLANTED} and {OTHER}", tmp_path, monkeypatch)
    assert message == "Deepgram: sent Token *** and ***"
    assert PLANTED not in shown and OTHER not in shown, "the original error is still attached"


def test_scrubbing_comes_before_the_cut(tmp_path, monkeypatch):
    message, _ = fail_with("x" * 290 + PLANTED, tmp_path, monkeypatch)
    assert message == "Deepgram: " + "x" * 290 + "***"


@pytest.mark.live
def test_live_recording_of_silence(tmp_path, monkeypatch, capsys):
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    present = bool(os.environ.get("DEEPGRAM_API_KEY", "").strip())
    assert present, "DEEPGRAM_API_KEY is empty: paste the TEST key into .env"
    out = silent_clip(tmp_path, monkeypatch)
    failure = None
    try:
        record_a1.main()
    except SystemExit as e:
        failure = str(e)
    assert failure is None, failure
    assert capsys.readouterr().out == "recorded a1_silence.json\n"
    assert json.loads((out / "a1_silence.json").read_text())["response"]["results"]
