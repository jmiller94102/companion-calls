"""Expressive voice test: TTS_PROVIDER=inworld and TTS_PROVIDER=cartesia, all offline.

Services are constructed but never started: no network, no real key. The keys below are made-up
values. Every voice name, model and mode comes from settings (INWORLD_VOICE, INWORLD_MODEL,
INWORLD_DELIVERY_MODE, CARTESIA_MODEL, CARTESIA_VOICE_ID); the default voice stays as today's."""
import pathlib

import pytest

from voice import providers

ROOT = pathlib.Path(__file__).resolve().parents[2]
NAMES = ("TTS_PROVIDER", "INWORLD_API_KEY", "INWORLD_VOICE", "INWORLD_MODEL", "INWORLD_DELIVERY_MODE",
         "CARTESIA_API_KEY", "CARTESIA_VOICE_ID", "CARTESIA_MODEL", "ELEVENLABS_API_KEY",
         "ELEVENLABS_VOICE_ID", "ELEVENLABS_TTS_MODEL", "KOKORO_VOICE", "KOKORO_SPEED")


class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)


def make():
    return providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def test_today_is_the_default_and_unchanged():
    assert isinstance(make(), FakeKokoro)
    assert providers.tts_provider() == "kokoro"


def test_inworld_reads_voice_model_and_mode_from_settings(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    monkeypatch.setenv("INWORLD_API_KEY", "not-a-real-key")
    monkeypatch.setenv("INWORLD_VOICE", "ExampleVoice")
    service = make()
    assert type(service).__name__ == "InworldTTSService"
    assert service._settings.voice == "ExampleVoice"
    assert service._settings.model == "inworld-tts-2"
    assert service._settings.delivery_mode == "BALANCED"
    monkeypatch.setenv("INWORLD_VOICE", "OtherVoice")
    monkeypatch.setenv("INWORLD_MODEL", "inworld-tts-2-flash")
    monkeypatch.setenv("INWORLD_DELIVERY_MODE", "STABLE")
    service = make()
    assert (service._settings.voice, service._settings.model,
            service._settings.delivery_mode) == ("OtherVoice", "inworld-tts-2-flash", "STABLE")


def test_cartesia_reads_voice_and_model_from_settings(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv("CARTESIA_API_KEY", "not-a-real-key")
    monkeypatch.setenv("CARTESIA_VOICE_ID", "voice-id-1")
    service = make()
    assert type(service).__name__ == "CartesiaTTSService"
    assert service._settings.voice == "voice-id-1" and service._settings.model == "sonic-3.6"
    monkeypatch.setenv("CARTESIA_VOICE_ID", "voice-id-2")
    monkeypatch.setenv("CARTESIA_MODEL", "sonic-3")
    service = make()
    assert (service._settings.voice, service._settings.model) == ("voice-id-2", "sonic-3")


@pytest.mark.parametrize("provider,missing,set_first", [
    ("inworld", "INWORLD_VOICE", {"INWORLD_API_KEY": "not-a-real-key"}),
    ("inworld", "INWORLD_API_KEY", {"INWORLD_VOICE": "ExampleVoice"}),
    ("cartesia", "CARTESIA_VOICE_ID", {"CARTESIA_API_KEY": "not-a-real-key"}),
    ("cartesia", "CARTESIA_API_KEY", {"CARTESIA_VOICE_ID": "voice-id-1"}),
])
def test_a_missing_setting_is_named_and_never_falls_back_silently(monkeypatch, provider, missing, set_first):
    monkeypatch.setenv("TTS_PROVIDER", provider)
    for name, value in set_first.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=missing) as raised:
        make()
    assert "not-a-real-key" not in str(raised.value)


def test_no_voice_name_or_key_is_in_code():
    source = (ROOT / "voice/providers.py").read_text()
    assert "Serena" not in source
    assert "INWORLD_VOICE" in source and "CARTESIA_VOICE_ID" in source


def test_a_voice_that_fails_to_build_falls_back_to_kokoro_with_one_quiet_line(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    lines = []

    def boom(rate):
        raise RuntimeError("secret detail that must not be logged")

    monkeypatch.setattr(providers, "_inworld_tts", boom)
    monkeypatch.setattr(providers.logger, "warning", lines.append)
    assert isinstance(make(), FakeKokoro)
    assert len(lines) == 1 and "inworld" in lines[0] and "kokoro" in lines[0]
    assert "secret detail" not in lines[0]


def test_elevenlabs_path_is_untouched(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    sentinel = object()
    monkeypatch.setattr(providers, "_elevenlabs_tts", lambda rate: sentinel)
    assert make() is sentinel


def test_an_unknown_provider_is_still_refused_and_the_message_lists_the_new_ones(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "nope")
    with pytest.raises(ValueError, match="unknown TTS_PROVIDER") as raised:
        make()
    assert "inworld" in str(raised.value) and "cartesia" in str(raised.value)
