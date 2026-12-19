"""Wins / value strip backend: the `value` block of GET /api/v2/portfolio.

Checks the contract in redesign/02-api-contract.md section 6.2 (`value`) and 6.4:
- exact shape, additive: every other top-level key unchanged;
- every number agrees with summary/today and the seeded cohort rows;
- missions_completed_week equals the sum of cohort_weeks.missions_completed for the seeded
  week, both in the fixture and in the database;
- the one estimate carries its basis string;
- live/sim, no cohort, or no cohort_calls overlay -> value: null (never fake leakage);
- deterministic across calls.
Every test that changes the database reseeds it afterwards."""
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from dashboard import portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

COHORT_FIXTURES = ROOT / "db/seed/fixtures_cohort"
VALUE_KEYS = {"week", "minutes_in_conversation", "minutes_prev_week", "wow_pct",
              "calls_completed_week", "avg_call_duration_min", "checkins_completed_today",
              "checkins_completed_week", "staff_hours_saved_week", "staff_hours_saved_basis",
              "missions_completed_week", "engagement_rate", "checkin_yes_rate",
              "residents_talked", "residents_total"}
BASIS = "Estimate: an 8-minute walk-and-check per call avoided; synthetic, not a time study."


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


def test_value_block_shape_and_derivations(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    v = body["value"]
    assert isinstance(v, dict) and set(v) == VALUE_KEYS
    assert v["week"] == body["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    s, today = body["summary"], body["today"]
    assert v["minutes_in_conversation"] == s["minutes_this_week"] == 4174.8
    assert v["minutes_prev_week"] == s["minutes_last_week"] == 4043.2
    assert v["wow_pct"] == s["wow_pct"] == 3.3
    assert v["calls_completed_week"] == s["calls_answered_total"] == 522
    assert v["avg_call_duration_min"] == round(
        v["minutes_in_conversation"] / v["calls_completed_week"], 1) == 8.0
    assert v["checkins_completed_today"] == today["completed"] == 76
    assert v["checkins_completed_week"] == v["calls_completed_week"] == 522
    assert v["staff_hours_saved_week"] == round(522 * 8 / 60, 1) == 69.6
    assert v["staff_hours_saved_basis"] == BASIS
    assert v["engagement_rate"] == round(s["picked_up_count"] / s["residents_total"], 3) == 0.96
    assert v["checkin_yes_rate"] == s["checkin_yes_rate"] == 0.615
    assert v["residents_talked"] == s["picked_up_count"] == 96
    assert v["residents_total"] == s["residents_total"] == 100
    # additive: the summary, today and attention blocks are unchanged in shape
    assert set(s) >= {"residents_total", "minutes_this_week", "checkin_yes_rate", "trend"}
    assert today["completed"] + today["pending"] + today["not_reached_count"] == 100
    # deterministic: a second call returns the identical block
    assert client.get("/api/v2/portfolio").json()["value"] == v


def test_missions_completed_week_equals_the_seeded_week_sum(fresh, client):
    cohort()
    fixture = json.loads((COHORT_FIXTURES / "cohort_weeks.json").read_text())
    fixture_sum = sum(w["missions_completed"] for w in fixture if w["week_index"] == 3)
    db_sum = rows("select sum(missions_completed) as s from cohort_weeks "
                  "where week_index = 3 and data_source = 'fake'")[0]["s"]
    assert fixture_sum == db_sum == 285
    v = client.get("/api/v2/portfolio").json()["value"]
    assert v["missions_completed_week"] == fixture_sum
    assert isinstance(v["missions_completed_week"], int)


def test_value_is_null_in_live_sim_and_without_the_overlay(fresh, client):
    # no cohort loaded at all
    empty = client.get("/api/v2/portfolio").json()
    assert "value" in empty and empty["value"] is None
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        assert portfolio.portfolio(conn, ["fake"], "fake", url)["value"] is not None
        for source in ("live", "sim"):
            body = portfolio.portfolio(conn, [source], source, url)
            assert body["value"] is None, source
            assert "staff_hours_saved" not in json.dumps(body), source
    # cohort present but no calls overlay -> today is None -> value is None
    assert portfolio.value_block(
        *([None] * 10), today=None) is None
