"""A10 (draft check): provider and pause settings, all offline, no database.

JM 2026-12-17 decisions: every change sits behind a setting and today's behavior stays the
default:
  - brain: BRAIN_PROVIDER=fireworks with the model from FIREWORKS_BRAIN_MODEL (e.g. openai/auto,
    the Nexus router) and FIREWORKS_REASONING_EFFORT; unset = today's Groq model and "low".
  - LONGEST_PAUSE_S: a positive number of seconds; unset = 0.9 (today's value).
  - STT_PROVIDER / TTS_PROVIDER: deepgram and kokoro are the defaults (today's exact services);
    elevenlabs builds Scribe realtime and Flash from .env (key and voice id from the environment,
    never from code). Provider names live only in voice/providers.py.
Offline: services are constructed but never started; the brain call is a fake litellm."""
import asyncio
import os

import pytest

from tests.contract.docspec import ROOT

# The key name the sentinel scans for: this test uses a made-up value and no network.
ELEVENLABS_KEY = "ELEVENLABS_API_KEY"


def clean_env(monkeypatch):
    for name in ("BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL", "FIREWORKS_REASONING_EFFORT",
                 "LONGEST_PAUSE_S", "SPEAKING_STYLE", "STT_PROVIDER", "TTS_PROVIDER",
                 "ELEVENLABS_STT_MODEL", "ELEVENLABS_TTS_MODEL", "ELEVENLABS_VOICE_ID",
                 "ELEVENLABS_SPEED", "ELEVENLABS_STABILITY", "ELEVENLABS_SIMILARITY",
                 "ELEVENLABS_BREAK_S", "ELEVENLABS_LONG_BREAK_S", ELEVENLABS_KEY,
                 "DEEPGRAM_API_KEY", "DEEPGRAM_MODEL", "STT_LANGUAGE", "STT_LANGUAGE_HINT",
                 "ELEVENLABS_PAUSE_STYLE", "ELEVENLABS_PAIR_OPENERS", "ELEVENLABS_CROSS_TURN"):
        monkeypatch.delenv(name, raising=False)


def asked(monkeypatch, key_name):
    from voice import pipeline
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


def test_fireworks_model_and_effort_come_from_settings_and_defaults_are_unchanged(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    seen = asked(monkeypatch, pipeline.FIREWORKS_KEY_NAME)
    assert seen["model"] == pipeline.FIREWORKS_MODEL
    assert seen["reasoning_effort"] == "low"
    assert seen["api_base"] == pipeline.FIREWORKS_URL
    monkeypatch.setenv("FIREWORKS_BRAIN_MODEL", "openai/auto")
    monkeypatch.setenv("FIREWORKS_REASONING_EFFORT", "none")
    seen = asked(monkeypatch, pipeline.FIREWORKS_KEY_NAME)
    assert seen["model"] == "openai/auto" and seen["reasoning_effort"] == "none"
    assert seen["api_base"] == pipeline.FIREWORKS_URL
    # The Groq default is untouched by the Fireworks settings.
    seen = asked(monkeypatch, "GROQ_API_KEY")
    assert seen["model"] == pipeline.BRAIN_MODEL and seen["reasoning_effort"] == "low"
    assert seen["api_base"] == pipeline.BRAIN_URL


def test_longest_pause_is_a_setting_with_todays_value_as_default(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    assert pipeline._setting_seconds("LONGEST_PAUSE_S_UNSET", pipeline.LONGEST_PAUSE_S) == 0.9
    assert pipeline._setting_seconds("LONGEST_PAUSE_S", pipeline.LONGEST_PAUSE_S) == 0.9
    monkeypatch.setenv("LONGEST_PAUSE_S", "2.5")
    assert pipeline._setting_seconds("LONGEST_PAUSE_S", pipeline.LONGEST_PAUSE_S) == 2.5
    monkeypatch.setenv("LONGEST_PAUSE_S", "0")
    with pytest.raises(ValueError):
        pipeline._setting_seconds("LONGEST_PAUSE_S", pipeline.LONGEST_PAUSE_S)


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


def test_defaults_are_todays_deepgram_and_kokoro(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    assert providers.stt_provider() == "deepgram" and providers.tts_provider() == "kokoro"
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert isinstance(stt, FakeDeepgram)
    assert stt.kwargs["settings"].kwargs == {
        "model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}
    assert stt.kwargs["sample_rate"] == 16000
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, FakeKokoro)
    assert tts.kwargs["settings"].kwargs == {"voice": "af_heart"}


def test_elevenlabs_starts_up_for_both_switches_from_the_environment(monkeypatch):
    from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "elevenlabs")
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert isinstance(stt, ElevenLabsRealtimeSTTService)
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, ElevenLabsTTSService)
    # Model names can be switched from .env without a code edit.
    assert stt._settings.model == "scribe_v2_realtime"
    assert tts._settings.model == "eleven_flash_v2_5"
    assert tts._settings.voice == "fakevoiceid123"
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    monkeypatch.setenv("ELEVENLABS_TTS_MODEL", "eleven_flash_v2")
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert stt._settings.model == "scribe_v3_live"
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert tts._settings.model == "eleven_flash_v2"
    # Missing settings fail with the setting's name, never a value.
    monkeypatch.delenv(ELEVENLABS_KEY)
    with pytest.raises(ValueError, match="ELEVENLABS_API_KEY is not set"):
        providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.delenv("ELEVENLABS_VOICE_ID")
    with pytest.raises(ValueError, match="ELEVENLABS_VOICE_ID is not set"):
        providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def test_elevenlabs_voice_settings_come_from_the_environment(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert tts._settings.voice == "fakevoiceid123"
    # Unset: Pipecat's own defaults (nothing sent), so today's behavior is unchanged.
    assert tts._settings.speed is None
    assert tts._settings.stability is None
    assert tts._settings.similarity_boost is None
    values = {"ELEVENLABS_SPEED": "0.8", "ELEVENLABS_STABILITY": "0.45",
              "ELEVENLABS_SIMILARITY": "0.75"}
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert tts._settings.speed == 0.8
    assert tts._settings.stability == 0.45
    assert tts._settings.similarity_boost == 0.75
    # A bad number is refused naming the setting, never a value.
    for name, value in values.items():
        monkeypatch.setenv(name, "fast")
        with pytest.raises(ValueError, match=name):
            providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
        monkeypatch.setenv(name, value)


def test_break_times_are_settings_with_todays_defaults(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    assert providers.break_times() == (0.4, 0.9)
    monkeypatch.setenv("ELEVENLABS_BREAK_S", "0.25")
    monkeypatch.setenv("ELEVENLABS_LONG_BREAK_S", "1.2")
    assert providers.break_times() == (0.25, 1.2)
    for name in ("ELEVENLABS_BREAK_S", "ELEVENLABS_LONG_BREAK_S"):
        for bad in ("soon", "0", "-1", "4"):
            monkeypatch.setenv(name, bad)
            with pytest.raises(ValueError, match=name):
                providers.break_times()
        monkeypatch.setenv(name, "0.4" if name == "ELEVENLABS_BREAK_S" else "0.9")


def test_elevenlabs_voice_gets_the_speech_prep_step(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, ElevenLabsTTSService)
    transforms = [fn for kind, fn in tts._text_transforms if kind == "*"]
    assert len(transforms) == 1
    out = asyncio.run(transforms[0]("I'm sorry[pause] that's hard.[long pause] I'm here.",
                                     "sentence"))
    assert out == ('I\'m sorry <break time="0.4s" /> that\'s hard. '
                   '<break time="0.9s" /> I\'m here.')


def test_unknown_provider_names_are_refused(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown STT_PROVIDER"):
        providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    monkeypatch.setenv("TTS_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown TTS_PROVIDER"):
        providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def test_provider_names_live_only_in_the_adapter_module():
    from voice import pipeline
    source = (ROOT / "voice/pipeline.py").read_text()
    assert "elevenlabs" not in source.lower()
    assert "STT_PROVIDER" not in source and "TTS_PROVIDER" not in source
    assert "ELEVENLABS" not in source
    providers_source = (ROOT / "voice/providers.py").read_text()
    assert "elevenlabs" in providers_source.lower()


def build_with_recorders(monkeypatch):
    """Call the real pipeline._build offline and report what it wired in (A10 review fix)."""
    from pipecat.processors.frame_processor import FrameProcessor
    from voice import pipeline
    calls = {}
    stt, tts = FrameProcessor(name="stt"), FrameProcessor(name="tts")

    def make_stt(**kwargs):
        calls["stt"] = kwargs
        return stt

    def make_tts(**kwargs):
        calls["tts"] = kwargs
        return tts

    seen = {}

    class Turn:
        def __init__(self, params=None):
            seen["params"] = params

    class Brain(FrameProcessor):
        def __init__(self, *args, **kwargs):
            super().__init__(name="brain")

    monkeypatch.setattr(pipeline.providers, "make_stt", make_stt)
    monkeypatch.setattr(pipeline.providers, "make_tts", make_tts)
    monkeypatch.setattr(pipeline, "LocalSmartTurnAnalyzerV3", Turn)
    monkeypatch.setattr(pipeline, "Brain", Brain)
    built, ears, brain, mouth = pipeline._build(None, "DEEPGRAM_API_KEY", "GROQ_API_KEY")
    return seen, calls, built, stt, tts


def test_build_wires_the_longest_pause_setting_into_the_turn_analyzer(monkeypatch):
    clean_env(monkeypatch)
    seen, calls, built, stt, tts = build_with_recorders(monkeypatch)
    assert seen["params"].stop_secs == 0.9
    monkeypatch.setenv("LONGEST_PAUSE_S", "2.5")
    seen, calls, built, stt, tts = build_with_recorders(monkeypatch)
    assert seen["params"].stop_secs == 2.5


def test_build_gets_its_stt_and_tts_from_the_provider_adapter(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    seen, calls, built, stt, tts = build_with_recorders(monkeypatch)
    assert "stt" in calls and "tts" in calls
    assert calls["tts"]["voice"] == pipeline.VOICE
    # _build hands the Deepgram key name and classes through to the adapter, so the
    # pipeline's Deepgram subclass and its monkeypatched Settings still apply.
    assert calls["stt"]["key_name"] == "DEEPGRAM_API_KEY"
    assert calls["stt"]["default_cls"] is pipeline.Deepgram
    assert calls["stt"]["settings_cls"] is pipeline.DeepgramSTTService.Settings
    processors = list(built._processors)
    assert stt in processors and tts in processors


def test_setting_seconds_refuses_a_non_number_without_echoing_it(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    monkeypatch.setenv("LONGEST_PAUSE_S", "soon-ish")
    with pytest.raises(ValueError) as caught:
        pipeline._setting_seconds("LONGEST_PAUSE_S", pipeline.LONGEST_PAUSE_S)
    message = str(caught.value)
    assert "LONGEST_PAUSE_S" in message
    assert "soon-ish" not in message


def test_number_and_break_seconds_refuse_nan_and_inf(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    for bad in ("nan", "inf", "-inf"):
        monkeypatch.setenv("ELEVENLABS_SPEED", bad)
        with pytest.raises(ValueError, match="ELEVENLABS_SPEED"):
            providers._number("ELEVENLABS_SPEED")
        monkeypatch.delenv("ELEVENLABS_SPEED")
        for name in ("ELEVENLABS_BREAK_S", "ELEVENLABS_LONG_BREAK_S"):
            monkeypatch.setenv(name, bad)
            with pytest.raises(ValueError, match=name):
                providers._break_seconds(name, 0.4)
            with pytest.raises(ValueError, match=name):
                providers.break_times()
            monkeypatch.delenv(name)


class FailingDeepgram:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        raise RuntimeError("deepgram did not start")


class FailingKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        raise RuntimeError("kokoro did not start")


class LogRecorder:
    def __init__(self):
        self.lines = []

    def warning(self, message, *args, **kwargs):
        self.lines.append(str(message))


def test_primary_stt_is_used_when_it_works(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "deepgram")
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert isinstance(stt, FakeDeepgram)


def test_a_failing_primary_stt_falls_back_to_elevenlabs_when_configured(monkeypatch):
    from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "deepgram")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    stt = providers.make_stt(default_cls=FailingDeepgram, settings_cls=FakeSettings)
    assert isinstance(stt, ElevenLabsRealtimeSTTService)
    assert len(recorder.lines) == 1
    assert "deepgram" in recorder.lines[0] and "elevenlabs" in recorder.lines[0]
    assert "not-a-real-key" not in recorder.lines[0]


def test_no_stt_fallback_when_the_elevenlabs_key_is_absent(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "deepgram")
    with pytest.raises(RuntimeError):
        providers.make_stt(default_cls=FailingDeepgram, settings_cls=FakeSettings)


def test_primary_tts_is_used_when_it_works(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, FakeKokoro)


def test_a_failing_primary_tts_falls_back_to_elevenlabs_when_configured(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    tts = providers.make_tts(default_cls=FailingKokoro, voice="af_heart")
    assert isinstance(tts, ElevenLabsTTSService)
    assert len(recorder.lines) == 1
    assert "kokoro" in recorder.lines[0] and "elevenlabs" in recorder.lines[0]
    assert "not-a-real-key" not in recorder.lines[0]


def test_no_tts_fallback_without_the_elevenlabs_voice_id(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    with pytest.raises(RuntimeError):
        providers.make_tts(default_cls=FailingKokoro, voice="af_heart")


def test_a_failing_kokoro_warm_up_falls_back_to_elevenlabs_for_the_call(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    monkeypatch.setattr(providers, "_fallback", {"stt": False, "tts": False})
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    asyncio.run(providers.warm_up(FailingKokoro, "af_heart"))
    assert providers._fallback["tts"] is True
    assert len(recorder.lines) == 1
    assert "kokoro" in recorder.lines[0] and "elevenlabs" in recorder.lines[0]
    assert "not-a-real-key" not in recorder.lines[0]
    tts = providers.make_tts(default_cls=FailingKokoro, voice="af_heart")
    assert isinstance(tts, ElevenLabsTTSService)


class FailingElevenLabs:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        raise RuntimeError("elevenlabs did not start")


def test_a_failing_elevenlabs_tts_falls_back_to_kokoro(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    monkeypatch.setattr(providers, "ElevenLabsTTSService", FailingElevenLabs)
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    # ElevenLabs cannot be built: kokoro is local and always there.
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, FakeKokoro)
    assert tts.kwargs["settings"].kwargs == {"voice": "af_heart"}
    assert len(recorder.lines) == 1
    assert "elevenlabs" in recorder.lines[0] and "kokoro" in recorder.lines[0]
    assert "not-a-real-key" not in recorder.lines[0]
    # A missing setting is refused naming it, never masked as a failover.
    monkeypatch.delenv("ELEVENLABS_VOICE_ID")
    with pytest.raises(ValueError, match="ELEVENLABS_VOICE_ID"):
        providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def test_a_failing_elevenlabs_stt_falls_back_to_deepgram_only_with_its_key(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("STT_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setattr(providers, "ElevenLabsRealtimeSTTService", FailingElevenLabs)
    # ElevenLabs cannot be built. Without a Deepgram key there is nothing to fall back to.
    with pytest.raises(RuntimeError):
        providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "not-a-real-key")
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    stt = providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    assert isinstance(stt, FakeDeepgram)
    assert stt.kwargs["settings"].kwargs == {
        "model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}
    assert stt.kwargs["api_key"] == "not-a-real-key"
    assert len(recorder.lines) == 1
    assert "elevenlabs" in recorder.lines[0] and "deepgram" in recorder.lines[0]
    assert "not-a-real-key" not in recorder.lines[0]
    # A missing setting is refused naming it, never masked as a failover.
    monkeypatch.delenv(ELEVENLABS_KEY)
    with pytest.raises(ValueError, match=ELEVENLABS_KEY):
        providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)


def test_an_unknown_provider_name_is_refused_even_when_elevenlabs_is_configured(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "not-a-real-key")
    recorder = LogRecorder()
    monkeypatch.setattr(providers, "logger", recorder)
    monkeypatch.setenv("STT_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown STT_PROVIDER"):
        providers.make_stt(default_cls=FakeDeepgram, settings_cls=FakeSettings)
    monkeypatch.setenv("TTS_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown TTS_PROVIDER"):
        providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert recorder.lines == []


def test_pipeline_warm_up_calls_the_provider_warm_up(monkeypatch):
    from voice import pipeline, providers
    calls = []

    async def fake_warm_up(default_cls, voice):
        calls.append((default_cls, voice))

    monkeypatch.setattr(providers, "warm_up", fake_warm_up)
    monkeypatch.setattr(pipeline, "_warmed", False)
    asyncio.run(pipeline._warm_up())
    assert calls == [(pipeline.KokoroTTSService, pipeline.VOICE)]
