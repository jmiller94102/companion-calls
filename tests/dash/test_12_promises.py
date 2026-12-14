"""Milestone 12 promises the audit found unguarded (docs/promises/12.md)."""
import http.server
import json
import os
import subprocess
import threading

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import seeded_url
from tests.dash.test_12_shell import head_sha, serve, stop


def doctor_against(health):
    """doctor.py, asking a stand-in app that answers /health with exactly this."""
    class Reply(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(health).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Reply)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        env = dict(os.environ, DATA_MODE="fake", PORT=str(server.server_port))
        return subprocess.run(["python3", "scripts/doctor.py", "--expect-sha", head_sha()],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    finally:
        server.shutdown()
        server.server_close()


def healthy():
    return {"git_sha": head_sha(), "data_mode": "fake",
            "schema_version": contract.SCHEMA_VERSION}


def test_doctor_passes_the_stand_in_when_all_is_right():
    seeded_url()
    r = doctor_against(healthy())
    assert r.returncode == 0 and "failed=0" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("field,value,complaint", [
    ("data_mode", "live", "FAIL app data_mode matches"),
    ("schema_version", 0, "FAIL app schema_version matches")])
def test_doctor_fails_an_app_that_differs(field, value, complaint):
    seeded_url()
    r = doctor_against(dict(healthy(), **{field: value}))
    assert r.returncode != 0 and "failed=1" in r.stdout and complaint in r.stdout, \
        r.stdout + r.stderr


def test_the_dashboard_listens_on_this_mac_only():
    seeded_url()
    base, env = serve("fake")
    try:
        r = subprocess.run(["lsof", "-nP", f"-iTCP:{env['PORT']}", "-sTCP:LISTEN", "-Fn"],
                           capture_output=True, text=True, timeout=30)
    finally:
        stop(env)
    listening = [line[1:] for line in r.stdout.splitlines() if line.startswith("n")]
    assert listening == [f"127.0.0.1:{env['PORT']}"], listening
