"""Plug-in slots: one small interface each for listening, brain and voice.

Staged development plan, "Settings and plug-in slots":

    ListeningSlot   audio in -> words with timings   (a Pipecat speech-to-text service)
    BrainSlot       conversation in -> reply text
    VoiceSlot       text in -> audio                  (a Pipecat text-to-speech service, plus
                                                       the reply's speech prep for that voice)

Today's providers sit behind the interfaces, each chosen by its existing setting, with
today's behaviour unchanged when every setting is unset:

    STT_PROVIDER    deepgram (default) | elevenlabs
    BRAIN_PROVIDER  groq (default) | fireworks
    TTS_PROVIDER    kokoro (default) | elevenlabs | inworld | cartesia |
                    orpheus | marvis | chatterbox (the local voice server, 127.0.0.1)

A provider is one entry in the registry below; a new voice (e.g. a local voice server) is
one more entry. The Pipecat service builders and the call-start failover stay in
voice/providers.py and the slots call into them, so tests that monkeypatch providers keep
working. Key names are passed around, never key values, and this module names no key
literal. The offline batch listening form (one WAV's bytes -> a Transcript with word
timings) is DeepgramListening.listen, backed by voice/stt.py.
"""
import os
from typing import Any, Protocol, runtime_checkable

from voice import providers, stt
from voice import style as style_mod


def _setting(name, default=""):
    return os.environ.get(name, "").strip() or default


@runtime_checkable
class ListeningSlot(Protocol):
    """Audio in -> words with timings: build() returns the Pipecat STT service for a call."""
    name: str

    def build(self, *, sample_rate: int = 16000, default_cls: Any = None,
              settings_cls: Any = None, key_name: str = "") -> Any: ...


@runtime_checkable
class BrainSlot(Protocol):
    """Conversation in (chat messages, system first) -> the reply text."""
    name: str

    async def complete(self, messages: list[dict], *, key_name: str) -> str: ...


@runtime_checkable
class VoiceSlot(Protocol):
    """Text in -> audio: build() returns the Pipecat TTS service for a call; prepare() is the
    reply's speech prep for this voice (pause markers in its own form)."""
    name: str

    def build(self, *, sample_rate: int = 24000, default_cls: Any = None,
              voice: str = "", switches: Any = None) -> Any: ...

    def prepare(self, text: str) -> str: ...


class DeepgramListening:
    name = "deepgram"

    def build(self, *, sample_rate=16000, default_cls=None, settings_cls=None, key_name="",
              filler_words=None):
        """The live Deepgram service for one call. filler_words is this call's connection
        setting ("true"/"false"); None reads DEEPGRAM_FILLER_WORDS (today's default: on)."""
        return providers._deepgram_stt(default_cls, settings_cls,
                                       key_name or stt.DEEPGRAM_KEY_NAME, sample_rate,
                                       filler_words=filler_words)

    def listen(self, audio, *, key_name="", transport=None):
        """One WAV's bytes -> a Transcript with word timings (voice/stt.py, batch Deepgram)."""
        return stt.transcribe_bytes(audio, key_name=key_name or stt.DEEPGRAM_KEY_NAME,
                                    transport=transport)


class ElevenLabsListening:
    name = "elevenlabs"

    def build(self, *, sample_rate=16000, default_cls=None, settings_cls=None, key_name="",
              filler_words=None):
        return providers._elevenlabs_stt(sample_rate)  # filler_words is a Deepgram lever


# Groq's gpt-oss models may reach for one of Groq's built-in tools on their own, even when
# the request offers none; Groq then refuses the whole reply with HTTP 400 "Tool choice is
# none, but model called a tool" (seen on JM's 2026-12-21 phone call with the Groq brain).
# The first request stays exactly as it always was; only after that refusal the Groq brain
# tries again, at once, with an empty tools list and one line telling the model it has no
# tools. A refusal that keeps coming back is raised like any other brain error.
GROQ_TOOL_RETRIES = 2  # extra tries after "Tool choice is none, but model called a tool"
NO_TOOLS_LINE = ("You have no tools or functions. Never call a tool; "
                 "reply with plain words only.")


def _called_a_tool(error):
    """Whether Groq refused the reply because the model called a tool it was not offered."""
    text = str(error).lower()
    return "tool choice is none" in text and "called a tool" in text


def _no_tools_messages(messages):
    """The same messages with the no-tools line added to the first (system) message. The
    brain request always starts with its system message; copies only, the input is not
    changed."""
    messages = [dict(m) for m in messages]
    if messages:
        messages[0]["content"] = f"{messages[0].get('content', '')}\n\n{NO_TOOLS_LINE}"
    return messages


async def _complete(model, url, effort, messages, key_name, retry_tool_calls=False):
    """The one brain request: LiteLLM completion, key read from the environment by name."""
    import litellm
    from voice import pipeline
    tries = 1 + GROQ_TOOL_RETRIES if retry_tool_calls else 1
    for attempt in range(tries):
        asked, extra = (messages, {}) if attempt == 0 else (
            _no_tools_messages(messages), {"tools": []})
        try:
            response = await litellm.acompletion(
                model=model, api_base=url, api_key=os.environ[key_name].strip(),
                messages=asked, reasoning_effort=effort,
                temperature=0.6, max_tokens=400,
                timeout=pipeline.BRAIN_DEADLINE_S, max_retries=0,  # _ask decides what is tried again
                **extra)
            return response.choices[0].message.content or ""
        except Exception as error:
            if attempt + 1 >= tries or not _called_a_tool(error):
                raise


class GroqBrain:
    name = "groq"

    async def complete(self, messages, *, key_name):
        from voice import pipeline
        return await _complete(
            pipeline._setting("GROQ_BRAIN_MODEL", pipeline.BRAIN_MODEL), pipeline.BRAIN_URL,
            pipeline._setting("GROQ_REASONING_EFFORT", "low"), messages, key_name,
            retry_tool_calls=True)


class FireworksBrain:
    name = "fireworks"

    async def complete(self, messages, *, key_name):
        from voice import pipeline
        return await _complete(
            pipeline._setting("FIREWORKS_BRAIN_MODEL", pipeline.FIREWORKS_MODEL),
            pipeline.FIREWORKS_URL,
            pipeline._setting("FIREWORKS_REASONING_EFFORT", "low"), messages, key_name)


class KokoroVoice:
    name = "kokoro"

    def build(self, *, sample_rate=24000, default_cls=None, voice="", switches=None):
        return (providers._kokoro_tts(default_cls, voice) if switches is None
                else providers._kokoro_tts(default_cls, voice, switches=switches))

    def prepare(self, text):
        return style_mod.clean(text)


class ElevenLabsVoice:
    name = "elevenlabs"

    def build(self, *, sample_rate=24000, default_cls=None, voice="", switches=None):
        return (providers._elevenlabs_tts(sample_rate) if switches is None
                else providers._elevenlabs_tts(sample_rate, switches=switches))

    def prepare(self, text):
        pause, long_pause = providers.break_times()
        return style_mod.with_breaks(text, pause, long_pause)


class InworldVoice:
    name = "inworld"

    def build(self, *, sample_rate=24000, default_cls=None, voice="", switches=None):
        return (providers._inworld_tts(sample_rate) if switches is None
                else providers._inworld_tts(sample_rate, switches=switches))

    def prepare(self, text):
        return style_mod.strip_markers(text)


class CartesiaVoice:
    name = "cartesia"

    def build(self, *, sample_rate=24000, default_cls=None, voice="", switches=None):
        return (providers._cartesia_tts(sample_rate) if switches is None
                else providers._cartesia_tts(sample_rate, switches=switches))

    def prepare(self, text):
        return style_mod.strip_markers(text)


class LocalVoice:
    """A local voice server voice (bench: local-voice-bench, outside the repo). One slot per
    model name: the server serves one model and refuses a request for another. The voice name
    is LOCAL_VOICE from .env; the server URL is LOCAL_VOICE_URL."""

    def __init__(self, name):
        self.name = name

    def build(self, *, sample_rate=24000, default_cls=None, voice="", switches=None):
        return providers._local_voice_tts(self.name, sample_rate, switches=switches)

    def prepare(self, text):
        return style_mod.strip_markers(text)


LISTENING = {"deepgram": DeepgramListening(), "elevenlabs": ElevenLabsListening()}
BRAINS = {"groq": GroqBrain(), "fireworks": FireworksBrain()}
VOICES = {"kokoro": KokoroVoice(), "elevenlabs": ElevenLabsVoice(),
          "inworld": InworldVoice(), "cartesia": CartesiaVoice(),
          "orpheus": LocalVoice("orpheus"), "marvis": LocalVoice("marvis"),
          "chatterbox": LocalVoice("chatterbox")}


def listening(name=None):
    """The listening slot for STT_PROVIDER (deepgram default). An unknown name is refused."""
    name = (name or _setting("STT_PROVIDER", "deepgram")).lower()
    if name not in LISTENING:
        raise ValueError(f"unknown STT_PROVIDER {name!r}: use deepgram or elevenlabs")
    return LISTENING[name]


def brain(name=None):
    """The brain slot for BRAIN_PROVIDER (groq default). An unknown name is refused."""
    name = (name or _setting("BRAIN_PROVIDER", "groq")).lower()
    if name not in BRAINS:
        raise ValueError(f"unknown BRAIN_PROVIDER {name!r}: use groq or fireworks")
    return BRAINS[name]


def voice(name=None):
    """The voice slot for TTS_PROVIDER (kokoro default). An unknown name is refused."""
    name = (name or _setting("TTS_PROVIDER", "kokoro")).lower()
    if name not in VOICES:
        raise ValueError(
            f"unknown TTS_PROVIDER {name!r}: use kokoro, elevenlabs, inworld, cartesia, "
            "orpheus, marvis or chatterbox")
    return VOICES[name]
