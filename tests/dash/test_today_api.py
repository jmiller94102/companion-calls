"""Morning check-in backend: the cohort_calls overlay and the `today` block of /api/v2/portfolio.

Checks the contract in redesign/02-api-contract.md section 6.2 (`today`) and 6.4:
- the cohort_calls generator is deterministic (sub-seed 100101), labelled fake, 700 rows
  (100 residents x 2026-11-30 .. 2026-12-06), and leaves the four original cohort fixtures
  byte-identical;
- each resident's completed calls over the week equal cohort_weeks.calls_answered, and the
  week's completed durations sum to cohort_weeks.minutes;
- today (2026-12-06) at the fixed 10:30 local cut-off: most completed, some pending, the Not
  reachable band missed with attempts 1-3 plus a couple of others;
- scripts/seed_cohort.py creates cohort_calls in the fake database only, idempotently;
- the `today` block: counts add up, not_reached sorted by attempts desc then name with rooms,
  calls sorted by scheduled_at, as_of is the seeded morning time, existing keys unchanged;
- live/sim, a database without the overlay, or one without the calls table -> today: null.
Every test that changes the database reseeds it afterwards."""
import datetime as dt
import filecmp
import json
import subprocess
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from dashboard import portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows, seed_cli, seeded_url

CALLS_FIXTURES = ROOT / "db/seed/fixtures_cohort_calls"
WEEK_DAYS = [dt.date(2026, 11, 30) + dt.timedelta(days=n) for n in range(7)]
TODAY = "2026-12-06"
AS_OF = "2026-12-06T10:30:00"
COHORT_TABLES = ("cohort_residents", "cohort_weeks", "cohort_exceptions",
                 "cohort_celebrations", "cohort_calls")
PORTFOLIO_KEYS = {"data_mode", "sources", "db", "as_of", "as_of_rule", "story_overlay",
                  "data_source", "cohort", "thresholds", "reason", "week", "last_week",
                  "summary", "exceptions", "exceptions_total", "exceptions_hidden",
                  "celebrate", "directory", "today", "attention", "attention_counts", "value",
                  "alerts", "drifting", "missions", "pulse", "family", "noi", "live_today"}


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


def gen_calls(out):
    r = subprocess.run([sys.executable, str(ROOT / "db/seed/cohort_100.py"),
                        "--out", str(out), "--out-calls", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    return json.loads((out / "cohort_calls.json").read_text())


# ---------- 1. the generator ----------

def test_calls_generator_is_deterministic_and_matches_its_fixture(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir(), two.mkdir()
    first, second = gen_calls(one), gen_calls(two)
    assert first == second
    assert (CALLS_FIXTURES / "cohort_calls.json").read_text() == \
        (two / "cohort_calls.json").read_text()
    # the four original cohort fixtures are unchanged by the extension
    for name in ("cohort_residents", "cohort_weeks", "cohort_exceptions", "cohort_celebrations"):
        assert filecmp.cmp(ROOT / "db/seed/fixtures_cohort" / f"{name}.json", one / f"{name}.json",
                           shallow=False), name
    assert sorted(p.name for p in CALLS_FIXTURES.glob("*.json")) == ["cohort_calls.json"]

    calls = first
    assert len(calls) == 700
    assert len({(c["resident_id"], c["call_date"]) for c in calls}) == 700
    assert len({c["resident_id"] for c in calls}) == 100
    assert {c["call_date"] for c in calls} == {d.isoformat() for d in WEEK_DAYS}
    assert all(c["data_source"] == "fake" and c["resident_id"].startswith("fa4e")
               for c in calls)
    assert {c["status"] for c in calls} <= {"completed", "missed", "pending"}
    for c in calls:
        assert (c["duration_min"] is not None) == (c["status"] == "completed"), c
        if c["status"] == "completed":
            assert c["duration_min"] > 0 and c["attempts"] == 1
        elif c["status"] == "pending":
            assert c["attempts"] == 0 and c["call_date"] == TODAY
        else:
            assert 1 <= c["attempts"] <= 3
        at = dt.datetime.fromisoformat(c["scheduled_at"])
        assert at.utcoffset() == dt.timedelta(0)
        assert at.astimezone(dt.timezone(dt.timedelta(hours=-8))).date().isoformat() == \
            c["call_date"]
        # today: pending calls are after the 10:30 cut-off, completed/missed at or before it
        if c["call_date"] == TODAY:
            local = at.astimezone(dt.timezone(dt.timedelta(hours=-8)))
            minutes = local.hour * 60 + local.minute
            assert (minutes > 10 * 60 + 30) == (c["status"] == "pending"), c

    # derived from the weeks: completed per resident over the week == calls_answered
    weeks = {w["resident_id"]: w for w in json.loads(
        (ROOT / "db/seed/fixtures_cohort/cohort_weeks.json").read_text()) if w["week_index"] == 3}
    by_res = {}
    for c in calls:
        by_res.setdefault(c["resident_id"], []).append(c)
    assert set(by_res) == set(weeks)
    for rid, mine in by_res.items():
        done = [c for c in mine if c["status"] == "completed"]
        assert len(done) == weeks[rid]["calls_answered"], rid
        assert abs(sum(c["duration_min"] for c in done) - weeks[rid]["minutes"]) <= 0.05, rid
        if weeks[rid]["calls_answered"]:
            typical = weeks[rid]["minutes"] / weeks[rid]["calls_answered"]
            assert all(0.7 * typical <= c["duration_min"] <= 1.3 * typical for c in done), rid

    # today at mid-morning: most completed, some pending, the Not reachable band missed
    today = [c for c in calls if c["call_date"] == TODAY]
    status = {c["status"] for c in today}
    assert status == {"completed", "missed", "pending"}
    completed = sum(1 for c in today if c["status"] == "completed")
    pending = sum(1 for c in today if c["status"] == "pending")
    missed = sum(1 for c in today if c["status"] == "missed")
    assert completed + pending + missed == 100 and completed > 60 and pending >= 5
    assert missed >= 8                    # the Not reachable band, minus any who picked up
    missed_ids = {c["resident_id"] for c in today if c["status"] == "missed"}
    not_reachable = {rid for rid, w in weeks.items()
                     if w["calls_answered"] <= 2 or w["missed_streak"] >= 3}
    assert len(not_reachable) == 10
    # every Not reachable resident who did not answer today is missed, not pending
    non_answerers = {rid for rid in not_reachable
                     if not any(c["status"] == "completed" for c in by_res[rid]
                                if c["call_date"] == TODAY)}
    assert non_answerers <= missed_ids
    assert 1 <= len(missed_ids - not_reachable) <= 3     # plus 1-2 others
    assert len(missed_ids - not_reachable) == missed - len(non_answerers)
    assert not any(c["resident_id"] in missed_ids for c in today if c["status"] == "pending")


# ---------- 2. the overlay loader ----------

def test_calls_overlay_is_fake_only_idempotent_and_labelled_fake(fresh):
    for mode in ("sim", "live"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                           capture_output=True, text=True,
                           env={"DATA_MODE": mode, "PATH": "/usr/bin"})
        assert r.returncode != 0, mode
    assert rows("select to_regclass('public.cohort_calls') as t")[0]["t"] is None
    cohort()
    cohort()
    counts = {t: rows(f"select count(*) as n from {t}")[0]["n"] for t in COHORT_TABLES}
    assert counts == {"cohort_residents": 100, "cohort_weeks": 400, "cohort_exceptions": 6,
                      "cohort_celebrations": 8, "cohort_calls": 700}
    bad = rows("select count(*) as n from cohort_calls where data_source <> 'fake' "
               "or resident_id::text not like 'fa4e%'")[0]["n"]
    assert bad == 0
    # the base seed is untouched
    assert rows("select count(*) as n from residents")[0]["n"] == 4
    assert rows("select count(*) as n from calls")[0]["n"] == 28


# ---------- 3. the `today` block ----------

def test_today_block_counts_shape_and_sorting(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    assert set(body) == PORTFOLIO_KEYS
    t = body["today"]
    assert set(t) == {"date", "as_of", "scheduled", "completed", "pending", "not_reached_count",
                      "not_reached", "calls"}
    assert t["date"] == TODAY and t["as_of"] == AS_OF
    assert t["scheduled"] == 100
    assert t["completed"] + t["pending"] + t["not_reached_count"] == t["scheduled"]
    assert t["completed"] == 76 and t["pending"] == 14 and t["not_reached_count"] == 10
    # not_reached: rooms, wing, attempts >= 1, sorted by attempts desc then name
    nr = t["not_reached"]
    assert len(nr) == t["not_reached_count"]
    for item in nr:
        assert set(item) == {"resident_id", "name", "room", "wing", "floor", "floor_label",
                             "attempts", "status"}
        assert item["resident_id"].startswith("fa4e") and item["name"].endswith(" Cohort")
        assert item["room"] and item["wing"] and 1 <= item["attempts"] <= 3
        assert item["status"] == "missed"
    assert [(i["attempts"], i["name"]) for i in nr] == \
        sorted([(i["attempts"], i["name"]) for i in nr], key=lambda x: (-x[0], x[1]))
    # calls: one per resident, sorted by scheduled_at, durations only on completed
    calls = t["calls"]
    assert len(calls) == 100 and len({c["resident_id"] for c in calls}) == 100
    assert [c["scheduled_at"] for c in calls] == sorted(c["scheduled_at"] for c in calls)
    assert all(len(c["scheduled_at"]) == 19 and c["scheduled_at"].startswith(TODAY)
               for c in calls)
    for c in calls:
        if c["status"] == "pending":
            assert c["scheduled_at"] > AS_OF
        else:
            assert c["scheduled_at"] <= AS_OF
    status = [c["status"] for c in calls]
    assert status.count("completed") == t["completed"]
    assert status.count("pending") == t["pending"]
    assert status.count("missed") == t["not_reached_count"]
    assert {c["resident_id"] for c in calls if c["status"] == "missed"} == \
        {i["resident_id"] for i in nr}
    for c in calls:
        assert set(c) == {"resident_id", "name", "room", "floor", "floor_label", "scheduled_at",
                          "status", "duration_min"}
        if c["status"] == "completed":
            assert 1.0 <= c["duration_min"] <= 15.0
        else:
            assert c["duration_min"] is None
    # the residents listed in not_reached match the directory's rooms and names
    directory = {d["id"]: d for d in body["directory"]}
    for item in nr:
        assert directory[item["resident_id"]]["room"] == item["room"]
        assert directory[item["resident_id"]]["name"] == item["name"]
    # every Not reachable band resident who did not answer today is in not_reached
    missed_ids = {i["resident_id"] for i in nr}
    for d in body["directory"]:
        if d["band"] == "not_reachable":
            mine = [c for c in calls if c["resident_id"] == d["id"]]
            assert mine[0]["status"] in ("completed", "missed")
    assert sum(1 for d in body["directory"]
               if d["band"] == "not_reachable" and d["id"] in missed_ids) == 8


def test_today_completed_matches_the_weeks_table(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    t = body["today"]
    weeks = {str(r["resident_id"]): r for r in rows(
        "select * from cohort_weeks where week_index = 3")}
    stored = {}
    for r in rows("select resident_id, status, duration_min from cohort_calls "
                  "where status = 'completed'"):
        stored.setdefault(str(r["resident_id"]), []).append(r)
    assert set(stored) | {d["id"] for d in body["directory"]} == set(weeks)
    for rid, w in weeks.items():
        assert len(stored.get(rid, [])) == w["calls_answered"], rid
        assert abs(sum(float(r["duration_min"]) for r in stored.get(rid, []))
                   - float(w["minutes"])) <= 0.05, rid
    # the completed residents today are exactly the directory rows whose answered count includes
    # today's call, and the summary's weekly totals are unchanged
    assert t["completed"] == sum(1 for c in t["calls"] if c["status"] == "completed")
    s = body["summary"]
    assert s["calls_answered_total"] == 522 and s["calls_scheduled_total"] == 700
    assert sum(d["calls_answered"] for d in body["directory"]) == s["calls_answered_total"]


def test_resident_detail_includes_today_call(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    t = body["today"]
    for c in t["calls"][:6]:
        detail = client.get(f"/api/v2/portfolio/{c['resident_id']}").json()
        tc = detail["today_call"]
        assert tc["date"] == TODAY and tc["status"] == c["status"]
        assert tc["scheduled_at"] == c["scheduled_at"]
        assert tc["duration_min"] == c["duration_min"]
        if c["status"] == "pending":
            assert tc["attempts"] == 0
        elif c["status"] == "missed":
            assert 1 <= tc["attempts"] <= 3
        else:
            assert tc["attempts"] == 1


# ---------- 4. null cases: no fake leakage ----------

def test_today_is_null_without_the_overlay_or_without_calls(fresh, client):
    # no cohort at all
    body = client.get("/api/v2/portfolio").json()
    assert body["today"] is None and body["cohort"]["present"] is False
    # cohort loaded but the calls table absent -> still null, everything else works
    cohort()
    with contract.connect(seeded_url()) as conn:
        conn.execute("drop table cohort_calls")
    body = client.get("/api/v2/portfolio").json()
    assert body["today"] is None and body["cohort"]["present"] is True
    assert body["summary"]["residents_total"] == 100 and len(body["directory"]) == 100
    detail = client.get(f"/api/v2/portfolio/{body['directory'][0]['id']}").json()
    assert detail["today_call"] is None


def test_live_and_sim_never_see_today(fresh):
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        fake = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert fake["today"]["scheduled"] == 100
        some_id = uuid.UUID(fake["today"]["not_reached"][0]["resident_id"])
        for source in ("live", "sim"):
            text = json.dumps(portfolio.portfolio(conn, [source], source, url))
            assert "fa4e" not in text and "Cohort" not in text
            body = json.loads(text)
            assert body["today"] is None
            assert portfolio.portfolio_resident(conn, [source], source, url, some_id) is None
            n = conn.execute("select count(*) as n from cohort_calls where data_source = any(%s)",
                             [[source]]).fetchone()["n"]
            assert n == 0, source
    # a database without the cohort tables answers today: null
    other = contract.db_url("companion_fake_a")
    with contract.connect(other) as conn:
        assert portfolio.portfolio(conn, ["fake"], "fake", other)["today"] is None
