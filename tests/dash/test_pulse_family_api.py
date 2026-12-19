"""Pulse desk and Family desk API (redesign/05-pulse-family-desk.md).

- GET /api/v2/pulse-board: the 5 seeded pulse rows ordered needs-response first (negative
  before mixed), then unaddressed positive, then addressed; action fields; summary counts;
  report rows (from a completed demo call) included with their mission / resident / date.
- PATCH /api/v2/pulse/{id}: address {note, by?} saves what the community did; reopen clears.
- GET /api/v2/family-board: all 100 family notes (drafts first, then held, then sent);
  held rows never carry a note; can_restore is true only for a withdrawn draft.
- PATCH /api/v2/family/{resident_id}: send / hold / restore, respecting the DB constraints.
- The portfolio's pulse and family blocks keep their exact key sets.
- live/sim: boards are None and writes answer 403 not_allowed.
Every test restores the seeded overlay afterwards."""
import copy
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

PULSE_ROAST = "fa4e0000-0000-0000-0000-d00100000000"
PULSE_HYMN = "fa4e0000-0000-0000-0000-d00200000000"
PULSE_YOGA = "fa4e0000-0000-0000-0000-d00300000000"
PULSE_SOUP = "fa4e0000-0000-0000-0000-d00400000000"
PULSE_MOVIE = "fa4e0000-0000-0000-0000-d00500000000"
UNKNOWN = "fa4e0000-0000-0000-0000-b99900000000"
DRAFT = "fa4e0000-0000-0000-0000-b00200000000"
DRAFT_QUILT = "Beamed while talking about a quilt finally finished after a year."
HELD = "fa4e0000-0000-0000-0000-b00100000000"
SENT = "fa4e0000-0000-0000-0000-b00400000000"
WALTER = "fa4e0000-0000-0000-0000-b00400000000"   # "Recovery after a fall" (single resident)

PULSE_BOARD_KEYS = {"week", "synthetic", "quote_note", "items", "summary"}
PULSE_ITEM_KEYS = {"id", "type", "title", "summary", "responses", "sentiment", "themes",
                   "quote", "quote_is_synthetic", "week_start", "week_end", "addressed",
                   "addressed_at", "action_note", "addressed_by", "mission_id", "resident_id",
                   "call_date"}
PULSE_SUMMARY_KEYS = {"topics", "responses", "needs_response", "addressed",
                      "needs_response_title"}
FAMILY_BOARD_KEYS = {"week", "counts", "total", "items", "summary"}
FAMILY_ITEM_KEYS = {"resident_id", "name", "room", "floor", "floor_label", "share_mode",
                    "status", "note", "held", "can_restore"}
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


def pulse_board(client):
    r = client.get("/api/v2/pulse-board")
    assert r.status_code == 200
    return r.json()["pulse_board"]


def family_board(client):
    r = client.get("/api/v2/family-board")
    assert r.status_code == 200
    return r.json()["family_board"]


def family_item(client, resident_id):
    return next(i for i in family_board(client)["items"] if i["resident_id"] == resident_id)


def db_family(resident_id):
    return rows("select * from cohort_family_notes where resident_id = %s", resident_id)[0]


def assert_family_constraints():
    """The table's own rules hold for every row: held <=> note is null; hold <=> held;
    quiet => draft."""
    for r in rows("select share_mode, status, note from cohort_family_notes"):
        held = r["status"] == "held"
        assert held == (r["note"] is None), r
        assert (r["share_mode"] == "hold") == held, r
        if r["share_mode"] == "quiet":
            assert r["status"] == "draft", r


# ---------- 1. pulse board ----------

def test_pulse_board_seeded(fresh, client):
    b = pulse_board(client)
    assert set(b) == PULSE_BOARD_KEYS
    assert b["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    assert b["synthetic"] is True
    assert b["quote_note"] == "Every quote is synthetic (fake data), never a real resident's words."
    items = b["items"]
    assert len(items) == 5
    # needs-response first: negative before mixed, then positive; all unaddressed
    assert [i["title"] for i in items] == [
        "Movie matinee", "Chair yoga", "New dining menu — soup of the day",
        "Sunday hymn sing", "Sunday roast lunch"]
    assert [i["id"] for i in items] == [PULSE_MOVIE, PULSE_YOGA, PULSE_SOUP, PULSE_HYMN,
                                        PULSE_ROAST]
    for i in items:
        assert set(i) == PULSE_ITEM_KEYS
        assert i["addressed"] is False
        assert i["addressed_at"] is None and i["action_note"] is None
        assert i["addressed_by"] is None
        assert i["mission_id"] is None and i["resident_id"] is None and i["call_date"] is None
        assert i["quote_is_synthetic"] is True
        assert i["week_start"] == "2026-11-30" and i["week_end"] == "2026-12-06"
    assert items[0]["sentiment"] == "negative" and items[0]["responses"] == 11
    assert items[0]["quote"] == "Good picture, but I could hardly hear the quiet parts."
    assert items[0]["themes"] == ["film choice", "volume", "seating"]
    assert set(b["summary"]) == PULSE_SUMMARY_KEYS
    assert b["summary"] == {"topics": 5, "responses": 92, "needs_response": 3,
                            "addressed": 0, "needs_response_title": "Movie matinee"}


def test_address_a_pulse_topic(fresh, client):
    r = client.patch(f"/api/v2/pulse/{PULSE_MOVIE}",
                     json={"op": "address",
                           "note": "  Asked the activities team to lower the volume.  ",
                           "by": "Activity coordinator"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"item", "pulse_board", "data_mode", "sources"}
    it = body["item"]
    assert set(it) == PULSE_ITEM_KEYS
    assert it["id"] == PULSE_MOVIE and it["addressed"] is True
    assert it["action_note"] == "Asked the activities team to lower the volume."
    assert it["addressed_by"] == "Activity coordinator"
    assert it["addressed_at"] is not None
    b = body["pulse_board"]
    assert b["summary"] == {"topics": 5, "responses": 92, "needs_response": 2,
                            "addressed": 1, "needs_response_title": "Chair yoga"}
    # addressed topics move to the end
    assert [i["id"] for i in b["items"]] == [PULSE_YOGA, PULSE_SOUP, PULSE_HYMN,
                                             PULSE_ROAST, PULSE_MOVIE]
    # stored on the row
    row = rows("select addressed_at, action_note, addressed_by from cohort_pulse "
               "where id = %s", PULSE_MOVIE)[0]
    assert row["action_note"] == "Asked the activities team to lower the volume."
    assert row["addressed_by"] == "Activity coordinator" and row["addressed_at"] is not None
    # default addressed_by is Activity coordinator
    r = client.patch(f"/api/v2/pulse/{PULSE_SOUP}",
                     json={"op": "address", "note": "Barley soup stays on the menu."})
    assert r.status_code == 200, r.text
    assert r.json()["item"]["addressed_by"] == "Activity coordinator"
    assert r.json()["pulse_board"]["summary"]["needs_response"] == 1
    # reopen clears the action and puts the topic back in needs-response
    r = client.patch(f"/api/v2/pulse/{PULSE_MOVIE}", json={"op": "reopen"})
    assert r.status_code == 200, r.text
    it = r.json()["item"]
    assert it["addressed"] is False
    assert it["addressed_at"] is None and it["action_note"] is None
    assert it["addressed_by"] is None
    b = r.json()["pulse_board"]
    assert b["summary"]["needs_response"] == 2 and b["summary"]["addressed"] == 1
    assert [i["id"] for i in b["items"]][:3] == [PULSE_MOVIE, PULSE_YOGA, PULSE_HYMN]
    assert b["items"][-1]["id"] == PULSE_SOUP
    row = rows("select addressed_at, action_note, addressed_by from cohort_pulse "
               "where id = %s", PULSE_MOVIE)[0]
    assert row["addressed_at"] is None and row["action_note"] is None
    assert row["addressed_by"] is None


def test_address_validation(fresh, client):
    cases = [
        ({"op": "address", "note": "   "}, 400),
        ({"op": "address"}, 400),
        ({"op": "address", "note": 12}, 400),
        ({"op": "address", "note": "x" * 301}, 400),
        ({"op": "address", "note": "ok", "by": "Nobody"}, 400),
        ({"op": "archive"}, 400),
        ({}, 400),
    ]
    for body, status in cases:
        r = client.patch(f"/api/v2/pulse/{PULSE_MOVIE}", json=body)
        assert r.status_code == status, (body, r.text)
        assert r.json()["error"] == "bad_request"
        assert r.json()["data_mode"] == "fake"
    r = client.patch("/api/v2/pulse/not-a-uuid", json={"op": "reopen"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    r = client.patch(f"/api/v2/pulse/{UNKNOWN}", json={"op": "reopen"})
    assert r.status_code == 404
    r = client.patch(f"/api/v2/pulse/{PULSE_MOVIE}", content=b"{not json",
                     headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    # nothing changed
    assert pulse_board(client)["summary"]["addressed"] == 0
    # the maximum length is accepted
    r = client.patch(f"/api/v2/pulse/{PULSE_YOGA}",
                     json={"op": "address", "note": "x" * 300, "by": "Wellness director"})
    assert r.status_code == 200 and r.json()["item"]["addressed_by"] == "Wellness director"


def test_report_row_appears_in_pulse_board(fresh, client, ollama):
    started = client.post("/api/v2/demo/call", json={"resident_id": WALTER})
    assert started.status_code == 201, started.text
    done = client.post(f"/api/v2/demo/call/{started.json()['call_id']}/complete")
    assert done.status_code == 200 and done.json()["state"] == "completed"
    missions = client.get("/api/v2/mission-board").json()["mission_board"]["missions"]
    recovery = next(m for m in missions if m["title"].startswith("Recovery after a fall"))
    b = pulse_board(client)
    assert len(b["items"]) == 6 and b["summary"]["topics"] == 6
    assert b["summary"]["responses"] == 93
    rep = next(i for i in b["items"] if i["type"] == "report")
    assert set(rep) == PULSE_ITEM_KEYS
    assert rep["title"] == recovery["title"]
    assert rep["mission_id"] == recovery["key"]
    assert rep["resident_id"] == WALTER and rep["call_date"] == "2026-12-06"
    assert rep["summary"] == GOOD_REPORT["summary"] and rep["quote"] == GOOD_REPORT["quote"]
    assert rep["themes"] == GOOD_REPORT["themes"] and rep["sentiment"] == "positive"
    assert rep["responses"] == 1 and rep["quote_is_synthetic"] is True
    assert rep["addressed"] is False
    # a positive, unaddressed report sorts with the positive group by title
    titles = [i["title"] for i in b["items"]]
    assert titles.index(rep["title"]) > titles.index("New dining menu — soup of the day")
    # the report can be addressed like any other topic
    r = client.patch(f"/api/v2/pulse/{rep['id']}",
                     json={"op": "address", "note": "Thanked Walter and shared the note."})
    assert r.status_code == 200 and r.json()["item"]["addressed"] is True


# ---------- 2. family board ----------

def test_family_board_seeded(fresh, client):
    b = family_board(client)
    assert set(b) == FAMILY_BOARD_KEYS
    assert b["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    assert b["counts"] == {"sent": 68, "draft": 22, "held": 10}
    assert b["total"] == 100 and len(b["items"]) == 100
    assert b["summary"] == {"drafts_waiting": 22, "held": 10, "sent": 68}
    assert len({i["resident_id"] for i in b["items"]}) == 100
    ranks = {"draft": 0, "held": 1, "sent": 2}
    seq = [ranks[i["status"]] for i in b["items"]]
    assert seq == sorted(seq)                       # drafts first, then held, then sent
    for i in b["items"]:
        assert set(i) == FAMILY_ITEM_KEYS
        assert i["status"] in ranks
        if i["held"]:
            assert i["status"] == "held" and i["share_mode"] == "hold"
            assert i["note"] is None and i["can_restore"] is False
        else:
            assert i["held"] is False and i["can_restore"] is False
            assert i["note"] and i["share_mode"] in ("normal", "quiet")
            if i["status"] == "draft":
                assert i["share_mode"] == "quiet"
            else:
                assert i["share_mode"] == "normal"
    # within a group: floor, then name
    drafts = [i for i in b["items"] if i["status"] == "draft"]
    assert [(i["floor"], i["name"]) for i in drafts] == sorted(
        (i["floor"], i["name"]) for i in drafts)
    quilt = family_item(client, DRAFT)
    assert quilt["status"] == "draft" and quilt["share_mode"] == "quiet"
    assert quilt["note"] == DRAFT_QUILT
    assert family_item(client, HELD)["status"] == "held"
    assert family_item(client, SENT)["status"] == "sent"


def test_hold_then_restore_a_draft(fresh, client):
    r = client.patch(f"/api/v2/family/{DRAFT}", json={"op": "hold"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"item", "family_board", "data_mode", "sources"}
    it = body["item"]
    assert set(it) == FAMILY_ITEM_KEYS
    assert it["status"] == "held" and it["share_mode"] == "hold"
    assert it["held"] is True and it["note"] is None and it["can_restore"] is True
    b = body["family_board"]
    assert b["counts"] == {"sent": 68, "draft": 21, "held": 11}
    assert b["summary"] == {"drafts_waiting": 21, "held": 11, "sent": 68}
    assert b["total"] == 100
    # the note is kept in held_note, never in note; held rows never leak it in the payload
    row = db_family(DRAFT)
    assert row["note"] is None and row["held_note"] == DRAFT_QUILT
    assert row["share_mode"] == "hold" and row["status"] == "held"
    assert all(i["note"] is None for i in b["items"] if i["held"])
    assert_family_constraints()
    # the held item now sorts in the held group, after the drafts
    ranks = {"draft": 0, "held": 1, "sent": 2}
    seq = [ranks[i["status"]] for i in b["items"]]
    assert seq == sorted(seq)
    # restore brings the draft and its note back
    r = client.patch(f"/api/v2/family/{DRAFT}", json={"op": "restore"})
    assert r.status_code == 200, r.text
    it = r.json()["item"]
    assert it["status"] == "draft" and it["share_mode"] == "quiet"
    assert it["note"] == DRAFT_QUILT and it["held"] is False and it["can_restore"] is False
    assert r.json()["family_board"]["counts"] == {"sent": 68, "draft": 22, "held": 10}
    row = db_family(DRAFT)
    assert row["note"] == DRAFT_QUILT and row["held_note"] is None
    assert_family_constraints()


def test_send_a_draft(fresh, client):
    r = client.patch(f"/api/v2/family/{DRAFT}", json={"op": "send"})
    assert r.status_code == 200, r.text
    it = r.json()["item"]
    assert it["status"] == "sent" and it["share_mode"] == "normal"
    assert it["note"] == DRAFT_QUILT and it["held"] is False
    b = r.json()["family_board"]
    assert b["counts"] == {"sent": 69, "draft": 21, "held": 10}
    assert b["summary"] == {"drafts_waiting": 21, "held": 10, "sent": 69}
    row = db_family(DRAFT)
    assert row["status"] == "sent" and row["share_mode"] == "normal"
    assert row["note"] == DRAFT_QUILT and row["held_note"] is None
    assert_family_constraints()
    # a sent note cannot be sent, held or restored again
    for op, detail in [("send", "Only a quiet draft can be sent."),
                       ("hold", "Only a draft can be held."),
                       ("restore", "This note has nothing to restore.")]:
        r = client.patch(f"/api/v2/family/{DRAFT}", json={"op": op})
        assert r.status_code == 400, (op, r.text)
        assert r.json()["error"] == "bad_request" and r.json()["detail"] == detail
    assert family_board(client)["counts"] == {"sent": 69, "draft": 21, "held": 10}


def test_family_wrong_state_and_validation(fresh, client):
    cases = [
        (HELD, {"op": "send"}, "Only a quiet draft can be sent."),
        (HELD, {"op": "hold"}, "Only a draft can be held."),
        (HELD, {"op": "restore"}, "This note has nothing to restore."),
        (SENT, {"op": "hold"}, "Only a draft can be held."),
        (DRAFT, {"op": "publish"}, "Unknown op."),
        (DRAFT, {}, "Send JSON with an op."),
    ]
    for rid, body, detail in cases:
        r = client.patch(f"/api/v2/family/{rid}", json=body)
        assert r.status_code == 400, (rid, body, r.text)
        assert r.json()["error"] == "bad_request" and r.json()["detail"] == detail
    r = client.patch("/api/v2/family/not-a-uuid", json={"op": "send"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    r = client.patch(f"/api/v2/family/{UNKNOWN}", json={"op": "send"})
    assert r.status_code == 404 and r.json()["error"] == "not_found"
    r = client.patch(f"/api/v2/family/{DRAFT}", content=b"{not json",
                     headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    # nothing changed
    assert family_board(client)["counts"] == {"sent": 68, "draft": 22, "held": 10}
    assert_family_constraints()


# ---------- 3. the portfolio's pulse and family blocks are untouched ----------

def test_portfolio_blocks_keep_their_shape(fresh, client):
    before = client.get("/api/v2/portfolio").json()
    pulse_item_keys = {frozenset(i) for i in before["pulse"]["items"]}
    family_item_keys = {frozenset(i) for i in before["family"]["items"]}
    assert set(before["pulse"]) == {"week", "synthetic", "quote_note", "items"}
    assert set(before["family"]) == {"week", "counts", "items"}
    assert pulse_item_keys == {frozenset({"id", "type", "title", "summary", "responses",
                                          "sentiment", "themes", "quote",
                                          "quote_is_synthetic"})}
    assert family_item_keys == {frozenset({"resident_id", "name", "room", "floor",
                                           "floor_label", "share_mode", "status", "note"})}
    assert before["family"]["counts"] == {"sent": 68, "draft": 22, "held": 10}
    # the desk writes do not add keys to those blocks (counts follow the rows as before)
    assert client.patch(f"/api/v2/pulse/{PULSE_MOVIE}",
                        json={"op": "address", "note": "Volume lowered."}).status_code == 200
    assert client.patch(f"/api/v2/family/{DRAFT}", json={"op": "send"}).status_code == 200
    after = client.get("/api/v2/portfolio").json()
    assert {frozenset(i) for i in after["pulse"]["items"]} == pulse_item_keys
    assert {frozenset(i) for i in after["family"]["items"]} == family_item_keys
    assert after["family"]["counts"] == {"sent": 69, "draft": 21, "held": 10}


# ---------- 4. live / sim modes ----------

def test_live_and_sim_modes_return_no_board_and_refuse_writes(fresh):
    url = contract.db_url(os.environ["FAKE_DB"])
    for data_mode in (contract.DataSource.LIVE, contract.DataSource.SIM):
        app = FastAPI()
        portfolio.add_routes(app, url, lambda m=data_mode: [str(m)], data_mode)
        c = TestClient(app, raise_server_exceptions=False)
        r = c.get("/api/v2/pulse-board")
        assert r.status_code == 200 and r.json()["pulse_board"] is None
        assert r.json()["data_mode"] == str(data_mode)
        r = c.get("/api/v2/family-board")
        assert r.status_code == 200 and r.json()["family_board"] is None
        r = c.patch(f"/api/v2/pulse/{PULSE_MOVIE}",
                    json={"op": "address", "note": "x"})
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"
        assert r.json()["data_mode"] == str(data_mode)
        r = c.patch(f"/api/v2/family/{DRAFT}", json={"op": "send"})
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"
    # nothing changed in the fake overlay
    with contract.connect(url) as conn:
        assert portfolio._pulse_board(conn, [contract.DataSource.FAKE])["summary"]["addressed"] == 0
        fb = portfolio._family_board(conn, [contract.DataSource.FAKE])
    assert fb["counts"] == {"sent": 68, "draft": 22, "held": 10}
