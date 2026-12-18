"""Stand-ins for A-voice's companion, with the signatures CONTRACT.md gives them.

voice/precall.py, voice/director.py and voice/brain.py don't exist yet. When they land, the
simulation imports them and this file goes, so sim and live calls run the same companion.
"""
import re

from db import contract
from sim import llm

WRAP_UP = "wrap up"
# Words she might say, matched anywhere in her last line.
LOW_WORDS = re.compile(r"lonely|miss |tired|hurts|worried|sad")
FUNNY_WORDS = re.compile(r"laugh|funny|ha ha|haha")


def load_context(resident_id, call_id) -> dict:
    with contract.connect() as conn:
        row = conn.execute("select preferred_name, persona_notes from residents where id = %s",
                           [resident_id]).fetchone()
    return {"resident_id": str(resident_id), "call_id": str(call_id),
            "preferred_name": row["preferred_name"], "persona_notes": row["persona_notes"]}


def pick_move(context: dict, turns: list[dict]) -> contract.DirectorMove:
    said = next((t["text"].lower() for t in reversed(turns)
                 if t["speaker"] == contract.Speaker.RESIDENT), "")
    move, reason = contract.Move.FOLLOW_UP, "keep her talking"
    if LOW_WORDS.search(said):
        move, reason = contract.Move.COMFORT, "she sounded low"
    elif FUNNY_WORDS.search(said):
        move, reason = contract.Move.LAUGH, "she found it funny"
    goal_id = None
    # Missions on: once a call, when nothing warmer is called for, steer to an open goal.
    if (not context.get("closing") and not context.get("steered")
            and move == contract.Move.FOLLOW_UP and context.get("mission_goals")):
        goal = context["mission_goals"][0]
        move, reason, goal_id = contract.Move.STEER, goal["text"], goal["id"]
        context["steered"] = True
    if context.get("closing"):
        reason = WRAP_UP
    return contract.DirectorMove(turn_no=len(turns) + 1, move=move, reason=reason,
                                 mission_goal_id=goal_id, latency_ms=None)


def reply(context: dict, turns: list[dict], move: contract.DirectorMove) -> str:
    system = (
        f"You are a friendly AI phone companion calling {context['preferred_name']}, an older "
        "adult. You are an AI and never claim to be human. Give no medical, financial or legal "
        "advice. Never use guilt or pressure. Encourage real-world contact. Speak in one or two "
        "short sentences, only the words you say aloud.")
    if not turns:
        task = "Open the call: greet them and ask one easy question."
    elif move.reason == WRAP_UP:
        task = "Wrap up: thank them warmly and say goodbye."
    elif move.move == contract.Move.STEER and move.mission_goal_id:
        task = (f"Your next move is 'steer'. Gently bring up this goal, without forcing it: "
                f"{move.reason}")
    else:
        task = f"Your next move is '{move.move.value}'."
    hint = context.get("retry_hint")  # set by sim/day.py ask() only on a retry
    if hint:
        task = f"{task} {hint}"
    messages = [{"role": "assistant" if t["speaker"] == contract.Speaker.COMPANION else "user",
                 "content": t["text"]} for t in turns]
    return llm.chat(f"{system} {task}", messages, context["sim_seed"])
