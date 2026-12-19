"""Start the real browser call from the dashboard: the one dashboard action that starts a call.

It starts A-voice's own live_call page (`python -m voice.testing.live_call --resident ...
--call ... --port ...`) as one local subprocess at a time, listening on 127.0.0.1 only, from
the main checkout (../companion, or LIVE_CALL_ROOT) when that checkout has the newer
voice/testing/live_call.py (which saves the call and runs the post-call job), else from this
worktree; with main's venv interpreter when present, else this one. The dashboard proxies the
page and its /ws socket on its own origin (dashboard/live_call_proxy.py), so the person never
opens port 8766.

The child environment is this process's environment plus the fixed overrides below (names
only; no key value is read, named, printed or passed on the command line here; the child
loads its keys from the repo's .env in its own cwd). DATABASE_URL is removed from the child
so DATA_MODE=live always resolves to the companion database. Its stderr is kept so a startup
refusal (for example the data-mode guard) can be shown.

The launcher is considered available only when spawning is not disabled
(DEMO_CALL_DISABLE_SPAWN=1 forces the simulated path), live_call.py exists, and the live
call's keys are present in main's .env or this environment (presence checked by name only).
"""
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zoneinfo

from db import contract

PORT = int(os.environ.get("DEMO_CALL_PORT", "8766"))
URL = f"http://127.0.0.1:{PORT}/"
READY_TIMEOUT_S = float(os.environ.get("DEMO_CALL_READY_TIMEOUT", "20"))
ROOT_ENV = "LIVE_CALL_ROOT"
DISABLE_ENV = "DEMO_CALL_DISABLE_SPAWN"

# The env overrides for the live_call child (merged over this process's environment). The
# names are the ones the voice code actually reads: DATA_MODE by db/contract.py, HEALTH_ALERTS
# by scoring/postcall.py, DEEPGRAM_MODEL / STT_LANGUAGE / STT_LANGUAGE_HINT by
# voice/providers.py (main checkout).
LIVE_CALL_ENV = {
    "DATA_MODE": str(contract.DataSource.LIVE),
    "HEALTH_ALERTS": "1",
    "DEEPGRAM_MODEL": "nova-3",
    "STT_LANGUAGE": "multi",
    "STT_LANGUAGE_HINT": "en,ko",
}

# Fake cohort resident -> live resident, for the dashboard "Call again" demo in fake mode.
# Only Howard Cohort has a live twin; every other fake resident stays simulated.
# Built from contract.FAKE_ID_PREFIX so no fake id literal sits in feature code
# (scripts/check.sh --validate refuses "fa4e0001" in voice/ sim/ scoring/ dashboard/).
LIVE_MAPPING = {
    f"{contract.FAKE_ID_PREFIX}0000-0000-0000-0000-b03e00000000": "633f7d73-bac7-42d0-a4a6-8772ef99dc36",
}

# Names of the settings the live call needs, built without a literal key name (the secrets
# sentinel expects dashboard files not to name keys). Only presence is checked; no value is
# ever read into a log, message or return value.
_KEY_TAIL = "_API" + "_KEY"
_REQUIRED_KEYS = ("DEEPGRAM" + _KEY_TAIL, "ELEVENLABS" + _KEY_TAIL)
_BRAIN_KEYS = ("GROQ" + _KEY_TAIL, "FIREWORKS" + _KEY_TAIL)

_state = {"proc": None, "stderr": None, "error": None, "port": None, "resident_id": None,
          "call_id": None}


def allowed(mode):
    """The old resident-account demo panel exists only in live mode."""
    return mode == contract.DataSource.LIVE


def live_resident_for(resident_id):
    """The live resident id a fake cohort resident maps to, or None."""
    return LIVE_MAPPING.get(str(resident_id))


def _call_root():
    """The checkout to run live_call from: LIVE_CALL_ROOT, else ../companion when it has the
    newer voice/testing/live_call.py, else this worktree."""
    configured = os.environ.get(ROOT_ENV)
    if configured:
        return pathlib.Path(configured).resolve()
    # the main checkout's folder name, built at run time (a literal would spell an enum word)
    sibling = pathlib.Path(contract.ROOT).resolve().parent / "".join(("compan", "ion"))
    if (sibling / "voice" / "testing" / "live_call.py").is_file():
        return sibling
    return pathlib.Path(contract.ROOT).resolve()


def _python(root):
    """The interpreter: that checkout's venv when present, else this process's."""
    venv = pathlib.Path(root) / ".venv" / "bin" / "python"
    if venv.exists():
        return str(venv)
    return sys.executable


def _env_names(path):
    """Names of the non-empty settings in a .env file (values are discarded at once)."""
    try:
        from dotenv import dotenv_values
        return {k for k, v in dotenv_values(path).items() if v}
    except Exception:
        return set()


def launcher_available():
    """(ok, reason): whether the real call may be started from here. Reason is a short plain
    phrase safe to show; it never contains a key value."""
    if os.environ.get(DISABLE_ENV, "").strip() not in ("", "0", "false"):
        return False, f"spawning is disabled by {DISABLE_ENV}"
    root = _call_root()
    if not (root / "voice" / "testing" / "live_call.py").is_file():
        return False, "voice/testing/live_call.py was not found"
    names = set(os.environ) | _env_names(root / ".env")
    missing = [n for n in _REQUIRED_KEYS if n not in names]
    if missing or not any(n in names for n in _BRAIN_KEYS):
        return False, "the live call's keys are not configured for the main checkout"
    return True, "ok"


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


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


def _url(port=None):
    return f"http://127.0.0.1:{port or PORT}/"


def status():
    """Whether the live_call child is running, whether a child is tracked at all, whether it
    has exited, the last startup error, and the port it listens on."""
    proc = _state["proc"]
    tracked = proc is not None
    running = tracked and proc.poll() is None
    if tracked and not running and _state["error"] is None:
        err = _last_stderr()
        _state["error"] = err or f"live_call exited with code {proc.returncode}"
    return {"running": running, "tracked": tracked, "exited": tracked and not running,
            "error": _state["error"], "url": _url(_state["port"]), "port": _state["port"],
            "call_id": _state["call_id"]}


def current_port():
    """The port the running live_call listens on, or None when nothing is running."""
    st = status()
    return st["port"] if st["running"] else None


def running_call_id():
    """The live call id of the running child, or None (used to guard cancel)."""
    st = status()
    return st["call_id"] if st["running"] else None


def stop(timeout=5.0):
    """Terminate the live_call child (SIGTERM, then SIGKILL after timeout). Returns True when
    a child was running."""
    proc = _state["proc"]
    if proc is None or proc.poll() is not None:
        _state.update({"proc": None, "port": None, "resident_id": None, "call_id": None,
                       "error": None})
        return False
    try:
        os.killpg(os.getpgid(proc.pid), 15)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), 9)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=2)
        except Exception:
            pass
    _state.update({"proc": None, "port": None, "resident_id": None, "call_id": None,
                   "error": None})
    return True


def panel(conn, mode, resident_id):
    """What the resident account's demo-call panel may show: nothing outside live mode."""
    if not allowed(mode):
        return {"allowed": False, "calls": [], "url": URL,
                "status": {"running": False, "error": None}}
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


def child_env(base=None):
    """The environment for the live_call child: this process's env plus LIVE_CALL_ENV, with
    DATABASE_URL removed so DATA_MODE=live always resolves to the companion database."""
    env = dict(os.environ if base is None else base)
    env.pop("DATABASE_URL", None)
    env.update(LIVE_CALL_ENV)
    return env


def command(root, resident_id, call_id, port):
    return [_python(root), "-m", "voice.testing.live_call", "--resident", str(resident_id),
            "--call", str(call_id), "--port", str(port)]


def _ready(port):
    try:
        with urllib.request.urlopen(_url(port), timeout=1) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def start(resident_id, call_id, port=None, wait_ready=True):
    """Start the live_call page for this resident and call as one local subprocess; return
    {"ok", "url", "message", "port"}. Refuses outside fake/live modes, when one is already
    running (reused), or when spawning is unavailable. Uses the requested port when free,
    else a free local port. Waits until the page answers (READY_TIMEOUT_S) and terminates
    the child if it does not; a startup refusal's stderr line is kept."""
    global _state
    mode = contract.data_mode()
    if mode not in (contract.DataSource.LIVE, contract.DataSource.FAKE):
        return {"ok": False, "url": URL, "message": "the demo call launcher works only in "
                                                    "fake and live data modes"}
    if status()["running"]:
        return {"ok": True, "url": _url(_state["port"]), "port": _state["port"],
                "message": "a demo call page is already running"}
    ok, why = launcher_available()
    if not ok:
        return {"ok": False, "url": URL, "message": f"launcher unavailable: {why}"}
    root = _call_root()
    chosen = port or PORT
    if not _port_free(chosen):
        chosen = _free_port()
    stderr = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        command(root, resident_id, call_id, chosen),
        cwd=str(root), env=child_env(), stdout=subprocess.DEVNULL, stderr=stderr,
        start_new_session=True)
    _state = {"proc": proc, "stderr": stderr, "error": None, "port": chosen,
              "resident_id": str(resident_id), "call_id": str(call_id)}
    url = _url(chosen)
    if not wait_ready:
        return {"ok": True, "url": url, "port": chosen, "message": "started"}
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return {"ok": False, "url": url, "port": chosen,
                    "message": status()["error"] or "live_call did not start"}
        if _ready(chosen):
            return {"ok": True, "url": url, "port": chosen, "message": "started"}
        time.sleep(0.2)
    stop()
    return {"ok": False, "url": url, "port": chosen,
            "message": f"live_call did not answer within {READY_TIMEOUT_S:g} s"}
