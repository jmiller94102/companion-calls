"""The Fireworks brain is a switch that is off unless a run turns it on."""
import asyncio

import pytest

from voice import pipeline


def asked(monkeypatch, key_name):
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "Hello."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(key_name, "not-a-real-key")
    brain = pipeline.Brain(None, key_name)
    asyncio.run(brain._write([{"role": "user", "content": "Hi."}]))
    return seen


def test_groq_is_still_the_brain_by_default(monkeypatch):
    seen = asked(monkeypatch, "GROQ_API_KEY")
    assert seen["model"] == "groq/openai/gpt-oss-20b"
    assert seen["api_base"] == pipeline.BRAIN_URL


def test_fireworks_brain_uses_its_own_model_url_and_key(monkeypatch):
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    seen = asked(monkeypatch, "FIREWORKS_API_KEY")
    assert seen["model"].startswith("fireworks_ai/")
    assert seen["api_base"] == "https://api.fireworks.ai/inference/v1"
    assert seen["api_key"] == "not-a-real-key"


def test_fireworks_model_and_effort_come_from_settings(monkeypatch):
    monkeypatch.setenv("FIREWORKS_BRAIN_MODEL", "openai/auto")
    monkeypatch.setenv("FIREWORKS_REASONING_EFFORT", "none")
    seen = asked(monkeypatch, "FIREWORKS_API_KEY")
    assert seen["model"] == "openai/auto"
    assert seen["reasoning_effort"] == "none"
    monkeypatch.delenv("FIREWORKS_BRAIN_MODEL")
    monkeypatch.delenv("FIREWORKS_REASONING_EFFORT")
    seen = asked(monkeypatch, "FIREWORKS_API_KEY")
    assert seen["model"] == pipeline.FIREWORKS_MODEL
    assert seen["reasoning_effort"] == "low"


def test_the_switch_picks_the_fireworks_key_name(monkeypatch):
    names = []

    monkeypatch.setattr(pipeline, "_warm_up", lambda: asyncio.sleep(0))
    monkeypatch.setattr(pipeline._pace, "wait", lambda: asyncio.sleep(0))
    monkeypatch.setattr(pipeline, "_build", lambda *a: stop_build(names, a))
    for value, expected in ((None, "GROQ_API_KEY"), ("fireworks", "FIREWORKS_API_KEY")):
        if value:
            monkeypatch.setenv("BRAIN_PROVIDER", value)
        else:
            monkeypatch.delenv("BRAIN_PROVIDER", raising=False)
        names.clear()
        with pytest.raises(RuntimeError):
            asyncio.run(pipeline.respond(None, None))
        assert names == [expected]


def stop_build(names, args):
    names.append(args[2])
    raise RuntimeError("stop")
