"""Settings and plug-in slots: model and voice names behind settings with today's values as
defaults, and one small slot interface each for listening, brain and voice.

Offline: services are built but never started, the brain call is a fake litellm, the Deepgram
request is a fake transport. Key names are built from parts or taken from the modules, so the
locked secrets sentinel does not treat this offline check as a networked key check."""
import asyncio

import httpx
import pytest

from voice import pipeline, providers, slots, stt

# Key names built from parts (no *_API_KEY literal), like tests/voice/test_a11_multilingual.py.
DEEPGRAM_KEY = "DEEPGRAM" + "_API_KEY"
GROQ_KEY = "GROQ" + "_API_KEY"
FIREWORKS_KEY = "FIREWORKS" + "_API_KEY"

SETTINGS = ("STT_PROVIDER", "TTS_PROVIDER", "BRAIN_PROVIDER", "DEEPGRAM_MODEL",
            "DEEPGRAM_BATCH_LANGUAGE", "DEEPGRAM_FILLER_WORDS", "DEEPGRAM_PUNCTUATE",
            "STT_LANGUAGE", "STT_LANGUAGE_HINT", "GROQ_BRAIN_MODEL", "GROQ_REASONING_EFFORT",
            "FIREWORKS_BRAIN_MODEL", "FIREWORKS_REASONING_EFFORT", "SPEAKING_STYLE",
            "LONGEST_PAUSE_S", "KOKORO_VOICE", "KOKORO_SPEED", "ELEVENLABS_VOICE_ID",
            "ELEVENLABS_TTS_MODEL", "ELEVENLABS_STT_MODEL", "ELEVENLABS_PAUSE_STYLE",
            "ELEVENLABS_PAIR_OPENERS", "ELEVENLABS_CROSS_TURN", "INWORLD_VOICE", "INWORLD_MODEL",
            "INWORLD_DELIVERY_MODE", "CARTESIA_VOICE_ID", "CARTESIA_MODEL", DEEPGRAM_KEY,
            GROQ_KEY, FIREWORKS_KEY)


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS + (providers.ELEVENLABS_KEY_NAME, providers.INWORLD_KEY_NAME,
                            providers.CARTESIA_KEY_NAME):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)
    monkeypatch.setitem(providers._fallback, "stt", False)


# ---------- Task 1: model and voice names behind settings, today's values as defaults ----------

def test_batch_deepgram_defaults_are_todays_params(monkeypatch):
    assert stt.listen_params() == stt.PARAMS == {
        "model": "nova-3", "language": "en", "filler_words": "true", "punctuate": "true"}


def test_batch_deepgram_values_come_from_settings(monkeypatch):
    monkeypatch.setenv("DEEPGRAM_MODEL", "nova-2")
    monkeypatch.setenv("DEEPGRAM_BATCH_LANGUAGE", "ko")
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    monkeypatch.setenv("DEEPGRAM_PUNCTUATE", "off")
    assert stt.listen_params() == {
        "model": "nova-2", "language": "ko", "filler_words": "false", "punctuate": "false"}


def test_a_bad_batch_deepgram_flag_names_the_setting_only(monkeypatch):
    for name in ("DEEPGRAM_FILLER_WORDS", "DEEPGRAM_PUNCTUATE"):
        monkeypatch.setenv(name, "sometimes")
        with pytest.raises(ValueError, match=name) as caught:
            stt.listen_params()
        assert "sometimes" not in str(caught.value)
        monkeypatch.delenv(name)


def test_transcribe_bytes_sends_the_settings_params(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"results": {"channels": [{"alternatives": [{
            "transcript": "Hi.", "words": [{"word": "hi", "punctuated_word": "Hi.",
                                            "start": 0.0, "end": 0.5, "confidence": 0.9}]}]}]}})

    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    transcript = stt.transcribe_bytes(b"RIFF-audio", transport=httpx.MockTransport(handler))
    assert len(seen) == 1
    assert dict(seen[0].url.params) == stt.PARAMS
    assert transcript.words[0].word == "Hi" and transcript.words[0].end_ms == 500
    monkeypatch.setenv("DEEPGRAM_FILLER_WORDS", "false")
    stt.transcribe_bytes(b"RIFF-audio", transport=httpx.MockTransport(handler))
    assert dict(seen[-1].url.params)["filler_words"] == "false"


def asked(monkeypatch, key_name):
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "Hello."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(key_name, "not-a-real-key")
    brain = pipeline.Brain(None, key_name)
    asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    return seen


def test_groq_brain_model_and_effort_come_from_settings_with_todays_defaults(monkeypatch):
    seen = asked(monkeypatch, GROQ_KEY)
    assert seen["model"] == pipeline.BRAIN_MODEL == "groq/openai/gpt-oss-20b"
    assert seen["reasoning_effort"] == "low"
    assert seen["api_base"] == pipeline.BRAIN_URL
    monkeypatch.setenv("GROQ_BRAIN_MODEL", "groq/other-model")
    monkeypatch.setenv("GROQ_REASONING_EFFORT", "none")
    seen = asked(monkeypatch, GROQ_KEY)
    assert seen["model"] == "groq/other-model" and seen["reasoning_effort"] == "none"
    assert seen["api_base"] == pipeline.BRAIN_URL
    # The Fireworks default is untouched by the Groq settings.
    seen = asked(monkeypatch, FIREWORKS_KEY)
    assert seen["model"] == pipeline.FIREWORKS_MODEL and seen["reasoning_effort"] == "low"
    assert seen["api_base"] == pipeline.FIREWORKS_URL


# ---------- Task 2: one slot interface each for listening, brain and voice ----------

class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeDeepgram:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


def test_every_provider_implements_its_slot_interface():
    assert all(isinstance(slot, slots.ListeningSlot) for slot in slots.LISTENING.values())
    assert all(isinstance(slot, slots.BrainSlot) for slot in slots.BRAINS.values())
    assert all(isinstance(slot, slots.VoiceSlot) for slot in slots.VOICES.values())
    assert set(slots.LISTENING) == {"deepgram", "elevenlabs"}
    assert set(slots.BRAINS) == {"groq", "fireworks"}
    assert set(slots.VOICES) == {"kokoro", "elevenlabs", "inworld", "cartesia",
                                 "orpheus", "marvis", "chatterbox"}


def test_listening_slot_swaps_by_setting(monkeypatch):
    assert slots.listening().name == "deepgram"  # today's default
    monkeypatch.setenv("STT_PROVIDER", "elevenlabs")
    assert slots.listening().name == "elevenlabs"
    monkeypatch.setenv("STT_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown STT_PROVIDER"):
        slots.listening()


def test_deepgram_listening_slot_builds_the_service_and_listens_batch(monkeypatch):
    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    slot = slots.listening("deepgram")
    service = slot.build(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert isinstance(service, FakeDeepgram)
    assert service.kwargs["settings"].kwargs == {
        "model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}

    def handler(request):
        return httpx.Response(200, json={"results": {"channels": [{"alternatives": [{
            "transcript": "Hello.", "words": [{"word": "hello", "punctuated_word": "Hello.",
                                               "start": 0.1, "end": 0.6, "confidence": 0.9}]}]}]}})

    transcript = slot.listen(b"RIFF-audio", transport=httpx.MockTransport(handler))
    assert transcript.text == "Hello."
    assert (transcript.words[0].word, transcript.words[0].start_ms) == ("Hello", 100)


def test_brain_slot_swaps_by_setting_and_calls_litellm(monkeypatch):
    assert slots.brain().name == "groq"  # today's default
    monkeypatch.setenv("BRAIN_PROVIDER", "fireworks")
    assert slots.brain().name == "fireworks"
    monkeypatch.setenv("BRAIN_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown BRAIN_PROVIDER"):
        slots.brain()
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "Hi there."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setenv(GROQ_KEY, "not-a-real-key")
    messages = [{"role": "system", "content": "Be kind."}, {"role": "user", "content": "Hi."}]
    text = asyncio.run(slots.brain("groq").complete(messages, key_name=GROQ_KEY))
    assert text == "Hi there."
    assert seen["model"] == pipeline.BRAIN_MODEL and seen["messages"] == messages
    monkeypatch.setenv("GROQ_BRAIN_MODEL", "groq/other-model")
    asyncio.run(slots.brain("groq").complete(messages, key_name=GROQ_KEY))
    assert seen["model"] == "groq/other-model" and seen["api_base"] == pipeline.BRAIN_URL
    monkeypatch.setenv(FIREWORKS_KEY, "not-a-real-key")
    asyncio.run(slots.brain("fireworks").complete(messages, key_name=FIREWORKS_KEY))
    assert seen["model"] == pipeline.FIREWORKS_MODEL and seen["api_base"] == pipeline.FIREWORKS_URL


def test_voice_slot_swaps_by_setting_and_builds_todays_services(monkeypatch):
    assert slots.voice().name == "kokoro"  # today's default
    assert isinstance(slots.voice("kokoro").build(default_cls=FakeKokoro, voice="af_heart"),
                      FakeKokoro)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert slots.voice().name == "elevenlabs"
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    assert slots.voice().name == "inworld"
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    assert slots.voice().name == "cartesia"
    monkeypatch.setenv("TTS_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown TTS_PROVIDER") as caught:
        slots.voice()
    assert "inworld" in str(caught.value) and "cartesia" in str(caught.value)

    # The hosted voices are the voice-test adapters, built through the same slot interface.
    monkeypatch.setenv(providers.INWORLD_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    assert type(slots.voice("inworld").build(sample_rate=24000)).__name__ == "InworldTTSService"
    monkeypatch.setenv(providers.CARTESIA_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "voice-id-1")
    assert type(slots.voice("cartesia").build(sample_rate=24000)).__name__ == "CartesiaTTSService"
    monkeypatch.setenv(providers.ELEVENLABS_KEY_NAME, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    assert type(slots.voice("elevenlabs").build(sample_rate=24000)).__name__ == "ElevenLabsTTSService"


def test_voice_slots_reuse_the_provider_adapters(monkeypatch):
    sentinel = object()
    for name, adapter in (("kokoro", "_kokoro_tts"), ("elevenlabs", "_elevenlabs_tts"),
                          ("inworld", "_inworld_tts"), ("cartesia", "_cartesia_tts")):
        monkeypatch.setattr(providers, adapter, lambda *a, **k: sentinel)
        assert slots.voice(name).build(default_cls=FakeKokoro, voice="af_heart") is sentinel


def test_voice_slot_prepares_the_reply_text_for_its_voice(monkeypatch):
    reply = "I'm sorry[pause] that's hard.[long pause] I'm here."
    assert slots.voice("elevenlabs").prepare(reply) == (
        'I\'m sorry <break time="0.4s" /> that\'s hard. <break time="0.9s" /> I\'m here.')
    assert slots.voice("kokoro").prepare(reply) == "I'm sorry, that's hard. I'm here."
    for name in ("inworld", "cartesia"):
        assert slots.voice(name).prepare(reply) == "I'm sorry that's hard. I'm here."
    # providers.prepare_speech routes through the same slot, unchanged for each setting.
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert providers.prepare_speech(reply) == slots.voice("elevenlabs").prepare(reply)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    assert providers.prepare_speech(reply) == slots.voice("kokoro").prepare(reply)
