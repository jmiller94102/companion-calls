"""A9 review fix: a guardrail script reply is an assistant turn with no director move, so the
move list stays aligned with the assistant turns (no move attached to the wrong turn)."""
import asyncio

from tests.contract.docspec import ROOT

CONTEXT_JSON = ROOT / "tests/voice/fixtures/a6_context_alpha_c101.json"


def test_a_guardrail_reply_keeps_the_moves_aligned_with_the_assistant_turns():
    import json
    from db import contract
    from voice import pipeline
    context = json.loads(CONTEXT_JSON.read_text())
    brain = pipeline.Brain(None, "TEST_BRAIN_KEY", companion_context=context)
    pushed = []

    async def push(frame, *args):
        pushed.append(frame)

    brain.push_frame = push

    class Finding:
        script = "fixed script words"
        quote = "q"

    asyncio.run(brain._say_script(1, Finding()))
    assert brain._moves == [None], "a guardrail reply has no director move"

    class Move:
        move = contract.Move.STEER
        mission_goal_id = "g1"

    brain._moves.append(Move())
    turns = brain._as_turns([
        {"role": "user", "content": "I want to die."},
        {"role": "assistant", "content": "fixed script words"},
        {"role": "user", "content": "Not much."},
        {"role": "assistant", "content": "Tell me about your garden?"},
        {"role": "user", "content": "Mm."},
    ])
    speakers = [t["speaker"] for t in turns]
    assert speakers == [str(contract.Speaker.RESIDENT), str(contract.Speaker.COMPANION),
                        str(contract.Speaker.RESIDENT), str(contract.Speaker.COMPANION),
                        str(contract.Speaker.RESIDENT)]
    assert "move" not in turns[1], "the guardrail reply carries no move"
    assert turns[3]["move"] == str(contract.Move.STEER)
    assert turns[3]["mission_goal_id"] == "g1"
    assert "move" not in turns[0] and "move" not in turns[2] and "move" not in turns[4]
