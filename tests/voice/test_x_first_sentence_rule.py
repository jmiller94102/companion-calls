"""The rewritten first-sentence rule (unlocked test_x_* guard; pairs with the TEST-CHANGE on
tests/voice/fixtures/a6_context_alpha_c101.json and tests/voice/test_a9_empathy.py).

JM 2026-12-21 (live-call feedback): replies sounded stale and repeated her words back. On the
real Fireworks brain (bench/brain-tune, 20 turns per variant) 12 of 20 replies repeated 3+
consecutive words of her turn with the old prompt and gentle line, 0 of 20 with the rewrite
plus the live call's default mission. The prompt sentence keeps the old sentence's 65 characters
so the prompt stays at 1145 characters and the locked A3/A10 1500-character request caps hold."""
import asyncio

import yaml

from tests.contract.docspec import ROOT
from voice import pipeline, style

COMPANION_YAML = ROOT / "voice/companion.yaml"
OLD_RULE = "reflects what she just said, in her own words"
NEW_RULE = "The first sentence reacts in fresh words; never repeat her words."
OLD_GENTLE = "Mirror her last few words now and then, without asking."
NEW_GENTLE = "React to what she said in your own words; never echo hers."


def test_the_prompt_no_longer_asks_her_to_reflect_in_her_own_words():
    prompt = yaml.safe_load(COMPANION_YAML.read_text())["prompt"]
    assert NEW_RULE in prompt
    assert OLD_RULE not in prompt and "in her own words" not in prompt
    assert len(prompt) == 1145, "the prompt keeps its length so the A3/A10 request caps hold"
    assert pipeline.PROMPT == prompt
    # the rules that must survive the rewrite
    for rule in ("Follow her lead", "only if it fits", "one gentle question",
                 "sad or tender, reflect only: no question", "Never ask a question every turn",
                 "if she declines, let it go", "one thing you hope to talk about",
                 "drop it the moment", "When she says goodbye", "never claim to be human",
                 "no medical, financial or legal advice", "never use guilt or pressure",
                 "Plain words only", "two or three short sentences (6 to 14 words)"):
        assert rule in prompt, f"rule missing after the rewrite: {rule}"


def test_the_gentle_line_no_longer_asks_her_to_mirror_her_words():
    assert NEW_GENTLE in style.GENTLE
    assert OLD_GENTLE not in style.GENTLE and "mirror her" not in style.GENTLE.lower()
    # what the gentle line is pinned for stays
    assert "[pause]" in style.GENTLE
    assert 'Do not start a reply with "um", "uh", "mm" or "hmm"' in style.GENTLE
    assert 'one "mm" or "oh"' not in style.GENTLE
    assert "never open two replies the same way" in style.GENTLE
    assert "one turn in three" in style.GENTLE


def test_the_gentle_request_with_the_prompt_stays_under_the_caps(monkeypatch):
    import json
    clean = ("SPEAKING_STYLE", "BRAIN_VARIETY", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
             "FIREWORKS_REASONING_EFFORT")
    for name in clean:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "That sounds nice."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv("FAKE_BRAIN_TOKEN", "not-a-real-key")
    asyncio.run(pipeline.Brain(None, "FAKE_BRAIN_TOKEN")._write(
        [{"role": "user", "content": "Hi."}]))
    body = {k: seen[k] for k in ("model", "temperature", "max_tokens", "reasoning_effort",
                                 "messages")}
    assert len(json.dumps(body)) < 1500
