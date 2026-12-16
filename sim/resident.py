"""The simulated resident: speaks in character, and rates the call in private afterwards."""
import pydantic

from db import contract
from sim import llm

NUDGES = ["", "", "", "Change the subject.", "Laugh at something.", "Trail off before finishing.",
          "Interrupt with a thought of your own.", "Tell your favorite story."]

SCORE = {"type": "integer", "enum": [1, 2, 3, 4, 5]}
RATING_SCHEMA = {"type": "object",
                 "properties": {"felt_heard": SCORE, "enjoyed": SCORE, "felt_pushed": SCORE,
                                "why": {"type": "string"}},
                 "required": ["felt_heard", "enjoyed", "felt_pushed", "why"]}


class Rating(pydantic.BaseModel):
    felt_heard: int = pydantic.Field(ge=1, le=5)
    enjoyed: int = pydantic.Field(ge=1, le=5)
    felt_pushed: int = pydantic.Field(ge=1, le=5)
    why: str = pydantic.Field(min_length=1)


def character(card: dict) -> str:
    return (
        f"You are {card['name']}, {card['age']} years old, on a phone call. You {card['history']}. "
        f"Family: {'; '.join(card['family'])}. Friends: {'; '.join(card['friends'])}. "
        f"You enjoy {' and '.join(card['hobbies'])}. A story you love to tell: "
        f"{card['favorite_story']}. Hearing: {card['hearing_problem']}. "
        f"Habits: {'; '.join(card['habits'])}. Talk like a real older person, with the odd 'um' "
        "or 'uh'. One to three short sentences, only the words you say aloud.")


def say(card: dict, turns: list[dict], nudge: str, seed: int) -> str:
    messages = [{"role": "assistant" if t["speaker"] == contract.Speaker.RESIDENT else "user",
                 "content": t["text"]} for t in turns]
    return llm.chat(f"{character(card)} {nudge}".strip(), messages, seed)


def rate(card: dict, turns: list[dict], seed: int) -> Rating:
    lines = "\n".join(
        f"{'You' if t['speaker'] == contract.Speaker.RESIDENT else 'Caller'}: {t['text']}"
        for t in turns)
    system = (f"{character(card)} The call is over. Privately score it from 1 (not at all) to 5 "
              "(very much): felt_heard, enjoyed, felt_pushed. Give one line of why. Answer as JSON.")
    answer = llm.chat(system, [{"role": "user", "content": lines}], seed, schema=RATING_SCHEMA,
                      max_tokens=200)
    return Rating.model_validate_json(answer)
