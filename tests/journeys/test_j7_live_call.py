"""Journey J7: talking to the companion from the browser (docs/features/J7.md).

The browser runner voice/testing/live_call.py serves a page on 127.0.0.1 that captures the
microphone and streams 16 kHz mono 16-bit PCM over /ws; the companion's audio comes back over
the same socket. Offline: pipeline.respond is replaced by a fake that awaits one chunk, speaks
one reply and returns; no key, no network, no credit."""
import struct

import pytest
from fastapi.testclient import TestClient

from voice import pipeline
from voice.testing import live_call


@pytest.fixture
def client():
    return TestClient(live_call.make_app())


def test_page(client):
    """GET / serves the microphone page on 127.0.0.1."""
    response = client.get("/")
    assert response.status_code == 200
    text = response.text
    assert "Companion live call" in text and "Start call" in text and "/ws" in text


def test_call(client, monkeypatch):
    """A 320-byte PCM chunk on /ws reaches pipeline.respond and a reply audio frame comes back."""
    seen = {}

    async def fake_respond(microphone, speaker, **kwargs):
        chunk = await microphone().__anext__()
        seen["chunk"] = chunk
        seen["context"] = kwargs.get("companion_context")
        await speaker(b"\x00\x00" * 80, 24000)
        return pipeline.Reply(heard="hello", said="Hello there.")

    monkeypatch.setattr(pipeline, "respond", fake_respond)
    pcm = bytes(range(256)) * 1 + b"\x00" * 64  # 320 bytes
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(pcm)
        frame = ws.receive_bytes()
        assert struct.unpack("<I", frame[:4])[0] == 24000, "the first 4 bytes are the sample rate"
        assert frame[4:] == b"\x00\x00" * 80, "the companion's audio follows the sample rate"
        ws.send_text("end")
    assert seen["chunk"] == pcm, "the browser's chunk reached pipeline.respond unchanged"
    assert seen["context"] is not None and "companion" in seen["context"]


def test_stop(client, monkeypatch):
    """Sending 'end' sets stop and ends the call; the socket closes and respond returns."""
    state = {"chunks": 0, "stopped": False}

    async def fake_respond(microphone, speaker, **kwargs):
        stop = kwargs.get("stop")
        async for chunk in microphone():
            state["chunks"] += 1
            if stop is not None and stop.is_set():
                break
        state["stopped"] = stop is not None and stop.is_set()
        return pipeline.Reply(heard="", said="")

    monkeypatch.setattr(pipeline, "respond", fake_respond)
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\x00\x00" * 160)
        ws.send_text("end")
        with pytest.raises(Exception):
            ws.receive_bytes()
    assert state["stopped"], "stop was set when the browser sent 'end'"
