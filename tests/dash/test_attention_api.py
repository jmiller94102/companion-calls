"""Today screen backend: floors and the "Who needs us today" attention pills.

Checks the contract in redesign/02-api-contract.md section 6.2/6.6:
- the 100 cohort residents live on 10 floors, 10 per floor, floor 1..10, floor_label "Floor N",
  deterministic from the existing cohort (no RNG), stored in the fixture and the overlay;
- `floor` and `floor_label` appear on every directory[] row, every today.not_reached[] row,
  every today.calls[] row and on /api/v2/portfolio/{id};
- `attention` gives each resident needing attention exactly one MECE pill in priority order
  (not_reached > not_feeling_well > feeling_down > memory_slip > off_routine > doing_fine);
  `attention_counts` sums to 100; rows sorted urgent first, pill priority, floor, name;
- priority order holds when one resident has several signals (synthetic and the seeded
  missed-streak resident);
- live/sim and a missing overlay -> attention [] and attention_counts null (no fake leakage);
- re-seeding is deterministic.
Every test that changes the database reseeds it afterwards."""
import json
import subprocess
import sys
import uuid
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from dashboard import portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

COHORT_FIXTURES = ROOT / "db/seed/fixtures_cohort"
PILLS = ["not_reached", "not_feeling_well", "feeling_down", "memory_slip", "off_routine",
         "doing_fine"]
ROW_KEYS = {"resident_id", "name", "room", "floor", "floor_label", "pill", "pill_label",
            "detail", "urgent", "suggested_action"}


@pytest.fixture
def fresh():
    seeded_url()
    yield
    assert seed_cli("--reset").returncode == 0


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def cohort():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _person(rid, name, room, floor, kinds=(), reasons=None, details=None):
    """Minimal resident row for portfolio.attention_for()."""
    reasons = reasons or {}
    details = details or {}
    return {
        "resident": {"resident_id": rid, "first_name": name, "last_name": "Cohort",
                     "room": room, "floor": floor, "floor_label": f"Floor {floor}",
                     "unit": "Maple Hall", "birth_year": 1940},
        "items": [{"kind": k, "reason": reasons.get(k, f"{k} reason."),
                   "detail": details.get(k, {})} for k in kinds]}


# ---------- 1. floors ----------

def test_floors_are_ten_per_floor_and_in_the_fixture_and_directory(fresh, client):
    fixture = json.loads((COHORT_FIXTURES / "cohort_residents.json").read_text())
    assert len(fixture) == 100
    assert Counter(r["floor"] for r in fixture) == {n: 10 for n in range(1, 11)}
    for r in fixture:
        assert isinstance(r["floor"], int) and 1 <= r["floor"] <= 10
        assert r["floor_label"] == f"Floor {r['floor']}"
        assert r["room"] and r["unit"] and r["last_name"] == "Cohort"
    # deterministic and derived from wing then room: floors never mix rooms out of order
    by_floor = {}
    for r in fixture:
        by_floor.setdefault(r["floor"], []).append((r["unit"], r["room"]))
    ordered = [x for f in range(1, 11) for x in sorted(by_floor[f])]
    assert ordered == sorted(ordered)

    cohort()
    body = client.get("/api/v2/portfolio").json()
    directory = body["directory"]
    assert len(directory) == 100
    assert Counter(d["floor"] for d in directory) == {n: 10 for n in range(1, 11)}
    fix_by_id = {r["resident_id"]: r for r in fixture}
    for d in directory:
        assert d["floor"] == fix_by_id[d["id"]]["floor"]
        assert d["floor_label"] == f"Floor {d['floor']}"
        assert d["room"] == fix_by_id[d["id"]]["room"]
        assert d["unit"] == fix_by_id[d["id"]]["unit"]
    # today rows carry the same floor
    t = body["today"]
    for item in t["not_reached"]:
        assert item["floor"] == fix_by_id[item["resident_id"]]["floor"]
        assert item["floor_label"] == f"Floor {item['floor']}"
    for c in t["calls"]:
        assert c["floor"] == fix_by_id[c["resident_id"]]["floor"]
        assert c["floor_label"] == f"Floor {c['floor']}"
    # the mini-detail carries it too
    for d in directory[:5] + [directory[-1]]:
        res = client.get(f"/api/v2/portfolio/{d['id']}").json()["resident"]
        assert res["floor"] == d["floor"] and res["floor_label"] == d["floor_label"]
    # stored in the overlay table, fake only
    bad = rows("select count(*) as n from cohort_residents where floor is null "
               "or floor_label <> 'Floor ' || floor or data_source <> 'fake'")[0]["n"]
    assert bad == 0


# ---------- 2. attention pills on the seeded cohort ----------

def test_attention_pills_are_mece_counts_and_sorted(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    attention, counts = body["attention"], body["attention_counts"]
    assert list(counts) == PILLS
    assert counts == {"not_reached": 10, "not_feeling_well": 2, "feeling_down": 2,
                      "memory_slip": 1, "off_routine": 2, "doing_fine": 83}
    assert sum(counts.values()) == 100 == body["summary"]["residents_total"]
    assert len(attention) + counts["doing_fine"] == 100
    assert len(attention) == 17
    directory = {d["id"]: d for d in body["directory"]}
    seen = set()
    for row in attention:
        assert set(row) == ROW_KEYS, row
        assert row["resident_id"] in directory and row["resident_id"] not in seen
        seen.add(row["resident_id"])
        d = directory[row["resident_id"]]
        assert row["pill"] in PILLS[:-1]                       # never doing_fine
        assert row["pill_label"] == portfolio.PILL_LABELS[row["pill"]]
        assert row["suggested_action"] == portfolio.PILL_ACTIONS[row["pill"]]
        assert row["name"] == d["name"] and row["room"] == d["room"]
        assert row["floor"] == d["floor"] and row["floor_label"] == d["floor_label"]
        assert isinstance(row["detail"], str) and row["detail"].endswith(".")
        assert len(row["detail"]) > 15
        lowered = row["detail"].lower()
        assert not any(w in lowered for w in ("dementia", "alzheimer", "depress", "diagnos"))
        assert isinstance(row["urgent"], bool)
        if row["pill"] == "not_feeling_well":
            assert row["urgent"] is True
        elif row["pill"] != "not_reached":
            assert row["urgent"] is False
    # counts match the rows
    assert Counter(r["pill"] for r in attention) == {p: counts[p] for p in PILLS[:-1]}
    # every resident who missed today's call has pill not_reached; no one else does
    missed = {n["resident_id"]: n["attempts"] for n in body["today"]["not_reached"]}
    nr = {r["resident_id"]: r for r in attention if r["pill"] == "not_reached"}
    assert set(nr) == set(missed) and len(nr) == 10
    for rid, attempts in missed.items():
        assert nr[rid]["urgent"] is (attempts >= 2)
        assert nr[rid]["suggested_action"] == "call_again"
        assert f"{attempts} attempt" in nr[rid]["detail"]
        assert nr[rid]["floor"] == next(
            n["floor"] for n in body["today"]["not_reached"] if n["resident_id"] == rid)
    # sorting: urgent first, then pill priority, then floor asc, then name
    keys = [(not r["urgent"], PILLS.index(r["pill"]), r["floor"], r["name"]) for r in attention]
    assert keys == sorted(keys)
    assert [r["urgent"] for r in attention] == sorted((r["urgent"] for r in attention),
                                                      reverse=True)
    # examples of the plain-language details
    by_pill = {}
    for r in attention:
        by_pill.setdefault(r["pill"], []).append(r)
    assert all("Mood score fell" in r["detail"] and "points this week" in r["detail"]
               for r in by_pill["feeling_down"])
    assert by_pill["memory_slip"][0]["detail"] == (
        "Called her daughter by the wrong name; she corrected it on the call.")
    assert any("Picked up 4 of 7 calls" in r["detail"] for r in by_pill["off_routine"])
    assert any("Calls averaged" in r["detail"] for r in by_pill["off_routine"])
    assert all(r["suggested_action"] == "tell_care_team" for r in by_pill["not_feeling_well"])
    # the seeded missed-streak resident missed today too: not_reached wins and the detail
    # mentions the secondary signal
    streak = [r for r in by_pill["not_reached"] if "calls in a row" in r["detail"]]
    assert len(streak) == 1 and "Also:" in streak[0]["detail"]


def test_attention_priority_order_when_signals_overlap():
    """One resident with every signal takes the first matching pill in PILL_ORDER."""
    flags = dict(clinician_flag="Clinician flag: longer pauses over 2 weeks.",
                 falling_sentiment="Weekly sentiment fell from +0.9 to -0.3 (down 1.2 points).",
                 wrong_memory="Companion called her daughter by the wrong name; she corrected it.",
                 pickup_drop="Picked up 4 of 7 calls, down from 7 of 7 last week.",
                 call_length_drop="Calls averaged 3.0 minutes, down from about 7.5 last week.",
                 missed_streak="Missed 4 calls in a row, Dec 3 to Dec 6.",
                 low_pickup="Answered 3 of 7 calls this week.")
    details = {"falling_sentiment": {"drop": 1.2}}
    all_kinds = list(flags)
    people = [_person("r1", "Alpha", "M-301", 1, all_kinds, flags, details)]
    # 1. missed today beats everything
    out, counts = portfolio.attention_for(people, [{"resident_id": "r1", "attempts": 2}])
    assert out[0]["pill"] == "not_reached" and out[0]["urgent"] is True
    assert out[0]["detail"].startswith("Missed today's call after 2 attempts. Also:")
    assert "clinician flag is open" in out[0]["detail"]
    # 2. without today's miss: clinician flag wins
    out, counts = portfolio.attention_for(people, [])
    assert out[0]["pill"] == "not_feeling_well" and out[0]["urgent"] is True
    assert out[0]["detail"].startswith("Longer pauses over 2 weeks. Also:")
    assert "mood score fell 1.2 points this week" in out[0]["detail"]
    # 3. no clinician flag: feeling down
    out, _ = portfolio.attention_for([_person("r1", "Alpha", "M-301", 1, all_kinds[1:], flags,
                                              details)], [])
    assert out[0]["pill"] == "feeling_down" and out[0]["urgent"] is False
    assert out[0]["detail"].startswith("Mood score fell 1.2 points this week. Also:")
    # 4. no falling sentiment: memory slip
    out, _ = portfolio.attention_for([_person("r1", "Alpha", "M-301", 1, all_kinds[2:], flags,
                                              details)], [])
    assert out[0]["pill"] == "memory_slip"
    assert out[0]["detail"].startswith("Called her daughter by the wrong name")
    # 5. only routine alerts: off routine
    out, _ = portfolio.attention_for([_person("r1", "Alpha", "M-301", 1, all_kinds[3:5], flags,
                                              details)], [])
    assert out[0]["pill"] == "off_routine"
    out, _ = portfolio.attention_for([_person("r1", "Alpha", "M-301", 1, ["missed_streak"],
                                              flags)], [])
    assert out[0]["pill"] == "off_routine"
    assert out[0]["detail"] == "Missed 4 calls in a row, Dec 3 to Dec 6."
    # 6. low pickup alone is a watch, not a pill: doing fine
    out, counts = portfolio.attention_for([_person("r1", "Alpha", "M-301", 1, ["low_pickup"],
                                                   flags)], [])
    assert out == [] and counts["doing_fine"] == 1
    # a single missed attempt is not urgent
    out, _ = portfolio.attention_for(people[:0] + [_person("r2", "Beta", "M-302", 1)],
                                     [{"resident_id": "r2", "attempts": 1}])
    assert out[0]["pill"] == "not_reached" and out[0]["urgent"] is False
    assert out[0]["detail"] == "Missed today's call after 1 attempt."


def test_attention_sorting_urgent_then_priority_then_floor_then_name():
    people = [
        _person("d1", "Zoe", "M-301", 4),
        _person("c1", "Ada", "M-302", 2, ["pickup_drop"], {"pickup_drop": "Picked up 4 of 7."}),
        _person("b1", "Mia", "M-303", 3, ["falling_sentiment"],
                {"falling_sentiment": "Mood fell."}, {"falling_sentiment": {"drop": 1.1}}),
        _person("a1", "Eve", "M-304", 1, ["wrong_memory"], {"wrong_memory": "Companion got it wrong."}),
        _person("e1", "Bea", "M-305", 2, ["pickup_drop"], {"pickup_drop": "Picked up 4 of 7."}),
        _person("f1", "Ann", "M-306", 1, ["clinician_flag"],
                {"clinician_flag": "Clinician flag: repeated stories over 2 weeks."}),
        _person("g1", "Cal", "M-307", 5, ["call_length_drop"],
                {"call_length_drop": "Calls averaged 3.0 minutes."}),
    ]
    missed = [{"resident_id": "c1", "attempts": 1},      # non-urgent not_reached, floor 2
              {"resident_id": "d1", "attempts": 3}]      # urgent not_reached, floor 4
    out, counts = portfolio.attention_for(people, missed)
    # urgent rows first (Zoe: missed 3 attempts; Ann: clinician flag), then by pill priority
    # (Ada: missed 1 attempt = non-urgent not_reached; Mia feeling_down; Eve memory_slip;
    # Bea then Cal off_routine by floor)
    assert [(r["name"], r["pill"], r["urgent"]) for r in out] == [
        ("Zoe Cohort", "not_reached", True),
        ("Ann Cohort", "not_feeling_well", True),
        ("Ada Cohort", "not_reached", False),
        ("Mia Cohort", "feeling_down", False),
        ("Eve Cohort", "memory_slip", False),
        ("Bea Cohort", "off_routine", False),
        ("Cal Cohort", "off_routine", False),
    ]
    assert counts == {"not_reached": 2, "not_feeling_well": 1, "feeling_down": 1,
                      "memory_slip": 1, "off_routine": 2, "doing_fine": 0}


# ---------- 3. null cases: no fake leakage ----------

def test_attention_is_empty_without_the_overlay_or_without_calls(fresh, client):
    body = client.get("/api/v2/portfolio").json()
    assert body["attention"] == [] and body["attention_counts"] is None
    cohort()
    with contract.connect(seeded_url()) as conn:
        conn.execute("drop table cohort_calls")
    body = client.get("/api/v2/portfolio").json()
    assert body["today"] is None
    assert body["attention_counts"]["not_reached"] == 0
    assert sum(body["attention_counts"].values()) == 100
    assert all(r["pill"] != "not_reached" for r in body["attention"])
    # the exception-backed pills remain: 2 clinician flags, 2 falling sentiment, 1 wrong memory,
    # 1 pickup drop, 1 call length drop, 1 missed streak -> off_routine
    assert len(body["attention"]) == 8
    assert body["attention_counts"]["off_routine"] == 3


def test_live_and_sim_never_see_attention_or_floors(fresh):
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        fake = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert fake["attention"] and fake["attention_counts"]["not_reached"] == 10
        some_id = uuid.UUID(fake["directory"][0]["id"])
        for source in ("live", "sim"):
            text = json.dumps(portfolio.portfolio(conn, [source], source, url))
            assert "fa4e" not in text and "Cohort" not in text
            body = json.loads(text)
            assert body["attention"] == [] and body["attention_counts"] is None
            assert body["directory"] == [] and body["today"] is None
            assert portfolio.portfolio_resident(conn, [source], source, url, some_id) is None


# ---------- 4. deterministic re-seed ----------

def test_attention_and_floors_are_deterministic_across_reseeds(fresh, client):
    cohort()
    first = client.get("/api/v2/portfolio").json()
    cohort()
    second = client.get("/api/v2/portfolio").json()
    assert first["attention"] == second["attention"]
    assert first["attention_counts"] == second["attention_counts"]
    assert [(d["id"], d["floor"], d["floor_label"]) for d in first["directory"]] == \
        [(d["id"], d["floor"], d["floor_label"]) for d in second["directory"]]
    assert first["today"] == second["today"]
