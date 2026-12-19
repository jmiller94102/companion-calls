"""Mission desk API (/api/v2/mission-board, /api/v2/missions): the mission-first board.

Option 4 (redesign/options/missions/option-4/recommended.md):
- GET /api/v2/mission-board: the 16 seeded cohort_missions rows grouped into 10 missions by
  (title, kind, given_by), keyed by the group's smallest row id; Fireworks has 7 residents,
  1 answered / 6 waiting, first window closes 2026-12-08 on Clifford Cohort, due_soon; the
  summary counts; no reports until a call completes;
- the /api/v2/portfolio payload is untouched (its exact key set is pinned elsewhere);
- POST /api/v2/missions: creates one active row per chosen resident, validation 400s;
- PATCH /api/v2/missions/{key}: extend one resident, edit shared fields / last window,
  add residents, mark done, reopen; 404 for an unknown key;
- report linkage: a completed demo call marks the resident's earliest-due active mission row
  done and writes the report with mission_id (the group key), resident_id and call_date;
- live/sim: the board is None and writes answer 403 not_allowed.
Every test restores the seeded overlay afterwards."""
import copy
import datetime as dt
import json
import os
import subprocess
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import demo_session, portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

BUILDATHON = "Feedback on the Fireworks Nexus Buildathon"
FIREWORKS_KEY = "fa4e0000-0000-0000-0000-c00a00000000"
CLIFFORD = "fa4e0000-0000-0000-0000-b02c00000000"
HAROLD = "fa4e0000-0000-0000-0000-b00200000000"
WALTER = "fa4e0000-0000-0000-0000-b00400000000"   # "Recovery after a fall" (single resident)
MISSION_KEYS = {"key", "title", "kind", "given_by", "note", "starts_on", "ends_on", "status",
                "residents_total", "answered", "waiting", "first_closes_on",
                "first_closes_resident", "due_soon", "residents", "reports"}
RESIDENT_KEYS = {"resident_id", "name", "room", "floor", "floor_label", "note", "status",
                 "ends_on", "days_left", "progress"}
REPORT_KEYS = {"id", "title", "summary", "quote", "themes", "sentiment", "responses",
               "week_start", "week_end", "resident_id", "call_date"}
SUMMARY_KEYS = {"active", "done", "residents_on_mission", "residents_total", "asked",
                "answered", "waiting", "due_soon", "due_soon_mission", "due_soon_resident",
                "due_soon_closes_on", "due_soon_days_left"}
GOOD_REPORT = {
    "summary": "Walter enjoyed the Buildathon, especially the demos and trying the build "
               "hands-on. He suggested a shorter intro and liked the mentors.",
    "themes": ["demos", "hands-on build", "shorter intro", "mentors"],
    "quote": "The demos were my favourite.",
    "sentiment": "positive",
}


@pytest.fixture
def fresh():
    seeded_url()
    assert cohort().returncode == 0
    demo_session._SESSIONS.clear()
    yield
    # Leave the fake database as the plain seeded week: the cohort_* overlay tables are not
    # in db/schema.sql, and tests/contract/test_fake_dbs.py requires the exact schema tables.
    assert seed_cli("--reset").returncode == 0
    demo_session._SESSIONS.clear()


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def ollama(monkeypatch):
    def fake(prompt, timeout=30):
        return copy.deepcopy(GOOD_REPORT)
    monkeypatch.setattr(demo_session, "_ollama_generate", fake)


def cohort():
    return subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                          capture_output=True, text=True)


def board(client):
    r = client.get("/api/v2/mission-board")
    assert r.status_code == 200
    return r.json()["mission_board"]


def mission(client, key=FIREWORKS_KEY):
    return next(m for m in board(client)["missions"] if m["key"] == key)


def unassigned(n, client):
    """n fake residents who are on no mission yet (from the directory)."""
    on = {x["resident_id"] for m in board(client)["missions"] for x in m["residents"]}
    ids = [str(r["resident_id"]) for r in rows(
        "select resident_id from cohort_residents where data_source = 'fake' "
        "order by resident_id")]
    return [i for i in ids if i not in on][:n]


# ---------- 1. the board ----------

def test_board_groups_rows_into_ten_missions(fresh, client):
    b = board(client)
    assert set(b) == {"missions", "summary"}
    ms = b["missions"]
    assert len(ms) == 10
    assert len({m["key"] for m in ms}) == 10
    for m in ms:
        assert set(m) == MISSION_KEYS
        assert m["status"] in ("active", "done")
        assert m["residents_total"] == m["answered"] + m["waiting"] == len(m["residents"])
        for x in m["residents"]:
            assert set(x) == RESIDENT_KEYS
            assert x["status"] in ("active", "done")
            assert isinstance(x["days_left"], int) and x["days_left"] >= 0
    # active first (by first window closing, then title), done last
    statuses = [m["status"] for m in ms]
    assert statuses == sorted(statuses, key=lambda s: s == "done")
    active_closes = [m["first_closes_on"] for m in ms if m["status"] == "active"]
    assert active_closes == sorted(active_closes)
    assert ms[-1]["title"] == "Try the new dining menu" and ms[-1]["status"] == "done"


def test_fireworks_mission_is_one_mission_with_seven_residents(fresh, client):
    m = mission(client)
    assert m["key"] == FIREWORKS_KEY
    assert m["title"] == BUILDATHON and m["kind"] == "feedback"
    assert m["given_by"] == "Wellness director"
    assert m["status"] == "active"
    assert m["starts_on"] == "2026-11-16" and m["ends_on"] == "2026-12-27"
    assert m["residents_total"] == 7 and m["answered"] == 1 and m["waiting"] == 6
    assert m["first_closes_on"] == "2026-12-08"
    assert m["first_closes_resident"] == {"id": CLIFFORD, "name": "Clifford Cohort"}
    assert m["due_soon"] is True
    assert m["reports"] == []
    # waiting first by due date, answered last
    assert [x["name"] for x in m["residents"]] == [
        "Clifford Cohort", "Harold Cohort", "Mabel Cohort", "Margaret Cohort",
        "Hazel Cohort", "Elmer Cohort", "Howard Cohort"]
    assert [x["status"] for x in m["residents"]] == ["active"] * 6 + ["done"]
    assert m["residents"][0]["days_left"] == 2 and m["residents"][0]["ends_on"] == "2026-12-08"
    assert m["residents"][-1]["days_left"] == 0 and m["residents"][-1]["progress"][-1]["pct"] == 100
    assert all(len(x["progress"]) == 4 for x in m["residents"])
    assert m["residents"][1]["note"] == (
        "Ask Harold what he thought of the Fireworks Nexus Buildathon session.")


def test_board_summary_counts(fresh, client):
    s = board(client)["summary"]
    assert set(s) == SUMMARY_KEYS
    assert s == {"active": 9, "done": 1, "residents_on_mission": 16, "residents_total": 100,
                 "asked": 16, "answered": 2, "waiting": 14, "due_soon": 1,
                 "due_soon_mission": BUILDATHON, "due_soon_resident": "Clifford Cohort",
                 "due_soon_closes_on": "2026-12-08", "due_soon_days_left": 2}


def test_single_resident_missions_and_done_mission(fresh, client):
    b = board(client)
    singles = [m for m in b["missions"] if m["residents_total"] == 1]
    assert len(singles) == 9
    recovery = next(m for m in b["missions"] if m["title"].startswith("Recovery after a fall"))
    assert recovery["residents"][0]["resident_id"] == WALTER
    assert recovery["first_closes_on"] == "2026-12-20"
    assert recovery["due_soon"] is False
    dining = next(m for m in b["missions"] if m["title"] == "Try the new dining menu")
    assert dining["status"] == "done" and dining["answered"] == 1 and dining["waiting"] == 0
    assert dining["first_closes_on"] is None and dining["first_closes_resident"] is None
    assert dining["due_soon"] is False


def test_portfolio_payload_shape_is_unchanged(fresh, client):
    body = client.get("/api/v2/portfolio").json()
    assert "mission_board" not in body
    assert len(body["missions"]) == 16 and len(body["pulse"]["items"]) == 5


def test_board_is_none_without_the_overlay():
    assert portfolio.mission_board_block(None, {}, None, dt.date(2026, 12, 6)) is None
    assert portfolio.mission_board_block([], {}, None, dt.date(2026, 12, 6)) is None


# ---------- 2. create ----------

def test_create_mission_inserts_one_row_per_resident(fresh, client):
    ids = unassigned(3, client)
    body = {"title": "Feedback on the holiday concert", "note": "Ask what they enjoyed.",
            "kind": "feedback", "given_by": "Activity coordinator",
            "starts_on": "2026-12-08", "ends_on": "2026-12-22", "resident_ids": ids}
    r = client.post("/api/v2/missions", json=body)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["data_mode"] == "fake" and out["sources"] == ["fake"]
    m = out["mission"]
    assert set(m) == MISSION_KEYS
    assert m["title"] == body["title"] and m["note"] == body["note"]
    assert m["kind"] == "feedback" and m["given_by"] == "Activity coordinator"
    assert m["starts_on"] == "2026-12-08" and m["ends_on"] == "2026-12-22"
    assert m["status"] == "active"
    assert m["residents_total"] == 3 and m["answered"] == 0 and m["waiting"] == 3
    assert m["first_closes_on"] == "2026-12-22" and m["due_soon"] is False
    assert m["reports"] == []
    assert [x["resident_id"] for x in m["residents"]] == ids
    assert all(x["status"] == "active" and x["progress"] == [] for x in m["residents"])
    assert all(x["note"] == body["note"] for x in m["residents"])
    # the board now has 11 missions and the new one is in the returned board
    b = out["mission_board"]
    assert len(b["missions"]) == 11
    assert b["summary"]["active"] == 10 and b["summary"]["asked"] == 19
    assert b["summary"]["residents_on_mission"] == 19
    # rows exist in the overlay
    db_rows = rows("select id, resident_id, status, progress, note, data_source "
                   "from cohort_missions where title = %s", body["title"])
    assert len(db_rows) == 3
    assert all(r_["status"] == "active" and r_["progress"] == [] for r_ in db_rows)
    assert all(r_["data_source"] == "fake" for r_ in db_rows)
    assert m["key"] == str(min(r_["id"] for r_ in db_rows))


def test_create_due_soon_mission_flags_the_summary(fresh, client):
    ids = unassigned(2, client)
    r = client.post("/api/v2/missions", json={
        "title": "Check on the new neighbours", "kind": "welcome",
        "given_by": "Care team", "starts_on": "2026-12-01", "ends_on": "2026-12-07",
        "resident_ids": ids})
    assert r.status_code == 201
    m = r.json()["mission"]
    assert m["note"] == "" and m["first_closes_on"] == "2026-12-07" and m["due_soon"] is True
    assert all(x["days_left"] == 1 for x in m["residents"])


@pytest.mark.parametrize("patch,words", [
    ({"title": ""}, "title"),
    ({"title": "   "}, "title"),
    ({"title": "x" * 121}, "title"),
    ({"kind": "party"}, "kind"),
    ({"given_by": "Nobody"}, "who gives"),
    ({"starts_on": "12/08/2026"}, "start date"),
    ({"ends_on": "soon"}, "due date"),
    ({"ends_on": "2026-12-01"}, "on or after"),
    ({"resident_ids": []}, "resident"),
    ({"resident_ids": "fa4e0000-0000-0000-0000-b00200000000"}, "resident"),
    ({"resident_ids": ["not-a-uuid"]}, "resident"),
    ({"resident_ids": ["fa4e0000-0000-0000-0000-ffffffffffff"]}, "not in this data mode"),
    ({"note": "x" * 401}, "ask"),
])
def test_create_validation_400s(fresh, client, patch, words):
    base = {"title": "Feedback on the holiday concert", "kind": "feedback",
            "given_by": "Wellness director", "starts_on": "2026-12-08",
            "ends_on": "2026-12-22", "resident_ids": unassigned(1, client)}
    r = client.post("/api/v2/missions", json=dict(base, **patch))
    assert r.status_code == 400, r.text
    err = r.json()
    assert err["error"] == "bad_request" and words in err["detail"].lower()
    assert err["data_mode"] == "fake" and err["sources"] == ["fake"]
    # nothing was written
    assert len(board(client)["missions"]) == 10


def test_create_rejects_bad_json(fresh, client):
    r = client.post("/api/v2/missions", content=b"not json",
                    headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    r = client.post("/api/v2/missions", json=["title"])
    assert r.status_code == 400


# ---------- 3. patch ops ----------

def test_extend_moves_one_resident_and_the_first_window(fresh, client):
    r = client.patch(f"/api/v2/missions/{FIREWORKS_KEY}",
                     json={"op": "extend", "resident_id": CLIFFORD, "days": 7})
    assert r.status_code == 200, r.text
    m = r.json()["mission"]
    by_id = {x["resident_id"]: x for x in m["residents"]}
    assert by_id[CLIFFORD]["ends_on"] == "2026-12-15"
    # waiting residents are still ordered by due date, so Harold is now first
    assert m["residents"][0]["resident_id"] == HAROLD
    # Harold (Dec 9) is now the first window to close; nobody is due in 2 days any more
    assert m["first_closes_on"] == "2026-12-09"
    assert m["first_closes_resident"]["name"] == "Harold Cohort"
    assert m["due_soon"] is False
    s = r.json()["mission_board"]["summary"]
    assert s["due_soon"] == 0 and s["due_soon_mission"] is None
    assert s["due_soon_resident"] is None and s["due_soon_closes_on"] is None
    # other rows untouched
    other = rows("select ends_on from cohort_missions where id = %s",
                 "fa4e0000-0000-0000-0000-c00c00000000")[0]
    assert other["ends_on"] == dt.date(2026, 12, 5)


def test_extend_validation(fresh, client):
    url = f"/api/v2/missions/{FIREWORKS_KEY}"
    assert client.patch(url, json={"op": "extend", "resident_id": CLIFFORD,
                                   "days": 0}).status_code == 400
    assert client.patch(url, json={"op": "extend", "resident_id": CLIFFORD,
                                   "days": 61}).status_code == 400
    assert client.patch(url, json={"op": "extend", "resident_id": CLIFFORD,
                                   "days": "7"}).status_code == 400
    # a resident who is not on this mission
    assert client.patch(url, json={"op": "extend", "resident_id": WALTER,
                                   "days": 3}).status_code == 400
    assert client.patch(url, json={"op": "extend", "resident_id": "nope",
                                   "days": 3}).status_code == 400


def test_edit_changes_shared_fields_and_the_last_window(fresh, client):
    r = client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "edit", "title": "Buildathon follow-up", "note": "Ask what they would change.",
        "given_by": "Activity coordinator", "ends_on": "2026-12-31"})
    assert r.status_code == 200, r.text
    m = r.json()["mission"]
    assert m["key"] == FIREWORKS_KEY
    assert m["title"] == "Buildathon follow-up" and m["note"] == "Ask what they would change."
    assert m["given_by"] == "Activity coordinator"
    # the last window (Elmer's 2026-12-27) moved; earlier windows are kept
    assert m["ends_on"] == "2026-12-31"
    by_name = {x["name"]: x["ends_on"] for x in m["residents"]}
    assert by_name["Elmer Cohort"] == "2026-12-31" and by_name["Clifford Cohort"] == "2026-12-08"
    assert by_name["Howard Cohort"] == "2026-12-05"
    assert all(x["note"] == "Ask what they would change." for x in m["residents"])
    # one mission on the board, still keyed the same, and the old title is gone
    titles = [x["title"] for x in r.json()["mission_board"]["missions"]]
    assert titles.count("Buildathon follow-up") == 1 and BUILDATHON not in titles
    # nothing to change / bad values
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={"op": "edit"}).status_code == 400
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "edit", "ends_on": "2026-11-01"}).status_code == 400
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "edit", "given_by": "Nobody"}).status_code == 400


def test_add_residents_uses_the_mission_window_and_skips_people_already_on_it(fresh, client):
    new = unassigned(2, client)
    r = client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "add_residents", "resident_ids": new + [CLIFFORD]})
    assert r.status_code == 200, r.text
    m = r.json()["mission"]
    assert m["residents_total"] == 9 and m["waiting"] == 8 and m["answered"] == 1
    added = [x for x in m["residents"] if x["resident_id"] in new]
    assert len(added) == 2
    assert all(x["ends_on"] == "2026-12-27" and x["status"] == "active" for x in added)
    assert all(x["progress"] == [] for x in added)
    assert len(rows("select id from cohort_missions where title = %s", BUILDATHON)) == 9
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "add_residents", "resident_ids": []}).status_code == 400
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={
        "op": "add_residents", "resident_ids": ["fa4e0000-0000-0000-0000-ffffffffffff"]
    }).status_code == 400


def test_mark_done_and_reopen(fresh, client):
    url = f"/api/v2/missions/{FIREWORKS_KEY}"
    r = client.patch(url, json={"op": "mark_done"})
    assert r.status_code == 200
    m = r.json()["mission"]
    assert m["status"] == "done" and m["answered"] == 7 and m["waiting"] == 0
    assert m["first_closes_on"] is None and m["first_closes_resident"] is None
    assert m["due_soon"] is False
    s = r.json()["mission_board"]["summary"]
    assert s["active"] == 8 and s["done"] == 2 and s["due_soon"] == 0 and s["answered"] == 8
    assert r.json()["mission_board"]["missions"][-2]["title"] == BUILDATHON  # done, by title
    r = client.patch(url, json={"op": "reopen"})
    assert r.status_code == 200
    m = r.json()["mission"]
    # reopen makes every resident row active again (Howard's earlier answer is not restored)
    assert m["status"] == "active" and m["answered"] == 0 and m["waiting"] == 7
    assert m["first_closes_on"] == "2026-12-05"
    assert r.json()["mission_board"]["summary"]["active"] == 9


def test_any_row_id_of_the_group_resolves_the_same_mission(fresh, client):
    # Clifford's row id is not the group key; the op still lands on the Fireworks mission
    r = client.patch("/api/v2/missions/fa4e0000-0000-0000-0000-c00b00000000",
                     json={"op": "mark_done"})
    assert r.status_code == 200 and r.json()["mission"]["key"] == FIREWORKS_KEY
    assert r.json()["mission"]["status"] == "done"


def test_patch_unknown_key_and_bad_op(fresh, client):
    r = client.patch("/api/v2/missions/fa4e0000-0000-0000-0000-ffffffffffff",
                     json={"op": "mark_done"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    assert client.patch("/api/v2/missions/not-a-uuid", json={"op": "mark_done"}).status_code == 404
    r = client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={"op": "explode"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    assert client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={}).status_code == 400
    r = client.patch(f"/api/v2/missions/{FIREWORKS_KEY}", content=b"not json",
                     headers={"content-type": "application/json"})
    assert r.status_code == 400


# ---------- 4. report linkage through the demo call ----------

def test_completed_demo_call_links_the_report_to_the_mission(fresh, client, ollama):
    # complete a simulated call for Walter, whose single mission is "Recovery after a fall"
    started = client.post("/api/v2/demo/call", json={"resident_id": WALTER})
    assert started.status_code == 201, started.text
    cid = started.json()["call_id"]
    assert started.json()["mission"]["title"].startswith("Recovery after a fall")
    done = client.post(f"/api/v2/demo/call/{cid}/complete")
    assert done.status_code == 200 and done.json()["state"] == "completed"
    recovery = next(m for m in board(client)["missions"]
                    if m["title"].startswith("Recovery after a fall"))
    assert recovery["status"] == "done" and recovery["answered"] == 1
    assert len(recovery["reports"]) == 1
    rep = recovery["reports"][0]
    assert set(rep) == REPORT_KEYS
    assert rep["title"] == recovery["title"]
    assert rep["resident_id"] == WALTER and rep["call_date"] == "2026-12-06"
    assert rep["summary"] == GOOD_REPORT["summary"] and rep["quote"] == GOOD_REPORT["quote"]
    assert rep["themes"] == GOOD_REPORT["themes"] and rep["sentiment"] == "positive"
    assert rep["responses"] == 1
    # stored with the linkage columns; the Fireworks mission has no report
    db_row = rows("select mission_id, resident_id, call_date from cohort_pulse "
                  "where type = 'report'")[0]
    assert str(db_row["mission_id"]) == recovery["key"]
    assert str(db_row["resident_id"]) == WALTER
    assert db_row["call_date"] == dt.date(2026, 12, 6)
    assert mission(client)["reports"] == []


def test_demo_call_on_a_fireworks_resident_answers_the_earliest_active_mission(
        fresh, client, ollama):
    started = client.post("/api/v2/demo/call", json={"resident_id": HAROLD})
    assert started.status_code == 201, started.text
    assert started.json()["mission"] == {
        "id": "fa4e0000-0000-0000-0000-c00a00000000", "title": BUILDATHON}
    done = client.post(f"/api/v2/demo/call/{started.json()['call_id']}/complete")
    assert done.status_code == 200
    m = mission(client)
    assert m["answered"] == 2 and m["waiting"] == 5
    assert len(m["reports"]) == 1
    rep = m["reports"][0]
    assert rep["title"] == BUILDATHON and rep["resident_id"] == HAROLD
    assert rep["call_date"] == "2026-12-06"


# ---------- 5. live / sim modes ----------

def test_live_and_sim_modes_refuse_writes_and_return_no_board(fresh):
    url = contract.db_url(os.environ["FAKE_DB"])
    app = FastAPI()
    portfolio.add_routes(app, url, lambda: [str(contract.DataSource.LIVE)],
                         contract.DataSource.LIVE)
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/api/v2/mission-board")
    assert r.status_code == 200 and r.json()["mission_board"] is None
    r = c.post("/api/v2/missions", json={"title": "x"})
    assert r.status_code == 403 and r.json()["error"] == "not_allowed"
    assert r.json()["data_mode"] == "live"
    r = c.patch(f"/api/v2/missions/{FIREWORKS_KEY}", json={"op": "mark_done"})
    assert r.status_code == 403 and r.json()["error"] == "not_allowed"
    # nothing changed
    with contract.connect(url) as conn:
        b = portfolio._mission_board(conn, [contract.DataSource.FAKE])
    assert len(b["missions"]) == 10 and mission_rows_done() == 2


def mission_rows_done():
    return rows("select count(*) as n from cohort_missions where status = 'done'")[0]["n"]
