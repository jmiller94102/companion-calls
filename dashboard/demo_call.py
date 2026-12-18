"""Start a live demo call from the dashboard: the one dashboard action that starts a call.

Live only: it refuses unless DATA_MODE=live and both the resident and the call are live rows.
It starts A-voice's own live_call page (`python -m voice.testing.live_call --resident ...
--call ... --port ...`) from the project venv interpreter, repo root as cwd, listening on
127.0.0.1 only, as one local subprocess at a time. The child inherits this process's
environment (live_call loads the repo .env itself); no key is read, named, printed or passed
on the command line here. Its stderr is kept so a startup refusal (for example the data-mode
guard) can be shown in the panel. Nothing is written to the database."""
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import zoneinfo

from db import contract

PORT = int(os.environ.get("DEMO_CALL_PORT", "8766"))
URL = f"http://127.0.0.1:{PORT}/"
_state = {"proc": None, "stderr": None, "error": None}


def allowed(mode):
    """The launcher exists only in live mode."""
    return mode == contract.DataSource.LIVE


def _python():
    """The project venv interpreter: this one when it already is the venv's, else .venv/bin/python."""
    venv = pathlib.Path(contract.ROOT) / ".venv" / "bin" / "python"
    exe = pathlib.Path(sys.executable)
    if str(exe).startswith(str(pathlib.Path(contract.ROOT) / ".venv")):
        return str(exe)
    return str(venv) if venv.exists() else str(exe)


def _port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _last_stderr():
    f = _state["stderr"]
    if f is None:
        return ""
    f.flush()
    f.seek(0)
    lines = [line.strip() for line in f.read().decode("utf-8", "replace").splitlines()
             if line.strip()]
    return lines[-1] if lines else ""


def status():
    """Whether the demo call page is running, and the last startup error when it is not."""
    proc = _state["proc"]
    running = proc is not None and proc.poll() is None
    if proc is not None and not running and _state["error"] is None:
        err = _last_stderr()
        _state["error"] = err or f"live_call exited with code {proc.returncode}"
    return {"running": running, "error": _state["error"], "url": URL}


def panel(conn, mode, resident_id):
    """What the resident account's demo-call panel may show: nothing outside live mode."""
    if not allowed(mode):
        return {"allowed": False, "calls": [], "url": URL, "status": {"running": False, "error": None}}
    calls = conn.execute(
        "select c.id, c.scheduled_at, c.status, r.timezone from calls c "
        "join residents r on r.id = c.resident_id where c.resident_id = %s "
        "and c.data_source = %s and r.data_source = %s order by c.scheduled_at desc, c.id",
        [resident_id, contract.DataSource.LIVE, contract.DataSource.LIVE]).fetchall()
    return {"allowed": True, "url": URL, "status": status(),
            "calls": [{"id": c["id"], "status_words": str(c["status"]).replace("_", " "),
                       "at": c["scheduled_at"].astimezone(
                           zoneinfo.ZoneInfo(c["timezone"] or "UTC")
                       ).strftime("%Y-%m-%d %H:%M")} for c in calls]}


def live_call(conn, resident_id, call_id):
    """True only when the call is this resident's and both rows are live."""
    return conn.execute(
        "select 1 from calls c join residents r on r.id = c.resident_id "
        "where c.id = %s and c.resident_id = %s and c.data_source = %s and r.data_source = %s",
        [call_id, resident_id, contract.DataSource.LIVE, contract.DataSource.LIVE]).fetchone() \
        is not None


def start(resident_id, call_id, port=PORT):
    """Start the live_call page for this resident and call as one local subprocess; return
    {"ok", "url", "message"}. Refuses outside live mode, when one is already running (reused)
    or when the port is taken; a startup refusal's stderr line is kept for the panel."""
    global _state
    if not allowed(contract.data_mode()):
        return {"ok": False, "url": URL, "message": "the demo call launcher works only in live mode"}
    if status()["running"]:
        return {"ok": True, "url": URL, "message": "a demo call page is already running"}
    if not _port_free(port):
        return {"ok": False, "url": URL,
                "message": f"port {port} on 127.0.0.1 is in use by another program"}
    stderr = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        [_python(), "-m", "voice.testing.live_call", "--resident", str(resident_id),
         "--call", str(call_id), "--port", str(port)],
        cwd=contract.ROOT, stdout=subprocess.DEVNULL, stderr=stderr, start_new_session=True)
    _state = {"proc": proc, "stderr": stderr, "error": None}
    for _ in range(20):  # give it a moment to refuse at start-up
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    if proc.poll() is not None:
        return {"ok": False, "url": URL,
                "message": status()["error"] or "live_call did not start"}
    return {"ok": True, "url": URL, "message": "started"}
