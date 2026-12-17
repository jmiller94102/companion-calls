"""A10 item 6 (unlocked): SPEAKING_STYLE=natural adds one short spoken-style line to the
brain's request; off (unset or blank) changes nothing. Offline: the brain call is a fake litellm.
The reply text reaches the voice step as written: the pipeline strips no punctuation."""
import asyncio
import json

import pytest

from voice import style

# A made-up env name (not a real key name): this check never reads or prints a real key.
BRAIN_KEY = "TEST_BRAIN_KEY"


def clean_env(monkeypatch):
    monkeypatch.delenv("SPEAKING_STYLE", raising=False)
    monkeypatch.delenv("BRAIN_PROVIDER", raising=False)
    monkeypatch.delenv("FIREWORKS_BRAIN_MODEL", raising=False)
    monkeypatch.delenv("FIREWORKS_REASONING_EFFORT", raising=False)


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
    assert "contraction" in line
    assert "..." in line and "periods" in line
    assert '"mm"' in line and '"oh"' in line
    assert "never more than one filler" in line
    assert len(style.NATURAL) <= 200  # fits the request cap headroom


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
