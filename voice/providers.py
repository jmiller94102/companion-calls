"""Hearing and speaking providers behind two settings (JM 2026-12-17).

    STT_PROVIDER   deepgram (default: nova-3-general, filler words on, today's exact settings)
                   elevenlabs (Scribe realtime; model ELEVENLABS_STT_MODEL, default scribe_v2_realtime)
    TTS_PROVIDER   kokoro (default: the voice in voice/companion.yaml)
                   elevenlabs (Flash; model ELEVENLABS_TTS_MODEL, default eleven_flash_v2_5;
                   voice ELEVENLABS_VOICE_ID; voice settings ELEVENLABS_SPEED,
                   ELEVENLABS_STABILITY, ELEVENLABS_SIMILARITY, unset = Pipecat's defaults)

The speech-prep step before the voice is picked by TTS_PROVIDER (JM 2026-12-17): ElevenLabs
gets <break time="0.4s" /> / <break time="0.9s" /> for [pause] / [long pause] (times from
ELEVENLABS_BREAK_S / ELEVENLABS_LONG_BREAK_S, at most 3 s, ElevenLabs' limit), Kokoro gets a
comma and a period, any other provider gets the markers stripped. It is registered as a Pipecat
text transform, so only the text sent to synthesis changes; the reply keeps its markers for
voice/style.py clean() to turn into the transcript's clean text.

Provider names live only in this module; voice/pipeline.py reads no provider name and calls
make_stt() / make_tts() / warm_up(). The defaults are today's behavior, so nothing changes
unless a setting is flipped. Keys are read from the environment by name here and never printed
(ELEVENLABS_API_KEY is the only key this file names; the pipeline passes the Deepgram key name
and class in, so its existing tests and monkeypatches keep working)."""
import os

from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
from pipecat.services.elevenlabs.tts import ElevenLabsTTSService

from voice import style as style_mod

ELEVENLABS_KEY_NAME = "ELEVENLABS_API_KEY"
ELEVENLABS_STT_MODEL = "scribe_v2_realtime"
ELEVENLABS_TTS_MODEL = "eleven_flash_v2_5"
ELEVENLABS_TTS_RATE = 24000
ELEVENLABS_BREAK_S = 0.4  # a [pause]: one breath
ELEVENLABS_LONG_BREAK_S = 0.9  # a [long pause]: after something heavy
ELEVENLABS_LONGEST_BREAK_S = 3.0  # ElevenLabs' own limit per break tag


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


def _key(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is not set in .env")
    return value


def _number(name):
    """A number from a setting, or None when unset or blank; a bad value names the setting."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number") from None


def _break_seconds(name, default):
    """A positive break time in seconds, at most ElevenLabs' 3 s; bad values name the setting."""
    value = _number(name)
    if value is None:
        return default
    if value <= 0 or value > ELEVENLABS_LONGEST_BREAK_S:
        raise ValueError(f"{name} must be more than 0 and at most {ELEVENLABS_LONGEST_BREAK_S:g}"
                         " seconds")
    return value


def break_times():
    """(pause, long pause) in seconds for the ElevenLabs break tags."""
    return (_break_seconds("ELEVENLABS_BREAK_S", ELEVENLABS_BREAK_S),
            _break_seconds("ELEVENLABS_LONG_BREAK_S", ELEVENLABS_LONG_BREAK_S))


def prepare_speech(text):
    """The speech-prep step: the reply as the voice should get it, markers turned into the
    voice's own pause for TTS_PROVIDER. Text without markers comes back unchanged."""
    name = tts_provider()
    if name == "elevenlabs":
        pause, long_pause = break_times()
        return style_mod.with_breaks(text, pause, long_pause)
    if name == "kokoro":
        return style_mod.clean(text)
    return style_mod.strip_markers(text)


async def _speech_transform(text, text_type):
    """Pipecat text transform: runs just before synthesis, after the reply is aggregated."""
    return prepare_speech(text)


def _attach_speech_prep(service):
    """Register the speech-prep step on a Pipecat TTS service, when it takes text transforms
    (test doubles without add_text_transformer are returned as they are)."""
    add = getattr(service, "add_text_transformer", None)
    if callable(add):
        add(_speech_transform)
    return service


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
        return _attach_speech_prep(default_cls(settings=default_cls.Settings(voice=voice)))
    if name == "elevenlabs":
        voice_id = _setting("ELEVENLABS_VOICE_ID")
        if not voice_id:
            raise ValueError("ELEVENLABS_VOICE_ID is not set in .env")
        service = ElevenLabsTTSService(
            api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
            settings=ElevenLabsTTSService.Settings(
                model=_setting("ELEVENLABS_TTS_MODEL", ELEVENLABS_TTS_MODEL), voice=voice_id,
                speed=_number("ELEVENLABS_SPEED"), stability=_number("ELEVENLABS_STABILITY"),
                similarity_boost=_number("ELEVENLABS_SIMILARITY")))
        return _attach_speech_prep(service)
    raise ValueError(f"unknown TTS_PROVIDER {name!r}: use kokoro or elevenlabs")


async def warm_up(default_cls, voice):
    """Kokoro's first words come over half a second late: say some to nobody before listening.
    ElevenLabs needs no warm-up (returns at once)."""
    if tts_provider() != "kokoro":
        return
    service = default_cls(settings=default_cls.Settings(voice=voice))
    async for _ in service._kokoro.create_stream("Hello.", voice=voice, lang="en-us", speed=1.0):
        pass
