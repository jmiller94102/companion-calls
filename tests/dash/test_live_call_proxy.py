"""The real call through the dashboard's own origin: launcher, page/WebSocket proxy, demo API.

Checks:
- the launcher child env carries the exact overrides the voice code reads (DATA_MODE=live,
  HEALTH_ALERTS=1, DEEPGRAM_MODEL=nova-3, STT_LANGUAGE=multi, STT_LANGUAGE_HINT=en,ko),
  removes DATABASE_URL, runs from the main checkout when it has voice/testing/live_call.py,
  and is gated by DEMO_CALL_DISABLE_SPAWN / missing keys / missing live_call.py;
- GET /call and /app/call serve the live_call page with hard-coded ws://127.0.0.1:<port>
  rewritten to a location.host expression, http://127.0.0.1:<port> stripped, the dashboard
  banner added; with no call running they answer 404 with a small honest page;
- WebSocket /ws forwards text and binary frames both ways to a fake upstream socket;
- POST /api/v2/demo/call for fake cohort Howard maps to live resident 633f7d73-… and today's
  scheduled live call when the launcher is available (mocked), else simulated with a reason;
- live-mode sessions never write fake rows; fake-mapped Howard applies the fake cohort
  completion on the FAKE resident when the real call's row ends, with the live duration and
  the report from the live transcript (mocked Ollama / plain-code fallback);
- one call at a time: 409 while a live call child is running;
- cancel terminates the child and closes the live call row only when it is still scheduled or
  in_progress; an ended row is never touched.
No real call is placed and the companion database is never written: live rows are planted in
the fake test database and live_call_proxy.live_db_url is monkeypatched to it."""
import asyncio
import copy
import http.server
import json
import socket
import subprocess
import sys
import threading
import uuid

import pytest
import websockets
from fastapi.testclient import TestClient

from dashboard import demo_call, demo_session, live_call_proxy
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

HOWARD_FAKE = "fa4e0000-0000-0000-0000-b03e00000000"
HOWARD_LIVE = "633f7d73-bac7-42d0-a4a6-8772ef99dc36"
HAROLD = "fa4e0000-0000-0000-0000-b00200000000"
BUILDATHON = "Feedback on the Fireworks Nexus Buildathon"
GOOD_REPORT = {
    "summary": "Howard enjoyed the Buildathon, especially the demos and trying the build "
               "hands-on. He suggested a shorter intro and liked the mentors.",
    "themes": ["demos", "hands-on build", "shorter intro", "mentors"],
    "quote": "The demos were my favourite.",
    "sentiment": "positive",
}


def cohort():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


@pytest.fixture
def fresh():
    seeded_url()
    demo_session._SESSIONS.clear()
    demo_call._state.update({"proc": None, "stderr": None, "error": None, "port": None,
                             "resident_id": None, "call_id": None})
    yield
    assert seed_cli("--reset").returncode == 0
    demo_session._SESSIONS.clear()
    demo_call._state.update({"proc": None, "stderr": None, "error": None, "port": None,
                             "resident_id": None, "call_id": None})


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def ollama(monkeypatch):
    state = {"calls": [], "result": GOOD_REPORT}

    def fake(prompt, timeout=30):
        state["calls"].append(prompt)
        if isinstance(state["result"], Exception):
            raise state["result"]
        return copy.deepcopy(state["result"])

    monkeypatch.setattr(demo_session, "_ollama_generate", fake)
    return state


# ---------- planting live rows in the fake test database ----------

def plant_live_resident(rid=HOWARD_LIVE, first="Howard", last="Cohort"):
    with contract.connect(seeded_url()) as c:
        c.execute("insert into residents (id, first_name, last_name, data_source) "
                  "values (%s, %s, %s, %s)", [rid, first, last, "live"])
    return rid


def plant_live_call(resident, scheduled_at, status, duration_s=None, call_id=None):
    cid = call_id or str(uuid.uuid4())
    with contract.connect(seeded_url()) as c:
        c.execute(
            "insert into calls (id, resident_id, data_source, scheduled_at, status, duration_s, "
            "started_at, ended_at) values (%s, %s, 'live', %s, %s, %s, %s, %s)",
            [cid, resident, scheduled_at, status, duration_s,
             scheduled_at if status in ("completed", "dropped", "error", "missed") else None,
             scheduled_at if status in ("completed", "dropped", "error") else None])
    return cid


def plant_live_world():
    """Live Howard with today's (2026-12-18 local = 08:00Z..08:00Z next day) calls."""
    plant_live_resident()
    old = plant_live_call(HOWARD_LIVE, "2026-12-18 15:00:00+00", "completed", 120)
    scheduled = plant_live_call(HOWARD_LIVE, "2026-12-18 20:00:00+00", "scheduled")
    return {"old": old, "scheduled": scheduled}


def fake_live_db(monkeypatch):
    """Point the live-DB reads at the planted fake test database."""
    monkeypatch.setattr(live_call_proxy, "live_db_url",
                        lambda mode_url=None, mode=None: seeded_url())


# ---------- 1. the launcher ----------

def test_launcher_env_has_the_required_overrides_and_drops_database_url():
    env = demo_call.child_env({"PATH": "/usr/bin", "DATA_MODE": "fake", "KEEP": "yes",
                               "DATABASE_URL": "postgresql://localhost/companion_fake_c"})
    assert env["DATA_MODE"] == "live"
    assert env["HEALTH_ALERTS"] == "1"
    assert env["DEEPGRAM_MODEL"] == "nova-3"
    assert env["STT_LANGUAGE"] == "multi"
    assert env["STT_LANGUAGE_HINT"] == "en,ko"
    assert env["KEEP"] == "yes" and "PATH" in env
    assert "DATABASE_URL" not in env


def test_launcher_root_prefers_main_checkout_and_its_venv(monkeypatch):
    main = ROOT.parent / "companion"
    monkeypatch.delenv(demo_call.ROOT_ENV, raising=False)
    if (main / "voice/testing/live_call.py").is_file():
        assert demo_call._call_root() == main.resolve()
        assert demo_call._python(demo_call._call_root()).endswith(".venv/bin/python")
        if ROOT.resolve() != main.resolve():  # in a track worktree, not on main itself
            assert demo_call._call_root() != ROOT.resolve()
    monkeypatch.setenv(demo_call.ROOT_ENV, str(ROOT))
    assert demo_call._call_root() == ROOT.resolve()


def test_launcher_available_gates(monkeypatch, tmp_path):
    monkeypatch.delenv(demo_call.DISABLE_ENV, raising=False)
    monkeypatch.setenv(demo_call.DISABLE_ENV, "1")
    ok, why = demo_call.launcher_available()
    assert ok is False and "DEMO_CALL_DISABLE_SPAWN" in why
    monkeypatch.delenv(demo_call.DISABLE_ENV)
    monkeypatch.setenv(demo_call.ROOT_ENV, str(tmp_path))   # no voice/testing/live_call.py
    ok, why = demo_call.launcher_available()
    assert ok is False and "live_call.py" in why
    # a root with live_call.py but an empty .env and no keys in env: not available
    (tmp_path / "voice/testing").mkdir(parents=True)
    (tmp_path / "voice/testing/live_call.py").write_text("# fake\n")
    (tmp_path / ".env").write_text("DATA_MODE=live\n")
    saved = {k: __import__("os").environ.pop(k) for k in list(__import__("os").environ)
             if k.endswith("_API" + "_KEY")}
    try:
        ok, why = demo_call.launcher_available()
        assert ok is False and "keys" in why
    finally:
        __import__("os").environ.update(saved)


def test_start_passes_overrides_cwd_and_tracks_the_child(monkeypatch, tmp_path):
    root = tmp_path / "main"
    (root / "voice/testing").mkdir(parents=True)
    (root / "voice/testing/live_call.py").write_text("# fake\n")
    monkeypatch.setenv(demo_call.ROOT_ENV, str(root))
    monkeypatch.delenv(demo_call.DISABLE_ENV, raising=False)
    captured = {}

    class FakeProc:
        pid = 424242
        returncode = None

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

    def fake_popen(cmd, cwd=None, env=None, **kw):
        captured.update({"cmd": cmd, "cwd": cwd, "env": env})
        return FakeProc()

    monkeypatch.setattr(demo_call, "launcher_available", lambda: (True, "ok"))
    monkeypatch.setattr(demo_call.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(demo_call, "_port_free", lambda port: True)
    monkeypatch.setattr(demo_call, "_ready", lambda port: True)
    stopped = []
    monkeypatch.setattr(demo_call.os, "getpgid", lambda pid: pid)
    monkeypatch.setattr(demo_call.os, "killpg", lambda pgid, sig: stopped.append((pgid, sig)))
    r = demo_call.start(HOWARD_LIVE, "call-1", port=8799)
    assert r["ok"] is True and r["port"] == 8799
    assert captured["cwd"] == str(root)
    cmd = captured["cmd"]
    assert cmd[1:] == ["-m", "voice.testing.live_call", "--resident", HOWARD_LIVE,
                       "--call", "call-1", "--port", "8799"]
    assert cmd[0] == demo_call._python(root)
    assert captured["env"]["DATA_MODE"] == "live"
    assert captured["env"]["HEALTH_ALERTS"] == "1"
    assert captured["env"]["DEEPGRAM_MODEL"] == "nova-3"
    assert captured["env"]["STT_LANGUAGE"] == "multi"
    assert captured["env"]["STT_LANGUAGE_HINT"] == "en,ko"
    assert "DATABASE_URL" not in captured["env"]
    assert demo_call.current_port() == 8799
    assert demo_call.running_call_id() == "call-1"
    assert demo_call.stop() is True
    assert stopped and stopped[0][1] == 15
    assert demo_call.current_port() is None


def test_start_falls_back_to_a_free_port_when_default_is_taken(monkeypatch):
    monkeypatch.setattr(demo_call, "launcher_available", lambda: (True, "ok"))
    monkeypatch.setattr(demo_call, "_port_free", lambda port: port != 8766)

    class FakeProc:
        pid = 1
        returncode = None

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(demo_call.subprocess, "Popen",
                        lambda *a, **k: FakeProc())
    monkeypatch.setattr(demo_call, "_ready", lambda port: True)
    monkeypatch.setattr(demo_call.os, "getpgid", lambda pid: pid)
    monkeypatch.setattr(demo_call.os, "killpg", lambda *a: None)
    r = demo_call.start(HOWARD_LIVE, "c", wait_ready=True)
    try:
        assert r["ok"] is True and r["port"] != 8766 and r["port"] > 0
    finally:
        demo_call.stop()


def test_start_refuses_when_child_exits_before_ready(monkeypatch):
    monkeypatch.setattr(demo_call, "launcher_available", lambda: (True, "ok"))
    monkeypatch.setattr(demo_call, "_port_free", lambda port: True)

    class DeadProc:
        pid = 7
        returncode = 1

        def poll(self):
            return 1

    monkeypatch.setattr(demo_call.subprocess, "Popen", lambda *a, **k: DeadProc())
    r = demo_call.start(HOWARD_LIVE, "c", port=8798)
    assert r["ok"] is False and "exited" in r["message"]
    assert demo_call.current_port() is None


# ---------- 2. the page proxy ----------

def _http_upstream(html_for_port):
    """A fake upstream page server on 127.0.0.1: returns (server, port); html_for_port(port)
    gives the page it serves (so it can hard-code its own port)."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = html_for_port(self.server.server_address[1]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


PAGE = ("<!doctype html><meta charset='utf-8'><title>Companion live call</title>"
        "<h2>Companion live call</h2><script>"
        "ws = new WebSocket('ws://127.0.0.1:PORT/ws');"
        "fetch('http://127.0.0.1:PORT/info');"
        "</script>")


def test_page_proxy_rewrites_ws_url_and_adds_banner(client, monkeypatch):
    server, port = _http_upstream(lambda p: PAGE.replace("PORT", str(p)).replace(
        "127.0.0.1", "127.0.0.1"))
    try:
        monkeypatch.setattr(demo_call, "current_port", lambda: port)
        r = client.get("/call")
        assert r.status_code == 200
        body = r.text
        assert f"127.0.0.1:{port}" not in body
        assert "location.host" in body and "/ws" in body
        assert "FAKE DATA" in body and "companion-mode-banner" in body
        assert "'/info'" in body
        alias = client.get("/app/call")
        assert alias.status_code == 200 and "location.host" in alias.text
    finally:
        server.shutdown()


def test_rewrite_page_handles_quotes_localhost_and_relative_paths():
    src = ('new WebSocket("ws://127.0.0.1:8766/ws");'
           "new WebSocket('ws://localhost:8766/ws');"
           "fetch('http://127.0.0.1:8766/x');"
           "const u = 'ws://127.0.0.1:8766';")
    out = live_call_proxy.rewrite_page(src, 8766)
    assert "127.0.0.1:8766" not in out and "localhost:8766" not in out
    assert out.count("location.host") == 3
    assert "'/x'" in out


def test_call_page_with_no_call_running_is_an_honest_404(client):
    r = client.get("/call")
    assert r.status_code == 404
    assert "No call is running" in r.text and "FAKE DATA" in r.text
    assert client.get("/app/call").status_code == 404


# ---------- 3. the WebSocket proxy ----------

@pytest.fixture
def ws_echo():
    state = {}
    ready = threading.Event()

    async def handler(ws):
        try:
            async for message in ws:
                if isinstance(message, bytes):
                    await ws.send(b"echo:" + message)
                else:
                    await ws.send("echo:" + message)
        except Exception:
            return

    async def main():
        from websockets.asyncio.server import serve
        server = await serve(handler, "127.0.0.1", 0)
        state["port"] = server.sockets[0].getsockname()[1]
        state["server"] = server
        ready.set()
        await asyncio.Future()

    def run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        state["loop"] = loop
        try:
            loop.run_until_complete(main())
        except BaseException:
            return

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(5)
    yield state["port"]
    state["loop"].call_soon_threadsafe(state["loop"].stop)


def test_ws_proxy_forwards_text_and_binary_frames(client, monkeypatch, ws_echo):
    monkeypatch.setattr(demo_call, "current_port", lambda: ws_echo)
    with client.websocket_connect("/ws") as ws:
        ws.send_text("hello")
        assert ws.receive_text() == "echo:hello"
        ws.send_bytes(b"\x00\x01\x02\x03")
        assert ws.receive_bytes() == b"echo:\x00\x01\x02\x03"
        ws.send_text("end")
        assert ws.receive_text() == "echo:end"


def test_ws_proxy_closes_when_no_call_is_running(client, monkeypatch):
    monkeypatch.setattr(demo_call, "current_port", lambda: None)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws") as ws:
            ws.receive_text()


# ---------- 4. the demo API: fake-mode Howard maps to the live resident ----------

def _mock_launcher(monkeypatch, started=None):
    started = started if started is not None else []
    monkeypatch.setattr(demo_call, "launcher_available", lambda: (True, "ok"))
    monkeypatch.setattr(demo_call, "start",
                        lambda rid, cid, *a, **k: (started.append((str(rid), str(cid))) or
                                                   {"ok": True, "url": "http://127.0.0.1:8766/",
                                                    "port": 8766, "message": "started"}))
    return started


def test_fake_mode_howard_maps_to_live_resident_and_todays_scheduled_call(
        fresh, client, monkeypatch):
    cohort()
    planted = plant_live_world()
    fake_live_db(monkeypatch)
    started = _mock_launcher(monkeypatch)
    now = {"t": 5000.0}
    monkeypatch.setattr(demo_session, "_now", lambda: now["t"])
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "live" and body["data_mode"] == "fake"
    assert body["state"] == "connecting"
    assert body["live_resident_id"] == HOWARD_LIVE
    assert body["live_call_id"] == planted["scheduled"]
    assert body["live"] == {"page_url": f"/call?call_id={body['call_id']}", "ws_url": "/ws"}
    assert body["resident"] == {"id": HOWARD_FAKE, "name": "Howard Cohort", "room": "G-221",
                                "floor": 3, "floor_label": "Floor 3"}
    assert body["mission"]["title"] == BUILDATHON
    assert started == [(HOWARD_LIVE, planted["scheduled"])]
    # the session polls as a live call: empty transcript, no fabricated levels, browser gate
    probe = {"call": {"id": uuid.UUID(planted["scheduled"]), "status": "in_progress"},
             "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    now["t"] += 5.0
    g = client.get(f"/api/v2/demo/call/{body['call_id']}").json()
    assert g["mode"] == "live" and g["state"] == "on_call"
    assert g["levels"] == [] and g["transcript"] == []
    assert g["noise_filter"] == {"enabled": True, "level": "open",
                                 "label": "Browser noise gate"}
    assert g["live"] == body["live"] and g["live_resident_id"] == HOWARD_LIVE
    assert g["live_call_id"] == planted["scheduled"]


def test_fake_mode_howard_simulated_with_reason_when_launcher_unavailable(
        fresh, client, monkeypatch, ollama):
    cohort()
    plant_live_world()
    fake_live_db(monkeypatch)
    monkeypatch.setenv(demo_call.DISABLE_ENV, "1")
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "simulated" and body["data_mode"] == "fake"
    assert "launcher unavailable" in body["reason"] and "simulated fallback" in body["reason"]
    assert "DEMO_CALL_DISABLE_SPAWN" in body["reason"]
    assert body["resident"]["name"] == "Howard Cohort"


def test_fake_mode_howard_simulated_when_no_scheduled_call_today(fresh, client, monkeypatch):
    cohort()
    plant_live_resident()
    fake_live_db(monkeypatch)
    _mock_launcher(monkeypatch)
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "simulated"
    assert "no scheduled live call today" in body["reason"]
    assert rows("select count(*) as n from calls where resident_id = %s", HOWARD_LIVE)[0]["n"] \
        == 0                                               # nothing created


def test_fake_mode_other_residents_stay_simulated(fresh, client, monkeypatch):
    cohort()
    plant_live_world()
    fake_live_db(monkeypatch)
    started = _mock_launcher(monkeypatch)
    r = client.post("/api/v2/demo/call", json={"resident_id": HAROLD})
    assert r.status_code == 201 and r.json()["mode"] == "simulated"
    assert started == []


def test_single_call_at_a_time_returns_409(fresh, client, monkeypatch):
    cohort()
    plant_live_world()
    fake_live_db(monkeypatch)
    _mock_launcher(monkeypatch)
    monkeypatch.setattr(demo_call, "status", lambda: {
        "running": True, "tracked": True, "exited": False, "error": None,
        "url": "http://127.0.0.1:8766/", "port": 8766, "call_id": "x"})
    r = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE})
    assert r.status_code == 409
    body = r.json()
    assert body["error"] == "call_in_progress" and body["data_mode"] == "fake"
    assert body["sources"] == ["fake"]


# ---------- 5. completion: fake-mapped Howard writes the fake cohort; live mode never does ----------

def test_fake_mapped_howard_completion_writes_fake_cohort_from_live_call(
        fresh, client, monkeypatch, ollama):
    cohort()
    planted = plant_live_world()
    fake_live_db(monkeypatch)
    _mock_launcher(monkeypatch)
    body = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE}).json()
    cid = body["call_id"]
    probe = {"call": {"id": planted["scheduled"], "status": "in_progress"}, "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    turns = [{"i": 0, "speaker": "companion", "text": "Hello Howard.", "at_ms": 100},
             {"i": 1, "speaker": "resident", "text": "The demos were my favourite.",
              "at_ms": 1500}]
    probe["turns"] = turns
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["state"] == "on_call" and g["transcript"] == turns
    assert ollama["calls"] == []
    # the live call row ends (completed, 160 s) -> the dashboard applies the fake completion
    probe["call"] = {"id": planted["scheduled"], "status": "completed", "duration_s": 160}
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["state"] == "completed"
    assert g["outcome"]["completed"] is True and g["outcome"]["duration_min"] == 2.7
    updated = g["outcome"]["updated"]
    assert updated["call"]["status"] == "completed" and updated["call"]["previous_status"] \
        == "missed"
    assert updated["call"]["duration_min"] == 2.7
    assert updated["week"] == {"calls_answered": 1, "calls_missed": 6, "missed_streak": 0,
                               "minutes": 2.7}
    assert updated["mission"]["status"] == "done"
    assert g["report"]["source"] == "ollama" and g["report"]["quote"] \
        == "The demos were my favourite."
    assert len(ollama["calls"]) == 1
    today = rows("select status, duration_min from cohort_calls where resident_id = %s "
                 "and call_date = '2026-12-06'", HOWARD_FAKE)[0]
    assert today["status"] == "completed" and float(today["duration_min"]) == 2.7
    pulse = rows("select type, title from cohort_pulse where type = 'report'")
    assert len(pulse) == 1 and pulse[0]["title"] == BUILDATHON
    # idempotent: a further poll does not write again
    again = client.get(f"/api/v2/demo/call/{cid}").json()
    assert again["outcome"] == g["outcome"] and len(ollama["calls"]) == 1


def test_fake_mapped_howard_completion_without_turns_uses_plain_code(fresh, client, monkeypatch,
                                                                      ollama):
    cohort()
    planted = plant_live_world()
    fake_live_db(monkeypatch)
    _mock_launcher(monkeypatch)
    body = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE}).json()
    probe = {"call": {"id": planted["scheduled"], "status": "completed", "duration_s": 90},
             "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    g = client.get(f"/api/v2/demo/call/{body['call_id']}").json()
    assert g["state"] == "completed" and g["outcome"]["duration_min"] == 1.5
    assert g["report"] is None and ollama["calls"] == []       # no turns: no report, no model
    assert g["outcome"]["updated"]["call"]["status"] == "completed"
    assert g["outcome"]["updated"]["pulse_item_id"] is None


def test_live_mode_real_completion_never_writes_fake_rows(fresh, monkeypatch, ollama):
    cohort()
    url = seeded_url()
    before = rows("select status, duration_min from cohort_calls where resident_id = %s "
                  "and call_date = '2026-12-06'", HOWARD_FAKE)
    live_call_id = uuid.uuid4()
    monkeypatch.setattr(demo_session, "_live_lookup", lambda conn, rid: (
        {"id": uuid.UUID(HOWARD_FAKE), "first_name": "Howard", "last_name": "Cohort"},
        {"id": live_call_id, "scheduled_at": None, "status": "scheduled"}))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid, *a, **k: {
        "ok": True, "url": "http://127.0.0.1:8766/", "port": 8766, "message": "started"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               uuid.UUID(HOWARD_FAKE))
    assert status == 201 and body["mode"] == "live"
    assert body["live"]["page_url"] == f"/call?call_id={body['call_id']}"
    assert body["live"]["ws_url"] == "/ws" and body["live_resident_id"] == HOWARD_FAKE
    cid = body["call_id"]
    probe = {"call": {"id": live_call_id, "status": "in_progress"}, "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    probe["turns"] = [{"i": 0, "speaker": "resident", "text": "The demos were my favourite.",
                       "at_ms": 10}]
    probe["call"] = {"id": live_call_id, "status": "completed", "duration_s": 300}
    g = demo_session.get_call(url, cid)[1]
    assert g["state"] == "completed" and g["outcome"]["completed"] is True
    assert g["outcome"]["duration_min"] == 5.0 and g["outcome"]["updated"] == {}
    assert "no dashboard database writes" in g["outcome"]["note"]
    assert g["report"] is None and ollama["calls"] == []
    after = rows("select status, duration_min from cohort_calls where resident_id = %s "
                 "and call_date = '2026-12-06'", HOWARD_FAKE)
    assert after == before


def test_live_session_state_follows_child_exit_and_wrap_up(fresh, monkeypatch):
    cohort()
    url = seeded_url()
    live_call_id = uuid.uuid4()
    monkeypatch.setattr(demo_session, "_live_lookup", lambda conn, rid: (
        {"id": uuid.UUID(HOWARD_FAKE), "first_name": "Howard", "last_name": "Cohort"},
        {"id": live_call_id, "scheduled_at": None, "status": "scheduled"}))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid, *a, **k: {
        "ok": True, "url": "http://127.0.0.1:8766/", "port": 8766, "message": "started"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               uuid.UUID(HOWARD_FAKE))
    cid = body["call_id"]
    probe = {"call": {"id": live_call_id, "status": "scheduled"}, "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    # child is tracked and alive, row still scheduled -> connecting
    monkeypatch.setattr(demo_call, "status", lambda: {
        "running": True, "tracked": True, "exited": False, "error": None,
        "url": "", "port": 8766, "call_id": str(live_call_id)})
    assert demo_session.get_call(url, cid)[1]["state"] == "connecting"
    # row in progress, child alive -> on_call
    probe["call"] = {"id": live_call_id, "status": "in_progress"}
    assert demo_session.get_call(url, cid)[1]["state"] == "on_call"
    # child exited (post-call job closing the row) -> wrap_up
    monkeypatch.setattr(demo_call, "status", lambda: {
        "running": False, "tracked": True, "exited": True, "error": None,
        "url": "", "port": 8766, "call_id": str(live_call_id)})
    assert demo_session.get_call(url, cid)[1]["state"] == "wrap_up"
    # row ended -> completed
    probe["call"] = {"id": live_call_id, "status": "completed", "duration_s": 60}
    g = demo_session.get_call(url, cid)[1]
    assert g["state"] == "completed" and g["outcome"]["duration_min"] == 1.0


def test_live_session_child_exit_before_start_is_failed(fresh, monkeypatch):
    cohort()
    url = seeded_url()
    live_call_id = uuid.uuid4()
    monkeypatch.setattr(demo_session, "_live_lookup", lambda conn, rid: (
        {"id": uuid.UUID(HOWARD_FAKE), "first_name": "Howard", "last_name": "Cohort"},
        {"id": live_call_id, "scheduled_at": None, "status": "scheduled"}))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid, *a, **k: {
        "ok": True, "url": "", "port": 8766, "message": "started"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               uuid.UUID(HOWARD_FAKE))
    cid = body["call_id"]
    monkeypatch.setattr(demo_session, "_live_probe",
                        lambda s: ({"id": live_call_id, "status": "scheduled"}, []))
    monkeypatch.setattr(demo_call, "status", lambda: {
        "running": False, "tracked": True, "exited": True,
        "error": "DATA_MODE guard refused", "url": "", "port": 8766,
        "call_id": str(live_call_id)})
    g = demo_session.get_call(url, cid)[1]
    assert g["state"] == "failed" and "DATA_MODE guard refused" in g["live_error"]


# ---------- 6. cancel: terminates the child, closes only an open live call row ----------

def _live_session_for_cancel(client, monkeypatch, planted_call_id):
    cohort()
    fake_live_db(monkeypatch)
    _mock_launcher(monkeypatch)
    body = client.post("/api/v2/demo/call", json={"resident_id": HOWARD_FAKE}).json()
    assert body["mode"] == "live"
    monkeypatch.setattr(demo_call, "running_call_id", lambda: planted_call_id)
    return body


def test_cancel_terminates_child_and_closes_scheduled_row(fresh, client, monkeypatch):
    planted = plant_live_world()
    body = _live_session_for_cancel(client, monkeypatch, planted["scheduled"])
    stopped = []
    monkeypatch.setattr(demo_call, "stop", lambda *a, **k: stopped.append(True) or True)
    monkeypatch.setattr(demo_session, "_live_probe",
                        lambda s: ({"id": planted["scheduled"], "status": "scheduled"}, []))
    r = client.post(f"/api/v2/demo/call/{body['call_id']}/cancel")
    assert r.status_code == 200
    out = r.json()
    assert out["state"] == "failed" and out["cancelled"] is True
    assert stopped == [True]
    row = rows("select status, end_reason from calls where id = %s", planted["scheduled"])[0]
    assert row["status"] == "dropped" and row["end_reason"] == "line_drop"
    # an earlier completed row is never touched
    old = rows("select status, end_reason from calls where id = %s", planted["old"])[0]
    assert old["status"] == "completed" and old["end_reason"] is None
    # no fake cohort completion on cancel
    today = rows("select status from cohort_calls where resident_id = %s "
                 "and call_date = '2026-12-06'", HOWARD_FAKE)[0]
    assert today["status"] == "missed"


def test_cancel_leaves_an_already_ended_row_alone(fresh, client, monkeypatch):
    planted = plant_live_world()
    body = _live_session_for_cancel(client, monkeypatch, planted["scheduled"])
    monkeypatch.setattr(demo_call, "stop", lambda *a, **k: True)
    with contract.connect(seeded_url()) as c:
        c.execute("update calls set status = 'completed', duration_s = 30, "
                  "end_reason = 'goodbye' where id = %s", [planted["scheduled"]])
    monkeypatch.setattr(demo_session, "_live_probe",
                        lambda s: ({"id": planted["scheduled"], "status": "completed",
                                    "duration_s": 30}, []))
    r = client.post(f"/api/v2/demo/call/{body['call_id']}/cancel")
    assert r.status_code == 200 and r.json()["cancelled"] is True
    row = rows("select status, end_reason, duration_s from calls where id = %s",
               planted["scheduled"])[0]
    assert row["status"] == "completed" and row["end_reason"] == "goodbye"
    assert row["duration_s"] == 30


def test_cancel_without_a_tracked_child_is_refused_409(fresh, client, monkeypatch):
    planted = plant_live_world()
    body = _live_session_for_cancel(client, monkeypatch, "some-other-call")
    monkeypatch.setattr(demo_call, "stop", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("stop must not be called")))
    r = client.post(f"/api/v2/demo/call/{body['call_id']}/cancel")
    assert r.status_code == 409
    row = rows("select status from calls where id = %s", planted["scheduled"])[0]
    assert row["status"] == "scheduled"


# ---------- 7. the live DB lookup (plain-code SQL, no writes) ----------

def test_today_scheduled_call_picks_todays_scheduled_or_in_progress_only(fresh):
    plant_live_resident()
    yesterday = plant_live_call(HOWARD_LIVE, "2026-12-17 20:00:00+00", "scheduled")
    done = plant_live_call(HOWARD_LIVE, "2026-12-18 15:00:00+00", "completed", 100)
    sched_early = plant_live_call(HOWARD_LIVE, "2026-12-18 16:00:00+00", "scheduled")
    sched_late = plant_live_call(HOWARD_LIVE, "2026-12-18 19:00:00+00", "scheduled")
    with contract.connect(seeded_url()) as conn:
        found = live_call_proxy.today_scheduled_call(conn, HOWARD_LIVE)
        assert str(found["id"]) == sched_late
        # an in-progress call wins over scheduled ones
        conn.execute("update calls set status = 'in_progress' where id = %s", [sched_early])
        found = live_call_proxy.today_scheduled_call(conn, HOWARD_LIVE)
        assert str(found["id"]) == sched_early
        # nothing today -> None (never creates a row)
        conn.execute("update calls set status = 'missed' where id = any(%s)",
                     [[sched_early, sched_late]])
        assert live_call_proxy.today_scheduled_call(conn, HOWARD_LIVE) is None
        assert live_call_proxy.today_scheduled_call(conn, str(uuid.uuid4())) is None
        assert conn.execute("select count(*) as n from calls where data_source = 'live'"
                            ).fetchone()["n"] == 4
    assert yesterday and done


def test_live_resident_and_turns_readers(fresh):
    plant_live_resident()
    cid = plant_live_call(HOWARD_LIVE, "2026-12-18 16:00:00+00", "in_progress")
    with contract.connect(seeded_url()) as conn:
        res = live_call_proxy.live_resident(conn, HOWARD_LIVE)
        assert res["first_name"] == "Howard"
        assert live_call_proxy.live_resident(conn, HOWARD_FAKE) is None
        conn.execute(
            "insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms) values "
            "(%s, 1, 'companion', 'Hello Howard.', 120, 700), "
            "(%s, 2, 'resident', 'Hi.', 900, 1200)",
            [cid, cid])
        turns = live_call_proxy.call_turns(conn, cid)
    assert turns == [
        {"i": 0, "speaker": "companion", "text": "Hello Howard.", "at_ms": 120},
        {"i": 1, "speaker": "resident", "text": "Hi.", "at_ms": 900}]
