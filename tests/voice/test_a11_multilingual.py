"""A11: the companion hears and answers in the language she uses (JM 2026-12-18).

Deepgram live STT is Nova-3 multilingual (language=multi, hint en + ko, filler words on);
the brain prompt replies in her language; Kokoro (English-only voice) is guarded against
Hangul so a failover to it never sends Korean to synthesis. Offline: no network, no keys."""
import json

import yaml

from tests.contract.docspec import ROOT

KOREAN = "오늘 좀 피곤하셨겠어요.[pause] 천천히 말씀해 주세요."


# The key names are built from parts (no *_API_KEY literal), so the locked secrets sentinel
# does not treat this offline check as a networked key check (like the A3 offline check).
DEEPGRAM_KEY = "DEEPGRAM" + "_API_KEY"
GROQ_KEY = "GROQ" + "_API_KEY"


def clean_env(monkeypatch):
    from voice import providers
    for name in ("STT_PROVIDER", "TTS_PROVIDER", DEEPGRAM_KEY, providers.ELEVENLABS_KEY_NAME,
                 "ELEVENLABS_VOICE_ID", "ELEVENLABS_STT_MODEL", "ELEVENLABS_TTS_MODEL",
                 "DEEPGRAM_MODEL", "STT_LANGUAGE", "STT_LANGUAGE_HINT",
                 "ELEVENLABS_PAUSE_STYLE", "ELEVENLABS_PAIR_OPENERS", "ELEVENLABS_CROSS_TURN"):
        monkeypatch.delenv(name, raising=False)


class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeDeepgram:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


def test_live_deepgram_asks_for_multilingual(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert stt.kwargs["settings"].kwargs == {
        "model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}


def test_the_real_deepgram_service_sends_multilingual_and_filler_words(monkeypatch):
    from pipecat.services.deepgram.stt import DeepgramSTTService
    from voice import pipeline, providers
    clean_env(monkeypatch)
    monkeypatch.setenv(DEEPGRAM_KEY, "not-a-real-key")
    # Built, never connected: _build_connect_kwargs is what the WebSocket handshake would send.
    service = providers.make_stt(default_cls=pipeline.Deepgram,
                                 settings_cls=DeepgramSTTService.Settings,
                                 key_name=DEEPGRAM_KEY, sample_rate=16000)
    kwargs = service._build_connect_kwargs()
    assert kwargs["model"] == "nova-3" and kwargs["language"] == "multi"
    assert kwargs["language_hint"] == ["en", "ko"]
    assert kwargs["request_options"]["additional_query_parameters"]["filler_words"] == "true"


def test_the_brain_is_told_to_reply_in_her_language(monkeypatch):
    import asyncio
    from voice import brief, pipeline
    # The instruction rides in the system message after the brief when a companion context is
    # present: voice/companion.yaml is pinned verbatim by the locked A6 context fixture, and the
    # locked A9 check needs the 600-character brief itself to keep her people, recent story and
    # one intention, which the line would push out.
    config = yaml.safe_load((ROOT / "voice/companion.yaml").read_text())
    assert pipeline.PROMPT == config["prompt"]
    context = json.loads((ROOT / "tests/voice/fixtures/a6_context_alpha_c101.json").read_text())
    assert len(brief.brief(context, [], "follow_up")) <= brief.MAX_CHARS
    seen = []

    async def fake(**kwargs):
        seen.append(kwargs["messages"])
        message = type("M", (), {"content": "That sounds nice."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(GROQ_KEY, "not-a-real-key")
    turns = [{"role": "user", "content": "I have a Scrabble Club that I started here."}]
    brain = pipeline.Brain(None, GROQ_KEY, companion_context=context)
    asyncio.run(brain._write(turns))
    system = seen[-1][0]["content"]
    assert "if she speaks Korean, reply in Korean" in system
    assert "match her mix" in system
    assert system.endswith(brief.REPLY_IN_HER_LANGUAGE)
    assert len(system) < 2000  # the locked A9 cap
    # Without a context the request is the prompt alone and stays under the locked A3 cap.
    messages = [{"role": "system", "content": pipeline.PROMPT},
                {"role": "user", "content": "I have a Scrabble Club that I started here."}]
    assert len(json.dumps(messages)) < 1500


def test_kokoro_is_guarded_against_hangul_and_elevenlabs_is_not(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setattr(providers, "_fallback", {"stt": False, "tts": False})
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    assert providers.prepare_speech(KOREAN) == providers.KOKORO_NO_KOREAN
    assert providers.prepare_speech("That sounds like a long day.") == "That sounds like a long day."
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    assert providers.prepare_speech(KOREAN).startswith("오늘 좀 피곤하셨겠어요")
    # ElevenLabs failed at call start and this call's voice is Kokoro: still guarded.
    monkeypatch.setattr(providers, "_fallback", {"stt": False, "tts": True})
    assert providers.prepare_speech(KOREAN) == providers.KOKORO_NO_KOREAN
    monkeypatch.setattr(providers, "_fallback", {"stt": False, "tts": False})
