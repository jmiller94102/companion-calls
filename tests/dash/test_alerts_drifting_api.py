"""Alerts desk and Drifting desk API (redesign/06-alerts-drifting-desk.md).

- GET /api/v2/alerts-board: the same alert rows alerts_block shows (2 urgent clinician flags
  paged 40-90 min before the cut-off, 6 soft concerns including the two derived
  falling-sentiment alerts) plus closed alerts; real status/ack/close fields; order open
  urgent -> open soft -> acknowledged -> closed; summary counts; null in live/sim.
- PATCH /api/v2/alerts/{id}: acknowledge / close (with optional note and handler) / reopen;
  a derived falling-sentiment alert is written to cohort_exceptions on its first action.
  Closing an alert removes it from the alerts panel, the exceptions list and the attention
  pills; acknowledging keeps it.
- GET /api/v2/drifting-board: the 8 drifting candidates (dismissed ones stay on the board
  with their status), status/note/updated_at from cohort_drift_followups, summary counts;
  null in live/sim.
- PATCH /api/v2/drifting/{resident_id}: watch / checked_in / dismiss / reopen; a dismissed
  resident leaves the portfolio drifting panel; reopen restores.
- The portfolio's alerts, drifting and attention shapes are unchanged for the seed.
Every test restores the seeded overlay afterwards."""
import os
import subprocess
import sys
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import demo_session, portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

WANDA_ALERT = "fa4e0000-0000-0000-0000-e03b00000000"     # clinician_flag, urgent, paged 09:22
AUDREY_ALERT = "fa4e0000-0000-0000-0000-e03700000000"    # clinician_flag, urgent, paged 09:26
SIDNEY_ALERT = "fa4e0000-0000-0000-0000-e06000000000"    # wrong_memory, high
HAROLD_ALERT = "fa4e0000-0000-0000-0000-e00200000000"    # missed_streak, high
ALVIN_ALERT = "fa4e0000-0000-0000-0000-e04e00000000"     # pickup_drop, medium
CORA_ALERT = "fa4e0000-0000-0000-0000-e06300000000"      # call_length_drop, medium
BERNICE_SYNTH = "fa4e0000-0000-0000-0000-b04100000000:falling_sentiment"
DELBERT_SYNTH = "fa4e0000-0000-0000-0000-b05200000000:falling_sentiment"
UNKNOWN = "fa4e0000-0000-0000-0000-b99900000000"

GERALD = "fa4e0000-0000-0000-0000-b03400000000"          # drifting, -100.0, S-118 Floor 9
GLADYS = "fa4e0000-0000-0000-0000-b04300000000"          # drifting, -100.0
HELEN = "fa4e0000-0000-0000-0000-b00b00000000"           # drifting, -100.0
HOWARD = "fa4e0000-0000-0000-0000-b03e00000000"          # drifting, -100.0
SYLVIA = "fa4e0000-0000-0000-0000-b03900000000"          # drifting, -87.5
KENNETH = "fa4e0000-0000-0000-0000-b03600000000"         # drifting, -87.4
GLORIA = "fa4e0000-0000-0000-0000-b02100000000"          # drifting, -83.5
THELMA = "fa4e0000-0000-0000-0000-b04d00000000"          # drifting, -72.1
ALBERT = "fa4e0000-0000-0000-0000-b00100000000"          # not drifting

ALERTS_BOARD_KEYS = {"items", "summary"}
ALERT_ITEM_KEYS = {"id", "resident_id", "name", "room", "floor", "floor_label", "kind",
                   "kind_label", "title", "detail", "paged_at", "urgent", "severity", "owner",
                   "opener", "tell", "next_step", "raised_at", "status", "acknowledged_at",
                   "closed_at", "outcome_note", "handled_by"}
ALERT_SUMMARY_KEYS = {"open", "urgent", "urgent_open", "soft", "acknowledged", "closed",
                      "needs_a_person", "first_open_title", "first_open_name",
                      "first_open_urgent"}
ALERT_PANEL_ROW_KEYS = {"id", "resident_id", "name", "room", "floor", "floor_label", "kind",
                        "title", "detail", "paged_at", "status", "owner", "opener"}
DRIFT_BOARD_KEYS = {"items", "summary"}
DRIFT_ITEM_KEYS = {"resident_id", "name", "room", "floor", "floor_label", "weeks", "usual_min",
                   "latest_min", "delta_pct", "direction", "reason", "status", "note",
                   "updated_at"}
DRIFT_SUMMARY_KEYS = {"drifting", "down", "up", "open", "watching", "checked_in", "dismissed",
                      "biggest_drop_name", "biggest_drop_pct", "biggest_drop_resident_id"}
DRIFT_PANEL_ITEM_KEYS = {"resident_id", "name", "room", "floor", "floor_label", "weeks",
                         "usual_min", "latest_min", "delta_pct", "direction", "reason"}
HANDLERS = {"Care team", "Wellness director", "Activity coordinator"}
SEEDED_ATTENTION = {"not_reached": 10, "not_feeling_well": 2, "feeling_down": 2,
                    "memory_slip": 1, "off_routine": 2, "doing_fine": 83}
DRIFT_ORDER = [GERALD, GLADYS, HELEN, HOWARD, SYLVIA, KENNETH, GLORIA, THELMA]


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


def cohort():
    return subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                          capture_output=True, text=True)


def alerts_board(client):
    r = client.get("/api/v2/alerts-board")
    assert r.status_code == 200
    return r.json()["alerts_board"]


def drifting_board(client):
    r = client.get("/api/v2/drifting-board")
    assert r.status_code == 200
    return r.json()["drifting_board"]


def alert_item(client, alert_id):
    return next(i for i in alerts_board(client)["items"] if i["id"] == alert_id)


def drift_item(client, resident_id):
    return next(i for i in drifting_board(client)["items"] if i["resident_id"] == resident_id)


def db_alert(alert_id):
    return rows("select * from cohort_exceptions where id = %s", alert_id)[0]


def portfolio_body(client):
    return client.get("/api/v2/portfolio").json()


# ---------- 1. alerts board ----------

def test_alerts_board_seeded_matches_the_alerts_panel(fresh, client):
    b = alerts_board(client)
    assert set(b) == ALERTS_BOARD_KEYS
    items = b["items"]
    # the same rows the Alerts panel shows: 2 urgent + 6 soft (incl. 2 derived falling-sentiment)
    panel = portfolio_body(client)["alerts"]
    assert [(a["id"], a["kind"], a["name"]) for a in items] == \
        [(a["id"], a["kind"], a["name"]) for a in panel["urgent"] + panel["soft"]]
    assert [a["kind"] for a in items] == [
        "clinician_flag", "clinician_flag", "wrong_memory", "missed_streak", "pickup_drop",
        "call_length_drop", "falling_sentiment", "falling_sentiment"]
    assert [a["name"] for a in items] == [
        "Wanda Cohort", "Audrey Cohort", "Sidney Cohort", "Harold Cohort", "Alvin Cohort",
        "Cora Cohort", "Bernice Cohort", "Delbert Cohort"]
    for a in items:
        assert set(a) == ALERT_ITEM_KEYS
        assert a["status"] == "open"
        assert a["acknowledged_at"] is None and a["closed_at"] is None
        assert a["outcome_note"] is None and a["handled_by"] is None
        assert a["owner"] in HANDLERS
        assert a["opener"].startswith(f"Hi {a['name'].split()[0]},")
        assert a["title"] and a["detail"] and a["tell"] and a["next_step"]
        assert a["raised_at"]
        assert a["kind_label"]
        if a["urgent"]:
            assert a["kind"] == "clinician_flag" and a["paged_at"]
        else:
            assert a["paged_at"] is None
    assert [a["paged_at"] for a in items[:2]] == sorted(a["paged_at"] for a in items[:2])
    assert [a["id"] for a in items[-2:]] == [BERNICE_SYNTH, DELBERT_SYNTH]
    assert b["summary"] == {
        "open": 8, "urgent": 2, "urgent_open": 2, "soft": 6, "acknowledged": 0, "closed": 0,
        "needs_a_person": 8,
        "first_open_title": "Longer pauses and slower speech over 2 weeks",
        "first_open_name": "Wanda Cohort", "first_open_urgent": True}
    assert set(b["summary"]) == ALERT_SUMMARY_KEYS
    # the alerts panel row shape is unchanged (pinned by test_panels_api)
    for a in panel["urgent"] + panel["soft"]:
        assert set(a) == ALERT_PANEL_ROW_KEYS and a["status"] == "open"


def test_acknowledge_keeps_the_alert_in_attention_and_reopen_restores(fresh, client):
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "acknowledge", "by": "Wellness director"})
    assert r.status_code == 200
    body = r.json()
    item = body["item"]
    assert item["status"] == "acknowledged"
    assert item["handled_by"] == "Wellness director"
    assert item["acknowledged_at"] is not None
    assert item["closed_at"] is None and item["outcome_note"] is None
    s = body["alerts_board"]["summary"]
    assert s["open"] == 7 and s["acknowledged"] == 1 and s["needs_a_person"] == 7
    assert s["urgent"] == 2 and s["urgent_open"] == 1 and s["soft"] == 6
    assert s["first_open_name"] == "Audrey Cohort"
    # board order: open first, acknowledged after them
    board = alerts_board(client)
    assert [a["id"] for a in board["items"][:7]] == [
        AUDREY_ALERT, SIDNEY_ALERT, HAROLD_ALERT, ALVIN_ALERT, CORA_ALERT, BERNICE_SYNTH,
        DELBERT_SYNTH]
    assert board["items"][-1]["id"] == WANDA_ALERT
    # acknowledged still counts as needing attention in the portfolio
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 2, "soft": 6}
    assert p["alerts"]["urgent"][0]["status"] == "acknowledged"
    assert p["attention_counts"] == SEEDED_ATTENTION
    assert db_alert(WANDA_ALERT)["status"] == "acknowledged"
    # acknowledge without "by" defaults to Care team
    r = client.patch(f"/api/v2/alerts/{AUDREY_ALERT}", json={"op": "acknowledge"})
    assert r.status_code == 200 and r.json()["item"]["handled_by"] == "Care team"
    # acknowledging an acknowledged alert is a 400
    r = client.patch(f"/api/v2/alerts/{AUDREY_ALERT}", json={"op": "acknowledge"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    # reopen clears everything
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "reopen"})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "open"
    assert item["handled_by"] is None and item["acknowledged_at"] is None
    # Audrey is still acknowledged from above, so 7 are open again
    assert r.json()["alerts_board"]["summary"]["open"] == 7
    assert r.json()["alerts_board"]["summary"]["acknowledged"] == 1
    assert r.json()["alerts_board"]["summary"]["first_open_name"] == "Wanda Cohort"


def test_close_with_note_leaves_the_live_picture(fresh, client):
    r = client.patch(f"/api/v2/alerts/{SIDNEY_ALERT}",
                     json={"op": "close", "note": "  Called the care team; memory note fixed.  "})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "closed"
    assert item["outcome_note"] == "Called the care team; memory note fixed."
    assert item["closed_at"] is not None
    assert item["handled_by"] == "Care team"
    s = r.json()["alerts_board"]["summary"]
    assert s["open"] == 7 and s["closed"] == 1 and s["soft"] == 5 and s["urgent"] == 2
    board = alerts_board(client)
    assert board["items"][-1]["id"] == SIDNEY_ALERT
    # gone from the alerts panel, the exceptions list and the attention pills
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 2, "soft": 5}
    assert SIDNEY_ALERT not in {a["id"] for a in p["alerts"]["urgent"] + p["alerts"]["soft"]}
    assert "wrong_memory" not in {e["kind"] for e in p["exceptions"]}
    assert p["attention_counts"] == {**SEEDED_ATTENTION, "memory_slip": 0, "doing_fine": 84}
    assert p["exceptions_total"] == 17
    # closing an already closed alert is a 400
    r = client.patch(f"/api/v2/alerts/{SIDNEY_ALERT}", json={"op": "close"})
    assert r.status_code == 400 and "already closed" in r.json()["detail"]
    r = client.patch(f"/api/v2/alerts/{SIDNEY_ALERT}", json={"op": "acknowledge"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    # close without a note or handler: no note, default handler
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "close"})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "closed" and item["outcome_note"] is None
    assert item["handled_by"] == "Care team"
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 1, "soft": 5}
    assert p["attention_counts"] == {**SEEDED_ATTENTION, "memory_slip": 0, "doing_fine": 85,
                                     "not_feeling_well": 1}
    # reopen brings the alert back everywhere
    r = client.patch(f"/api/v2/alerts/{SIDNEY_ALERT}", json={"op": "reopen"})
    assert r.status_code == 200 and r.json()["item"]["status"] == "open"
    assert r.json()["item"]["closed_at"] is None and r.json()["item"]["outcome_note"] is None
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 1, "soft": 6}
    assert p["attention_counts"]["memory_slip"] == 1


def test_close_acknowledged_alert_keeps_its_handler(fresh, client):
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "acknowledge", "by": "Wellness director"})
    assert r.status_code == 200
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "close", "note": "Visited."})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "closed" and item["handled_by"] == "Wellness director"
    assert item["outcome_note"] == "Visited."
    assert item["acknowledged_at"] is not None
    # explicit by wins
    r = client.patch(f"/api/v2/alerts/{AUDREY_ALERT}",
                     json={"op": "close", "by": "Activity coordinator"})
    assert r.status_code == 200
    assert r.json()["item"]["handled_by"] == "Activity coordinator"


def test_derived_falling_sentiment_alert_is_actionable(fresh, client):
    item = alert_item(client, BERNICE_SYNTH)
    assert item["kind"] == "falling_sentiment" and item["name"] == "Bernice Cohort"
    assert item["urgent"] is False and item["status"] == "open"
    r = client.patch(f"/api/v2/alerts/{BERNICE_SYNTH}", json={"op": "acknowledge"})
    assert r.status_code == 200
    got = r.json()["item"]
    new_id = str(uuid.uuid5(uuid.NAMESPACE_URL, BERNICE_SYNTH))
    assert got["id"] == new_id and got["status"] == "acknowledged"
    assert got["kind"] == "falling_sentiment" and got["name"] == "Bernice Cohort"
    assert got["title"] == item["title"] and got["detail"] == item["detail"]
    board = r.json()["alerts_board"]
    assert BERNICE_SYNTH not in {a["id"] for a in board["items"]}
    assert board["summary"]["open"] == 7 and board["summary"]["acknowledged"] == 1
    # exactly one stored row for Bernice's falling sentiment
    stored = rows("select id from cohort_exceptions where kind = 'falling_sentiment' "
                  "and resident_id = %s", "fa4e0000-0000-0000-0000-b04100000000")
    assert [str(s["id"]) for s in stored] == [new_id]
    # the pill detail is unchanged
    p = portfolio_body(client)
    assert p["attention_counts"] == SEEDED_ATTENTION
    bernice = next(a for a in p["attention"] if a["name"] == "Bernice Cohort")
    assert bernice["pill"] == "feeling_down"
    assert bernice["detail"] == "Mood score fell 1.5 points this week."
    # closing it removes the feeling_down pill; reopening restores it
    r = client.patch(f"/api/v2/alerts/{new_id}", json={"op": "close", "note": "Checked in."})
    assert r.status_code == 200
    assert r.json()["item"]["status"] == "closed"
    p = portfolio_body(client)
    assert p["attention_counts"] == {**SEEDED_ATTENTION, "feeling_down": 1, "doing_fine": 84}
    r = client.patch(f"/api/v2/alerts/{new_id}", json={"op": "reopen"})
    assert r.status_code == 200 and r.json()["item"]["status"] == "open"
    p = portfolio_body(client)
    assert p["attention_counts"] == SEEDED_ATTENTION
    # a synthetic id for a resident who does not have that derived alert is a 404
    r = client.patch(f"/api/v2/alerts/{ALBERT}:falling_sentiment", json={"op": "acknowledge"})
    assert r.status_code == 404


def test_alert_errors_validation_and_not_found(fresh, client):
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "explode"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={})
    assert r.status_code == 400
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", content=b"not json",
                     headers={"content-type": "application/json"})
    assert r.status_code == 400
    r = client.patch("/api/v2/alerts/not-a-uuid", json={"op": "close"})
    assert r.status_code == 404
    r = client.patch(f"/api/v2/alerts/{UNKNOWN}", json={"op": "close"})
    assert r.status_code == 404
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "acknowledge", "by": "The intern"})
    assert r.status_code == 400 and "Choose who is handling it" in r.json()["detail"]
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "close", "by": "The intern"})
    assert r.status_code == 400
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "close", "note": "x" * 301})
    assert r.status_code == 400 and "300 characters" in r.json()["detail"]
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                     json={"op": "close", "note": 42})
    assert r.status_code == 400
    r = client.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "close", "note": "x" * 300})
    assert r.status_code == 200 and len(r.json()["item"]["outcome_note"]) == 300
    # a non-alert exception kind (a watch, not an alert) is not on the board and is a 404
    watch = "fa4e0000-0000-0000-0000-e9a100000000"
    with contract.connect(contract.db_url(os.environ["FAKE_DB"])) as conn:
        conn.execute(
            "insert into cohort_exceptions (id, resident_id, kind, severity, reason, next_step, "
            "tell, detail, raised_at, data_source) values (%s, %s, 'low_pickup', 'low', "
            "'Answered 3 of 7 calls this week.', 'Watch this week.', 'Nobody yet — just watch.', "
            "'{}'::jsonb, '2026-12-06', 'fake')", [watch, ALBERT])
        conn.commit()
    assert watch not in {a["id"] for a in alerts_board(client)["items"]}
    r = client.patch(f"/api/v2/alerts/{watch}", json={"op": "close"})
    assert r.status_code == 404


# ---------- 2. drifting board ----------

def test_drifting_board_seeded(fresh, client):
    b = drifting_board(client)
    assert set(b) == DRIFT_BOARD_KEYS
    items = b["items"]
    assert [i["resident_id"] for i in items] == DRIFT_ORDER
    for it in items:
        assert set(it) == DRIFT_ITEM_KEYS
        assert it["status"] == "open" and it["note"] is None and it["updated_at"] is None
        assert it["direction"] == "down" and it["delta_pct"] <= -20.0
        assert it["weeks"] and it["reason"]
    gerald = items[0]
    assert gerald["name"] == "Gerald Cohort" and gerald["room"] == "S-118"
    assert gerald["floor"] == 9 and gerald["floor_label"] == "Floor 9"
    assert gerald["usual_min"] == 24.0 and gerald["latest_min"] == 0.0
    assert gerald["delta_pct"] == -100.0
    assert b["summary"] == {
        "drifting": 8, "down": 8, "up": 0, "open": 8, "watching": 0, "checked_in": 0,
        "dismissed": 0, "biggest_drop_name": "Gerald Cohort", "biggest_drop_pct": -100.0,
        "biggest_drop_resident_id": GERALD}
    assert set(b["summary"]) == DRIFT_SUMMARY_KEYS
    # the portfolio drifting panel is the same 8, same shape as before
    panel = portfolio_body(client)["drifting"]
    assert [d["resident_id"] for d in panel] == DRIFT_ORDER
    for d in panel:
        assert set(d) == DRIFT_PANEL_ITEM_KEYS


def test_drifting_followups_are_recorded_and_dismiss_removes_from_the_panel(fresh, client):
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "watch"})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "watching" and item["note"] is None
    assert item["updated_at"] is not None
    s = r.json()["drifting_board"]["summary"]
    assert s["open"] == 7 and s["watching"] == 1 and s["drifting"] == 8
    # order: open first, watching after them
    board = drifting_board(client)
    assert [i["resident_id"] for i in board["items"]] == DRIFT_ORDER[1:] + [GERALD]
    # the portfolio panel still has all 8 (watching is not dismissed)
    assert len(portfolio_body(client)["drifting"]) == 8
    # checked in with a note (stripped)
    r = client.patch(f"/api/v2/drifting/{GLADYS}",
                     json={"op": "checked_in", "note": "  Stopped by after lunch.  "})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "checked_in"
    assert item["note"] == "Stopped by after lunch."
    s = r.json()["drifting_board"]["summary"]
    assert s["checked_in"] == 1 and s["watching"] == 1 and s["open"] == 6 and s["drifting"] == 8
    # dismiss: leaves summary.drifting, biggest_drop moves on, leaves the portfolio panel
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "dismiss"})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "dismissed" and item["note"] is None
    s = r.json()["drifting_board"]["summary"]
    assert s["drifting"] == 7 and s["dismissed"] == 1 and s["watching"] == 0 and s["open"] == 6
    assert s["down"] == 7
    assert s["biggest_drop_name"] == "Gladys Cohort"
    assert s["biggest_drop_resident_id"] == GLADYS
    assert s["biggest_drop_pct"] == -100.0
    board = drifting_board(client)
    assert board["items"][-1]["resident_id"] == GERALD
    assert board["items"][-1]["status"] == "dismissed"
    panel = portfolio_body(client)["drifting"]
    assert len(panel) == 7 and GERALD not in {d["resident_id"] for d in panel}
    # dismiss with a note keeps the note
    r = client.patch(f"/api/v2/drifting/{THELMA}",
                     json={"op": "dismiss", "note": "Away visiting family."})
    assert r.status_code == 200
    assert r.json()["item"]["note"] == "Away visiting family."
    assert r.json()["drifting_board"]["summary"]["dismissed"] == 2
    assert r.json()["drifting_board"]["summary"]["drifting"] == 6
    # reopen clears the note and brings the resident back
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "reopen"})
    assert r.status_code == 200
    item = r.json()["item"]
    assert item["status"] == "open" and item["note"] is None
    s = r.json()["drifting_board"]["summary"]
    assert s["drifting"] == 7 and s["dismissed"] == 1 and s["open"] == 6
    assert s["checked_in"] == 1 and s["watching"] == 0
    assert s["biggest_drop_name"] == "Gerald Cohort"
    panel = portfolio_body(client)["drifting"]
    assert len(panel) == 7 and GERALD in {d["resident_id"] for d in panel}


def test_drifting_errors_validation_and_not_found(fresh, client):
    r = client.patch(f"/api/v2/drifting/{ALBERT}", json={"op": "watch"})
    assert r.status_code == 404                      # not drifting
    r = client.patch("/api/v2/drifting/not-a-uuid", json={"op": "watch"})
    assert r.status_code == 404
    r = client.patch(f"/api/v2/drifting/{UNKNOWN}", json={"op": "watch"})
    assert r.status_code == 404
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "explode"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={})
    assert r.status_code == 400
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "checked_in", "note": "x" * 301})
    assert r.status_code == 400 and "300 characters" in r.json()["detail"]
    r = client.patch(f"/api/v2/drifting/{GERALD}", json={"op": "checked_in", "note": 7})
    assert r.status_code == 400
    r = client.patch(f"/api/v2/drifting/{GERALD}", content=b"nope",
                     headers={"content-type": "application/json"})
    assert r.status_code == 400
    # nothing was written by the failed calls
    assert rows("select count(*) as n from cohort_drift_followups")[0]["n"] == 0


# ---------- 3. seeded portfolio, live/sim ----------

def test_seeded_portfolio_payload_is_unchanged(fresh, client):
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 2, "soft": 6}
    assert [a["id"] for a in p["alerts"]["urgent"]] == [WANDA_ALERT, AUDREY_ALERT]
    assert [a["id"] for a in p["alerts"]["soft"]] == [
        SIDNEY_ALERT, HAROLD_ALERT, ALVIN_ALERT, CORA_ALERT, BERNICE_SYNTH, DELBERT_SYNTH]
    assert p["attention_counts"] == SEEDED_ATTENTION
    assert [d["resident_id"] for d in p["drifting"]] == DRIFT_ORDER
    assert p["exceptions_total"] == 18
    assert "alerts_board" not in p and "drifting_board" not in p
    # deterministic across calls
    assert portfolio_body(client) == p


def test_live_and_sim_modes_return_no_board_and_refuse_writes(fresh):
    url = contract.db_url(os.environ["FAKE_DB"])
    for data_mode in (contract.DataSource.LIVE, contract.DataSource.SIM):
        app = FastAPI()
        portfolio.add_routes(app, url, lambda m=data_mode: [str(m)], data_mode)
        c = TestClient(app, raise_server_exceptions=False)
        r = c.get("/api/v2/alerts-board")
        assert r.status_code == 200 and r.json()["alerts_board"] is None
        assert r.json()["data_mode"] == str(data_mode)
        r = c.get("/api/v2/drifting-board")
        assert r.status_code == 200 and r.json()["drifting_board"] is None
        r = c.patch(f"/api/v2/alerts/{WANDA_ALERT}", json={"op": "acknowledge"})
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"
        assert r.json()["data_mode"] == str(data_mode)
        r = c.patch(f"/api/v2/drifting/{GERALD}", json={"op": "watch"})
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"
    # nothing changed in the fake overlay
    with contract.connect(url) as conn:
        assert portfolio._alerts_board(conn, ["fake"])["summary"]["open"] == 8
        db = portfolio._drifting_board(conn, ["fake"])
    assert db["summary"]["open"] == 8 and db["summary"]["dismissed"] == 0


def test_reset_restores_the_seeded_boards(fresh, client):
    assert client.patch(f"/api/v2/alerts/{WANDA_ALERT}",
                        json={"op": "close", "note": "done"}).status_code == 200
    assert client.patch(f"/api/v2/drifting/{GERALD}",
                        json={"op": "dismiss"}).status_code == 200
    r = client.post("/api/v2/demo/reset")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert alerts_board(client)["summary"]["open"] == 8
    assert drifting_board(client)["summary"] == {
        "drifting": 8, "down": 8, "up": 0, "open": 8, "watching": 0, "checked_in": 0,
        "dismissed": 0, "biggest_drop_name": "Gerald Cohort", "biggest_drop_pct": -100.0,
        "biggest_drop_resident_id": GERALD}
    assert rows("select count(*) as n from cohort_drift_followups")[0]["n"] == 0
    p = portfolio_body(client)
    assert p["alerts"]["counts"] == {"urgent": 2, "soft": 6}
    assert p["attention_counts"] == SEEDED_ATTENTION
    assert len(p["drifting"]) == 8
