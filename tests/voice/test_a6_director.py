"""A6: the pre-call loader and the director.

voice/precall.py: load_context(resident_id, call_id) -> dict reads everything the companion
knows before a call: the resident profile, the companion config (voice/companion.yaml), memory
(facts, people, episodes, stories), the call's mission and goals, community events and consents.
The shape follows docs/architecture-future.md F2: the resident profile and the companion config
are separate top-level keys, resident and companion; memory, mission and events keep their own.

voice/director.py: pick_move(context, turns) -> contract.DirectorMove picks the companion's next
move in plain code (no model, no network, no clock, no random): the same context and turns give
the same move. The prompt and voice live in voice/companion.yaml, never as a string literal in
the director.

Every test runs offline against this session's seeded fake database. The expected context JSON
was authored from db/seed/fixtures for Test Resident Alpha and call c101, not from load_context.
The move fixtures were written by hand: each has a planted cue, and seven are harmless
lookalikes that resemble another move's cue."""
import ast
import collections
import copy
import json
import os
import socket

import pytest
import yaml

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url

RESIDENT = fid("a001")
CALL = fid("c101")
CONTEXT_JSON = ROOT / "tests/voice/fixtures/a6_context_alpha_c101.json"
MOVES_JSON = ROOT / "tests/voice/fixtures/a6_moves.json"
COMPANION_YAML = ROOT / "voice/companion.yaml"
TOP_LEVEL = {"resident_id", "call_id", "call", "resident", "companion", "memory", "mission",
             "events", "consents"}


def precall():
    """The module under test, imported inside the tests so a missing module is a red test."""
    from voice import precall as module
    return module


def director():
    from voice import director as module
    return module


def companion_config():
    return yaml.safe_load(COMPANION_YAML.read_text())


def move_fixtures():
    return json.loads(MOVES_JSON.read_text())["moves"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Nothing may leave this Mac."""
    real = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a connection to {address[0]} was tried: the test must stay local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture
def conn(monkeypatch):
    """This session's seeded fake database, after the startup guard logs its one line.
    load_context connects through contract.connect(), so DATABASE_URL names this database."""
    url = seeded_url()
    with contract.connect(url, autocommit=True) as c:
        line = contract.assert_data_mode(conn=c)
        assert line.startswith(f"DATA_MODE=fake db={os.environ['FAKE_DB']} rows: "), line
        monkeypatch.setenv("DATABASE_URL", url)
        yield c


def test_the_companion_config_is_one_file_with_five_fields_and_the_pipeline_reads_it():
    config = companion_config()
    assert set(config) == {"version", "voice", "speaking_rate", "tone", "prompt"}
    assert isinstance(config["version"], int) and not isinstance(config["version"], bool)
    assert config["voice"] == "af_heart", "the Kokoro voice id the pipeline already uses"
    assert isinstance(config["speaking_rate"], (int, float)) and 0 < config["speaking_rate"] <= 2
    assert isinstance(config["tone"], str) and config["tone"].strip()
    assert isinstance(config["prompt"], str) and len(config["prompt"]) > 100
    for banned in ("persona", "character", "archetype"):
        assert banned not in config, "no persona, character or archetype field"
    from voice import pipeline
    assert pipeline.VOICE == config["voice"], "pipeline.py speaks with the configured voice"
    assert pipeline.PROMPT == config["prompt"], "pipeline.py sends the configured prompt"


def test_load_context_on_seed_equals_the_expected_json_exactly(conn):
    expected = json.loads(CONTEXT_JSON.read_text())
    actual = precall().load_context(RESIDENT, CALL)
    assert set(actual) == TOP_LEVEL, "F2 shape: resident and companion apart; memory, mission, events own keys"
    assert actual == expected
    assert actual["resident"]["persona_notes"].startswith("Lively.")
    assert actual["companion"] == companion_config()
    memory = actual["memory"]
    texts = [f["text"] for f in memory["facts"]]
    assert "Grows tomatoes; the biggest is named Herbert" in texts
    assert "Belongs to the garden club" in texts
    assert {"hobby", "preference"} <= {f["category"] for f in memory["facts"]}, \
        "hobby and preference facts are kept"
    assert (len(memory["facts"]), len(memory["people"]), len(memory["episodes"]),
            len(memory["stories"])) == (10, 5, 15, 3)
    assert [g["text"] for g in actual["mission"]["goals"]] == [
        "Ask how they are feeling today", "Ask about the garden", "Mention Garden club"]
    assert len(actual["events"]) == 8 and len(actual["consents"]) == 4
    for banned in ("persona", "character", "archetype"):
        assert banned not in actual, "no top-level persona field"


def test_load_context_refuses_an_unknown_resident_or_another_residents_call(conn):
    with pytest.raises(LookupError):
        precall().load_context(RESIDENT, fid("c201"))  # Bravo's call
    with pytest.raises(LookupError):
        precall().load_context(fid("a099"), CALL)


def test_load_context_writes_nothing(conn):
    def counts(c):
        return {t: c.execute(f"select count(*) as n from {t}").fetchone()["n"]
                for t in contract.TABLES}
    before = counts(conn)
    precall().load_context(RESIDENT, CALL)
    assert counts(conn) == before, "load_context must only read"


def test_pick_move_fixtures_cover_every_move_and_agree_at_least_80_percent():
    cases = move_fixtures()
    assert len(cases) >= 30, "at least 30 labeled fixtures"
    assert len({c["id"] for c in cases}) == len(cases), "fixture ids are unique"
    labels = [c["expected"] for c in cases]
    assert set(labels) == {str(move) for move in contract.Move}, "every move is labeled"
    assert max(collections.Counter(labels).values()) < len(cases), "not all one move"
    assert sum(1 for c in cases if c.get("lookalike")) >= 6, "harmless lookalikes are included"
    matches, misses = 0, []
    for case in cases:
        context, turns = copy.deepcopy(case["context"]), copy.deepcopy(case["turns"])
        result = director().pick_move(case["context"], case["turns"])
        assert case["context"] == context and case["turns"] == turns, \
            f"{case['id']}: pick_move changed its inputs"
        assert isinstance(result, contract.DirectorMove), case["id"]
        dumped = result.model_dump(mode="json")
        assert set(dumped) == {"turn_no", "move", "reason", "mission_goal_id", "latency_ms"}, case["id"]
        contract.DirectorMove.model_validate(dumped)
        assert result.move in set(contract.Move), case["id"]
        last = max((t["turn_no"] for t in case["turns"]), default=0)
        assert result.turn_no == last + 1, case["id"]
        assert result.reason is None or (isinstance(result.reason, str) and result.reason.strip())
        assert result.latency_ms is None or isinstance(result.latency_ms, int)
        expected = contract.Move(case["expected"])
        if result.move == expected:
            matches += 1
            if expected == contract.Move.STEER:
                goals = (case["context"].get("mission") or {}).get("goals", [])
                open_ids = [g["id"] for g in goals if g["status"] == contract.GoalStatus.OPEN]
                assert open_ids, case["id"]
                assert str(result.mission_goal_id) == open_ids[0], case["id"]
            else:
                assert result.mission_goal_id is None, case["id"]
        else:
            misses.append((case["id"], str(expected), str(result.move)))
    assert matches * 5 >= 4 * len(cases), \
        f"{matches}/{len(cases)} agreed, below 80%; missed: {misses}"


def test_pick_move_is_plain_deterministic_code_with_no_prompt_text():
    source = (ROOT / "voice/director.py").read_text()
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    for forbidden in ("litellm", "ollama", "openai", "anthropic", "httpx", "requests", "urllib",
                      "socket", "random", "time", "datetime", "asyncio"):
        assert forbidden not in imported, f"voice/director.py imports {forbidden}: not plain code"
    lowered = source.lower()
    for forbidden in ("api_key", "temperature", "acompletion"):
        assert forbidden not in lowered, f"voice/director.py names {forbidden}"
    strings = [n.value for n in ast.walk(tree)
               if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert max(len(s) for s in strings) < 100, "no prompt text as a string literal"
    config = companion_config()
    assert config["prompt"] not in source and "You are an AI companion" not in source
    for case in move_fixtures():
        first = director().pick_move(case["context"], case["turns"])
        second = director().pick_move(case["context"], case["turns"])
        assert first == second, f"{case['id']}: pick_move is not deterministic"
