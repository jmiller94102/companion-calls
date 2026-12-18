"""B7 fast guard: the simulated companion steers to an open mission goal once a call, only
when missions are on, and never on the closing turn. Offline, no model, no database."""
import uuid

from db import contract
from sim import companion


def _context(goals):
    return {"preferred_name": "Mabel", "sim_seed": 7, "mission_goals": list(goals)}


def _turns(said="I was out in the garden."):
    return [{"turn_no": 1, "speaker": contract.Speaker.COMPANION, "text": "Hello Mabel."},
            {"turn_no": 2, "speaker": contract.Speaker.RESIDENT, "text": said}]


def test_with_missions_on_the_companion_steers_to_the_first_open_goal_once():
    goal_id = str(uuid.uuid4())
    context = _context([{"id": goal_id, "kind": "wellbeing", "text": "Ask how she is today"}])
    first = companion.pick_move(context, _turns())
    assert first.move == contract.Move.STEER
    assert str(first.mission_goal_id) == goal_id
    assert first.reason == "Ask how she is today"
    second = companion.pick_move(context, _turns())
    assert second.move != contract.Move.STEER and second.mission_goal_id is None


def test_with_missions_off_the_companion_never_steers():
    move = companion.pick_move(_context([]), _turns())
    assert move.move == contract.Move.FOLLOW_UP and move.mission_goal_id is None


def test_the_closing_turn_never_steers_and_a_low_remark_comes_first():
    goal_id = str(uuid.uuid4())
    context = _context([{"id": goal_id, "kind": "wellbeing", "text": "Ask how she is today"}])
    context["closing"] = True
    closing = companion.pick_move(context, _turns())
    assert closing.move != contract.Move.STEER and closing.mission_goal_id is None
    context["closing"] = False
    low = companion.pick_move(context, _turns("I feel a bit lonely today."))
    assert low.move == contract.Move.COMFORT and low.mission_goal_id is None
