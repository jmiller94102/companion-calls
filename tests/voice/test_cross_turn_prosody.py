"""Cross-turn prosody continuity for the ElevenLabs voice (new check, offline, no network).

ELEVENLABS_CROSS_TURN=1 makes each reply's ElevenLabs context init carry the previous reply's
tail as `previous_text` (request stitching), so the model keeps reading in the same voice
across turns instead of restarting at every reply. These checks pin:
  - the second turn's context init carries the first reply's text as previous_text, next to
    the voice settings that still come from .env;
  - the carry-over is bounded (CROSS_TURN_MAX_CHARS), trimmed at a word boundary, and a new
    service (a new call) starts with nothing carried over; an interrupted reply is not carried;
  - with ELEVENLABS_CROSS_TURN unset the plain ElevenLabsTTSService is built and no
    previous_text is sent (today's behaviour stays the default);
  - thinking clips are requested with the same voice settings and their cache stamp includes
    them, so clips made with other settings are not reused."""
import asyncio
import json

import pytest

from voice.providers import ELEVENLABS_KEY_NAME as ELEVENLABS_KEY  # the key's name, never its value


class FakeKokoro:
    class Settings:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def send(self, message):
        self.sent.append(json.loads(message))


def clean_env(monkeypatch):
    for name in ("STT_PROVIDER", "TTS_PROVIDER", "ELEVENLABS_TTS_MODEL", "ELEVENLABS_VOICE_ID",
                 "ELEVENLABS_SPEED", "ELEVENLABS_STABILITY", "ELEVENLABS_SIMILARITY",
                 "ELEVENLABS_STYLE", "ELEVENLABS_CROSS_TURN", "ELEVENLABS_PAIR_OPENERS",
                 "ELEVENLABS_PAUSE_STYLE", "DEEPGRAM_MODEL", "STT_LANGUAGE",
                 "STT_LANGUAGE_HINT", ELEVENLABS_KEY):
        monkeypatch.delenv(name, raising=False)


def elevenlabs_env(monkeypatch, **extra):
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    monkeypatch.setenv("ELEVENLABS_STABILITY", "0.60")
    monkeypatch.setenv("ELEVENLABS_STYLE", "0")
    monkeypatch.setenv("ELEVENLABS_SIMILARITY", "0.75")
    monkeypatch.setenv("ELEVENLABS_SPEED", "0.90")
    for name, value in extra.items():
        monkeypatch.setenv(name, value)


def make(monkeypatch, **extra):
    from voice import providers
    elevenlabs_env(monkeypatch, **extra)
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    ws = FakeWebSocket()
    tts._websocket = ws
    tts._get_websocket = lambda: ws
    return tts, ws


def speak_turn(tts, context_id, sentences, complete=True):
    """One reply on the service: open the context, send each sentence, finish (or interrupt)."""
    async def run():
        await tts._send_context_init(context_id)
        for sentence in sentences:
            await tts._send_text(sentence, context_id)
        tts._turn_context_id = context_id
        if complete:
            await tts.on_turn_context_completed()
        else:
            await tts.on_audio_context_interrupted(context_id)
            tts._turn_context_id = None
    asyncio.run(run())


def inits(ws):
    return [m for m in ws.sent if m.get("text") == " " and "context_id" in m]


def test_previous_reply_is_carried_as_previous_text_on_the_next_turn(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    tts, ws = make(monkeypatch, ELEVENLABS_CROSS_TURN="1")
    assert isinstance(tts, ElevenLabsTTSService)
    assert type(tts).__name__ == "_StitchedElevenLabsTTS"
    speak_turn(tts, "ctx1", ["Hello there.", "How are you today?"])
    speak_turn(tts, "ctx2", ["I'm glad to hear it."])
    first, second = inits(ws)
    assert "previous_text" not in first
    assert second["previous_text"] == "Hello there. How are you today?"
    # the voice settings still come from .env and travel with both context inits
    expected = {"stability": 0.60, "style": 0.0, "similarity_boost": 0.75, "speed": 0.90}
    assert first["voice_settings"] == expected and second["voice_settings"] == expected
    # the first context was closed at its turn's end (Pipecat's own behaviour, still there)
    assert {"context_id": "ctx1", "close_context": True} in ws.sent


def test_carry_over_is_bounded_and_a_new_call_starts_clean(monkeypatch):
    from voice import providers
    tts, ws = make(monkeypatch, ELEVENLABS_CROSS_TURN="1")
    sentences = [f"Sentence number {i} is here to make the reply long." for i in range(20)]
    speak_turn(tts, "ctx1", sentences)
    speak_turn(tts, "ctx2", ["Short one."])
    previous = inits(ws)[1]["previous_text"]
    assert len(previous) <= providers.CROSS_TURN_MAX_CHARS
    reply = " ".join(sentences)
    assert reply.endswith(previous)  # the tail, not the start
    assert reply[-len(previous) - 1] == " "  # trimmed at a word boundary
    # a new service (a new call) carries nothing
    fresh, fresh_ws = make(monkeypatch, ELEVENLABS_CROSS_TURN="1")
    speak_turn(fresh, "ctxA", ["First reply of a new call."])
    assert "previous_text" not in inits(fresh_ws)[0]


def test_an_interrupted_reply_is_not_carried_over(monkeypatch):
    tts, ws = make(monkeypatch, ELEVENLABS_CROSS_TURN="1")
    speak_turn(tts, "ctx1", ["The first reply."])
    speak_turn(tts, "ctx2", ["This one gets cut off."], complete=False)
    speak_turn(tts, "ctx3", ["The next reply."])
    third = inits(ws)[2]
    assert third["previous_text"] == "The first reply."


def test_cross_turn_off_keeps_todays_plain_service(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    tts, ws = make(monkeypatch)
    assert type(tts) is ElevenLabsTTSService
    speak_turn(tts, "ctx1", ["Hello there."])
    speak_turn(tts, "ctx2", ["And again."])
    assert all("previous_text" not in m for m in inits(ws))
    for value in ("0", "off", "false", "no"):
        tts, ws = make(monkeypatch, ELEVENLABS_CROSS_TURN=value)
        assert type(tts) is ElevenLabsTTSService


def test_thinking_clips_use_the_reply_voice_settings_and_their_stamp(monkeypatch, tmp_path):
    from voice import providers
    elevenlabs_env(monkeypatch)
    cache = tmp_path / "thinking_clips.json"
    monkeypatch.setattr(providers, "THINKING_CACHE", cache)
    seen = []

    class Response:
        status_code = 200
        content = b"\x01\x02" * 4000

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, params=None, headers=None, json=None):
            seen.append(json)
            return Response()

    monkeypatch.setattr(providers.httpx, "AsyncClient", Client)
    clips = asyncio.run(providers.thinking_clips())
    assert len(clips) == len(providers.THINKING_LINES)
    expected = {"stability": 0.60, "style": 0.0, "similarity_boost": 0.75, "speed": 0.90}
    assert all(payload.get("voice_settings") == expected for payload in seen)
    assert "stability=0.6" in cache.read_text() and "speed=0.9" in cache.read_text()
    # same settings again: served from the cache, no new request
    before = len(seen)
    asyncio.run(providers.thinking_clips())
    assert len(seen) == before
    # a different setting misses the old clips and asks again with the new setting
    monkeypatch.setenv("ELEVENLABS_SPEED", "0.85")
    asyncio.run(providers.thinking_clips())
    assert len(seen) == before + len(providers.THINKING_LINES)
    assert all(payload["voice_settings"]["speed"] == 0.85 for payload in seen[before:])
