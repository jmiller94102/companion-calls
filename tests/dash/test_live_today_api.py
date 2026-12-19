"""Live-mode Today block: the additive `live_today` key of GET /api/v2/portfolio.

Checks redesign/02-api-contract.md section 6.8:
- `live_today` is null in fake and sim mode (and in fake mode via the HTTP endpoint);
- in live mode it is built from the live tables only: live residents and live calls, plus the
  open live alerts from the same reader as GET /api/v2/alerts;
- today = the calendar day of as_of (the latest scheduled live call) in community local time
  (UTC-8); counts add up (completed + missed + pending == scheduled, pending counts scheduled and
  in-progress calls); dropped and error calls count as missed; duration_min only on completed;
  room is null (residents has no room column);
- not_reached groups today's missed calls per resident with attempts = count;
- week = the Monday-Sunday UTC week containing as_of: minutes of completed calls (duration_s/60,
  1 dp), completed calls, residents with at least one completed call;
- no fake or sim row ever appears in live_today; no live row in the fake blocks;
- no live calls at all -> the block is still returned, date/as_of null and zeros;
- deterministic.
A test cannot write to `companion`, so live rows are planted with raw SQL in the fake database
and the portfolio function is called in live mode (as C6 does). Every test reseeds afterwards."""
import datetime as dt
import json
import uuid

import pytest
from psycopg.types.json import Jsonb

from dashboard import portfolio
from db import contract
from tests.contract.seeded import rows, seed_cli, seeded_url

AS_OF = "2026-12-18T22:00:00"
TODAY = "2026-12-18"
LIVE_KEYS = {"date", "as_of", "residents_total", "scheduled", "completed", "missed", "pending",
             "calls", "not_reached", "alerts", "week", "basis"}
CALL_KEYS = {"resident_id", "name", "scheduled_at", "status", "duration_min", "room"}
ALERT_KEYS = {"alert_id", "resident_id", "resident", "level", "kind", "status", "created_at",
              "excerpt"}
WEEK_KEYS = {"minutes_in_conversation", "calls_completed", "residents_talked",
             "residents_total"}
FAKE_NAMES = ("Test Resident Alpha", "Test Resident Bravo", "Test Resident Charlie",
              "Test Resident Delta")


@pytest.fixture
def fresh():
    seeded_url()
    yield
    assert seed_cli("--reset").returncode == 0


def plant_resident(first, last, source="live"):
    with contract.connect(seeded_url()) as c:
        return c.execute(
            "insert into residents (first_name, last_name, data_source) values (%s, %s, %s) "
            "returning id::text as id", [first, last, source]).fetchone()["id"]


def plant_call(resident, scheduled_at, status, source="live", duration_s=None, ended=False):
    with contract.connect(seeded_url()) as c:
        return c.execute(
            "insert into calls (resident_id, data_source, scheduled_at, status, duration_s, "
            "started_at, ended_at) values (%s, %s, %s, %s, %s, %s, %s) returning id::text as id",
            [resident, source, scheduled_at, status, duration_s,
             scheduled_at if status in ("completed", "dropped", "error", "missed") else None,
             scheduled_at if ended else None]).fetchone()["id"]


def plant_alert(resident, level, kind, status, source="live", text="my knees are a little sore"):
    with contract.connect(seeded_url()) as c:
        return c.execute(
            "insert into alerts (resident_id, level, kind, source, excerpt, status, data_source, "
            "created_at) values (%s, %s, %s, 'live_check', %s, %s, %s, %s) returning id::text as id",
            [resident, level, kind, Jsonb([{"turn_no": 3, "speaker": "resident", "text": text}]),
             status, source, "2026-12-18 19:10:00+00"]).fetchone()["id"]


def plant_live_world():
    """Four live residents and a live week around 2026-12-18 (community local = UTC-8), plus a
    sim resident and call with the same timestamps that live_today must never read."""
    one = plant_resident("Lena", "Livecase")
    two = plant_resident("Owen", "Livecase")
    three = plant_resident("Pia", "Livecase")
    four = plant_resident("Quinn", "Livecase")
    sim = plant_resident("Sima", "Simcase", source="sim")
    # today, 2026-12-18 local = 2026-12-18T08:00Z .. 2026-12-19T08:00Z
    plant_call(two, "2026-12-18 15:00:00+00", "dropped", duration_s=40)      # -> missed
    plant_call(two, "2026-12-18 16:00:00+00", "completed", duration_s=600)   # 10.0 min
    plant_call(one, "2026-12-18 17:00:00+00", "completed", duration_s=318)   # 5.3 min
    plant_call(one, "2026-12-18 18:00:00+00", "completed", duration_s=60)    # 1.0 min
    plant_call(one, "2026-12-18 19:00:00+00", "missed")
    plant_call(one, "2026-12-18 19:30:00+00", "missed")
    plant_call(one, "2026-12-18 20:00:00+00", "in_progress")
    plant_call(one, "2026-12-18 21:00:00+00", "scheduled")
    plant_call(three, "2026-12-18 22:00:00+00", "scheduled")                 # as_of
    # earlier in the same UTC week (Mon 2026-12-14 .. Sun 2026-12-20)
    plant_call(one, "2026-12-17 20:00:00+00", "completed", duration_s=120)   # yesterday local
    plant_call(four, "2026-12-15 10:00:00+00", "completed", duration_s=300)  # Tuesday
    # before this week (Sunday 2026-12-13)
    plant_call(four, "2026-12-13 10:00:00+00", "completed", duration_s=999)
    # a sim call today, same shape: never in live_today
    plant_call(sim, "2026-12-18 18:30:00+00", "completed", source="sim", duration_s=9999)
    plant_call(sim, "2026-12-18 18:45:00+00", "missed", source="sim")
    alert = plant_alert(one, "same_day", "health_concern", "open")
    plant_alert(one, "same_day", "health_concern", "closed")
    plant_alert(sim, "urgent", "crisis", "open", source="sim")
    return {"residents": [one, two, three, four], "sim": sim, "alert": alert}


def live_body(conn, url, sources=("live",)):
    return portfolio.portfolio(conn, list(sources), "live", url)


# ---------- 1. the live block from planted live rows ----------

def test_live_today_counts_calls_alerts_and_week(fresh):
    planted = plant_live_world()
    url = seeded_url()
    with contract.connect(url) as conn:
        body = live_body(conn, url)
    lt = body["live_today"]
    assert set(lt) == LIVE_KEYS
    assert lt["date"] == TODAY and lt["as_of"].startswith(AS_OF)
    assert lt["residents_total"] == 4
    assert lt["scheduled"] == 9
    assert (lt["completed"], lt["missed"], lt["pending"]) == (3, 3, 3)
    assert lt["completed"] + lt["missed"] + lt["pending"] == lt["scheduled"]
    assert len(lt["calls"]) == lt["scheduled"]
    # calls: sorted by local scheduled time, one per row, durations only on completed
    times = [c["scheduled_at"] for c in lt["calls"]]
    assert times == sorted(times)
    assert times[0] == "2026-12-18T07:00:00" and times[-1] == "2026-12-18T14:00:00"
    assert all(len(t) == 19 and t.startswith(TODAY) for t in times)
    statuses = [c["status"] for c in lt["calls"]]
    assert statuses.count("completed") == 3
    assert statuses.count("missed") == 3
    assert statuses.count("pending") == 2 and statuses.count("in_progress") == 1
    assert set(statuses) == {"completed", "missed", "pending", "in_progress"}
    for c in lt["calls"]:
        assert set(c) == CALL_KEYS and c["room"] is None
        assert uuid.UUID(c["resident_id"]) and not c["resident_id"].startswith("fa4e")
        if c["status"] == "completed":
            assert c["duration_min"] is not None and c["duration_min"] > 0
        else:
            assert c["duration_min"] is None
    by_time = {c["scheduled_at"]: c for c in lt["calls"]}
    assert by_time["2026-12-18T09:00:00"]["duration_min"] == 5.3
    assert by_time["2026-12-18T09:00:00"]["name"] == "Lena Livecase"
    assert by_time["2026-12-18T10:00:00"]["duration_min"] == 1.0
    assert by_time["2026-12-18T08:00:00"]["duration_min"] == 10.0
    assert by_time["2026-12-18T07:00:00"]["status"] == "missed"     # dropped -> missed
    # not_reached: today's missed grouped per resident, attempts desc then name
    nr = lt["not_reached"]
    assert nr == [
        {"resident_id": planted["residents"][0], "name": "Lena Livecase", "attempts": 2,
         "room": None},
        {"resident_id": planted["residents"][1], "name": "Owen Livecase", "attempts": 1,
         "room": None}]
    # alerts: open live alerts only, same shape as GET /api/v2/alerts
    assert len(lt["alerts"]) == 1
    a = lt["alerts"][0]
    assert set(a) == ALERT_KEYS and a["alert_id"] == planted["alert"]
    assert a["resident_id"] == planted["residents"][0] and a["resident"] == "Lena Livecase"
    assert (a["level"], a["kind"], a["status"]) == ("same_day", "health_concern", "open")
    assert a["created_at"].startswith("2026-12-18T19:10:00")
    assert a["excerpt"][0]["text"] == "my knees are a little sore"
    # week: Monday-Sunday UTC week containing as_of (2026-12-14 .. 2026-12-20)
    assert set(lt["week"]) == WEEK_KEYS
    assert lt["week"] == {"minutes_in_conversation": 23.3, "calls_completed": 5,
                          "residents_talked": 3, "residents_total": 4}
    assert lt["basis"] == portfolio.LIVE_TODAY_BASIS and "Monday" in lt["basis"]
    # the rest of the portfolio is untouched: cohort-only blocks stay null/empty in live mode
    assert body["today"] is None and body["attention"] == [] and body["value"] is None
    assert body["cohort"]["present"] is False and body["data_source"] == "live"


def test_live_today_never_contains_fake_or_sim_rows(fresh):
    plant_live_world()
    url = seeded_url()
    with contract.connect(url) as conn:
        live_only = live_body(conn, url, ["live"])["live_today"]
        live_plus_sim = live_body(conn, url, ["live", "sim"])["live_today"]
        fake = portfolio.portfolio(conn, ["fake"], "fake", url)
        sim = portfolio.portfolio(conn, ["sim"], "sim", url)
    # live reads live + sim in the rest of the API, but live_today stays live-only either way
    assert live_plus_sim == live_only
    text = json.dumps(live_only)
    assert "fa4e" not in text and "Simcase" not in text and "9999" not in text
    assert "999.0" not in text and "16.6" not in text
    for name in FAKE_NAMES:
        assert name not in text
    assert live_only["week"]["calls_completed"] == 5
    # fake and sim: live_today is null, and no live row leaks into their blocks
    assert fake["live_today"] is None and sim["live_today"] is None
    for body in (fake, sim):
        blob = json.dumps(body)
        assert "Livecase" not in blob and "health_concern" not in blob


def test_live_today_is_deterministic(fresh):
    plant_live_world()
    url = seeded_url()
    with contract.connect(url) as conn:
        first = live_body(conn, url)["live_today"]
        second = live_body(conn, url)["live_today"]
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_live_today_without_any_live_calls_is_zeros(fresh):
    one = plant_resident("Lena", "Livecase")
    plant_resident("Owen", "Livecase")
    alert = plant_alert(one, "same_day", "health_concern", "open")
    url = seeded_url()
    with contract.connect(url) as conn:
        lt = live_body(conn, url)["live_today"]
    assert set(lt) == LIVE_KEYS
    assert lt["date"] is None and lt["as_of"] is None
    assert lt["residents_total"] == 2
    assert (lt["scheduled"], lt["completed"], lt["missed"], lt["pending"]) == (0, 0, 0, 0)
    assert lt["calls"] == [] and lt["not_reached"] == []
    assert [a["alert_id"] for a in lt["alerts"]] == [alert]
    assert lt["week"] == {"minutes_in_conversation": 0.0, "calls_completed": 0,
                          "residents_talked": 0, "residents_total": 2}
    assert lt["basis"] == portfolio.LIVE_TODAY_BASIS


def test_live_today_with_no_residents_is_still_an_honest_block(fresh):
    url = seeded_url()
    with contract.connect(url) as conn:
        lt = live_body(conn, url)["live_today"]
    assert set(lt) == LIVE_KEYS and lt["residents_total"] == 0
    assert lt["calls"] == [] and lt["alerts"] == [] and lt["week"]["residents_total"] == 0


# ---------- 2. the HTTP endpoint: fake mode carries the key as null ----------

def test_portfolio_endpoint_has_live_today_null_in_fake_mode(fresh):
    from fastapi.testclient import TestClient
    from dashboard.app import create_app
    client = TestClient(create_app(), raise_server_exceptions=False)
    body = client.get("/api/v2/portfolio").json()
    assert "live_today" in body and body["live_today"] is None
    assert body["data_mode"] == "fake" and body["cohort"]["present"] is False


# ---------- 3. timezone boundary: the day is community local, the week is UTC ----------

def test_today_is_community_local_day_and_week_is_utc_monday(fresh):
    one = plant_resident("Lena", "Livecase")
    # 2026-12-19 03:00Z is 2026-12-18 19:00 local (UTC-8): still "today" for as_of 12-19 07:30Z
    plant_call(one, "2026-12-19 03:00:00+00", "completed", duration_s=180)
    plant_call(one, "2026-12-19 07:30:00+00", "scheduled")                 # as_of
    # 2026-12-14 00:30Z is Sunday 2026-12-13 local, but Monday of THIS UTC week
    plant_call(one, "2026-12-14 00:30:00+00", "completed", duration_s=60)
    url = seeded_url()
    with contract.connect(url) as conn:
        lt = live_body(conn, url)["live_today"]
    assert lt["date"] == "2026-12-18"
    assert lt["as_of"].startswith("2026-12-19T07:30:00")
    assert lt["scheduled"] == 2 and lt["completed"] == 1 and lt["pending"] == 1
    assert lt["calls"][0]["scheduled_at"] == "2026-12-18T19:00:00"
    assert lt["calls"][0]["duration_min"] == 3.0
    # week Mon 2026-12-14 .. Sun 2026-12-20 UTC: both completed calls count
    assert lt["week"] == {"minutes_in_conversation": 4.0, "calls_completed": 2,
                          "residents_talked": 1, "residents_total": 1}
    assert dt.date.fromisoformat(lt["date"]) == dt.date(2026, 12, 18)


def test_week_is_the_utc_week_containing_as_of(fresh):
    one = plant_resident("Lena", "Livecase")
    # as_of 2026-12-21 01:00Z = Sunday 2026-12-20 17:00 local; it is Monday of the NEXT UTC week
    plant_call(one, "2026-12-20 23:00:00+00", "completed", duration_s=300)  # Sunday UTC, local 20th
    plant_call(one, "2026-12-21 01:00:00+00", "completed", duration_s=600)  # as_of, new UTC week
    plant_call(one, "2026-12-14 00:30:00+00", "completed", duration_s=60)   # previous UTC week
    url = seeded_url()
    with contract.connect(url) as conn:
        lt = live_body(conn, url)["live_today"]
    assert lt["date"] == "2026-12-20"
    assert lt["as_of"].startswith("2026-12-21T01:00:00")
    assert lt["scheduled"] == 2 and lt["completed"] == 2
    # week = Mon 2026-12-21 .. Sun 2026-12-27 UTC: only the as_of call; the Sunday 23:00Z and
    # the 12-14 calls belong to the neighbouring UTC weeks even though both are local 12-20/12-13
    assert lt["week"] == {"minutes_in_conversation": 10.0, "calls_completed": 1,
                          "residents_talked": 1, "residents_total": 1}
