"""Kokoro settings from .env (new check, offline, no network).

The backup voice (TTS_PROVIDER=kokoro) reads its voice and speed from .env: KOKORO_VOICE
(default: the voice passed in from voice/companion.yaml, af_heart) and KOKORO_SPEED (default:
Kokoro's own 1.0, kept out of the settings dict when unset so the locked default check's
{"voice": "af_heart"} stays exact). These checks pin:
  - unset KOKORO_* keeps today's settings exactly ({"voice": <yaml voice>});
  - KOKORO_VOICE and KOKORO_SPEED override them, and a bad KOKORO_SPEED names the setting;
  - the ElevenLabs path is not affected by KOKORO_* settings;
  - the warm-up speaks with the same voice and speed as the call."""
import asyncio

import pytest

from voice.providers import ELEVENLABS_KEY_NAME as ELEVENLABS_KEY  # the key's name, never its value


class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


def clean_env(monkeypatch):
    for name in ("TTS_PROVIDER", "STT_PROVIDER", "KOKORO_VOICE", "KOKORO_SPEED",
                 "ELEVENLABS_TTS_MODEL", "ELEVENLABS_VOICE_ID", "ELEVENLABS_SPEED",
                 "ELEVENLABS_STABILITY", "ELEVENLABS_SIMILARITY", "ELEVENLABS_STYLE",
                 "ELEVENLABS_CROSS_TURN", "ELEVENLABS_PAIR_OPENERS", ELEVENLABS_KEY):
        monkeypatch.delenv(name, raising=False)


def test_kokoro_defaults_stay_exactly_todays_settings(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, FakeKokoro)
    assert tts.kwargs["settings"].kwargs == {"voice": "af_heart"}


def test_kokoro_voice_and_speed_come_from_the_environment(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("KOKORO_VOICE", "bf_emma")
    monkeypatch.setenv("KOKORO_SPEED", "0.95")
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert tts.kwargs["settings"].kwargs == {"voice": "bf_emma", "speed": 0.95}


def test_a_bad_kokoro_speed_names_the_setting_only(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    for bad in ("fast", "nan", "3.0", "0.2"):
        monkeypatch.setenv("KOKORO_SPEED", bad)
        with pytest.raises(Exception, match="KOKORO_SPEED") as caught:
            providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
        assert bad not in str(caught.value), "the value never appears in the error"


def test_kokoro_settings_do_not_touch_the_elevenlabs_path(monkeypatch):
    from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv(ELEVENLABS_KEY, "not-a-real-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "fakevoiceid123")
    monkeypatch.setenv("KOKORO_VOICE", "bf_emma")
    monkeypatch.setenv("KOKORO_SPEED", "0.95")
    tts = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(tts, ElevenLabsTTSService)
    assert tts._settings.voice == "fakevoiceid123"


def test_warm_up_speaks_with_the_same_voice_and_speed(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("KOKORO_VOICE", "bf_emma")
    monkeypatch.setenv("KOKORO_SPEED", "0.95")
    seen = {}

    class Stream:
        async def create_stream(self, text, voice=None, lang=None, speed=None):
            seen.update(text=text, voice=voice, lang=lang, speed=speed)
            if False:
                yield None

    class WarmKokoro:
        Settings = FakeSettings

        def __init__(self, **kwargs):
            self._kokoro = Stream()

    asyncio.run(providers.warm_up(WarmKokoro, "af_heart"))
    assert seen == {"text": "Hello.", "voice": "bf_emma", "lang": "en-us", "speed": 0.95}
