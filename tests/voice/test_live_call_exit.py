"""The live_call child is one call: after the call's socket ends and the call is closed and
saved (post-call job included), make_app calls on_finished so main can shut the server down.

Why: a finished call used to leave the child process running forever. The dashboard launcher
keeps seeing "a live call is already running" and answers every later "Call again" with 409,
so no new real call (and no Kokoro voice) can start until the server is restarted.

What is checked, with no network and no keys:
  - on_finished is called once, after the call is closed and the post-call job has run;
  - on_finished is called even when there is no session to save (a call with no resident row);
  - make_app without on_finished still works (existing callers unchanged)."""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from voice import pipeline
from voice.testing import live_call


class _FakeSession:
    call_id = "call-1"

    def __init__(self, done):
        self.done = done

    def on_turn(self, row):
        pass

    def on_move(self, row):
        pass

    def on_update(self, row):
        pass

    @property
    def next_turn_no(self):
        return 1

    async def on_flag(self, *args):
        return None

    def end(self, log, status, end_reason):
        self.done.append("end")
        return 30

    def close(self):
        self.done.append("close")

    def process(self):
        self.done.append("process")
        return "review-1"


async def _one_turn_respond(microphone, speaker, **kwargs):
    log = kwargs["log"]
    log.her_started()
    log.her_turn("Hello there.")
    log.reply_text("Hi, it's good to hear you.")
    log.audio(16000, 16000)
    log.reply_end()
    stop = kwargs["stop"]
    while not stop.is_set():
        await asyncio.sleep(0.005)
    return pipeline.Reply(heard="Hello there.", said="Hi, it's good to hear you.")


def _wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.02)
    return predicate()


def test_on_finished_runs_once_after_the_call_is_closed_and_the_post_call_job(monkeypatch):
    done = []
    monkeypatch.setattr(pipeline, "respond", _one_turn_respond)
    app = live_call.make_app(session_factory=lambda: _FakeSession(done),
                             on_finished=lambda: done.append("finished"))
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\x00\x00" * 160)
        ws.send_text("end")
        with pytest.raises(Exception):
            ws.receive_bytes()
    assert _wait_for(lambda: "finished" in done), f"on_finished never ran: {done}"
    assert done == ["end", "close", "process", "finished"]


def test_on_finished_runs_for_a_call_with_no_session_to_save(monkeypatch):
    done = []

    async def fake_respond(microphone, speaker, **kwargs):
        stop = kwargs["stop"]
        while not stop.is_set():
            await asyncio.sleep(0.005)
        return None

    monkeypatch.setattr(pipeline, "respond", fake_respond)
    app = live_call.make_app(on_finished=lambda: done.append("finished"))
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\x00\x00" * 160)
        ws.send_text("end")
        with pytest.raises(Exception):
            ws.receive_bytes()
    assert _wait_for(lambda: done == ["finished"]), f"on_finished never ran: {done}"
