"""The live call's default mission (untracked-test style name test_x_*: a new guard, unlocked).

JM 2026-12-21 (live-call feedback): the test call had no mission and no events, so the prompt's
"If there is one thing you hope to talk about" had nothing to work with. A live call with no
planned mission now gets one gentle open goal, in the shape voice/precall.py returns; plain
code (voice/director.py, voice/missions.py, voice/brief.py) still decides when it is offered.
Offline: no network, no database."""
import copy

from db import contract
from voice import brief, director, missions
from voice.testing import live_call


def test_empty_context_carries_one_open_default_goal():
    ctx = live_call.empty_context("Test")
    mission = ctx["mission"]
    assert mission is not None and set(mission) == {
        "id", "call_id", "resident_id", "planned_at", "planner_model", "goals"}
    assert len(mission["goals"]) == 1
    goal = mission["goals"][0]
    assert set(goal) == {"id", "kind", "text", "why", "added_by", "status", "covered_turn_no",
                         "rolled_from_goal_id", "event_id"}
    assert goal["status"] == str(contract.GoalStatus.OPEN)
    assert goal["kind"] == str(contract.GoalKind.FOLLOWUP)
    assert goal["text"] == live_call.DEFAULT_MISSION_GOAL
    assert goal["text"].startswith("Ask what she did today")


def test_with_default_mission_fills_only_a_missing_mission():
    missing = {**live_call.empty_context("Test"), "mission": None}
    filled = live_call.with_default_mission(missing)
    assert filled["mission"] == live_call.default_mission()
    assert missing["mission"] is None, "the input is not changed"
    planned = copy.deepcopy(live_call.empty_context("Test"))
    planned["mission"]["goals"][0]["text"] = "Ask about the garden"
    assert live_call.with_default_mission(planned)["mission"]["goals"][0]["text"] == \
        "Ask about the garden", "a planned mission is never replaced"


def test_the_brief_offers_the_default_goal_when_it_fits_and_holds_it_back_after_sad_news():
    ctx = live_call.empty_context("Test")
    turns = [{"turn_no": 1, "speaker": "resident", "text": "Good morning, dear."}]
    line = "If it fits, you may gently bring up: " + live_call.DEFAULT_MISSION_GOAL + "."
    text = brief.brief(ctx, turns, str(contract.Move.FOLLOW_UP))
    assert line in text and len(text) <= brief.MAX_CHARS
    assert "one thing you might gently bring up" in text
    for move in (contract.Move.COMFORT, contract.Move.LABEL, contract.Move.LAUGH):
        assert "gently bring up" not in brief.brief(ctx, turns, str(move))
    # without any mission there is no intention line (the old empty call)
    none = {**ctx, "mission": None}
    assert "gently bring up" not in brief.brief(none, turns, str(contract.Move.FOLLOW_UP))


def test_the_default_goal_is_raised_once_and_dropped_on_a_decline():
    ctx = live_call.empty_context("Test")
    goal_id = ctx["mission"]["goals"][0]["id"]
    turns = [{"turn_no": 1, "speaker": "resident", "text": "Not much."}]
    move = director.pick_move(ctx, turns)
    assert move.move == contract.Move.STEER and str(move.mission_goal_id) == goal_id
    first = missions.next_nudge(ctx, turns)
    assert first == {"type": "goal", "id": goal_id, "text": live_call.DEFAULT_MISSION_GOAL}
    # raised on this call: not offered again
    raised = turns + [{"turn_no": 2, "speaker": "companion", "text": "How was your day?",
                       "move": "steer", "mission_goal_id": goal_id}]
    assert missions.next_nudge(ctx, raised) is None
    # she declined: let it go
    declined = turns + [{"turn_no": 2, "speaker": "resident", "text": "No thanks, not now."}]
    assert missions.next_nudge(ctx, declined) is None


def test_the_default_mission_names_no_resident_and_no_key():
    mission = live_call.default_mission()
    assert mission["call_id"] is None and mission["resident_id"] is None
    text = str(mission).lower()
    for word in ("api_key", "_api_key", "fireworks", "deepgram", "groq"):
        assert word not in text
