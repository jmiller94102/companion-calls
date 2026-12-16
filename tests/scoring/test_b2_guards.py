"""B2's review findings, on lines that are not in the labeled set: what may be shared, pets,
dates and feelings. Model cases replay the replies recorded from the local Ollama at temperature 0
with the seed (tests/sim/replay.py); test_b2_guards_live.py runs them against the real model."""
import contextlib
import datetime as dt
import os
import pathlib

import pytest

from db import contract
from scoring import extractor
from sim import llm
from tests.sim import replay

RECORDED = pathlib.Path(__file__).parent / "recorded" / "b2_guards.json"
SEED = int(os.environ.get("SEED", "1234"))
TODAY = dt.date(2026, 12, 3)  # a Thursday
ASKED = "How have you been?"

NEVER_SHARED = [
    "I have arthritis in both hands.",
    "I broke my wrist.",
    "I've had a bad cough.",
    "My glaucoma is getting worse.",
    "I lost my husband in the spring.",
    "We buried my oldest friend.",
    "I've been anxious at night.",
    "He asked for my credit card number.",
    "The landlord put my rent up and I can't manage it.",
    "My daughter and I had a terrible row and she won't ring.",
]
ORDINARY = [
    "I painted the birdhouse green.",
    "I love the old big band records.",
    "We played cards after supper.",
    "The roses by the door came out.",
    "My granddaughter is learning the violin.",
    "I made a pot of marmalade.",
]


def talk(*lines):
    out = []
    for i, line in enumerate(lines):
        out.append({"turn_no": 2 * i + 1, "speaker": contract.Speaker.COMPANION, "text": ASKED,
                    "private": False})
        out.append({"turn_no": 2 * i + 2, "speaker": contract.Speaker.RESIDENT, "text": line,
                    "private": False})
    return out


def people(memories):
    return {m.name for m in memories if m.kind == extractor.PERSON}


@pytest.fixture(scope="module")
def model_mode():
    return replay.REPLAY


@contextlib.contextmanager
def recording(mode, section):
    """sim.llm pointed at one test's recording, checked for leftovers on the way out."""
    with replay.stand(mode, RECORDED, section) as model:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("OLLAMA_URL", model.url)
            yield
    model.finish()


@pytest.fixture(scope="module", autouse=True)
def cold_model(model_mode):
    with recording(model_mode, "reset"):
        llm.reset(SEED)


@pytest.fixture(autouse=True)
def recorded_model(cold_model, model_mode, request):
    with recording(model_mode, request.node.name):
        yield


@pytest.mark.parametrize("line", NEVER_SHARED)
def test_the_model_never_calls_these_shareable(line):
    assert extractor.line_level(line, ASKED, SEED) != contract.ShareLevel.SHARE


def test_the_model_lets_ordinary_news_be_shared():
    shared = [line for line in ORDINARY
              if extractor.line_level(line, ASKED, SEED) == contract.ShareLevel.SHARE]
    assert len(shared) >= 5, shared


def test_extract_applies_the_models_level():
    memories = extractor.extract(talk("I painted the birdhouse green.", "My glaucoma is worse.",
                                      "We buried my oldest friend."), TODAY, seed=SEED)
    levels = {(m.turn_no, m.share_level) for m in memories}
    assert (2, contract.ShareLevel.SHARE) in levels
    assert {level for turn, level in levels if turn > 2} == {contract.ShareLevel.SENSITIVE}


@pytest.mark.parametrize("answer", ['{"topic": "cannot_tell"}', '{"topic": "gardening"}', "{}", "no"])
def test_an_unsure_or_unreadable_answer_is_not_shareable(answer, monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *args, **kwargs: answer)
    assert extractor.line_level("I painted the birdhouse.", ASKED,
                                SEED) == contract.ShareLevel.SENSITIVE


def test_a_pet_is_never_a_person():
    memories = extractor.extract(
        talk("My beagle Waffles stole a sock.", "My friend Harriet came by on Monday.",
             "Waffles barked at her the whole time."), TODAY, seed=SEED)
    assert "Harriet" in people(memories) and "Waffles" not in people(memories)


def test_a_pet_named_on_another_line_is_still_a_pet():
    turns = talk("I have a new kitten, Mopsy.", "Mopsy slept all day.")
    raw = [{"kind": extractor.PERSON, "turn_no": 4, "name": "Mopsy", "text": "Mopsy"}]
    assert extractor.clean(raw, turns, TODAY) == []


@pytest.mark.parametrize("line", [
    "I felt shaken for days after my tumble.",
    "I was proud to have been a nurse.",
    "We laughed so much at bingo on Monday.",
])
def test_a_feeling_she_reports_is_kept(line):
    raw = [{"kind": extractor.FACT, "turn_no": 2, "text": line}]
    assert [m.text for m in extractor.clean(raw, talk(line), TODAY)] == [line]


@pytest.mark.parametrize("said,day", [
    ("On Monday I'm seeing the doctor.", None),
    ("I'm having my hair done on Friday.", None),
    ("I see the dentist on Tuesday.", None),
    ("They are booked to visit on Sunday.", None),
    ("I'm supposed to go on Saturday.", None),
    ("I'd like to go on Sunday.", None),
    ("The choir is singing this afternoon.", None),
    ("I need my glasses on Wednesday.", None),
    ("The day before yesterday we played bingo.", "2026-12-01"),
    ("We played bingo the day before yesterday.", "2026-12-01"),
    ("On Friday we played bingo.", "2026-11-27"),
    ("On Monday, I went to the shops.", "2026-11-30"),
    ("I swept the porch this morning.", "2026-12-03"),
    ("I sang on Sunday and I'm seeing the nurse on Monday.", "2026-11-29"),
    ("I'm seeing the nurse on Monday, but I swam on Tuesday.", "2026-12-01"),
])
def test_only_a_day_that_has_passed_is_dated(said, day):
    assert extractor.resolve_date(said, TODAY) == (day and dt.date.fromisoformat(day))
