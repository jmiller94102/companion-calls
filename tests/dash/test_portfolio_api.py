"""All Residents view backend: the synthetic 100-resident cohort and /api/v2/portfolio.

Checks the contract in redesign/02-api-contract.md section 6:
- the cohort generator is deterministic, labelled fake, and separate from the four original
  fake residents;
- scripts/seed_cohort.py is fake-only and idempotent;
- /api/v2/portfolio returns 100 residents in four bands that sum to 100 within the founder's
  ranges, at most 8 exceptions sorted by urgency, 6-10 celebrations each with a quote, a
  100-row directory, and the plain-code thresholds;
- /api/v2/portfolio/{id} returns a mini-detail or a JSON 404;
- sim and live never see a fake cohort row, and a database without the cohort tables answers
  with an honest empty structure;
- every existing /api/v2 endpoint is byte-for-byte unchanged when the cohort is loaded.
Every test that changes the database reseeds it afterwards."""
import datetime as dt
import filecmp
import json
import os
import subprocess
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from dashboard import portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows, seed_cli, seeded_url

COHORT_FIXTURES = ROOT / "db/seed/fixtures_cohort"
COHORT_TABLES = ("cohort_residents", "cohort_weeks", "cohort_exceptions",
                 "cohort_celebrations")
BAND_RANGES = {"thriving": (35, 45), "steady": (30, 40), "needs_a_look": (15, 20),
               "not_reachable": (5, 10)}
EXISTING = ["/api/v2/story", "/api/v2/residents", "/api/v2/alerts", "/api/v2/analytics",
            f"/api/v2/residents/{fid('a003')}", f"/api/v2/flags/{fid('f001')}/evidence"]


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


# ---------- 1. the generator ----------

def test_cohort_generator_is_deterministic_and_matches_its_fixtures(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    for out in (first, second):
        r = subprocess.run([sys.executable, str(ROOT / "db/seed/cohort_100.py"), "--out", str(out)],
                           capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stderr
    names = sorted(p.name for p in COHORT_FIXTURES.glob("*.json"))
    assert names == sorted(f"{t}.json" for t in COHORT_TABLES)
    _, differ, errors = filecmp.cmpfiles(first, second, names, shallow=False)
    assert differ == [] and errors == []
    _, differ, errors = filecmp.cmpfiles(COHORT_FIXTURES, second, names, shallow=False)
    assert differ == [] and errors == []
    residents = json.loads((second / "cohort_residents.json").read_text())
    weeks = json.loads((second / "cohort_weeks.json").read_text())
    exceptions = json.loads((second / "cohort_exceptions.json").read_text())
    celebrations = json.loads((second / "cohort_celebrations.json").read_text())
    assert len(residents) == 100 and len({r["resident_id"] for r in residents}) == 100
    assert len({r["first_name"] for r in residents}) == 100
    assert all(r["data_source"] == "fake" and r["resident_id"].startswith("fa4e")
               for r in residents)
    assert all(r["last_name"] == "Cohort" and 1928 <= r["birth_year"] <= 1948
               and r["room"] and r["unit"] for r in residents)
    # the four original fake residents are not part of the cohort
    assert not {r["resident_id"] for r in residents} & {fid(f"a00{n}") for n in range(1, 5)}
    assert len(weeks) == 400 and {w["week_index"] for w in weeks} == {0, 1, 2, 3}
    assert all(w["data_source"] == "fake" and w["calls_scheduled"] == 7 for w in weeks)
    # the handful of flag/alert-backed exceptions: 2 clinician flags, 4 open alerts
    kinds = sorted(e["kind"] for e in exceptions)
    assert kinds == ["call_length_drop", "clinician_flag", "clinician_flag", "missed_streak",
                     "pickup_drop", "wrong_memory"]
    assert all(e["data_source"] == "fake" and e["id"].startswith("fa4e") for e in exceptions)
    assert len(celebrations) == 8 and len({c["quote"] for c in celebrations}) == 8
    assert all(c["data_source"] == "fake" and len(c["quote"]) > 20 for c in celebrations)


def test_cohort_overlay_is_fake_only(fresh):
    for mode in ("sim", "live"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                           capture_output=True, text=True,
                           env={"DATA_MODE": mode, "PATH": "/usr/bin"})
        assert r.returncode != 0, mode
        assert "refusing" in r.stderr or "DataModeError" in r.stderr, (mode, r.stderr)
    assert rows("select to_regclass('public.cohort_residents') as t")[0]["t"] is None
    assert rows("select to_regclass('public.cohort_weeks') as t")[0]["t"] is None


def test_cohort_overlay_is_idempotent_and_labelled_fake(fresh):
    cohort()
    first = rows("select count(*) as n from cohort_residents")[0]["n"]
    cohort()
    counts = {t: rows(f"select count(*) as n from {t}")[0]["n"] for t in COHORT_TABLES}
    assert first == counts["cohort_residents"] == 100
    assert counts == {"cohort_residents": 100, "cohort_weeks": 400, "cohort_exceptions": 6,
                      "cohort_celebrations": 8}
    for table in COHORT_TABLES:
        bad = rows(f"select count(*) as n from {table} where data_source <> 'fake' "
                   "or resident_id::text not like 'fa4e%'")[0]["n"]
        assert bad == 0, table
    # the four original residents and the base seed are untouched
    assert rows("select count(*) as n from residents")[0]["n"] == 4
    assert rows("select count(*) as n from calls")[0]["n"] == 28


# ---------- 2. the endpoint without the cohort ----------

def test_portfolio_without_cohort_is_an_honest_empty_structure(fresh, client):
    r = client.get("/api/v2/portfolio")
    assert r.status_code == 200
    body = r.json()
    assert body["data_mode"] == "fake" and body["data_source"] == "fake"
    assert body["sources"] == ["fake"] and body["db"] == os.environ["FAKE_DB"]
    assert body["cohort"]["present"] is False
    assert body["summary"] is None and body["reason"] == "no cohort data in this data mode"
    assert body["exceptions"] == [] and body["celebrate"] == [] and body["directory"] == []
    # the band definitions come from code, so they are still returned
    assert [b["band"] for b in body["thresholds"]["bands"]] == list(portfolio.BANDS)
    assert body["thresholds"]["calls_per_week"] == 7
    r = client.get(f"/api/v2/portfolio/{fid('b00100000000')}")
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    assert r.json()["data_mode"] == "fake"


def test_tables_absent_in_a_database_answers_empty_not_an_error():
    # companion_fake_a is another session's fake database and never has the cohort tables.
    url = contract.db_url("companion_fake_a")
    with contract.connect(url) as conn:
        body = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert body["cohort"]["present"] is False and body["summary"] is None
        assert body["directory"] == [] and body["reason"] == "no cohort data in this data mode"
        assert portfolio.portfolio_resident(conn, ["fake"], "fake", url,
                                            uuid.UUID(fid("b00100000000"))) is None


# ---------- 3. the endpoint with the cohort ----------

def test_portfolio_summary_bands_and_value_story(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    assert body["data_mode"] == "fake" and body["data_source"] == "fake"
    assert body["as_of"].startswith("2026-12-06")
    assert body["cohort"]["present"] is True and body["cohort"]["residents"] == 100
    assert body["cohort"]["synthetic"] is True
    assert body["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    assert body["last_week"]["start"] == "2026-11-23"
    assert body["reason"] is None
    s = body["summary"]
    assert s["residents_total"] == 100

    bands = {b["band"]: b for b in s["engagement_bands"]}
    assert list(bands) == ["thriving", "steady", "needs_a_look", "not_reachable"]
    counts = {k: v["count"] for k, v in bands.items()}
    assert sum(counts.values()) == 100
    for band, (low, high) in BAND_RANGES.items():
        assert low <= counts[band] <= high, (band, counts[band])
        assert bands[band]["label"] == portfolio.BAND_LABELS[band]
        assert bands[band]["definition"] == portfolio.BAND_DEFINITIONS[band]
        assert len(bands[band]["definition"]) > 30
    # deterministic: the seeded cohort lands on the founder's exact split
    assert counts == {"thriving": 40, "steady": 33, "needs_a_look": 17, "not_reachable": 10}

    directory = body["directory"]
    assert len(directory) == 100 and len({d["id"] for d in directory}) == 100
    assert all(d["id"].startswith("fa4e") and d["name"].endswith(" Cohort") for d in directory)
    assert not {d["id"] for d in directory} & {fid(f"a00{n}") for n in range(1, 5)}
    dir_counts = {b: sum(1 for d in directory if d["band"] == b) for b in portfolio.BANDS}
    assert dir_counts == counts
    for row in directory:
        assert set(row) >= {"id", "name", "unit", "room", "band", "band_label", "minutes_week",
                            "calls_answered", "calls_scheduled", "last_call_at", "flags"}
        assert row["band_label"] == portfolio.BAND_LABELS[row["band"]]
        assert row["calls_scheduled"] == 7 and 0 <= row["calls_answered"] <= 7
        assert isinstance(row["flags"], list)
        if row["calls_answered"] == 0:
            assert row["last_call_at"] is None and row["minutes_week"] == 0.0
        else:
            assert "2026-11-30" <= row["last_call_at"] <= "2026-12-07"
    assert [d["name"] for d in directory] == sorted(d["name"] for d in directory)

    # value panel numbers are plain sums over the directory
    assert s["minutes_this_week"] == round(sum(d["minutes_week"] for d in directory), 1)
    assert s["minutes_last_week"] > 0
    assert s["delta_minutes"] == round(s["minutes_this_week"] - s["minutes_last_week"], 1)
    assert s["wow_pct"] == round(s["delta_minutes"] / s["minutes_last_week"] * 100, 1)
    assert 0 < s["wow_pct"] < 15
    assert s["picked_up_count"] == sum(1 for d in directory if d["calls_answered"] >= 1)
    assert 90 <= s["picked_up_count"] < 100
    assert s["picked_up_label"] == f"{s['picked_up_count']} of 100 picked up at least one call"
    assert s["avg_calls_answered"] == round(
        sum(d["calls_answered"] for d in directory) / 100, 2)
    ck = s["checkin"]
    assert ck["yes"] + ck["no"] + ck["unsure"] == ck["answered"] == s["picked_up_count"]
    assert s["checkin_yes_rate"] == round(ck["yes"] / ck["answered"], 3)
    assert 0.4 < s["checkin_yes_rate"] < 0.8
    # the caption a director can read aloud in a budget meeting
    story = s["value_story"]
    assert story.startswith(f"{s['picked_up_count']} of 100 residents talked with their "
                            f"companion this week, for {s['minutes_this_week']:,.0f} minutes")
    assert "up" in story and "last week" in story
    # 4-week trend, ending on this week and last week
    trend = s["trend"]
    assert [t["week_start"] for t in trend] == ["2026-11-09", "2026-11-16", "2026-11-23",
                                                "2026-11-30"]
    assert trend[-1]["minutes"] == s["minutes_this_week"]
    assert trend[-2]["minutes"] == s["minutes_last_week"]
    assert [t["minutes"] for t in trend] == sorted(t["minutes"] for t in trend)
    assert set(s["basis"]) >= {"minutes_this_week", "picked_up_count", "engagement_bands",
                               "value_story"}


def test_portfolio_exceptions_are_capped_and_sorted_by_urgency(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    items = body["exceptions"]
    assert len(items) == portfolio.EXCEPTIONS_CAP == 8
    assert body["exceptions_total"] == 18
    assert body["exceptions_hidden"] == 10
    keys = [(portfolio.SEVERITY_RANK[i["severity"]], portfolio.KIND_RANK[i["kind"]], i["name"])
            for i in items]
    assert keys == sorted(keys)
    assert [i["severity"] for i in items] == ["high"] * 4 + ["medium"] * 4
    kinds = [i["kind"] for i in items]
    assert kinds == ["wrong_memory", "clinician_flag", "clinician_flag", "missed_streak",
                     "pickup_drop", "call_length_drop", "falling_sentiment", "falling_sentiment"]
    for item in items:
        assert set(item) >= {"resident_id", "name", "unit", "room", "kind", "severity", "reason",
                             "next_step", "tell", "raised_at", "band", "href"}
        assert item["resident_id"].startswith("fa4e") and item["name"].endswith(" Cohort")
        assert len(item["reason"]) > 20 and len(item["next_step"]) > 10 and item["tell"]
        assert item["band"] in ("needs_a_look", "not_reachable")
        assert item["href"] == f"/api/v2/portfolio/{item['resident_id']}"
    by_kind = {}
    for i in items:
        by_kind.setdefault(i["kind"], []).append(i)
    # the missed-call streak is the Not reachable resident who missed the last 4 calls
    streak = by_kind["missed_streak"][0]
    assert streak["band"] == "not_reachable" and "4 calls in a row" in streak["reason"]
    # falling sentiment is computed from the weekly numbers, not stored
    for item in by_kind["falling_sentiment"]:
        assert item["detail"]["drop"] >= portfolio.FALLING_SENTIMENT_DROP
        assert item["detail"]["last_week_sentiment"] - item["detail"]["this_week_sentiment"] \
            == pytest.approx(item["detail"]["drop"], abs=0.11)
    # the 10 low-pickup cards are hidden behind the cap
    low = rows("select count(*) as n from cohort_weeks where week_index = 3 "
               "and calls_answered = 3")[0]["n"]
    assert low >= 10 and body["exceptions_hidden"] >= 10


def test_portfolio_celebrate_cards(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    cards = body["celebrate"]
    assert len(cards) == portfolio.CELEBRATE_CAP == 8 and 6 <= len(cards) <= 10
    ids = {d["id"]: d for d in body["directory"]}
    assert len({c["resident_id"] for c in cards}) == len(cards)
    for card in cards:
        assert set(card) >= {"resident_id", "name", "unit", "room", "why", "signals", "quote",
                             "quote_date", "minutes_week", "calls_answered", "band", "href"}
        assert card["quote"] and len(card["quote"]) > 20
        assert card["why"] and len(card["why"]) > 20
        assert isinstance(card["signals"], list) and len(card["signals"]) >= 4
        assert any("check-in: yes" == s for s in card["signals"])
        assert card["quote_date"].startswith("2026-12-")
        assert card["band"] == "thriving"
        row = ids[card["resident_id"]]
        assert row["band"] == "thriving" and row["calls_answered"] >= 5
        assert card["minutes_week"] == row["minutes_week"]
    assert len({c["quote"] for c in cards}) == len(cards)


def test_band_rules_match_the_stored_numbers(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    weeks = {str(r["resident_id"]): r for r in rows(
        "select * from cohort_weeks where week_index = 3")}
    last = {str(r["resident_id"]): r for r in rows(
        "select * from cohort_weeks where week_index = 2")}
    exc = {}
    for r in rows("select resident_id, kind from cohort_exceptions"):
        exc.setdefault(str(r["resident_id"]), set()).add(r["kind"])
    recomputed = {}
    for rid, w in weeks.items():
        recomputed[rid] = portfolio.band_for(w, last[rid], exc.get(rid, set()))
    for row in body["directory"]:
        assert row["band"] == recomputed[row["id"]], row["name"]
        w = weeks[row["id"]]
        if row["band"] == "thriving":
            assert w["calls_answered"] >= 5 and w["checkin_answer"] == "yes"
            assert w["sentiment_avg"] >= 0.5 and row["flags"] == []
        elif row["band"] == "steady":
            assert w["calls_answered"] >= 4 and row["flags"] == []
            assert not (w["calls_answered"] >= 5 and w["checkin_answer"] == "yes"
                        and w["sentiment_avg"] >= 0.5)
        elif row["band"] == "needs_a_look":
            assert w["calls_answered"] >= 3 and row["flags"]
        else:
            assert w["calls_answered"] <= 2 or w["missed_streak"] >= 3
    assert sum(1 for r in body["directory"] if "low pickup" in r["flags"]) == 10
    # thresholds returned equal the constants the code uses
    t = body["thresholds"]
    assert t["not_reachable"] == {"max_answered": portfolio.NOT_REACHABLE_MAX_ANSWERED,
                                  "missed_streak": portfolio.NOT_REACHABLE_MISSED_STREAK}
    assert t["needs_a_look"]["falling_sentiment_drop"] == portfolio.FALLING_SENTIMENT_DROP
    assert t["thriving"] == {"min_answered": portfolio.THRIVING_MIN_ANSWERED, "checkin": "yes",
                             "min_sentiment": portfolio.THRIVING_MIN_SENTIMENT}
    assert t["rule_order"] == portfolio.RULE_ORDER


def test_portfolio_resident_mini_detail_and_404(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    for item in body["exceptions"]:
        d = client.get(item["href"])
        assert d.status_code == 200, item["name"]
        detail = d.json()
        assert detail["data_mode"] == "fake" and detail["data_source"] == "fake"
        res = detail["resident"]
        assert res["id"] == item["resident_id"] and res["name"] == item["name"]
        assert res["band"] == item["band"] and res["unit"] == item["unit"]
        assert res["room"] == item["room"] and 78 <= res["age"] <= 98
        assert res["band_definition"] == portfolio.BAND_DEFINITIONS[res["band"]]
        assert res["why_band"] and res["data_source"] == "fake"
        assert [e["kind"] for e in detail["exceptions"]] == [item["kind"]]
        assert detail["this_week"]["week_start"] == "2026-11-30"
        assert detail["last_week"]["week_start"] == "2026-11-23"
        assert len(detail["trend"]) == 4
    card = body["celebrate"][0]
    detail = client.get(card["href"]).json()
    assert detail["resident"]["band"] == "thriving"
    assert detail["celebration"]["quote"] == card["quote"]
    assert detail["exceptions"] == []
    assert "check-in yes" in detail["resident"]["why_band"]
    # unknown cohort id, an original fake resident, a bad uuid -> JSON 404 naming the mode
    for bad in (fid("b09900000000"), fid("a001"), "not-a-uuid"):
        r = client.get(f"/api/v2/portfolio/{bad}")
        assert r.status_code == 404, bad
        assert r.json()["error"] == "not_found" and r.json()["data_mode"] == "fake"


# ---------- 4. mode isolation ----------

def test_live_and_sim_never_see_the_fake_cohort(fresh):
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        fake = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert fake["cohort"]["present"] is True and len(fake["directory"]) == 100
        some_id = uuid.UUID(fake["directory"][0]["id"])
        for source in ("live", "sim"):
            text = json.dumps(portfolio.portfolio(conn, [source], source, url))
            assert "fa4e" not in text and "Cohort" not in text and "Margaret" not in text
            body = json.loads(text)
            assert body["data_mode"] == source and body["data_source"] == source
            assert body["cohort"]["present"] is False
            assert body["summary"] is None and body["reason"] == "no cohort data in this data mode"
            assert body["exceptions"] == [] and body["celebrate"] == []
            assert body["directory"] == []
            assert body["thresholds"]["calls_per_week"] == 7
            assert portfolio.portfolio_resident(conn, [source], source, url, some_id) is None
            # the rows are there, filtered out only by data_source
            for table in COHORT_TABLES:
                n = conn.execute(f"select count(*) as n from {table} where data_source = any(%s)",
                                 [[source]]).fetchone()["n"]
                assert n == 0, (source, table)


# ---------- 5. existing endpoints are unchanged ----------

def test_existing_endpoints_are_unchanged_with_the_cohort_loaded(fresh, client):
    before = {p: client.get(p).json() for p in EXISTING}
    cohort()
    after = {p: client.get(p).json() for p in EXISTING}
    for path in EXISTING:
        assert after[path] == before[path], path
    story = after["/api/v2/story"]
    assert story["hero"]["minutes_in_conversation"] == 179.1
    assert story["hero"]["this_week"]["calls_completed"] == 25
    assert story["calls"]["answered"] == 25 and story["calls"]["missed"] == 3
    assert story["story_card"]["declining"]["resident"] == "Charlie Test Resident"
    assert story["story_card"]["healthy"]["resident"] == "Alpha Test Resident"
    assert [r["resident"] for r in after["/api/v2/residents"]["residents"]] == [
        "Alpha Test Resident", "Bravo Test Resident", "Charlie Test Resident",
        "Delta Test Resident"]
    assert len(after["/api/v2/alerts"]["alerts"]) == 4
    assert after["/api/v2/analytics"]["guardrails"]["total"] == 250
    # the story overlay and the cohort overlay coexist
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_story.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    both = client.get("/api/v2/portfolio").json()
    assert both["story_overlay"]["present"] is True and both["cohort"]["present"] is True
    assert both["summary"]["residents_total"] == 100
    assert client.get("/api/v2/story").json()["hero"]["last_week"]["minutes"] == 113.7
