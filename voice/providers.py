"""Hearing and speaking providers behind two settings (JM 2026-12-17).

    STT_PROVIDER   deepgram (default: nova-3 multilingual, language=multi with an English and
                   Korean hint, filler words on)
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
and class in, so its existing tests and monkeypatches keep working).

Failover at call start (JM 2026-12-17): if the configured speech provider fails to build or
warm up a call, the call falls back to the other provider when it is available and one line is
logged naming the two providers (never a key): deepgram -> ElevenLabs when the ElevenLabs
settings are present (ELEVENLABS_API_KEY, and for the voice ELEVENLABS_VOICE_ID); kokoro ->
ElevenLabs likewise; ElevenLabs TTS -> kokoro (local, always there); ElevenLabs STT ->
deepgram only when the Deepgram key is set. A bad or missing setting and an unknown provider
name are refused with ValueError naming the setting, never masked as a failover. When the
configured provider works nothing changes. Mid-call failover is out of scope."""
import math
import os

from loguru import logger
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
# Deepgram Nova-3 multilingual (JM 2026-12-18): she may speak Korean or mix English and Korean.
# Deepgram wants model "nova-3" (not nova-3-general) with language "multi"; the hint only
# biases language detection and is ignored by Deepgram unless both of those are set.
DEEPGRAM_MODEL = "nova-3"
DEEPGRAM_LANGUAGE = "multi"
DEEPGRAM_LANGUAGE_HINT = ("en", "ko")
# Kokoro's voice (af_heart, en-us) cannot speak Korean: say a short English line instead of
# sending Hangul to synthesis. ElevenLabs Flash speaks Korean, so it is never touched.
KOKORO_NO_KOREAN = "I'm sorry, I can't speak Korean out loud yet."


class _SettingError(ValueError):
    """A missing or bad setting: refused as ValueError, never treated as a failover."""


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


def _key(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise _SettingError(f"{name} is not set in .env")
    return value


def _number(name):
    """A finite number from a setting, or None when unset or blank; a bad value names the
    setting only (never the value)."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        raise _SettingError(f"{name} must be a number") from None
    if not math.isfinite(value):
        raise _SettingError(f"{name} must be a finite number")
    return value


def _break_seconds(name, default):
    """A positive break time in seconds, at most ElevenLabs' 3 s; bad values name the setting."""
    value = _number(name)
    if value is None:
        return default
    if value <= 0 or value > ELEVENLABS_LONGEST_BREAK_S:
        raise _SettingError(f"{name} must be more than 0 and at most {ELEVENLABS_LONGEST_BREAK_S:g}"
                            " seconds")
    return value


def break_times():
    """(pause, long pause) in seconds for the ElevenLabs break tags."""
    return (_break_seconds("ELEVENLABS_BREAK_S", ELEVENLABS_BREAK_S),
            _break_seconds("ELEVENLABS_LONG_BREAK_S", ELEVENLABS_LONG_BREAK_S))


def _has_hangul(text):
    """Any Hangul syllable or jamo: Korean text Kokoro's English voice cannot say."""
    return any("\uac00" <= ch <= "\ud7af" or "\u1100" <= ch <= "\u11ff"
               or "\u3130" <= ch <= "\u318f" for ch in text)


def prepare_speech(text):
    """The speech-prep step: the reply as the voice should get it, markers turned into the
    voice's own pause for TTS_PROVIDER. Text without markers comes back unchanged.
    When the voice is Kokoro (by setting or by failover from ElevenLabs) and the text has
    Hangul, a short English line is spoken instead; the transcript keeps the reply."""
    name = tts_provider()
    if (name == "kokoro" or _fallback["tts"]) and _has_hangul(text):
        return KOKORO_NO_KOREAN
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


def _elevenlabs_ready(*, tts):
    """Whether the ElevenLabs settings a failover needs are present (names only, no values)."""
    if not os.environ.get(ELEVENLABS_KEY_NAME, "").strip():
        return False
    return bool(_setting("ELEVENLABS_VOICE_ID")) if tts else True


def _log_failover(kind, primary, fallback, error):
    """One line naming the two providers; the error's type only, never its message or a key."""
    logger.warning(f"{kind} provider {primary} failed at call start; "
                   f"falling back to {fallback} ({type(error).__name__})")


def _deepgram_stt(default_cls, settings_cls, key_name, sample_rate):
    return default_cls(api_key=os.environ.get(key_name, "").strip(),
                       sample_rate=sample_rate,
                       settings=settings_cls(model=DEEPGRAM_MODEL, language=DEEPGRAM_LANGUAGE,
                                             language_hint=list(DEEPGRAM_LANGUAGE_HINT)))


def _kokoro_tts(default_cls, voice):
    return _attach_speech_prep(default_cls(settings=default_cls.Settings(voice=voice)))


def _elevenlabs_stt(sample_rate):
    return ElevenLabsRealtimeSTTService(
        api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
        settings=ElevenLabsRealtimeSTTService.Settings(
            model=_setting("ELEVENLABS_STT_MODEL", ELEVENLABS_STT_MODEL)))


def _elevenlabs_tts(sample_rate):
    voice_id = _setting("ELEVENLABS_VOICE_ID")
    if not voice_id:
        raise _SettingError("ELEVENLABS_VOICE_ID is not set in .env")
    service = ElevenLabsTTSService(
        api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
        settings=ElevenLabsTTSService.Settings(
            model=_setting("ELEVENLABS_TTS_MODEL", ELEVENLABS_TTS_MODEL), voice=voice_id,
            speed=_number("ELEVENLABS_SPEED"), stability=_number("ELEVENLABS_STABILITY"),
            similarity_boost=_number("ELEVENLABS_SIMILARITY")))
    return _attach_speech_prep(service)


# Set when the configured voice failed to warm up for this process: the call uses ElevenLabs.
_fallback = {"stt": False, "tts": False}


def make_stt(*, default_cls, settings_cls, key_name="DEEPGRAM_API_KEY", sample_rate=16000):
    """The speech-to-text service for STT_PROVIDER. `default_cls` and `settings_cls` are the
    pipeline's Deepgram class and its Settings, passed in so its monkeypatches still apply.
    An unknown provider name is refused (never treated as a failover). If the configured
    provider fails to build, the call falls back to the other one when its settings are
    present: deepgram -> ElevenLabs, ElevenLabs -> deepgram only if the Deepgram key is set.
    One log line names the providers; otherwise the error is raised."""
    name = stt_provider()
    if name not in ("deepgram", "elevenlabs"):
        raise ValueError(f"unknown STT_PROVIDER {name!r}: use deepgram or elevenlabs")
    try:
        if name == "deepgram":
            return _deepgram_stt(default_cls, settings_cls, key_name, sample_rate)
        return _elevenlabs_stt(sample_rate)
    except Exception as error:
        if isinstance(error, _SettingError):
            raise
        if name == "elevenlabs":
            if not os.environ.get(key_name, "").strip():
                raise
            service = _deepgram_stt(default_cls, settings_cls, key_name, sample_rate)
            _log_failover("STT", "elevenlabs", "deepgram", error)
            return service
        if not _elevenlabs_ready(tts=False):
            raise
        service = _elevenlabs_stt(sample_rate)
        _log_failover("STT", name, "elevenlabs", error)
        return service


def make_tts(*, default_cls, voice, sample_rate=ELEVENLABS_TTS_RATE):
    """The text-to-speech service for TTS_PROVIDER. `default_cls` is the pipeline's Kokoro
    class and `voice` the Kokoro voice id from voice/companion.yaml. An unknown provider name
    is refused (never treated as a failover). If the configured voice failed to warm up or
    fails to build, the call falls back to the other one when it is available: kokoro ->
    ElevenLabs when its settings are present, ElevenLabs -> kokoro (local, always there).
    One log line names the providers; otherwise the error is raised."""
    name = tts_provider()
    if name not in ("kokoro", "elevenlabs"):
        raise ValueError(f"unknown TTS_PROVIDER {name!r}: use kokoro or elevenlabs")
    try:
        if name == "kokoro" and not _fallback["tts"]:
            return _kokoro_tts(default_cls, voice)
        return _elevenlabs_tts(sample_rate)
    except Exception as error:
        if isinstance(error, _SettingError):
            raise
        if name == "elevenlabs" or _fallback["tts"]:
            service = _kokoro_tts(default_cls, voice)
            _log_failover("TTS", "elevenlabs", "kokoro", error)
            return service
        if not _elevenlabs_ready(tts=True):
            raise
        service = _elevenlabs_tts(sample_rate)
        _log_failover("TTS", name, "elevenlabs", error)
        return service


async def warm_up(default_cls, voice):
    """Kokoro's first words come over half a second late: say some to nobody before listening.
    ElevenLabs needs no warm-up (returns at once). If Kokoro fails to warm up and the
    ElevenLabs settings are present, this call's voice is ElevenLabs and one line is logged."""
    if tts_provider() != "kokoro":
        return
    try:
        service = default_cls(settings=default_cls.Settings(voice=voice))
        async for _ in service._kokoro.create_stream("Hello.", voice=voice, lang="en-us",
                                                     speed=1.0):
            pass
    except Exception as error:
        if not _elevenlabs_ready(tts=True):
            raise
        _log_failover("TTS", "kokoro", "elevenlabs", error)
        _fallback["tts"] = True
