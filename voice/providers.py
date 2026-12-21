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
make_stt() / make_tts() / warm_up(). The plug-in slot interfaces (listening, brain, voice)
are in voice/slots.py: make_stt() and make_tts() pick the slot by setting there and the slot
calls the builders here. The defaults are today's behavior, so nothing changes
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
import base64
import dataclasses
import json
import math
import os
import pathlib
import re

import httpx

from loguru import logger
from pipecat.frames.frames import ErrorFrame, Frame
from pipecat.services.elevenlabs.stt import ElevenLabsRealtimeSTTService
from pipecat.services.cartesia.tts import CartesiaTTSService, GenerationConfig
from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
from pipecat.services.inworld.tts import InworldTTSService
from pipecat.services.tts_service import TTSService

from voice import deepgram
from voice import style as style_mod

ELEVENLABS_KEY_NAME = "ELEVENLABS_API_KEY"
INWORLD_KEY_NAME = "INWORLD_API_KEY"  # the voice test (docs: expressive voice test); names only
CARTESIA_KEY_NAME = "CARTESIA_API_KEY"
INWORLD_TTS_MODEL = "inworld-tts-2"
INWORLD_DELIVERY_MODE = "BALANCED"
CARTESIA_TTS_MODEL = "sonic-3.6"
# Cartesia Sonic 3 speaking speed (generation_config.speed): 0.6 to 1.5, default 1.0.
# Cartesia's docs say to slow speech with a clear step (0.7 rather than 0.9).
CARTESIA_SPEED_MIN = 0.6
CARTESIA_SPEED_MAX = 1.5
HOSTED_TTS = ("inworld", "cartesia")  # new TTS_PROVIDER values; the voice name is never in code
# Local voice server (staged plan, "Local voice bench"): TTS_PROVIDER=orpheus | marvis | chatterbox
# speaks through a server on this Mac (local-voice-bench, outside the repo, 127.0.0.1 only). The
# server serves one model and refuses another; the voice name is a setting, never in code.
LOCAL_TTS = ("orpheus", "marvis", "chatterbox")
LOCAL_VOICE_URL_DEFAULT = "http://127.0.0.1:8770"  # 8766 is the live-call page
LOCAL_VOICE_SAMPLE_RATE = 24000  # what the local voice server streams (raw PCM s16le mono)
LOCAL_VOICE_HEALTH_TIMEOUT_S = 0.5
LOCAL_VOICE_READ_TIMEOUT_S = 60.0  # a long line can take a while to finish streaming
ELEVENLABS_STT_MODEL = "scribe_v2_realtime"
ELEVENLABS_TTS_MODEL = "eleven_flash_v2_5"
ELEVENLABS_TTS_RATE = 24000
ELEVENLABS_BREAK_S = 0.4  # a [pause]: one breath
ELEVENLABS_LONG_BREAK_S = 0.9  # a [long pause]: after something heavy
ELEVENLABS_LONGEST_BREAK_S = 3.0  # ElevenLabs' own limit per break tag
# Deepgram Nova-3 multilingual (JM 2026-12-18): she may speak Korean or mix English and Korean.
# Deepgram wants model "nova-3" (not nova-3-general) with language "multi"; the hint only
# biases language detection and is ignored by Deepgram unless both of those are set.
# Every Deepgram value (model, language, hint, filler words, punctuate, keyterms, privacy)
# lives in voice/deepgram.py; these names stay here for the code and tests that read them.
DEEPGRAM_MODEL = deepgram.DEEPGRAM_MODEL
DEEPGRAM_LANGUAGE = deepgram.DEEPGRAM_LIVE_LANGUAGE
DEEPGRAM_LANGUAGE_HINT = deepgram.DEEPGRAM_LANGUAGE_HINT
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


def prepare_speech(text, voice_provider=None):
    """The speech-prep step: the reply as the voice should get it, markers turned into the
    voice's own pause for TTS_PROVIDER (or the call's voice provider when the traffic dial
    picked one). Text without markers comes back unchanged.
    When the voice is Kokoro (by setting or by failover from ElevenLabs) and the text has
    Hangul, a short English line is spoken instead; the transcript keeps the reply."""
    name = (voice_provider or tts_provider()).lower()
    if (name == "kokoro" or _fallback["tts"]) and _has_hangul(text):
        return KOKORO_NO_KOREAN
    from voice import slots  # lazy: voice/slots.py imports this module
    slot = slots.VOICES.get(name)
    return slot.prepare(text) if slot is not None else style_mod.strip_markers(text)


_LEADING_BREAK = re.compile(r"^(?:\s*<break\s+time=\"[^\"]+\"\s*/>)+\s*", re.IGNORECASE)


THINKING_LINES = ("Hmm.", "Let me think.", "Well,")  # no "Mm.": the voice says it like "um"
THINKING_CACHE = pathlib.Path(__file__).resolve().parents[1] / "logs" / "thinking_clips.json"


# Synthesized breath clips (filtered noise) were removed 2026-12-18: JM heard them as a
# strange "whoosh" at the start of a call and every ~20 s. Only real spoken thinking sounds
# (THINKING_LINES, in the ElevenLabs voice) play now.


async def thinking_clips(key_name=ELEVENLABS_KEY_NAME):
    """Short thinking sounds ("Hmm.", "Let me think.", "Well,") in the ElevenLabs voice,
    as [(pcm_16bit_mono, sample_rate)], for the gap while the brain writes the reply. Empty
    when the voice is not ElevenLabs or its settings are missing. Cached in
    logs/thinking_clips.json, keyed by voice, model, rate and the voice settings, so clips
    are made once and match the reply voice (ELEVENLABS_STABILITY, STYLE, SIMILARITY, SPEED)."""
    if tts_provider() != "elevenlabs":
        return []
    key = os.environ.get(key_name, "").strip()
    voice = _setting("ELEVENLABS_VOICE_ID")
    model = _setting("ELEVENLABS_TTS_MODEL", ELEVENLABS_TTS_MODEL)
    if not key or not voice:
        return []
    try:
        saved = json.loads(THINKING_CACHE.read_text())
    except (OSError, ValueError):
        saved = {}
    settings = _elevenlabs_voice_settings()
    stamp = f"{voice}|{model}|{ELEVENLABS_TTS_RATE}|" + ",".join(
        f"{k}={v}" for k, v in sorted(settings.items()))
    clips, changed = [], False
    for text in THINKING_LINES:
        entry = (saved.get(stamp) or {}).get(text)
        if entry:
            clips.append((base64.b64decode(entry), ELEVENLABS_TTS_RATE))
            continue
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                    params={"output_format": f"pcm_{ELEVENLABS_TTS_RATE}"},
                    headers={"xi-api-key": key, "Content-Type": "application/json"},
                    json={"text": text, "model_id": model,
                          **({"voice_settings": settings} if settings else {})})
            pcm = response.content if response.status_code == 200 else b""
        except Exception:
            pcm = b""
        if len(pcm) < 2000:  # nothing usable (an error body or an empty take): skip this line
            continue
        clips.append((pcm, ELEVENLABS_TTS_RATE))
        # Wrapped at 32 characters: one long base64 line of quiet audio can contain a 40-hex
        # run, which the secrets scan refuses as a Deepgram-token shape. b64decode skips "\n".
        b64 = base64.b64encode(pcm).decode()
        saved.setdefault(stamp, {})[text] = "\n".join(b64[i:i + 32] for i in range(0, len(b64), 32))
        changed = True
    if changed:
        try:
            THINKING_CACHE.parent.mkdir(parents=True, exist_ok=True)
            THINKING_CACHE.write_text(json.dumps(saved))
        except OSError:
            pass
    return clips


# ELEVENLABS_PAUSE_STYLE: "breaks" (default: <break time="0.4s" /> tags, as tested) or
# "punctuation" ([pause] reads as a comma, [long pause] as a period). ElevenLabs Flash read
# the break tags aloud in live calls (JM 2026-12-18: "it said break time"), so the live call
# runs with "punctuation": the pauses come from the punctuation, and nothing is ever spoken.
def pause_style():
    value = _setting("ELEVENLABS_PAUSE_STYLE", "breaks").lower()
    if value not in ("breaks", "punctuation"):
        raise _SettingError("ELEVENLABS_PAUSE_STYLE must be breaks or punctuation")
    return value


# A reply in a second language is spoken word by word, with a small pause after each word,
# and a little more slowly: JM 2026-12-18 asked for a non-native speaker's second language
# to be much slower, each word broken up, with no pause words read out.
SECOND_SCRIPT = re.compile(r"[\uac00-\ud7af\u3040-\u30ff\u4e00-\u9fff\u0e00-\u0e7f\u0400-\u04ff]")


def _broken_up_for_second_language(text):
    """The words of a second-language reply separated by commas, so the voice says each one
    slowly with a short gap: '안녕하세요, 만나서, 반가워요.' Text in Latin script is unchanged."""
    if not SECOND_SCRIPT.search(text):
        return text
    out = []
    for sentence in re.split(r"(?<=[.!?。！？])\s+", text.strip()):
        words = [w.strip(" ,;:") for w in sentence.split() if w.strip(" ,;:")]
        if not words:
            continue
        joined = ", ".join(words)
        if not re.search(r"[.!?。！？]$", joined):
            joined += "."
        out.append(joined)
    return " ".join(out)


async def _speech_transform(text, text_type, switches=None, voice_provider=None):
    """Pipecat text transform: runs just before synthesis, after the reply is aggregated.
    Pipecat aggregates the reply into sentences before this runs, so a [pause] right after a
    full stop opens the next chunk as a break tag. ElevenLabs Flash reads a tag that opens a
    chunk aloud ("break time 0.4"), so a leading tag is dropped: the gap between two sentences
    is already a pause. With ELEVENLABS_PAUSE_STYLE=punctuation the markers become commas and
    periods instead of tags, so no tag can be spoken. A second-language reply is broken up
    word by word with commas. With TTS_TAGS_ENABLED on, neutral tags are translated for the
    active voice (and unsupported ones dropped) first, just before sending; off = unchanged.
    With TTS_BREATHS_ENABLED on, the breath rules place neutral breath marks first
    (voice/breaths.py, settings-driven) and they are translated for the active voice the same
    way, so a voice with no breath tag drops them; both switches off = unchanged.

    The traffic dial's per-call switches and voice: when `switches` is given (a dict with
    "breaths" and "tags" booleans, the call's resolved plan) those two values decide instead
    of the TTS_BREATHS_ENABLED / TTS_TAGS_ENABLED settings; `voice_provider` is the provider
    serving this call (dial pick or fallback) instead of TTS_PROVIDER. Both None = today."""
    from voice import breaths as breaths_mod  # lazy: voice/breaths.py imports this module
    from voice import tags as tags_mod  # lazy: voice/tags.py imports this module
    voice = (voice_provider or tts_provider()).lower()
    if _fallback["tts"] and voice == "kokoro":
        voice = "elevenlabs"  # Kokoro failed to warm up this process: ElevenLabs is speaking
    table = tags_mod.active_table(voice)
    if switches is None:
        breaths_on, tags_on = breaths_mod.breaths_enabled(), tags_mod.tags_enabled()
    else:
        breaths_on, tags_on = bool(switches.get("breaths")), bool(switches.get("tags"))
    if breaths_on:
        rules = dataclasses.replace(breaths_mod.rules_from_env(), enabled=True)
        text = tags_mod.translate(breaths_mod.place(text, table=table, rules=rules), table=table)
    elif tags_on:
        text = tags_mod.translate(text, table=table)
    if voice == "elevenlabs" and pause_style() == "punctuation":
        out = style_mod.clean(text)
    else:
        out = prepare_speech(text, voice_provider=voice)
        if voice == "elevenlabs":
            out = _LEADING_BREAK.sub("", out)
    return _broken_up_for_second_language(out)


def _attach_speech_prep(service, switches=None, voice_provider=None):
    """Register the speech-prep step on a Pipecat TTS service, when it takes text transforms
    (test doubles without add_text_transformer are returned as they are). `switches` and
    `voice_provider` bind the step to one call's traffic plan (see _speech_transform)."""
    add = getattr(service, "add_text_transformer", None)
    if callable(add):
        if switches is None and voice_provider is None:
            add(_speech_transform)
        else:
            async def transform(text, text_type):
                return await _speech_transform(text, text_type, switches=switches,
                                               voice_provider=voice_provider)
            add(transform)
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


def _deepgram_stt(default_cls, settings_cls, key_name, sample_rate, filler_words=None):
    # Every Deepgram value comes from voice/deepgram.py (today's values when unset): the
    # model, the language settings (STT_LANGUAGE, STT_LANGUAGE_HINT; JM 2026-12-18), the
    # keyterms (DEEPGRAM_KEYTERMS_COMMUNITY) and the privacy switches (DEEPGRAM_REDACT_USAGE,
    # DEEPGRAM_OPT_OUT). filler_words rides on the connection itself: the
    # DEEPGRAM_FILLER_WORDS setting read now (call start), or the per-call value given.
    try:
        options = deepgram.live_settings()
        init = deepgram.live_init()
        if filler_words is not None:
            init["filler_words"] = deepgram.flag_value("filler_words", filler_words)
    except ValueError as error:
        # A bad Deepgram setting is refused naming the setting, never masked as a failover.
        raise _SettingError(str(error)) from None
    return default_cls(api_key=os.environ.get(key_name, "").strip(),
                       sample_rate=sample_rate,
                       settings=settings_cls(**options),
                       **init)


def kokoro_voice(voice=""):
    """The Kokoro voice: KOKORO_VOICE from .env when set, else the voice in
    voice/companion.yaml (af_heart) that the pipeline passes in. JM 2026-12-18: the backup
    voice is switched from .env alone, like the ElevenLabs settings."""
    return _setting("KOKORO_VOICE", voice or "")


def kokoro_speed():
    """KOKORO_SPEED from .env (0.5–2.0, Kokoro's range), or None for Kokoro's own 1.0.
    Unset stays out of the settings dict, so the default settings stay {"voice": ...}."""
    speed = _number("KOKORO_SPEED")
    if speed is not None and not 0.5 <= speed <= 2.0:
        raise _SettingError("KOKORO_SPEED must be between 0.5 and 2.0")
    return speed


def cartesia_speed():
    """CARTESIA_SPEED from .env (0.6 to 1.5, Cartesia Sonic 3's range), or None for Cartesia's
    own 1.0. Unset stays out of the settings, so the default settings stay as today's."""
    speed = _number("CARTESIA_SPEED")
    if speed is not None and not CARTESIA_SPEED_MIN <= speed <= CARTESIA_SPEED_MAX:
        raise _SettingError(f"CARTESIA_SPEED must be between {CARTESIA_SPEED_MIN:g}"
                            f" and {CARTESIA_SPEED_MAX:g}")
    return speed


def _kokoro_tts(default_cls, voice, switches=None):
    settings = {"voice": kokoro_voice(voice)}
    speed = kokoro_speed()
    if speed is not None:
        settings["speed"] = speed
    return _attach_speech_prep(default_cls(settings=default_cls.Settings(**settings)),
                               switches=switches, voice_provider="kokoro")


def _elevenlabs_stt(sample_rate):
    return ElevenLabsRealtimeSTTService(
        api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
        settings=ElevenLabsRealtimeSTTService.Settings(
            model=_setting("ELEVENLABS_STT_MODEL", ELEVENLABS_STT_MODEL)))


def _elevenlabs_voice_settings():
    """The voice settings shared by replies and thinking clips, from the same .env settings;
    unset stays out of the dict (Pipecat's / ElevenLabs' own default)."""
    values = {"stability": _number("ELEVENLABS_STABILITY"), "style": _number("ELEVENLABS_STYLE"),
              "similarity_boost": _number("ELEVENLABS_SIMILARITY"), "speed": _number("ELEVENLABS_SPEED")}
    return {k: v for k, v in values.items() if v is not None}


def cross_turn():
    """Whether each reply's context init carries the previous reply as previous_text:
    ELEVENLABS_CROSS_TURN=1 (true/on) turns it on; unset or off is today's behaviour."""
    return _setting("ELEVENLABS_CROSS_TURN", "").lower() in ("1", "true", "on")


def pair_openers():
    """Whether a reply's short first sentence waits for the sentence that follows so the two
    are spoken as one ElevenLabs request (ELEVENLABS_PAIR_OPENERS=1): a lone "That's alright."
    is read as a bright pitch spike of its own, and pairing it with the sentence after it
    keeps the reading level. Unset or off is today's behaviour."""
    return _setting("ELEVENLABS_PAIR_OPENERS", "").lower() in ("1", "true", "on")


OPENER_MAX_WORDS = 5   # a reply's first sentence up to this many words ...
OPENER_MAX_CHARS = 30  # ... or this many characters, ending . ! or , counts as a short opener


def _is_short_opener(text):
    """A first sentence that stands alone: short, and ending in a period, bang or comma
    ("Oh," "That's alright." "Good morning!"). Anything longer opens the reply itself."""
    words = " ".join(str(text).split())
    return bool(words) and words[-1] in ".!," and (
        len(words.split()) <= OPENER_MAX_WORDS or len(words) <= OPENER_MAX_CHARS)


CROSS_TURN_MAX_CHARS = 300  # how much of the last reply is carried as prosody context


def _carry_tail(text, limit=CROSS_TURN_MAX_CHARS):
    """The last `limit` characters of a reply, trimmed at the front to a word boundary."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[-limit:]
    space = cut.find(" ")
    return cut[space + 1:] if 0 <= space < limit - 1 else cut


def _stitched_elevenlabs(base):
    """A subclass of `base` that keeps the voice's reading level steady.

    Two things, each behind its own .env setting:

    ELEVENLABS_CROSS_TURN=1 — each reply's context init carries the previous reply as
    previous_text. Pipecat's websocket ElevenLabs service opens a new context for every
    reply and sends no prosody context, so the model restarts its reading each turn and the
    pitch resets across turns (JM's 2026-12-18 call: one reply 4.8 st above the rest).
    `previous_text` on the context init is ElevenLabs' request stitching; the websocket
    multi-stream-input accepts it for eleven_multilingual_v2 (scripts/voice_stitch_probe.py:
    three paired takes, the reply's median pitch shifted every time it was sent). Only the
    tail of the last completed reply is kept (CROSS_TURN_MAX_CHARS), and an interrupted reply
    is not carried over.

    ELEVENLABS_PAIR_OPENERS=1 — a reply's short first sentence (a lone "That's alright."
    or "Oh, I see.") is held until the sentence that follows aggregates, and the two go out
    as one TTS request ("That's alright. I sat by the window..."), which reads level instead
    of spiking. The hold happens in _handle_aggregated_text, before Pipecat opens the audio
    context, so no half-spoken turn is left waiting; the reply's end (and any interruption)
    flushes the held opener alone, so nothing is ever dropped. Only the first sentence of a
    reply is held, and only in the LLM turn path — TTSSpeakFrame utterances (thinking clips)
    pass straight through.

    `base` is passed in so tests that swap providers.ElevenLabsTTSService still replace it."""

    class _StitchedElevenLabsTTS(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._turn_texts = {}      # context_id -> the sentences sent in that reply
            self._previous_reply = ""  # the tail of the last completed reply
            self._held_opener = {}     # context_id -> first sentence waiting to pair

        async def _send_text(self, text, context_id):
            if context_id:
                self._turn_texts.setdefault(context_id, []).append(str(text))
            await super()._send_text(text, context_id)

        async def _send_context_init(self, context_id):
            # the parent's message, plus the previous reply as prosody context
            self._context_init_sent.add(context_id)
            msg = {"text": " ", "context_id": context_id}
            if self._voice_settings:
                msg["voice_settings"] = self._voice_settings
            if self._pronunciation_dictionary_locators:
                msg["pronunciation_dictionary_locators"] = [
                    locator.model_dump() for locator in self._pronunciation_dictionary_locators
                ]
            if cross_turn() and self._previous_reply:
                msg["previous_text"] = self._previous_reply
            await self._get_websocket().send(json.dumps(msg))

        async def _handle_aggregated_text(self, src_frame, context_id=None):
            # The reply's first sentence: hold a short opener, or pair a held one with the
            # sentence that follows. Anything else (a later sentence, an explicit context,
            # an utterance with no turn context) goes straight to the parent.
            if (not pair_openers() or context_id is not None
                    or self._expression_formatter is not None):
                return await super()._handle_aggregated_text(src_frame, context_id)
            turn = self._turn_context_id
            if not turn or src_frame.text_type in self._skip_text_types:
                return await super()._handle_aggregated_text(src_frame, context_id)
            if turn in self._held_opener:
                held = self._held_opener.pop(turn)
                combined = dataclasses.replace(
                    src_frame,
                    text=f"{held.text.rstrip()} {src_frame.text.lstrip()}",
                    raw_text=f"{(held.raw_text or held.text).rstrip()} "
                             f"{(src_frame.raw_text or src_frame.text).lstrip()}")
                return await super()._handle_aggregated_text(combined, context_id)
            if not self._turn_texts.get(turn) and _is_short_opener(src_frame.text):
                self._held_opener[turn] = src_frame  # held; nothing spoken yet
                return
            return await super()._handle_aggregated_text(src_frame, context_id)

        async def _handle_llm_response_end(self, frame, direction):
            context_id = self._turn_context_id
            if context_id and context_id in self._held_opener:
                # The reply is ending with an opener still held. Flush the aggregator first
                # so an unfinished final sentence still pairs with it, then speak whatever
                # is still held (the opener alone if the reply was just that) before the
                # parent ends the turn. Nothing is dropped either way.
                remaining = await self._text_aggregator.flush()
                if remaining:
                    await self._handle_aggregated_text(self._aggregated_text_frame(remaining))
                held = self._held_opener.pop(context_id, None)
                if held is not None:
                    await super()._handle_aggregated_text(held, context_id)
            await super()._handle_llm_response_end(frame, direction)

        async def _handle_interruption(self, frame, direction):
            self._held_opener.clear()  # a held opener is never spoken into the next reply
            await super()._handle_interruption(frame, direction)

        async def on_turn_context_completed(self):
            context_id = self._turn_context_id
            texts = self._turn_texts.pop(context_id, []) if context_id else []
            if context_id:
                self._held_opener.pop(context_id, None)
            if texts and cross_turn():
                self._previous_reply = _carry_tail(" ".join(texts))
            await super().on_turn_context_completed()

        async def on_audio_context_interrupted(self, context_id):
            self._turn_texts.pop(context_id, None)
            self._held_opener.pop(context_id, None)
            await super().on_audio_context_interrupted(context_id)

    return _StitchedElevenLabsTTS


def _elevenlabs_tts(sample_rate, switches=None):
    voice_id = _setting("ELEVENLABS_VOICE_ID")
    if not voice_id:
        raise _SettingError("ELEVENLABS_VOICE_ID is not set in .env")
    settings_cls = ElevenLabsTTSService.Settings
    service_cls = (_stitched_elevenlabs(ElevenLabsTTSService)
                   if cross_turn() or pair_openers() else ElevenLabsTTSService)
    service = service_cls(
        api_key=_key(ELEVENLABS_KEY_NAME), sample_rate=sample_rate,
        settings=settings_cls(
            model=_setting("ELEVENLABS_TTS_MODEL", ELEVENLABS_TTS_MODEL), voice=voice_id,
            speed=_number("ELEVENLABS_SPEED"), stability=_number("ELEVENLABS_STABILITY"),
            similarity_boost=_number("ELEVENLABS_SIMILARITY"),
            style=_number("ELEVENLABS_STYLE")))
    return _attach_speech_prep(service, switches=switches, voice_provider="elevenlabs")


def local_voice_url():
    """LOCAL_VOICE_URL: where the local voice server listens (default 127.0.0.1:8770; 8766
    is the live-call page). Only a
    loopback address is accepted; a bad value names the setting, never the value."""
    url = _setting("LOCAL_VOICE_URL", LOCAL_VOICE_URL_DEFAULT).rstrip("/")
    if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$", url):
        raise _SettingError("LOCAL_VOICE_URL must be a loopback http://127.0.0.1 address")
    return url


def _local_voice_settings_cls():
    from dataclasses import dataclass

    from pipecat.services.settings import TTSSettings

    @dataclass
    class LocalVoiceTTSSettings(TTSSettings):
        """Settings for LocalVoiceTTSService: model (which local model) and voice."""
        pass

    return LocalVoiceTTSSettings


class LocalVoiceTTSService(TTSService):
    """Pipecat TTS service for the local voice server: POST /speak, raw PCM streamed back as
    each frame is decoded, so the first sound plays while the rest is still being generated.
    The model and voice ride on the request (the server refuses a model it does not serve)."""

    Settings = _local_voice_settings_cls()
    _settings: Settings

    def __init__(self, *, base_url, settings=None, http_client=None, **kwargs):
        default_settings = self.Settings(model=None, voice=None, language=None)
        if settings is not None:
            default_settings.apply_update(settings)
        super().__init__(push_start_frame=True, push_stop_frames=True,
                         settings=default_settings, **kwargs)
        self._base_url = base_url.rstrip("/")
        self._http_client = http_client  # tests inject an httpx.AsyncClient with a fake transport

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, text, context_id):
        client = self._http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(connect=2.0, read=LOCAL_VOICE_READ_TIMEOUT_S, write=5.0,
                                  pool=5.0))
        try:
            async with client.stream(
                    "POST", f"{self._base_url}/speak",
                    json={"text": text, "voice": self._settings.voice,
                          "model": self._settings.model}) as response:
                if response.status_code != 200:
                    body = await response.aread()
                    detail = body.decode("utf-8", "replace")[:200]
                    yield ErrorFrame(error=f"local voice server error (status "
                                           f"{response.status_code}): {detail}")
                    return
                await self.start_tts_usage_metrics(text)

                async def chunks():
                    async for chunk in response.aiter_raw():
                        if chunk:
                            yield chunk

                async for frame in self._stream_audio_frames_from_iterator(
                        chunks(), in_sample_rate=LOCAL_VOICE_SAMPLE_RATE,
                        context_id=context_id):
                    await self.stop_ttfb_metrics()
                    yield frame
        except Exception as error:
            logger.error(f"{self} local voice server failed: {type(error).__name__}")
            yield ErrorFrame(error=f"local voice server failed ({type(error).__name__})")
        finally:
            if self._http_client is None:
                await client.aclose()
            await self.stop_ttfb_metrics()


def _local_voice_tts(model, sample_rate, switches=None):
    """The local voice server service for TTS_PROVIDER=orpheus|marvis|chatterbox. The voice is
    LOCAL_VOICE from .env (never in code); a missing setting is refused naming it. `switches`
    is this call's traffic-dial switch plan (None = the TTS_BREATHS_ENABLED / TTS_TAGS_ENABLED
    settings)."""
    voice = _setting("LOCAL_VOICE")
    if not voice:
        raise _SettingError("LOCAL_VOICE is not set in .env")
    from pipecat.services.settings import TTSSettings
    service = LocalVoiceTTSService(
        base_url=local_voice_url(), sample_rate=sample_rate,
        settings=TTSSettings(model=model, voice=voice))
    if switches is None:
        return _attach_speech_prep(service)
    return _attach_speech_prep(service, switches=switches, voice_provider=model)


async def local_voice_health(url, model):
    """GET /health on the local voice server: True when it answers ok and serves `model`."""
    async with httpx.AsyncClient(timeout=LOCAL_VOICE_HEALTH_TIMEOUT_S) as client:
        response = await client.get(f"{url}/health")
        response.raise_for_status()
        data = response.json()
    return data.get("status") == "ok" and data.get("model") == model


def _inworld_tts(sample_rate, switches=None):
    voice = _setting("INWORLD_VOICE")  # the voice name is set in .env, never in code
    if not voice:
        raise _SettingError("INWORLD_VOICE is not set in .env")
    service = InworldTTSService(
        api_key=_key(INWORLD_KEY_NAME), sample_rate=sample_rate,
        settings=InworldTTSService.Settings(
            model=_setting("INWORLD_MODEL", INWORLD_TTS_MODEL), voice=voice,
            delivery_mode=_setting("INWORLD_DELIVERY_MODE", INWORLD_DELIVERY_MODE)))
    return _attach_speech_prep(service, switches=switches, voice_provider="inworld")


def _cartesia_tts(sample_rate, switches=None):
    voice_id = _setting("CARTESIA_VOICE_ID")
    if not voice_id:
        raise _SettingError("CARTESIA_VOICE_ID is not set in .env")
    options = {"model": _setting("CARTESIA_MODEL", CARTESIA_TTS_MODEL), "voice": voice_id}
    speed = cartesia_speed()
    if speed is not None:
        options["generation_config"] = GenerationConfig(speed=speed)
    service = CartesiaTTSService(
        api_key=_key(CARTESIA_KEY_NAME), sample_rate=sample_rate,
        settings=CartesiaTTSService.Settings(**options))
    return _attach_speech_prep(service, switches=switches, voice_provider="cartesia")


# Set when the configured voice failed to warm up for this process: the call uses ElevenLabs.
_fallback = {"stt": False, "tts": False}


def _served(on_served, piece, name):
    if callable(on_served):
        on_served(piece, name)


def make_stt(*, default_cls, settings_cls, key_name="DEEPGRAM_API_KEY", sample_rate=16000,
             filler_words=None, provider=None, chain=None, on_served=None, on_fallback=None):
    """The speech-to-text service for STT_PROVIDER (or `provider`, the traffic dial's pick for
    this call). `default_cls` and `settings_cls` are the pipeline's Deepgram class and its
    Settings, passed in so its monkeypatches still apply. `filler_words` is this call's
    connection setting ("true"/"false"); None reads DEEPGRAM_FILLER_WORDS now (today's
    default: on).
    An unknown provider name is refused (never treated as a failover). With a fallback `chain`
    (two or more names: the traffic dial's listening chain) the names are tried in order at
    call start and `on_fallback(piece, from, to, error)` is called for each failure. Without
    a chain, if the configured provider fails to build, the call falls back to the other one
    when its settings are present: deepgram -> ElevenLabs, ElevenLabs -> deepgram only if the
    Deepgram key is set. One log line names the providers; otherwise the error is raised.
    `on_served(piece, name)` is called with the provider that actually served."""
    from voice import slots  # lazy: voice/slots.py imports this module
    name = (provider or stt_provider()).lower()
    names = [n.strip().lower() for n in (chain or []) if n and n.strip()]
    if names and names[0] != name:
        names = [name] + [n for n in names if n != name]
    if len(names) > 1:
        for i, candidate in enumerate(names):
            slot = slots.listening(candidate)  # unknown provider name refused here
            try:
                service = slot.build(sample_rate=sample_rate, default_cls=default_cls,
                                     settings_cls=settings_cls, key_name=key_name,
                                     filler_words=filler_words)
            except Exception as error:
                if isinstance(error, _SettingError) or i == len(names) - 1:
                    raise
                _log_failover("STT", candidate, names[i + 1], error)
                if callable(on_fallback):
                    on_fallback("listening", candidate, names[i + 1], error)
                continue
            _served(on_served, "listening", candidate)
            return service
    slot = slots.listening(name)  # unknown provider name refused here, never a failover
    try:
        service = slot.build(sample_rate=sample_rate, default_cls=default_cls,
                             settings_cls=settings_cls, key_name=key_name,
                             filler_words=filler_words)
        _served(on_served, "listening", name)
        return service
    except Exception as error:
        if isinstance(error, _SettingError):
            raise
        if name == "elevenlabs":
            if not os.environ.get(key_name, "").strip():
                raise
            service = slots.listening("deepgram").build(
                sample_rate=sample_rate, default_cls=default_cls, settings_cls=settings_cls,
                key_name=key_name, filler_words=filler_words)
            _log_failover("STT", "elevenlabs", "deepgram", error)
            if callable(on_fallback):
                on_fallback("listening", "elevenlabs", "deepgram", error)
            _served(on_served, "listening", "deepgram")
            return service
        if not _elevenlabs_ready(tts=False):
            raise
        service = slots.listening("elevenlabs").build(sample_rate=sample_rate)
        _log_failover("STT", name, "elevenlabs", error)
        if callable(on_fallback):
            on_fallback("listening", name, "elevenlabs", error)
        _served(on_served, "listening", "elevenlabs")
        return service


def make_tts(*, default_cls, voice, sample_rate=ELEVENLABS_TTS_RATE, provider=None, chain=None,
             switches=None, log=None, wait_s=None, on_served=None, on_fallback=None):
    """The text-to-speech service for TTS_PROVIDER (or `provider`, the traffic dial's pick for
    this call). `default_cls` is the pipeline's Kokoro class and `voice` the Kokoro voice id
    from voice/companion.yaml. `switches` is this call's resolved switch plan (breaths, tags)
    bound to the speech step (None = the TTS_BREATHS_ENABLED / TTS_TAGS_ENABLED settings).
    An unknown provider name is refused (never treated as a failover). With a fallback `chain`
    (two or more names: the traffic dial's voice chain, e.g. cartesia -> inworld) every
    provider in the chain is built and kept warm, and the call speaks through a FailoverVoice
    (voice/traffic.py) that moves to the next provider mid-call when the serving one stops;
    `log` is the call's ProviderLog and `wait_s` the no-sound time before a fallback.
    Without a chain, if the configured voice failed to warm up or fails to build, the call
    falls back to the other one when it is available: kokoro -> ElevenLabs when its settings
    are present, ElevenLabs -> kokoro (local, always there). One log line names the
    providers; otherwise the error is raised. `on_served(piece, name)` is called with the
    provider that actually served."""
    from voice import slots  # lazy: voice/slots.py imports this module
    name = (provider or tts_provider()).lower()
    names = [n.strip().lower() for n in (chain or []) if n and n.strip()]
    if names and names[0] != name:
        names = [name] + [n for n in names if n != name]
    if len(names) > 1:
        built, built_names, errors = [], [], []
        for i, candidate in enumerate(names):
            slot = slots.voice(candidate)  # unknown provider name refused here
            try:
                service = slot.build(sample_rate=sample_rate, default_cls=default_cls,
                                     voice=voice, switches=switches)
            except Exception as error:
                if isinstance(error, _SettingError):
                    raise
                errors.append(error)
                if not built_names and i + 1 < len(names):
                    _log_failover("TTS", candidate, names[i + 1], error)
                    if callable(on_fallback):
                        on_fallback("voice", candidate, names[i + 1], error)
                continue
            built.append(service)
            built_names.append(candidate)
        if not built:
            raise errors[-1]
        _served(on_served, "voice", built_names[0])
        if len(built) == 1:
            return built[0]
        from voice import traffic  # lazy: voice/traffic.py imports nothing from here
        return traffic.FailoverVoice(built, built_names, log=log, wait_s=wait_s)
    slot = slots.voice(name)  # unknown provider name refused here, never a failover
    try:
        if name == "kokoro" and _fallback["tts"]:
            # Kokoro failed to warm up this process: this call's voice is ElevenLabs.
            service = slots.voice("elevenlabs").build(
                sample_rate=sample_rate, default_cls=default_cls, voice=voice,
                switches=switches)
            _served(on_served, "voice", "elevenlabs")
            return service
        if name in LOCAL_TTS and _fallback["tts"]:
            # No usable local voice server this process: this call's voice is Kokoro.
            service = slots.voice("kokoro").build(
                sample_rate=sample_rate, default_cls=default_cls, voice=voice,
                switches=switches)
            _served(on_served, "voice", "kokoro")
            return service
        service = slot.build(sample_rate=sample_rate, default_cls=default_cls, voice=voice,
                             switches=switches)
        _served(on_served, "voice", name)
        return service
    except Exception as error:
        if isinstance(error, _SettingError):
            raise
        if name == "elevenlabs" or name in HOSTED_TTS or name in LOCAL_TTS or _fallback["tts"]:
            service = slots.voice("kokoro").build(
                sample_rate=sample_rate, default_cls=default_cls, voice=voice,
                switches=switches)
            _log_failover("TTS", name if name != "kokoro" else "elevenlabs", "kokoro", error)
            if callable(on_fallback):
                on_fallback("voice", name if name != "kokoro" else "elevenlabs", "kokoro", error)
            _served(on_served, "voice", "kokoro")
            return service
        if not _elevenlabs_ready(tts=True):
            raise
        service = slots.voice("elevenlabs").build(
            sample_rate=sample_rate, default_cls=default_cls, voice=voice, switches=switches)
        _log_failover("TTS", name, "elevenlabs", error)
        if callable(on_fallback):
            on_fallback("voice", name, "elevenlabs", error)
        _served(on_served, "voice", "elevenlabs")
        return service


async def warm_up(default_cls, voice):
    """Kokoro's first words come over half a second late: say some to nobody before listening.
    ElevenLabs needs no warm-up (returns at once). If Kokoro fails to warm up and the
    ElevenLabs settings are present, this call's voice is ElevenLabs and one line is logged.
    A local voice (TTS_PROVIDER=orpheus|marvis|chatterbox) warms itself at server start; here
    its /health is checked, and a server that is down or serves another model falls back to
    Kokoro with one line logged (a bad LOCAL_VOICE_URL is refused, never a failover)."""
    name = tts_provider()
    if name in LOCAL_TTS:
        url = local_voice_url()  # a bad setting is refused here
        try:
            if not await local_voice_health(url, name):
                raise RuntimeError("local voice server serves another model")
        except Exception as error:
            _log_failover("TTS", name, "kokoro", error)
            _fallback["tts"] = True
        return
    if name != "kokoro":
        return
    try:
        voice_id = kokoro_voice(voice)
        speed = kokoro_speed() or 1.0
        service = default_cls(settings=default_cls.Settings(voice=voice_id, speed=speed))
        async for _ in service._kokoro.create_stream("Hello.", voice=voice_id, lang="en-us",
                                                     speed=speed):
            pass
    except Exception as error:
        if not _elevenlabs_ready(tts=True):
            raise
        _log_failover("TTS", "kokoro", "elevenlabs", error)
        _fallback["tts"] = True
