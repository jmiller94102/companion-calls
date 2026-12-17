"""Hearing and speaking providers behind two settings (JM 2026-12-17).

    STT_PROVIDER   deepgram (default: nova-3-general, filler words on, today's exact settings)
                   elevenlabs (Scribe realtime; model ELEVENLABS_STT_MODEL, default scribe_v2_realtime)
    TTS_PROVIDER   kokoro (default: the voice in voice/companion.yaml)
                   elevenlabs (Flash; model ELEVENLABS_TTS_MODEL, default eleven_flash_v2_5;
                   voice ELEVENLABS_VOICE_ID)

Provider names live only in this module; voice/pipeline.py reads no provider name and calls
make_stt() / make_tts() / warm_up(). The defaults are today's behavior, so nothing changes
unless a setting is flipped. Keys are read from the environment by name here and never printed
(ELEVENLABS_API_KEY is the only key this file names; the pipeline passes the Deepgram key name
and class in, so its existing tests and monkeypatches keep working)."""
import os

from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
from pipecat.services.elevenlabs.tts import ElevenLabsTTSService

ELEVENLABS_KEY_NAME = "ELEVENLABS_API_KEY"
ELEVENLABS_STT_MODEL = "scribe_v2_realtime"
ELEVENLABS_TTS_MODEL = "eleven_flash_v2_5"
ELEVENLABS_TTS_RATE = 24000


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


def _key(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is not set in .env")
    return value


def stt_provider():
    """STT_PROVIDER, lower case; the default is deepgram (today's hearing)."""
    return _setting("STT_PROVIDER", "deepgram").lower()


def tts_provider():
    """TTS_PROVIDER, lower case; the default is kokoro (today's voice)."""
    return _setting("TTS_PROVIDER", "kokoro").lower()


def make_stt(*, default_cls, settings_cls, key_name="DEEPGRAM_API_KEY", sample_rate=16000):
    """The speech-to-text service for STT_PROVIDER. `default_cls` and `settings_cls` are the
    pipeline's Deepgram class and its Settings, passed in so its monkeypatches still apply."""
    name = stt_provider()
    if name == "deepgram":
        return default_cls(api_key=os.environ.get(key_name, "").strip(), sample_rate=sample_rate,
                           settings=settings_cls(model="nova-3-general"))
    if name == "elevenlabs":
        return ElevenLabsRealtimeSTTService(
            api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
            settings=ElevenLabsRealtimeSTTService.Settings(
                model=_setting("ELEVENLABS_STT_MODEL", ELEVENLABS_STT_MODEL)))
    raise ValueError(f"unknown STT_PROVIDER {name!r}: use deepgram or elevenlabs")


def make_tts(*, default_cls, voice, sample_rate=ELEVENLABS_TTS_RATE):
    """The text-to-speech service for TTS_PROVIDER. `default_cls` is the pipeline's Kokoro
    class and `voice` the Kokoro voice id from voice/companion.yaml."""
    name = tts_provider()
    if name == "kokoro":
        return default_cls(settings=default_cls.Settings(voice=voice))
    if name == "elevenlabs":
        voice_id = _setting("ELEVENLABS_VOICE_ID")
        if not voice_id:
            raise ValueError("ELEVENLABS_VOICE_ID is not set in .env")
        return ElevenLabsTTSService(
            api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
            settings=ElevenLabsTTSService.Settings(
                model=_setting("ELEVENLABS_TTS_MODEL", ELEVENLABS_TTS_MODEL), voice=voice_id))
    raise ValueError(f"unknown TTS_PROVIDER {name!r}: use kokoro or elevenlabs")


async def warm_up(default_cls, voice):
    """Kokoro's first words come over half a second late: say some to nobody before listening.
    ElevenLabs needs no warm-up (returns at once)."""
    if tts_provider() != "kokoro":
        return
    service = default_cls(settings=default_cls.Settings(voice=voice))
    async for _ in service._kokoro.create_stream("Hello.", voice=voice, lang="en-us", speed=1.0):
        pass
