"""Brain variety for the gentle style (JM 2026-12-21, live-call finding), all offline.

On JM's live calls nearly every reply opened with a stock lead-in ("It sounds like",
"I wonder") and ended in a question: the old gentle style line asked for exactly that.
This covers the rewrite (voice/style.py GENTLE) and the per-reply variety line
(voice/variety.py, added by voice/pipeline.py Brain._write only with the gentle style):
  - the gentle line no longer teaches the stock lead-ins and now asks for fresh words and
    plain, warm endings, with questions the exception
  - nudge() is plain code: no model, no network, no clock, no random; it reads the turn's
    messages (never changes them) and says how the companion's own recent replies began
    and whether the last one asked a question
  - after a reply that asked a question, the next request is told not to ask one
  - the first reply of a call, and every reply while the style is off or natural, or
    BRAIN_VARIETY=off, carries no variety line
The brain call is a fake litellm; no key and no connection is real."""
import asyncio
import copy

import pytest

from voice import style, variety

BRAIN_KEY = "TEST_BRAIN_KEY"  # a made-up env name (not a real key), like the A10 check


def clean_env(monkeypatch):
    for name in ("SPEAKING_STYLE", "BRAIN_VARIETY", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "TTS_PROVIDER", "TTS_TAGS_ENABLED",
                 "TTS_TAGS_MAX_PER_REPLY"):
        monkeypatch.delenv(name, raising=False)


def written(monkeypatch, messages, context=None):
    """What Brain._write asked the (fake) brain for, given the turn's messages."""
    from voice import pipeline
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "That sounds nice."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv(BRAIN_KEY, "not-a-real-key")
    brain = pipeline.Brain(None, BRAIN_KEY, companion_context=context)
    asyncio.run(brain._write(messages))
    return seen["messages"][0]["content"]


def history(*replies, resident="I had a quiet morning."):
    """A call so far: her turn, then each of the companion's replies with her answers."""
    messages = []
    for i, reply in enumerate(replies):
        messages.append({"role": "user", "content": resident})
        messages.append({"role": "assistant", "content": reply})
    messages.append({"role": "user", "content": resident})
    return messages


def test_the_gentle_line_no_longer_teaches_the_stock_lead_ins():
    gentle = style.GENTLE.lower()
    assert "label it softly" not in gentle
    assert '"it sounds like..."' not in gentle and '"it feels like..."' not in gentle
    assert 'wonder aloud ("i wonder' not in gentle
    assert "stock lead-ins" in gentle
    assert "never open two replies the same way" in gentle
    assert "not a question" in gentle and "one turn in three" in gentle
    # what the gentle line is kept for (test_live_session pins these too)
    assert "[pause]" in style.GENTLE
    assert 'Do not start a reply with "um", "uh", "mm" or "hmm"' in style.GENTLE
    assert 'one "mm" or "oh"' not in style.GENTLE


def test_the_setting_is_on_by_default_and_off_refuses_nothing_real(monkeypatch):
    clean_env(monkeypatch)
    assert variety.enabled() is True
    monkeypatch.setenv("BRAIN_VARIETY", "off")
    assert variety.enabled() is False
    monkeypatch.setenv("BRAIN_VARIETY", "on")
    assert variety.enabled() is True
    monkeypatch.setenv("BRAIN_VARIETY", "sometimes")
    with pytest.raises(ValueError, match="BRAIN_VARIETY"):
        variety.enabled()


def test_the_nudge_is_empty_on_the_first_reply_and_names_no_model():
    assert variety.nudge([]) == ""
    assert variety.nudge([{"role": "user", "content": "Hello."}]) == ""
    assert variety.nudge(None) == ""


def test_the_nudge_reminds_the_brain_of_its_own_openers():
    messages = history("It sounds like you had a lovely morning.",
                       "The soup sounds warm and filling.")
    line = variety.nudge(messages)
    assert line.startswith('You have already begun replies with: "the soup sounds"')
    assert '"it sounds like"' in line
    assert "one gentle question if it truly fits" in line


def test_the_nudge_forbids_a_question_after_one_was_asked():
    asked = history("That sounds like a slow day. Did you sleep well?")
    line = variety.nudge(asked)
    assert "No question this time" in line
    assert "one gentle question if it truly fits" not in line
    settled = history("That sounds like a slow day. I am glad you called.")
    assert "No question this time" not in variety.nudge(settled)


def test_plain_code_allows_a_question_at_most_one_reply_in_three():
    # the first reply of a call, and a call with no questions yet: allowed
    assert variety.question_allowed([]) is True
    assert variety.question_allowed(history("I am glad you called.")) is True
    # one question, then even one quiet reply: still not allowed (never two in a row)
    assert variety.question_allowed(history("Are you tired?")) is False
    assert variety.question_allowed(history("Are you tired?", "That is a long day.")) is False
    # two quiet replies after the question: allowed again
    assert variety.question_allowed(
        history("Are you tired?", "That is a long day.", "I am glad you called.")) is True
    # so at most one of any three replies in a row can end with a question
    asked = [variety.asks_question(r) for r in
             ("Did you sleep?", "That sounds hard.", "I hear you.", "How is the soup?")]
    assert sum(asked[:3]) <= 1 and sum(asked[1:]) <= 1


def test_the_nudge_reads_pause_markers_and_trailing_quotes_as_no_words():
    assert variety.opener("[pause] Oh, that sounds hard.") == "oh that sounds"
    asked = history('So the garden is coming along?[pause] "You planted the tomatoes?"')
    assert variety.asks_question(asked[-2]["content"]) is True
    assert variety.asks_question("That is good to hear.") is False


def test_the_nudge_is_plain_code_deterministic_and_changes_nothing():
    messages = history("It sounds like you had a quiet morning. Are you tired?",
                       "Mm, three weeks is a long time with a puzzle.")
    before = copy.deepcopy(messages)
    first, again = variety.nudge(messages), variety.nudge(messages)
    assert first == again
    assert messages == before


def test_the_brain_request_carries_the_variety_line_only_with_the_gentle_style(monkeypatch):
    from voice import pipeline
    clean_env(monkeypatch)
    # the first reply of a call: the request is the prompt plus the gentle line, nothing else
    monkeypatch.setenv("SPEAKING_STYLE", "gentle")
    assert written(monkeypatch, [{"role": "user", "content": "I had a quiet morning."}]) \
        == pipeline.PROMPT + "\n\n" + style.GENTLE
    # a later reply: the variety line follows the gentle line
    messages = history("It sounds like a slow day. Did you sleep well?")
    system = written(monkeypatch, messages)
    assert system.startswith(pipeline.PROMPT + "\n\n" + style.GENTLE + "\n\n")
    assert "No question this time" in system
    # natural, or BRAIN_VARIETY=off: no variety line, exactly as before
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    assert written(monkeypatch, messages) == pipeline.PROMPT + "\n\n" + style.NATURAL
    monkeypatch.setenv("SPEAKING_STYLE", "gentle")
    monkeypatch.setenv("BRAIN_VARIETY", "off")
    assert written(monkeypatch, messages) == pipeline.PROMPT + "\n\n" + style.GENTLE


def test_the_variety_line_goes_before_the_tags_block_and_the_brief(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("SPEAKING_STYLE", "gentle")
    monkeypatch.setenv("TTS_PROVIDER", "inworld")
    monkeypatch.setenv("TTS_TAGS_ENABLED", "on")
    context = {"resident": {"preferred_name": "Alpha"},
               "memory": {"facts": [{"id": "f1", "text": "Loves gardening",
                                     "category": "hobby"}]}}
    messages = history("You finished the puzzle. What is on it?")
    system = written(monkeypatch, messages, context=context)
    variety_at = system.index("You have already begun replies with:")
    assert variety_at < system.index("About Alpha:") \
        and variety_at < system.index("Spoken tags:"), "the variety line rides the style line"
