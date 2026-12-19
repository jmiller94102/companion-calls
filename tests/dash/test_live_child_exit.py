"""A finished live call must not block the next one.

Checks:
- while the tracked live_call child is running and its call row is still open (scheduled or
  in progress), POST /api/v2/demo/call answers 409 call_in_progress and never stops the child;
- when the running child's call row has already ended (completed / dropped / failed — the
  call is over and the child is only finishing or lingering), the dashboard stops that child
  and starts the next call (201, mode live) instead of answering 409 forever;
- the same guard applies to live-mode sessions (start_call with a live connection).

No real call is placed: the launcher is mocked and live rows are planted in the fake test
database (live_call_proxy.live_db_url is monkeypatched to it)."""
import subprocess
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from dashboard import demo_call, demo_session, live_call_proxy
from db import contract
from tests.contract.seeded import seed_cli, seeded_url

HOWARD_FAKE = "fa4e0000-0000-0000-0000-b03e00000000"
HOWARD_LIVE = "633f7d73-bac7-42d0-a4a6-8772ef99dc36"
ROOT = contract.ROOT


def _reset_state():
    demo_session._SESSIONS.clear()
    demo_call._state.update({"proc": None, "stderr": None, "error": None, "port": None,
                             "resident_id": None, "call_id": None})


@pytest.fixture
def fresh():
    seeded_url()
    _reset_state()
    yield
    assert seed_cli("--reset").returncode == 0
    _reset_state()


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def _cohort():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _plant_call(status, duration_s=None, scheduled_at="2026-12-18 20:00:00+00"):
    cid = str(uuid.uuid4())
    with contract.connect(seeded_url()) as c:
        c.execute("insert into residents (id, first_name, last_name, data_source) "
                  "values (%s, %s, %s, %s) on conflict (id) do nothing",
                  [HOWARD_LIVE, "Howard", "Cohort", "live"])
        c.execute(
            "insert into calls (id, resident_id, data_source, scheduled_at, status, duration_s, "
            "started_at, ended_at) values (%s, %s, 'live', %s, %s, %s, %s, %s)",
            [cid, HOWARD_LIVE, scheduled_at, status, duration_s,
             scheduled_at if status in ("completed", "dropped", "error", "missed") else None,
             scheduled_at if status in ("completed", "dropped", "error") else None])
    return cid


def _wire(monkeypatch, running_call_id, stop_calls=None):
    """Mock the launcher: status reports a running child for running_call_id; stop records
    the call and clears the child; start records the call and answers ok."""
    stop_calls = stop_calls if stop_calls is not None else []
    started = []
    child = {"running": True}

    def status():
        return {"running": child["running"], "tracked": True, "exited": not child["running"],
                "error": None, "url": "http://127.0.0.1:8766/", "port": 8766,
                "call_id": str(running_call_id)}

    def stop(*a, **k):
        was = child["running"]
        child["running"] = False
        stop_calls.append(str(running_call_id))
        return was

    def start(rid, cid, *a, **k):
        started.append((str(rid), str(cid)))
        child["running"] = True
        return {"ok": True, "url": "http://127.0.0.1:8766/", "port": 8766,
                "message": "started"}

    monkeypatch.setattr(live_call_proxy, "live_db_url",
                        lambda mode_url=None, mode=None: seeded_url())
    monkeypatch.setattr(demo_call, "launcher_available", lambda: (True, "ok"))
    monkeypatch.setattr(demo_call, "status", status)
    monkeypatch.setattr(demo_call, "stop", stop)
    monkeypatch.setattr(demo_call, "start", start)
    return {"started": started, "stopped": stop_calls}


def test_finished_child_with_ended_call_row_is_stopped_and_the_next_call_starts(
        fresh, client, monkeypatch):
    _cohort()
    done = _plant_call("completed", duration_s=22)
    scheduled = _plant_call("scheduled")
    wired = _wire(monkeypatch, done)
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["mode"] == "live" and body["live_call_id"] == scheduled
    assert wired["stopped"] == [done], "the lingering finished child was stopped"
    assert wired["started"] == [(HOWARD_LIVE, scheduled)], "the next scheduled call started"


def test_running_child_with_an_open_call_row_still_answers_409(fresh, client, monkeypatch):
    _cohort()
    scheduled = _plant_call("scheduled")
    wired = _wire(monkeypatch, scheduled)
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 409
    assert r.json()["error"] == "call_in_progress"
    assert wired["stopped"] == [] and wired["started"] == []


def test_in_progress_call_row_is_never_stopped(fresh, client, monkeypatch):
    _cohort()
    live = _plant_call("in_progress")
    wired = _wire(monkeypatch, live)
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 409
    assert wired["stopped"] == [] and wired["started"] == []


def test_live_mode_session_also_replaces_a_finished_child(fresh, monkeypatch):
    _cohort()
    done = _plant_call("completed", duration_s=30)
    scheduled = _plant_call("scheduled")
    wired = _wire(monkeypatch, done)
    monkeypatch.setattr(demo_session, "_live_lookup", lambda conn, rid: (
        {"id": uuid.UUID(HOWARD_LIVE), "first_name": "Howard", "last_name": "Cohort"},
        {"id": scheduled, "scheduled_at": None, "status": "scheduled"}))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    with contract.connect(seeded_url()) as conn:
        code, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE,
                                             seeded_url(), uuid.UUID(HOWARD_LIVE))
    assert code == 201 and body["mode"] == "live" and body["live_call_id"] == scheduled
    assert wired["stopped"] == [done]
    assert wired["started"] == [(HOWARD_LIVE, scheduled)]
