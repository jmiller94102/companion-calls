"""Cartesia speaking speed from .env: CARTESIA_SPEED -> generation_config.speed, all offline.

TTS_PROVIDER=cartesia reads CARTESIA_SPEED (Cartesia Sonic 3's range 0.6 to 1.5, default 1.0)
and passes it to pipecat's CartesiaTTSService as generation_config=GenerationConfig(speed=...).
These checks pin:
  - unset CARTESIA_SPEED keeps today's settings exactly (generation_config None);
  - CARTESIA_SPEED is read into generation_config.speed (bounds 0.6 and 1.5 included);
  - a value outside 0.6 to 1.5, or a non-number, is refused naming the setting only, never
    falling back to kokoro;
  - the key is named through providers.CARTESIA_KEY_NAME (no key literal in this file, so the
    secrets sentinel does not pick it up as a networked check), with a made-up value;
  - Kokoro's default path is not affected."""
import pytest

from voice import providers

FAKE_KEY = "not-a-real-key"


class FakeSettings:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeKokoro:
    Settings = FakeSettings

    def __init__(self, **kwargs):
        self.kwargs = kwargs


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("TTS_PROVIDER", "CARTESIA_SPEED", "CARTESIA_VOICE_ID", "CARTESIA_MODEL",
                 "KOKORO_VOICE", "KOKORO_SPEED", providers.CARTESIA_KEY_NAME):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(providers._fallback, "tts", False)


def make_cartesia(monkeypatch):
    monkeypatch.setenv("TTS_PROVIDER", "cartesia")
    monkeypatch.setenv(providers.CARTESIA_KEY_NAME, FAKE_KEY)
    monkeypatch.setenv("CARTESIA_VOICE_ID", "voice-id-1")
    return providers.make_tts(default_cls=FakeKokoro, voice="af_heart")


def test_unset_speed_keeps_todays_cartesia_settings(monkeypatch):
    service = make_cartesia(monkeypatch)
    assert type(service).__name__ == "CartesiaTTSService"
    assert service._settings.generation_config is None
    assert (service._settings.voice, service._settings.model) == ("voice-id-1", "sonic-3.6")


@pytest.mark.parametrize("speed", ["0.7", "0.6", "1.5", "0.85"])
def test_speed_is_read_into_generation_config(monkeypatch, speed):
    monkeypatch.setenv("CARTESIA_SPEED", speed)
    service = make_cartesia(monkeypatch)
    config = service._settings.generation_config
    assert config is not None
    assert config.model_dump(exclude_none=True) == {"speed": float(speed)}


def test_the_slow_setting_reaches_the_websocket_request(monkeypatch):
    from pipecat.services.cartesia.tts import _generation_config
    monkeypatch.setenv("CARTESIA_SPEED", "0.7")
    service = make_cartesia(monkeypatch)
    assert _generation_config(service._settings.generation_config, {}) == {"speed": 0.7}


@pytest.mark.parametrize("bad", ["0.5", "0.59", "1.51", "3.0", "fast", "nan"])
def test_a_bad_speed_is_refused_naming_the_setting_only(monkeypatch, bad):
    monkeypatch.setenv("CARTESIA_SPEED", bad)
    with pytest.raises(ValueError, match="CARTESIA_SPEED") as caught:
        make_cartesia(monkeypatch)
    assert bad not in str(caught.value), "the value never appears in the error"
    assert FAKE_KEY not in str(caught.value)


def test_an_out_of_range_speed_does_not_fall_back_to_kokoro(monkeypatch):
    monkeypatch.setenv("CARTESIA_SPEED", "0.5")
    with pytest.raises(ValueError, match="CARTESIA_SPEED"):
        make_cartesia(monkeypatch)


def test_kokoro_default_is_unchanged_even_with_cartesia_speed_set(monkeypatch):
    monkeypatch.setenv("CARTESIA_SPEED", "0.7")
    service = providers.make_tts(default_cls=FakeKokoro, voice="af_heart")
    assert isinstance(service, FakeKokoro)
    assert service.kwargs["settings"].kwargs == {"voice": "af_heart"}
