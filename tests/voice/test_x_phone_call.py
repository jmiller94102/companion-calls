"""Twilio phone bridge, all offline: fake phone audio, fake HTTP, no Twilio account, no keys.

voice/testing/phone_call.py puts the companion's voice on a phone call: it asks Twilio's REST
API to place one call, serves the TwiML webhook and accepts Twilio's Media Streams WebSocket,
converting 8 kHz mu-law phone audio to and from the pipeline's 16 kHz PCM with Pipecat's own
TwilioFrameSerializer. These checks pin, with no network and no real credentials:
  - mu-law phone audio round-trips through the serializer: 8 kHz mu-law -> 16 kHz PCM in,
    24 kHz voice PCM -> 8 kHz mu-law out, 20 ms frames, no clipping;
  - a missing Twilio setting fails closed naming only the setting name, never a value, and
    no request is made;
  - call placement builds the right Twilio Calls request against a fake HTTP layer (URL,
    form fields, Basic auth from the environment) and a refusal never echoes the token;
  - /call, /twiml and one full fake call over /ws: the approved opening line is spoken first,
    her voice comes back as Twilio media messages, a barge-in sends "clear", and "stop" or a
    closed socket (caller hung up) stops the pipeline cleanly;
  - nothing is recorded or saved: no CallLog, no voice-consistency tap, no files written."""
import asyncio
import ast
import base64
import inspect
import json
import threading
import time

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pipecat.audio import g711
from pipecat.frames.frames import AudioRawFrame, InputAudioRawFrame

from voice import pipeline
from voice.testing import live_call, phone_call

# Made-up settings: names match .env, values are obviously fake and never real.
FAKE = {
    "TWILIO_ACCOUNT_SID": "AC" + "0" * 32,
    "TWILIO_AUTH_TOKEN": "not-a-real-auth-value",
    "TWILIO_FROM_NUMBER": "+15550100001",
    "TWILIO_TO_NUMBER": "+15550100002",
    "TWILIO_PUBLIC_URL": "https://demo-tunnel.example.test",
}
STREAM_SID = "MZ" + "1" * 32
CALL_SID = "CA" + "2" * 32


def tone(rate, seconds, freq=440.0, amp=0.5):
    """A sine tone as 16-bit little-endian mono PCM, like a voice line would carry."""
    n = int(rate * seconds)
    t = np.arange(n) / rate
    return (amp * 32767 * np.sin(2 * np.pi * freq * t)).astype("<i2").tobytes()


def media_message(pcm8k, chunk="1", timestamp="0"):
    """A Twilio Media Streams 'media' message carrying 8 kHz mu-law audio, base64."""
    return {"event": "media", "streamSid": STREAM_SID,
            "media": {"track": "inbound", "chunk": chunk, "timestamp": timestamp,
                      "payload": base64.b64encode(g711.pcm_to_ulaw(pcm8k)).decode()}}


def start_message():
    return {"event": "start", "sequenceNumber": "1", "streamSid": STREAM_SID,
            "start": {"streamSid": STREAM_SID, "callSid": CALL_SID,
                      "accountSid": FAKE["TWILIO_ACCOUNT_SID"], "tracks": ["inbound"],
                      "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000,
                                      "channels": 1}}}


def best_correlation(samples, reference, max_lag=96):
    """The correlation of `samples` with `reference` at the best small lag: the stream
    resampler adds a few samples of delay, so the same tone sits a little later."""
    a = samples.astype(float)
    b = reference.astype(float)
    best = -1.0
    for lag in range(0, min(max_lag, len(a) // 2)):
        n = min(len(b), len(a) - lag)
        best = max(best, float(np.corrcoef(a[lag:lag + n], b[:n])[0, 1]))
    return best


def _wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.02)
    return predicate()


def test_mulaw_phone_audio_round_trips_through_the_serializer():
    async def go():
        serializer = await phone_call.prepare_serializer(
            phone_call.make_serializer(STREAM_SID))
        # Phone -> companion: 20 ms of 8 kHz mu-law becomes 20 ms of 16 kHz PCM.
        pcm8 = tone(8000, 0.02)
        frame = await serializer.deserialize(json.dumps(media_message(pcm8)))
        assert isinstance(frame, InputAudioRawFrame)
        assert (frame.sample_rate, frame.num_channels) == (phone_call.RATE, 1)
        heard = np.frombuffer(frame.audio, dtype="<i2")
        assert len(heard) == 320, "20 ms at 16 kHz is 320 samples"
        assert int(np.abs(heard).max()) <= 32767, "no clipping on the way in"
        ref16 = np.frombuffer(tone(16000, 0.02), dtype="<i2")
        assert best_correlation(heard, ref16) > 0.9

        # Companion -> phone: 20 ms of 24 kHz voice PCM becomes 20 ms of 8 kHz mu-law.
        voice = tone(24000, 0.02, freq=520.0)
        out = await serializer.serialize(
            AudioRawFrame(audio=voice, sample_rate=24000, num_channels=1))
        message = json.loads(out)
        assert message["event"] == "media" and message["streamSid"] == STREAM_SID
        sent = base64.b64decode(message["media"]["payload"])
        assert len(sent) == 160, "20 ms at 8 kHz is 160 mu-law bytes"
        back = np.frombuffer(g711.ulaw_to_pcm(sent), dtype="<i2")
        assert int(np.abs(back).max()) <= 32767
        ref8 = np.frombuffer(tone(8000, 0.02, freq=520.0), dtype="<i2")
        assert best_correlation(back, ref8) > 0.95

        # A near-full-scale voice is never clipped: mu-law peaks just under 32767.
        loud = tone(24000, 0.02, amp=0.99)
        loud_message = json.loads(await serializer.serialize(
            AudioRawFrame(audio=loud, sample_rate=24000, num_channels=1)))
        loud_back = np.frombuffer(
            g711.ulaw_to_pcm(base64.b64decode(loud_message["media"]["payload"])), dtype="<i2")
        assert 30000 <= int(np.abs(loud_back).max()) <= 32767

    asyncio.run(go())


def test_missing_settings_fail_closed_naming_only_the_names():
    with pytest.raises(phone_call.MissingSettings) as caught:
        phone_call.require_settings(environ={})
    text = str(caught.value)
    for name in phone_call.SETTING_NAMES:
        assert name in text
    partial = {"TWILIO_ACCOUNT_SID": FAKE["TWILIO_ACCOUNT_SID"],
               "TWILIO_AUTH_TOKEN": FAKE["TWILIO_AUTH_TOKEN"],
               "TWILIO_FROM_NUMBER": "   "}  # blank counts as missing
    with pytest.raises(phone_call.MissingSettings) as caught:
        phone_call.require_settings(environ=partial)
    text = str(caught.value)
    assert "TWILIO_FROM_NUMBER" in text and "TWILIO_TO_NUMBER" in text
    assert "TWILIO_ACCOUNT_SID" not in text and "TWILIO_AUTH_TOKEN" not in text
    assert FAKE["TWILIO_AUTH_TOKEN"] not in text and FAKE["TWILIO_ACCOUNT_SID"] not in text


def test_place_call_with_missing_settings_makes_no_request():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"sid": CALL_SID})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(phone_call.MissingSettings) as caught:
                await phone_call.place_call(client=client, environ={"TWILIO_ACCOUNT_SID": "x"})
        return str(caught.value)

    message = asyncio.run(go())
    assert seen == [], "Twilio must not be asked to call when a setting is missing"
    assert "TWILIO_AUTH_TOKEN" in message and FAKE["TWILIO_AUTH_TOKEN"] not in message


def test_place_call_builds_the_twilio_calls_request():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"sid": CALL_SID, "status": "queued"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await phone_call.place_call(client=client, environ=FAKE)

    assert asyncio.run(go()) == CALL_SID
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == (
        "https://api.twilio.com/2010-04-01/Accounts/"
        f"{FAKE['TWILIO_ACCOUNT_SID']}/Calls.json")
    form = dict(httpx.QueryParams(request.content.decode()))
    assert form == {"To": FAKE["TWILIO_TO_NUMBER"], "From": FAKE["TWILIO_FROM_NUMBER"],
                    "Url": "https://demo-tunnel.example.test/twiml", "Method": "POST"}
    pair = f"{FAKE['TWILIO_ACCOUNT_SID']}:{FAKE['TWILIO_AUTH_TOKEN']}".encode()
    assert request.headers["authorization"] == "Basic " + base64.b64encode(pair).decode()
    assert FAKE["TWILIO_AUTH_TOKEN"] not in str(request.url)


def test_a_refused_call_error_never_echoes_the_auth_token():
    def handler(request):
        return httpx.Response(401, text=f"bad credentials for {FAKE['TWILIO_AUTH_TOKEN']}")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(phone_call.CallFailed) as caught:
                await phone_call.place_call(client=client, environ=FAKE)
        return str(caught.value)

    message = asyncio.run(go())
    assert "HTTP 401" in message and "***" in message
    assert FAKE["TWILIO_AUTH_TOKEN"] not in message


def test_call_route_places_one_call_through_a_fake_http_layer():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"sid": CALL_SID})

    def factory():
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    response = TestClient(phone_call.make_app(environ=FAKE, client_factory=factory)).post("/call")
    assert response.status_code == 200
    assert response.json()["sid"] == CALL_SID
    assert len(seen) == 1
    assert FAKE["TWILIO_AUTH_TOKEN"] not in response.text


def test_call_route_refuses_requests_that_came_through_the_tunnel():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"sid": CALL_SID})

    def factory():
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    client = TestClient(phone_call.make_app(environ=FAKE, client_factory=factory))
    for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
        response = client.post("/call", headers={header: "203.0.113.9"})
        assert response.status_code == 403, header
    assert seen == [], "a request from the public tunnel must never place a call"


def test_call_route_fails_closed_without_settings():
    response = TestClient(phone_call.make_app(environ={})).post("/call")
    assert response.status_code == 400
    error = response.json()["error"]
    assert "TWILIO_AUTH_TOKEN" in error and "TWILIO_TO_NUMBER" in error


def test_twiml_route_connects_the_call_audio_to_our_websocket():
    client = TestClient(phone_call.make_app(environ=FAKE))
    for method in ("get", "post"):
        response = getattr(client, method)("/twiml")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/xml")
        assert ('<Connect><Stream url="wss://demo-tunnel.example.test/ws"/></Connect>'
                in response.text)


def test_the_bridge_records_nothing_by_default():
    """No session saving, no CallLog, no voice-consistency tap: the bridge has no switches for
    them, so a demo call cannot write a recording, transcript or database row."""
    parameters = inspect.signature(phone_call.make_app).parameters
    assert "session_factory" not in parameters and "tap" not in parameters
    source = inspect.getsource(phone_call)
    used = {node.id for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Name)}
    used |= {node.attr for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Attribute)}
    for recorder in ("CallLog", "CallSession", "tts_tap", "Recorder", "wave", "save"):
        assert recorder not in used, f"phone_call.py should not use {recorder}"


def _fake_call_responder(seen):
    """Stands in for pipeline.respond: speaks the opening, listens for Twilio audio until the
    caller hangs up, barges in once, then answers. No provider is called."""
    async def respond(microphone, speaker, **kwargs):
        seen["opening"] = kwargs.get("opening")
        seen["context"] = kwargs.get("companion_context")
        stop = kwargs["stop"]
        on_interrupt = kwargs.get("on_interrupt")
        await speaker(tone(24000, 0.06, freq=330.0), 24000)  # the opening line, first sound
        chunks = []
        async for chunk in microphone:
            chunks.append(chunk)
            if len(chunks) == 1 and on_interrupt is not None:
                on_interrupt()
                await asyncio.sleep(0.02)  # let the "clear" reach the socket before the reply
        seen["chunks"] = chunks
        seen["stopped"] = stop.is_set()
        await speaker(tone(24000, 0.04, freq=520.0), 24000)  # her reply
        return pipeline.Reply(heard="hello there", said="Hi, it's good to hear you.")
    return respond


def test_a_full_fake_call_speaks_first_returns_her_voice_and_stops_cleanly(tmp_path, monkeypatch,
                                                                         capsys):
    monkeypatch.setenv("VOICE_CONSISTENCY_LOG", "1")
    monkeypatch.setenv("VOICE_CONSISTENCY_DIR", str(tmp_path))
    # The pipeline's own listening key is named here with a made-up value (the stand-in
    # responder never uses it): the bridge must never print it.
    monkeypatch.setenv("DEEPGRAM_API_KEY", "not-a-real-deepgram-value")
    seen, finished = {}, []
    app = phone_call.make_app(responder=_fake_call_responder(seen),
                              on_finished=lambda: finished.append(True), environ=FAKE)
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
        ws.send_text(json.dumps(start_message()))
        for i in range(3):
            ws.send_text(json.dumps(media_message(tone(8000, 0.02, freq=300 + 20 * i),
                                                  chunk=str(i + 1))))
        ws.send_text(json.dumps({"event": "stop", "streamSid": STREAM_SID}))
        messages = []
        while True:
            try:
                messages.append(json.loads(ws.receive_text()))
            except Exception:
                break
    assert _wait_for(lambda: finished == [True]), f"on_finished never ran: {finished}"
    assert seen["opening"] == live_call.OPENING == phone_call.OPENING
    assert seen["context"] is not None, "the pipeline gets a load_context-shaped context"
    assert seen["stopped"] is True, "Twilio's stop event set the pipeline's stop event"
    assert len(seen["chunks"]) == 3 and all(len(c) == 640 for c in seen["chunks"]), \
        "each 20 ms of phone audio reached the pipeline as 20 ms of 16 kHz PCM"
    kinds = [m["event"] for m in messages]
    assert kinds[0] == "media", "the companion's opening line is the first sound"
    assert kinds == ["media", "clear", "media"], kinds
    assert all(m.get("streamSid") == STREAM_SID for m in messages if m["event"] == "media")
    opening = base64.b64decode(messages[0]["media"]["payload"])
    assert len(opening) == 480, "60 ms of her voice as 8 kHz mu-law"
    assert list(tmp_path.iterdir()) == [], "no audio or transcript file was written"
    printed = capsys.readouterr()
    assert "not-a-real-deepgram-value" not in printed.out + printed.err
    assert FAKE["TWILIO_AUTH_TOKEN"] not in printed.out + printed.err


def test_hang_up_socket_close_stops_the_pipeline():
    seen, finished, started = {}, [], threading.Event()

    async def respond(microphone, speaker, **kwargs):
        started.set()
        await kwargs["stop"].wait()
        seen["stopped"] = kwargs["stop"].is_set()
        return pipeline.Reply(heard="", said="")

    app = phone_call.make_app(responder=respond, on_finished=lambda: finished.append(True),
                              environ=FAKE)
    with TestClient(app).websocket_connect("/ws") as ws:
        ws.send_text(json.dumps(start_message()))
        assert started.wait(5), "the pipeline never started"
        ws.send_text(json.dumps(media_message(tone(8000, 0.02))))
    assert _wait_for(lambda: finished == [True]), f"on_finished never ran: {finished}"
    assert seen.get("stopped") is True


def test_stop_before_start_ends_without_running_the_pipeline():
    called = []

    async def respond(*args, **kwargs):
        called.append(True)

    app = phone_call.make_app(responder=respond, environ=FAKE)
    with TestClient(app).websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"event": "connected"}))
        ws.send_text(json.dumps({"event": "stop"}))
    assert called == []
