"""Community-dashboard panels backend: alerts, drifting, missions, pulse, family, noi.

Checks the contract in redesign/02-api-contract.md section 6.7 and 6.4:
- the three new panel fixtures (cohort_missions, cohort_pulse, cohort_family_notes) are
  deterministic, labelled fake, in their own folders, and leave the four original cohort
  fixtures and the calls overlay byte-identical;
- scripts/seed_cohort.py creates and loads the three fake-only overlay tables, idempotently;
- `alerts`: urgent = the clinician-flag family (paged_at 40-90 min before the 10:30 cut-off,
  sorted by paged_at asc), soft = the remaining open exceptions (low_pickup excluded), plain
  non-clinical openers with the first name;
- `drifting`: computed from cohort_weeks minutes, |delta_pct| >= 20, most negative first, cap 8;
- `missions`: sorted days_left asc, days_left = max(0, ends_on - 2026-12-06), trend from the
  last two weekly pcts;
- `pulse`: 5 synthetic-quote items for the seeded week;
- `family`: counts across all 100 sum to 100, a hold row has note null and status held, quiet ->
  draft, moments only (no banned words from the family-note list);
- `noi`: agrees with value/summary and the band rule for residents_kept;
- live/sim and a missing overlay -> every panel block null (never fake leakage);
- deterministic across re-seeds; the existing top-level keys are unchanged by the new tables.
Every test that changes the database reseeds it afterwards."""
import datetime as dt
import filecmp
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from dashboard import family_note, portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

COHORT_FIXTURES = ROOT / "db/seed/fixtures_cohort"
CALLS_FIXTURES = ROOT / "db/seed/fixtures_cohort_calls"
MISSIONS_FIXTURES = ROOT / "db/seed/fixtures_cohort_missions"
PULSE_FIXTURES = ROOT / "db/seed/fixtures_cohort_pulse"
FAMILY_FIXTURES = ROOT / "db/seed/fixtures_cohort_family"
PANEL_TABLES = ("cohort_missions", "cohort_pulse", "cohort_family_notes")
PANEL_KEYS = ("alerts", "drifting", "missions", "pulse", "family", "noi")
AS_OF_DAY = dt.date(2026, 12, 6)
ALERT_ROW_KEYS = {"id", "resident_id", "name", "room", "floor", "floor_label", "kind", "title",
                  "detail", "paged_at", "status", "owner", "opener"}
OWNERS = {"Care team", "Activity coordinator", "Wellness director"}
URGENT_KINDS = {"clinician_flag", "health_flag", "safety_alert"}
SOFT_KINDS = {"wrong_memory", "missed_streak", "pickup_drop", "call_length_drop",
              "falling_sentiment"}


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


def gen(out):
    r = subprocess.run([sys.executable, str(ROOT / "db/seed/cohort_100.py"), "--out", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr


def fixture(folder, name):
    return json.loads((folder / f"{name}.json").read_text())


# ---------- 1. the generator and the fixtures ----------

def test_panel_generator_is_deterministic_and_originals_unchanged(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    gen(one), gen(two)
    # the four original cohort fixtures and the calls overlay are byte-identical
    for name in ("cohort_residents", "cohort_weeks", "cohort_exceptions", "cohort_celebrations"):
        assert filecmp.cmp(COHORT_FIXTURES / f"{name}.json", one / f"{name}.json",
                           shallow=False), name
        assert filecmp.cmp(COHORT_FIXTURES / f"{name}.json", two / f"{name}.json",
                           shallow=False), name
    assert filecmp.cmp(CALLS_FIXTURES / "cohort_calls.json", one / "cohort_calls.json",
                       shallow=False)
    # each panel fixture lives in its own folder, deterministic and matching the repo copy
    for folder, name in ((MISSIONS_FIXTURES, "cohort_missions"),
                         (PULSE_FIXTURES, "cohort_pulse"),
                         (FAMILY_FIXTURES, "cohort_family_notes")):
        assert sorted(p.name for p in folder.glob("*.json")) == [f"{name}.json"]
        assert (one / f"{name}.json").read_text() == (two / f"{name}.json").read_text()
        assert (folder / f"{name}.json").read_text() == (two / f"{name}.json").read_text()


def test_missions_fixture_is_well_formed():
    missions = fixture(MISSIONS_FIXTURES, "cohort_missions")
    residents = {r["resident_id"] for r in fixture(COHORT_FIXTURES, "cohort_residents")}
    # 16 since 2026-12-18: the 9 RNG missions + 7 Fireworks Buildathon feedback missions
    assert 6 <= len(missions) <= 16
    assert len({m["id"] for m in missions}) == len(missions)
    assert len({m["resident_id"] for m in missions}) == len(missions)
    assert {m["status"] for m in missions} == {"active", "done"}
    # 2 done: the RNG "Try the new dining menu" plus Howard Cohort's Fireworks Buildathon
    assert sum(1 for m in missions if m["status"] == "done") == 2
    kinds = {m["kind"] for m in missions}
    assert {"recovery", "welcome", "social", "family", "community", "activity"} <= kinds
    for m in missions:
        assert m["data_source"] == "fake" and m["id"].startswith("fa4e")
        assert m["resident_id"] in residents
        assert m["title"] and m["given_by"] in OWNERS and m["note"].endswith(".")
        starts = dt.date.fromisoformat(m["starts_on"])
        ends = dt.date.fromisoformat(m["ends_on"])
        assert starts < ends
        assert [p["week_start"] for p in m["progress"]] == \
            ["2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"]
        assert all(0 <= p["pct"] <= 100 for p in m["progress"])
        if m["status"] == "done":
            assert ends <= AS_OF_DAY and m["progress"][-1]["pct"] == 100
        else:
            assert ends > AS_OF_DAY


def test_pulse_fixture_is_well_formed():
    pulse = fixture(PULSE_FIXTURES, "cohort_pulse")
    assert 4 <= len(pulse) <= 6
    assert len({p["id"] for p in pulse}) == len(pulse)
    assert {p["type"] for p in pulse} == {"event", "meal"}
    assert {p["sentiment"] for p in pulse} <= {"positive", "mixed", "negative"}
    for p in pulse:
        assert p["data_source"] == "fake" and p["id"].startswith("fa4e")
        assert p["title"] and p["summary"].endswith(".")
        assert p["responses"] > 0 and 2 <= len(p["themes"]) <= 3
        assert p["quote"] and len(p["quote"]) > 15
        assert p["week_start"] == "2026-11-30" and p["week_end"] == "2026-12-06"


def test_family_fixture_moments_only_and_hold_rule():
    notes = fixture(FAMILY_FIXTURES, "cohort_family_notes")
    residents = {r["resident_id"] for r in fixture(COHORT_FIXTURES, "cohort_residents")}
    assert len(notes) == 100 and {n["resident_id"] for n in notes} == residents
    status = {"hold": "held", "quiet": "draft", "normal": "sent"}
    for n in notes:
        assert n["data_source"] == "fake" and n["resident_id"].startswith("fa4e")
        assert n["week_start"] == "2026-11-30" and n["week_end"] == "2026-12-06"
        assert n["status"] == status[n["share_mode"]]
        if n["share_mode"] == "hold":
            assert n["status"] == "held" and n["note"] is None
        else:
            assert isinstance(n["note"], str) and n["note"].endswith(".")
            assert family_note.banned_hits(n["note"]) == [], n["note"]
    counts = {s: sum(1 for n in notes if n["status"] == s) for s in ("sent", "draft", "held")}
    assert counts == {"sent": 68, "draft": 22, "held": 10}
    featured = [n for n in notes if n["featured"]]
    assert len(featured) == 12
    assert sum(1 for n in featured if n["status"] == "held") >= 1
    assert sum(1 for n in featured if n["share_mode"] == "quiet") >= 1


# ---------- 2. the overlay tables ----------

def test_panel_tables_are_fake_only_idempotent_and_labelled_fake(fresh):
    for mode in ("sim", "live"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                           capture_output=True, text=True,
                           env={"DATA_MODE": mode, "PATH": "/usr/bin"})
        assert r.returncode != 0, mode
        assert "refusing" in r.stderr or "DataModeError" in r.stderr, (mode, r.stderr)
    cohort()
    cohort()
    # 16 since 2026-12-18: the 9 RNG missions plus 7 fixed "Feedback on the Fireworks Nexus
    # Buildathon" feedback missions on 7 residents across 7 floors (TEST-CHANGE for the
    # founder-approved seeded missions, see 02-api-contract s6.7 and s7)
    assert rows("select count(*) as n from cohort_missions")[0]["n"] == 16
    assert rows("select count(*) as n from cohort_pulse")[0]["n"] == 5
    assert rows("select count(*) as n from cohort_family_notes")[0]["n"] == 100
    for table in PANEL_TABLES:
        bad = rows(f"select count(*) as n from {table} where data_source <> 'fake'")[0]["n"]
        assert bad == 0, table
    assert rows("select count(*) as n from cohort_family_notes where status = 'held' "
                "and note is not null")[0]["n"] == 0
    # the base seed is untouched
    assert rows("select count(*) as n from residents")[0]["n"] == 4
    assert rows("select count(*) as n from calls")[0]["n"] == 28


# ---------- 3. alerts ----------

def test_alerts_block_shape_sorting_and_openers(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    alerts = body["alerts"]
    assert set(alerts) == {"urgent", "soft", "counts"}
    urgent, soft = alerts["urgent"], alerts["soft"]
    assert alerts["counts"] == {"urgent": len(urgent), "soft": len(soft)}
    assert len(urgent) == 2 and len(soft) == 6
    assert {a["kind"] for a in urgent} == {"clinician_flag"}
    assert {a["kind"] for a in soft} == SOFT_KINDS
    assert "low_pickup" not in {a["kind"] for a in urgent + soft}
    first_names = {r["id"]: r["name"].split()[0] for r in body["directory"]}
    for a in urgent + soft:
        assert set(a) == ALERT_ROW_KEYS
        assert a["resident_id"].startswith("fa4e") and a["name"].endswith(" Cohort")
        assert a["room"] and a["floor_label"] == f"Floor {a['floor']}"
        assert a["title"] and a["detail"] and a["status"] == "open"
        assert a["owner"] in OWNERS
        assert a["opener"].startswith(f"Hi {first_names[a['resident_id']]},"), a["opener"]
        assert a["opener"].endswith(("?", "."))
        # gentle: no diagnosis or alarm words in the opener or the title
        low = (a["opener"] + " " + a["title"]).lower()
        for word in ("urgent", "emergency", "danger", "diagnos", "dementia", "alzheimer",
                     "decline", "crisis", "warning", "risk", "abnormal"):
            assert word not in low, (word, a["opener"])
    cutoff = dt.datetime(2026, 12, 6, 10, 30, 0)
    for a in urgent:
        at = dt.datetime.fromisoformat(a["paged_at"])
        assert at.date() == AS_OF_DAY and at.tzinfo is None
        minutes = (cutoff - at).total_seconds() / 60
        assert 40 <= minutes <= 90, a["paged_at"]
    assert [a["paged_at"] for a in urgent] == sorted(a["paged_at"] for a in urgent)
    assert all(a["paged_at"] is None for a in soft)
    # soft: severity then kind priority then name
    rank = {"high": 0, "medium": 1, "low": 2}
    kinds = list(portfolio.SOFT_ALERT_KINDS)
    exc_sev = {str(r["id"]): r["severity"]
               for r in rows("select id, severity from cohort_exceptions")}
    order = [(rank[exc_sev.get(a["id"], "medium")], kinds.index(a["kind"]), a["name"])
             for a in soft]
    assert order == sorted(order)
    assert all(a["owner"] == "Wellness director" for a in urgent)
    # deterministic: a second call returns the identical block
    assert client.get("/api/v2/portfolio").json()["alerts"] == alerts


# ---------- 4. drifting ----------

def test_drifting_matches_the_weekly_minutes(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    drifting = body["drifting"]
    weeks = fixture(COHORT_FIXTURES, "cohort_weeks")
    by_id = {}
    for w in weeks:
        by_id.setdefault(w["resident_id"], {})[w["week_index"]] = w["minutes"]
    directory = {d["id"]: d for d in body["directory"]}
    expected = []
    for rid, mine in by_id.items():
        earlier = [mine[i] for i in (0, 1, 2)]
        usual = round(sum(earlier) / 3, 1)
        latest = round(mine[3], 1)
        if usual <= 0:
            continue
        delta = round((latest - usual) / usual * 100, 1)
        if abs(delta) >= 20.0:
            expected.append((delta, rid))
    expected.sort(key=lambda x: (x[0], directory[x[1]]["name"], x[1]))
    assert len(expected) > 8
    assert len(drifting) == 8
    assert [d["resident_id"] for d in drifting] == [rid for _, rid in expected[:8]]
    for d in drifting:
        assert set(d) == {"resident_id", "name", "room", "floor", "floor_label", "weeks",
                          "usual_min", "latest_min", "delta_pct", "direction", "reason"}
        mine = by_id[d["resident_id"]]
        usual = round(sum(mine[i] for i in (0, 1, 2)) / 3, 1)
        latest = round(mine[3], 1)
        assert d["usual_min"] == usual and d["latest_min"] == latest
        assert d["delta_pct"] == round((latest - usual) / usual * 100, 1)
        assert abs(d["delta_pct"]) >= 20.0
        assert d["direction"] == ("down" if d["delta_pct"] <= -20 else "up")
        assert [w["week_start"] for w in d["weeks"]] == \
            ["2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30"]
        assert [w["minutes"] for w in d["weeks"]] == [mine[i] for i in (0, 1, 2, 3)]
        assert d["name"] == directory[d["resident_id"]]["name"]
        assert d["floor"] == directory[d["resident_id"]]["floor"]
        assert d["floor_label"] == f"Floor {d['floor']}"
        if d["direction"] == "down":
            assert d["reason"] == (f"Talked {latest:.1f} min this week, down from their usual "
                                   f"{usual:.1f} min.")
        else:
            assert d["reason"] == (f"Talked {latest:.1f} min this week, more than their usual "
                                   f"{usual:.1f} min.")
    assert [d["delta_pct"] for d in drifting] == sorted(d["delta_pct"] for d in drifting)


def test_drifting_direction_up_and_steady_are_plain_code():
    def person(rid, name, minutes):
        return {"resident": {"resident_id": rid, "first_name": name, "last_name": "Cohort",
                             "room": "S-101", "floor": 1, "floor_label": "Floor 1"},
                "weeks": {i: {"week_start": dt.date(2026, 11, 9) + dt.timedelta(days=7 * i),
                              "minutes": m} for i, m in enumerate(minutes)}}
    people = [person("a", "Ann", [10.0, 10.0, 10.0, 13.0]),     # +30% -> up
              person("b", "Bob", [10.0, 10.0, 10.0, 11.5]),     # +15% -> excluded
              person("c", "Cal", [10.0, 10.0, 10.0, 8.0]),      # -20% -> down (boundary)
              person("d", "Dee", [0.0, 0.0, 0.0, 0.0])]         # no baseline -> skipped
    out = portfolio.drifting_block(people)
    assert [(d["resident_id"], d["direction"], d["delta_pct"]) for d in out] == [
        ("c", "down", -20.0), ("a", "up", 30.0)]
    assert out[1]["reason"] == "Talked 13.0 min this week, more than their usual 10.0 min."


# ---------- 5. missions ----------

def test_missions_block_sorted_with_days_left_and_trend(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    missions = body["missions"]
    fixture_rows = {m["id"]: m for m in fixture(MISSIONS_FIXTURES, "cohort_missions")}
    directory = {d["id"]: d for d in body["directory"]}
    assert len(missions) == len(fixture_rows) == 16
    assert [m["days_left"] for m in missions] == sorted(m["days_left"] for m in missions)
    for m in missions:
        assert set(m) == {"id", "resident_id", "name", "room", "floor", "floor_label", "title",
                          "kind", "given_by", "starts_on", "ends_on", "days_left", "status",
                          "progress", "trend", "note"}
        src = fixture_rows[m["id"]]
        ends = dt.date.fromisoformat(m["ends_on"])
        assert m["days_left"] == max(0, (ends - AS_OF_DAY).days)
        assert m["days_left"] >= 0
        assert m["starts_on"] == src["starts_on"] and m["ends_on"] == src["ends_on"]
        assert m["title"] == src["title"] and m["kind"] == src["kind"]
        assert m["status"] in ("active", "done")
        assert m["progress"] == src["progress"]
        assert len(m["progress"]) == 4
        assert all(0 <= p["pct"] <= 100 for p in m["progress"])
        step = m["progress"][-1]["pct"] - m["progress"][-2]["pct"]
        assert m["trend"] == ("up" if step >= 5 else "down" if step <= -5 else "flat")
        assert m["note"].endswith(".")
        assert m["resident_id"] == src["resident_id"]
        assert m["name"] == directory[m["resident_id"]]["name"]
        assert m["floor"] == directory[m["resident_id"]]["floor"]
        assert m["floor_label"] == f"Floor {m['floor']}"
    assert {m["trend"] for m in missions} == {"up", "flat", "down"}
    # 2 done since 2026-12-18: "Try the new dining menu" and Howard Cohort's Fireworks
    # Buildathon mission (both days_left 0, Howard first by name)
    assert sum(1 for m in missions if m["status"] == "done") == 2
    assert missions[0]["status"] == "done" and missions[0]["days_left"] == 0


# ---------- 6. pulse ----------

def test_pulse_block_shape_and_synthetic_quotes(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    pulse = body["pulse"]
    assert set(pulse) == {"week", "synthetic", "quote_note", "items"}
    assert pulse["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    assert pulse["synthetic"] is True
    assert len(pulse["items"]) == 5
    assert {p["type"] for p in pulse["items"]} == {"event", "meal"}
    assert {p["sentiment"] for p in pulse["items"]} == {"positive", "mixed", "negative"}
    for p in pulse["items"]:
        assert set(p) == {"id", "type", "title", "summary", "responses", "sentiment", "themes",
                          "quote", "quote_is_synthetic"}
        assert p["id"].startswith("fa4e") and p["quote_is_synthetic"] is True
        assert isinstance(p["responses"], int) and p["responses"] > 0
        assert 2 <= len(p["themes"]) <= 3 and all(isinstance(t, str) and t for t in p["themes"])
        assert p["title"] and p["summary"] and p["quote"]
    assert body["pulse"] == client.get("/api/v2/portfolio").json()["pulse"]


# ---------- 7. family ----------

def test_family_block_counts_items_and_hold_rule(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    family = body["family"]
    assert set(family) == {"week", "counts", "items"}
    assert family["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    counts = family["counts"]
    assert set(counts) == {"sent", "draft", "held"}
    assert sum(counts.values()) == 100 == body["summary"]["residents_total"]
    assert counts == {"sent": 68, "draft": 22, "held": 10}
    db_counts = {s: rows("select count(*) as n from cohort_family_notes where status = %s", s)[0]["n"]
                 for s in ("sent", "draft", "held")}
    assert counts == db_counts
    items = family["items"]
    assert 10 <= len(items) <= 14 and len(items) == 12
    directory = {d["id"]: d for d in body["directory"]}
    rank = {"held": 0, "draft": 1, "sent": 2}
    assert [rank[i["status"]] for i in items] == sorted(rank[i["status"]] for i in items)
    assert any(i["status"] == "held" for i in items)
    assert any(i["share_mode"] == "quiet" and i["status"] == "draft" for i in items)
    for i in items:
        assert set(i) == {"resident_id", "name", "room", "floor", "floor_label", "share_mode",
                          "status", "note"}
        assert i["name"] == directory[i["resident_id"]]["name"]
        assert i["floor"] == directory[i["resident_id"]]["floor"]
        assert i["floor_label"] == f"Floor {i['floor']}"
        if i["share_mode"] == "hold" or i["status"] == "held":
            assert i["status"] == "held" and i["note"] is None
        else:
            assert isinstance(i["note"], str) and i["note"].endswith(".")
            assert family_note.banned_hits(i["note"]) == [], i["note"]
        if i["share_mode"] == "quiet":
            assert i["status"] == "draft"
        if i["share_mode"] == "normal":
            assert i["status"] == "sent"
    # every note in the table is a moment, never a finding
    all_notes = rows("select note from cohort_family_notes where note is not null")
    assert len(all_notes) == 90
    assert all(family_note.banned_hits(r["note"]) == [] for r in all_notes)


# ---------- 8. noi ----------

def test_noi_agrees_with_value_and_the_kept_rule(fresh, client):
    cohort()
    body = client.get("/api/v2/portfolio").json()
    noi, value, summary = body["noi"], body["value"], body["summary"]
    assert set(noi) == {"staff_hours_saved_week", "staff_hours_saved_basis", "residents_kept",
                        "residents_kept_basis", "engagement_rate", "checkin_yes_rate",
                        "residents_total", "minutes_in_conversation", "calls_completed_week"}
    assert noi["staff_hours_saved_week"] == value["staff_hours_saved_week"] == 69.6
    assert noi["staff_hours_saved_basis"] == value["staff_hours_saved_basis"]
    assert noi["residents_kept_basis"] == (
        "Estimate: residents who stayed this quarter whose engagement suggests they would "
        "otherwise have moved; synthetic, not a measured retention rate.")
    assert noi["engagement_rate"] == value["engagement_rate"] == 0.96
    assert noi["checkin_yes_rate"] == value["checkin_yes_rate"] == summary["checkin_yes_rate"]
    assert noi["residents_total"] == summary["residents_total"] == 100
    assert noi["minutes_in_conversation"] == value["minutes_in_conversation"] == 4174.8
    assert noi["calls_completed_week"] == value["calls_completed_week"] == 522
    kept = [d for d in body["directory"]
            if d["band"] in ("thriving", "steady") and d["calls_answered"] >= 5]
    assert noi["residents_kept"] == len(kept)
    assert isinstance(noi["residents_kept"], int) and 40 < noi["residents_kept"] <= 100
    # plain code: everyone in Thriving qualifies (5+ answered), Steady only with 5+
    assert sum(1 for d in body["directory"] if d["band"] == "thriving") == 40
    assert all(d["calls_answered"] >= 5 for d in body["directory"] if d["band"] == "thriving")


# ---------- 9. null cases and mode isolation ----------

def test_panels_are_null_without_the_cohort(fresh, client):
    body = client.get("/api/v2/portfolio").json()
    assert body["cohort"]["present"] is False
    for key in PANEL_KEYS:
        assert key in body and body[key] is None, key


def test_panels_are_null_in_live_and_sim(fresh):
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        fake = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert all(fake[k] is not None for k in PANEL_KEYS)
        for source in ("live", "sim"):
            text = json.dumps(portfolio.portfolio(conn, [source], source, url))
            assert "fa4e" not in text and "Cohort" not in text and "hymn" not in text, source
            body = json.loads(text)
            assert body["data_mode"] == source
            for key in PANEL_KEYS:
                assert body[key] is None, (source, key)
            for table in PANEL_TABLES:
                n = conn.execute(f"select count(*) as n from {table} where data_source = any(%s)",
                                 [[source]]).fetchone()["n"]
                assert n == 0, (source, table)


def test_panel_tables_absent_leaves_other_blocks_unchanged(fresh):
    cohort()
    url = seeded_url()
    with contract.connect(url) as conn:
        before = portfolio.portfolio(conn, ["fake"], "fake", url)
        assert before["missions"] is not None and before["pulse"] is not None
        assert before["family"] is not None
        conn.execute("drop table cohort_missions, cohort_pulse, cohort_family_notes")
        after = portfolio.portfolio(conn, ["fake"], "fake", url)
    for key in ("missions", "pulse", "family"):
        assert after[key] is None, key
    # alerts, drifting and noi are computed from the core tables and stay
    assert after["alerts"] == before["alerts"]
    assert after["drifting"] == before["drifting"]
    assert after["noi"] == before["noi"]
    # the existing top-level blocks do not depend on the panel tables
    for key in before:
        if key not in ("missions", "pulse", "family"):
            assert after[key] == before[key], key


def test_panels_are_deterministic_across_reseeds(fresh, client):
    cohort()
    first = client.get("/api/v2/portfolio").json()
    cohort()
    second = client.get("/api/v2/portfolio").json()
    for key in PANEL_KEYS:
        assert first[key] == second[key] and first[key] is not None, key
