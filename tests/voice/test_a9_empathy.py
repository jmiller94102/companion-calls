"""A9 (draft check): the empathy and good-sample tuning, all offline, no database.

Covers the refinements from the diagnosis (docs/progress/A-voice.md "Good-sample analysis"):
  - voice/companion.yaml prompt: react in fresh words first, one question only if it fits, no
    question after a sad or tender turn, let a decline go, at most one intention, warm closing;
    product rules kept; pipeline.PROMPT is the configured prompt (A6 still green).
  - voice/director.py: at most one steer per call; a decline is FOLLOW_UP and no goal; the 46
    locked move fixtures still agree 46/46 (the change is additive).
  - voice/missions.py: next_nudge() returns at most one nudge, prefers an event, drops on
    decline, skips a goal already raised; nudges() is unchanged.
  - voice/brief.py: her memory and at most one intention, at most 600 characters, no intention
    after a comfort or label move or after a long story from her.
  - voice/pipeline.py: with a companion context the system message is the prompt plus the
    brief; without one (the locked A3 request check) it is the prompt alone, under 1500 chars.
  - voice/adherence.py: the plain-code scorecard separates the good sample (known good) from
    the canned seed lines (known bad).
  - voice/testing/live_call.py: the browser runner exists with / and /ws, and names no key."""
import asyncio
import copy
import json
import os
import re
import socket

import pytest
import yaml

from tests.contract.docspec import ROOT
from tests.voice.test_a3_latency import require_golden

CONTEXT_JSON = ROOT / "tests/voice/fixtures/a6_context_alpha_c101.json"
MOVES_JSON = ROOT / "tests/voice/fixtures/a6_moves.json"
COMPANION_YAML = ROOT / "voice/companion.yaml"
SAMPLE_TXT = ROOT / "fixtures/golden/sample_call.txt"
SAMPLE_SPEAKERS = ROOT / "fixtures/golden/sample_call.speakers.json"
SEED_TURNS = ROOT / "db/seed/fixtures/turns.json"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Nothing may leave this Mac."""
    real = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a connection to {address[0]} was tried: the test must stay local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


def seed_context():
    return json.loads(CONTEXT_JSON.read_text())


def sample_turns():
    """The good sample transcript as turns (R: resident, C: companion), split lines merged."""
    turns, current = [], None
    for line in SAMPLE_TXT.read_text(encoding="utf-8").splitlines():
        if line.startswith(("R:", "C:")):
            if current:
                turns.append(current)
            current = {"speaker": "resident" if line.startswith("R:") else "companion",
                       "text": line[2:].strip()}
        elif current is not None and line.strip():
            current["text"] += " " + line.strip()
    if current:
        turns.append(current)
    return turns


def test_the_prompt_reflects_her_first_and_does_not_force_a_question_every_turn():
    config = yaml.safe_load(COMPANION_YAML.read_text())
    prompt = config["prompt"]
    assert "Follow her lead" in prompt
    assert "reacts in fresh words" in prompt and "never repeat her words" in prompt
    assert "only if it fits" in prompt and "one gentle question" in prompt
    assert "sad or tender, reflect only: no question" in prompt
    assert "Never ask a question every turn" in prompt
    assert "if she declines, let it go" in prompt
    assert "one thing you hope to talk about" in prompt and "drop it the moment" in prompt
    assert "When she says goodbye" in prompt
    assert "two to four words" not in prompt and "Then one gentle comment or question" not in prompt
    for rule in ("never claim to be human", "no medical, financial or legal advice",
                 "never use guilt or pressure", "Plain words only"):
        assert rule in prompt, f"product rule missing: {rule}"
    from voice import pipeline
    assert pipeline.PROMPT == prompt


def test_the_director_steers_at_most_once_and_respects_a_decline():
    from voice import director
    context = seed_context()
    context = copy.deepcopy(context)
    context["mission"]["goals"][0]["status"] = "open"
    goal_id = context["mission"]["goals"][0]["id"]
    stalled = [{"turn_no": 1, "speaker": "companion", "text": "How are you today?"},
               {"turn_no": 2, "speaker": "resident", "text": "Not much."}]
    first = director.pick_move(context, stalled)
    assert first.move == "steer" and str(first.mission_goal_id) == str(goal_id)
    steered = stalled + [{"turn_no": 3, "speaker": "companion", "text": "How is the garden?",
                          "move": "steer", "mission_goal_id": str(goal_id)},
                         {"turn_no": 4, "speaker": "resident", "text": "Not much."}]
    second = director.pick_move(context, steered)
    assert second.move == "follow_up" and second.mission_goal_id is None, \
        "a second steer in the same call is not allowed"
    for text in ("No thanks.", "Not now.", "I'd rather not.", "No.", "Let's not."):
        turns = [{"turn_no": 1, "speaker": "resident", "text": text}]
        move = director.pick_move(context, turns)
        assert move.move == "follow_up" and move.mission_goal_id is None, text


def test_the_locked_move_fixtures_still_all_agree():
    from voice import director
    cases = json.loads(MOVES_JSON.read_text())["moves"]
    missed = [(c["id"], c["expected"], str(director.pick_move(c["context"], c["turns"]).move))
              for c in cases
              if str(director.pick_move(c["context"], c["turns"]).move) != c["expected"]]
    assert not missed, f"the additive rules changed a locked fixture: {missed}"


def test_next_nudge_gives_at_most_one_and_drops_on_decline():
    from voice import missions
    context = seed_context()
    nudge = missions.next_nudge(context, [])
    assert nudge is not None and nudge["type"] == "event" and nudge["text"] == "Holiday crafts"
    assert missions.nudges(context, [])[0] == nudge, "next_nudge picks the first of nudges()"
    declined = [{"turn_no": 1, "speaker": "resident", "text": "No thanks, not today."}]
    assert missions.next_nudge(context, declined) is None, "a decline drops the nudge"
    goal_context = copy.deepcopy(context)
    goal_context["events"] = []
    goal_context["mission"]["goals"][0]["status"] = "open"
    gid = goal_context["mission"]["goals"][0]["id"]
    raised = [{"turn_no": 1, "speaker": "companion", "text": "How are you?",
               "move": "steer", "mission_goal_id": str(gid)}]
    assert missions.next_nudge(goal_context, [])["id"] == gid
    assert missions.next_nudge(goal_context, raised) is None, "a goal already raised is not raised again"
    before = copy.deepcopy((context, declined))
    assert missions.next_nudge(context, declined) == missions.next_nudge(context, declined)
    assert (context, declined) == before


def test_brief_is_short_with_her_memory_and_at_most_one_intention():
    from voice import brief
    context = seed_context()
    text = brief.brief(context, [], "follow_up")
    assert len(text) <= brief.MAX_CHARS
    assert "About Alpha:" in text and "Alpha" in text
    assert "People:" in text and "Lily" in text
    assert "Recently:" in text
    assert text.count("If it fits, you may gently bring up:") == 1
    assert "Holiday crafts" in text
    for move in ("comfort", "label", "laugh"):
        assert "If it fits, you may gently bring up:" not in brief.brief(context, [], move), move
    long_story = [{"turn_no": 1, "speaker": "resident", "text": " ".join(["word"] * 40)}]
    assert "If it fits, you may gently bring up:" not in brief.brief(context, long_story, "follow_up")
    assert len(brief.brief(context, long_story, "follow_up")) <= brief.MAX_CHARS


def test_the_brain_sends_prompt_alone_without_context_and_prompt_plus_brief_with_it(monkeypatch):
    from voice import pipeline
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    seen = []

    async def fake(**kwargs):
        seen.append(kwargs["messages"])
        message = type("M", (), {"content": "That sounds nice. Tell me more?"})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    turns = [{"role": "user", "content": "I have a Scrabble Club that I started here."}]
    plain = pipeline.Brain(None, "GROQ_API_KEY")
    asyncio.run(plain._write(turns))
    assert seen[-1][0] == {"role": "system", "content": pipeline.PROMPT}
    assert len(json.dumps(seen[-1])) < 1500, "the locked A3 request cap still holds"
    with_ctx = pipeline.Brain(None, "GROQ_API_KEY", companion_context=seed_context())
    asyncio.run(with_ctx._write(turns))
    system = seen[-1][0]["content"]
    assert system.startswith(pipeline.PROMPT + "\n\n")
    assert "About Alpha:" in system and "gently bring up" in system
    assert len(system) < 2000


def test_the_scorecard_separates_the_good_sample_from_the_canned_seed():
    require_golden(SAMPLE_TXT)
    from voice import adherence
    good = adherence.score(sample_turns())
    assert good["companion_turns"] == 24 and good["resident_turns"] == 24
    assert abs(good["resident_word_share"] - 0.580) < 0.01
    assert abs(good["companion_words_per_turn_mean"] - 19.1) < 0.2
    assert good["echo_share"] >= 0.35, "the sample reflects her words"
    assert good["question_after_comfort"] == 0
    share = adherence.time_share_from_segments(json.loads(SAMPLE_SPEAKERS.read_text()))
    assert abs(share - 0.656) < 0.005
    assert adherence.grade({**good, "resident_time_share": share}) == {"talk_share": "strong",
                                                                      "echo": "strong"}
    seed = adherence.score(json.loads(SEED_TURNS.read_text()))
    assert seed["echo_share"] < 0.10, "the canned seed lines do not reflect her words"
    assert adherence.grade({**seed, "resident_time_share": 0.59})["echo"] == "weak"


def test_the_live_call_runner_has_the_page_and_socket_and_names_no_key():
    from voice.testing import live_call
    app = live_call.make_app()
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/" in paths and "/ws" in paths
    assert "getUserMedia" in live_call.PAGE and "WebSocket" in live_call.PAGE
    context = live_call.empty_context("Test")
    assert context["resident"]["preferred_name"] == "Test" and "companion" in context
    source = (ROOT / "voice/testing/live_call.py").read_text()
    for word in ("api_key", "_API_KEY", "GROQ_API", "DEEPGRAM_API", "FIREWORKS_API"):
        assert word not in source, f"live_call.py names {word}"
    assert "127.0.0.1" in source, "the server listens on 127.0.0.1 only"
