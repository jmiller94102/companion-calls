"""A7: missions and event nudges in calls.

voice/missions.py: nudges(context, turns) -> list of nudges the companion may still make on
this call, in plain code (no model, no network, no clock, no random):

  {"type": "goal",  "id": <mission goal id>, "text": <goal text>}
      one for each open goal of context["mission"] (covered, rolled over and dropped goals are
      done); in the order the context gives them.
  {"type": "event", "id": <event id>, "text": <event title>}
      one for each upcoming event in context["events"] that starts at most 7 days after the
      call's scheduled_at, unless the event has a mission goal pointing at it (then the goal
      carries it) or a turn already names the event's title (then she raised it herself).

Goals come before events. Each fixture's nudge list must equal its expected list exactly.
Fixtures: one from the seed (the locked A6 seed context for Alpha's call c101, read from
tests/voice/fixtures/a6_context_alpha_c101.json) and made-up sim-style contexts around it.
Every test is offline and reads no database."""
import copy
import importlib
import json

from tests.contract.docspec import ROOT

FIXTURES = ROOT / "tests/voice/fixtures/a7_nudges.json"
GOAL, EVENT = "goal", "event"


def missions():
    """The module under test, imported inside the tests so a missing module is a red test."""
    return importlib.import_module("voice.missions")


def fixtures():
    return json.loads(FIXTURES.read_text())["fixtures"]


def context_of(fixture):
    if "seed_context" in fixture:
        return json.loads((FIXTURES.parent / fixture["seed_context"]).read_text())
    return copy.deepcopy(fixture["context"])


def test_each_fixtures_nudge_list_equals_the_expected_list_exactly():
    m = missions()
    cases = fixtures()
    assert len(cases) >= 10, "enough fixtures to pin every rule"
    for case in cases:
        got = m.nudges(context_of(case), copy.deepcopy(case["turns"]))
        assert got == case["expected"], f"{case['id']}: {got!r} != {case['expected']!r}"


def test_the_fixtures_cover_goals_events_both_and_neither():
    expected = [case["expected"] for case in fixtures()]
    types = [{n["type"] for n in nudges} for nudges in expected]
    assert any(t == {GOAL} for t in types), "a goal-only fixture"
    assert any(t == {EVENT} for t in types), "an event-only fixture"
    assert any(t == {GOAL, EVENT} for t in types), "a goal-and-event fixture"
    assert any(t == set() for t in types), "an empty fixture"
    for nudges in expected:
        for nudge in nudges:
            assert set(nudge) == {"type", "id", "text"} and nudge["id"] and nudge["text"], nudge


def test_nudges_is_deterministic_and_does_not_change_its_inputs():
    m = missions()
    for case in fixtures():
        context, turns = context_of(case), copy.deepcopy(case["turns"])
        before = copy.deepcopy((context, turns))
        first, second = m.nudges(context, turns), m.nudges(context, turns)
        assert first == second == case["expected"], case["id"]
        assert (context, turns) == before, f"{case['id']}: nudges changed its inputs"


def test_missions_is_plain_code_with_no_model_or_network():
    source = (ROOT / "voice/missions.py").read_text().lower()
    for forbidden in ("litellm", "ollama", "openai", "anthropic", "httpx", "requests", "urllib",
                      "socket", "temperature", "acompletion", "random", "datetime.now"):
        assert forbidden not in source, f"voice/missions.py names {forbidden}: not plain code"
