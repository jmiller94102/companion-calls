"""A10 item 5 (updated by JM 2026-12-17): SPEAKING_STYLE=natural adds one short spoken-style
line to the brain's request; off (unset or blank) changes nothing. Offline: the brain call is a
fake litellm.

When natural is on the companion may write [pause] and [long pause] in its reply. A speech-prep
step before the voice turns them into the voice's own pause: ElevenLabs Flash break tags with
the times from settings, Kokoro a comma and a period, any other provider strips them. Markers
are never spoken and never reach the transcript or the assistant context: both get clean text.
With no markers the reply is passed through untouched, so the default checks see no change."""
import asyncio
import json

import pytest

from voice import style

# A made-up env name (not a real key name): this check never reads or prints a real key.
BRAIN_KEY = "TEST_BRAIN_KEY"


def clean_env(monkeypatch):
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "TTS_PROVIDER", "ELEVENLABS_BREAK_S",
                 "ELEVENLABS_LONG_BREAK_S"):
        monkeypatch.delenv(name, raising=False)


def asked(monkeypatch, reply="Hello.", companion_context=None):
    from voice import pipeline
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": reply})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(BRAIN_KEY, "not-a-real-key")
    brain = pipeline.Brain(None, BRAIN_KEY, companion_context=companion_context)
    text = asyncio.run(brain._ask([{"role": "user", "content": "Hi."}], 1))
    return seen, text


def system_of(seen):
    return seen["messages"][0]["content"]


def test_off_by_default_adds_nothing(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    seen, _ = asked(monkeypatch)
    assert system_of(seen) == pipeline.PROMPT
    monkeypatch.setenv("SPEAKING_STYLE", "")
    seen, _ = asked(monkeypatch)
    assert system_of(seen) == pipeline.PROMPT
    monkeypatch.setenv("SPEAKING_STYLE", "off")
    seen, _ = asked(monkeypatch)
    assert system_of(seen) == pipeline.PROMPT


def test_natural_adds_one_short_speaking_style_line(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    seen, _ = asked(monkeypatch)
    system = system_of(seen)
    assert system == pipeline.PROMPT + "\n\n" + style.NATURAL
    line = style.NATURAL.lower()
    assert "short spoken sentences" in line
    assert "contraction" in line
    assert "[pause]" in line and "where a person would pause" in line
    assert "[long pause]" in line and "something heavy" in line
    assert "at most two pauses per reply" in line
    assert '"mm"' in line and '"oh"' in line
    assert "never more than one per reply" in line
    assert len(style.NATURAL) <= 218  # fits the request cap headroom


def test_natural_goes_before_the_memory_brief(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    context = {"resident": {"preferred_name": "Alpha"},
               "memory": {"facts": [{"id": "f1", "text": "Loves gardening", "category": "hobby"}]}}
    seen, _ = asked(monkeypatch, companion_context=context)
    system = system_of(seen)
    assert system.startswith(pipeline.PROMPT + "\n\n" + style.NATURAL + "\n\n")
    assert "Loves gardening" in system


def test_unknown_speaking_style_is_refused(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "shouty")
    with pytest.raises(ValueError, match="SPEAKING_STYLE"):
        style.style_line()


def test_request_stays_under_the_1500_character_cap_with_natural_on(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    seen, _ = asked(monkeypatch)
    # The same request fields the locked A3 request check measures.
    body = {k: seen[k] for k in ("model", "temperature", "max_tokens", "reasoning_effort",
                                 "messages")}
    assert len(json.dumps(body)) < 1500


def test_the_reply_keeps_its_punctuation_for_the_voice_step(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    reply = 'Oh... that sounds like a long day. I\'m glad you called, mm.'
    _, (text, why) = asked(monkeypatch, reply=reply)
    assert why is None and text == reply


def test_prep_for_kokoro_turns_markers_into_punctuation(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    reply = "Oh[pause] that sounds like a long day.[long pause] I'm glad you called."
    assert providers.prepare_speech(reply) == "Oh, that sounds like a long day. I'm glad you called."
    assert providers.prepare_speech("That's heavy[long pause] I'm here.") == "That's heavy. I'm here."
    assert providers.prepare_speech("[pause] Well, hello.") == "Well, hello."


def test_prep_for_elevenlabs_turns_markers_into_break_tags(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    reply = "I'm sorry[pause] that sounds hard.[long pause] I'm here."
    assert providers.prepare_speech(reply) == (
        'I\'m sorry <break time="0.4s" /> that sounds hard. <break time="0.9s" /> I\'m here.')
    monkeypatch.setenv("ELEVENLABS_BREAK_S", "0.25")
    monkeypatch.setenv("ELEVENLABS_LONG_BREAK_S", "1.2")
    assert providers.prepare_speech(reply) == (
        'I\'m sorry <break time="0.25s" /> that sounds hard. <break time="1.2s" /> I\'m here.')


def test_prep_for_any_other_provider_strips_the_markers(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "other")
    assert providers.prepare_speech("Oh[pause] that's hard.[long pause] I'm here.") == (
        "Oh that's hard. I'm here.")


def test_prep_leaves_plain_text_alone(monkeypatch):
    from voice import providers
    reply = "Hello there, mm. I'm glad you called."
    for name in ("kokoro", "elevenlabs", "other"):
        clean_env(monkeypatch)
        monkeypatch.setenv("TTS_PROVIDER", name)
        assert providers.prepare_speech(reply) == reply


class FakeVoice:
    class Settings:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.transforms = []

    def add_text_transformer(self, function, text_type="*"):
        self.transforms.append(function)


def test_the_voice_service_gets_the_speech_prep_step(monkeypatch):
    from voice import providers
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    voice = providers.make_tts(default_cls=FakeVoice, voice="af_heart")
    assert len(voice.transforms) == 1
    out = asyncio.run(voice.transforms[0]("Oh[pause] that's hard.", "sentence"))
    assert out == "Oh, that's hard."


def pushed_by_mouth(monkeypatch, texts):
    """Feed TTSTextFrames through pipeline.Mouth and report what went on downstream."""
    from pipecat.frames.frames import LLMFullResponseEndFrame, TTSTextFrame
    from pipecat.processors.frame_processor import FrameDirection
    from voice import pipeline
    pushed = []

    async def speak(pcm, rate):
        pass

    async def push(frame, *args):
        pushed.append(frame)

    mouth = pipeline.Mouth(speak)
    mouth.push_frame = push
    for text in texts:
        asyncio.run(mouth.process_frame(TTSTextFrame(text, text_type="sentence"),
                                        FrameDirection.DOWNSTREAM))
    asyncio.run(mouth.process_frame(LLMFullResponseEndFrame(), FrameDirection.DOWNSTREAM))
    return mouth, pushed


def test_markers_never_reach_the_transcript_or_the_assistant_context(monkeypatch):
    from pipecat.frames.frames import TTSTextFrame
    clean_env(monkeypatch)
    reply = "Oh[pause] that sounds like a long day.[long pause] I'm here."
    mouth, pushed = pushed_by_mouth(monkeypatch, [reply])
    assert mouth.said == "Oh, that sounds like a long day. I'm here."
    texts = [f.text for f in pushed if isinstance(f, TTSTextFrame)]
    assert texts == ["Oh, that sounds like a long day. I'm here."]
    for frame in pushed:
        text = getattr(frame, "text", "")
        assert "[pause]" not in text and "[long pause]" not in text
        assert "<break" not in text


def test_a_reply_without_markers_passes_through_unchanged(monkeypatch):
    clean_env(monkeypatch)
    reply = "Oh... that sounds like a long day. I'm glad you called, mm."
    mouth, _ = pushed_by_mouth(monkeypatch, [reply])
    assert mouth.said == reply
