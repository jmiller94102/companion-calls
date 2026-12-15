"""Recorded model replies, so `make verify` runs offline (TEST-CHANGE 2026-12-14, "replay").

A small server stands where Ollama stands, so the code under test sends its requests over HTTP
as it always does. In REPLAY it answers each request with the reply recorded for exactly that
request. Anything else is an error: no recording, a request that differs, one more than was
recorded, or a recorded one that was never made. Nothing can connect to Ollama meanwhile.
The one exception is LOOKUP, litellm's own question about the model: it caches the answer, so how
often it asks is not up to the code under test. Its recorded answer serves any number of times.
In LIVE it passes requests to the local Ollama, and with RECORD_REPLIES=1 writes them down.
"""
import contextlib
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPLAY, LIVE = "replay", "live"
OLLAMA_PORT = 11434
OLLAMA = f"http://127.0.0.1:{OLLAMA_PORT}"
NOWHERE = "http://127.0.0.1:1"  # where a run that must not reach a model is pointed
LOOKUP = "/api/show"
# Left out of a recorded lookup: long, and the model file names a folder on this machine.
LOOKUP_DROPS = ("license", "licenses", "modelfile")
STALE = ("replay: no recorded reply for this request, so the recording is missing or stale "
         "(record again: RECORD_REPLIES=1 with the live tests)")

_blocking = [0]


def _refuse_ollama(event, args):
    if _blocking[0] and event == "socket.connect":
        address = args[1]
        if isinstance(address, tuple) and address[1] == OLLAMA_PORT:
            raise ConnectionRefusedError("replay: nothing may connect to Ollama")


sys.addaudithook(_refuse_ollama)


def block_ollama() -> None:
    _blocking[0] += 1


def sim_command(mode: str, *args: str) -> list[str]:
    """`python -m sim.run`; in replay, the same module in a process that cannot reach Ollama."""
    if mode == LIVE:
        return [sys.executable, "-m", "sim.run", *args]
    code = ("import runpy; from tests.sim import replay; replay.block_ollama(); "
            "runpy.run_module('sim.run', run_name='__main__', alter_sys=True)")
    return [sys.executable, "-c", code, *args]


def _key(method: str, path: str, body) -> str:
    return json.dumps([method, path, body], sort_keys=True)


class Stand:
    """One recording: `section` of the JSON file at `file`."""

    def __init__(self, mode: str, file, section: str):
        assert mode in (REPLAY, LIVE), mode
        self.mode, self.file, self.section = mode, file, section
        self.url = ""
        self.seen = []  # (path, body) of every POST
        self.misses = []
        self.made = []
        self.left = {}
        self.lookups = {}
        self.lock = threading.Lock()
        if mode == REPLAY:  # a missing file raises, so it can never pass
            saved = json.loads(file.read_text())
            for name, exchanges in saved.items():
                for one in exchanges:
                    key = _key(one["method"], one["path"], one["request"])
                    if one["path"] == LOOKUP:
                        self.lookups[key] = one["reply"]
                    elif name == section:
                        self.left.setdefault(key, []).append(one["reply"])

    def answer(self, method: str, path: str, data: bytes | None) -> tuple[int, bytes]:
        body = None if data is None else json.loads(data)
        with self.lock:
            if method == "POST":
                self.seen.append((path, body))
            if self.mode == REPLAY:
                key = _key(method, path, body)
                if key in self.lookups:
                    return 200, self.lookups[key].encode()
                replies = self.left.get(key)
                if replies:
                    return 200, replies.pop(0).encode()
                self.misses.append(f"{method} {path} {json.dumps(body)[:300]}")
                return 500, json.dumps({"error": STALE}).encode()
        request = urllib.request.Request(OLLAMA + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=600) as response:
            reply = response.read()
        kept = reply.decode()
        if path == LOOKUP:
            kept = json.dumps({k: v for k, v in json.loads(kept).items() if k not in LOOKUP_DROPS})
        with self.lock:
            self.made.append({"method": method, "path": path, "request": body, "reply": kept})
        return 200, reply

    def finish(self) -> None:
        """Fail on any request that was not recorded and any recorded one that was not made."""
        if self.mode == LIVE:
            if os.environ.get("RECORD_REPLIES") == "1":
                self.save()
            return
        assert self.misses == [], f"{STALE}: {self.file.name} [{self.section}] {self.misses}"
        unused = [key[:300] for key, replies in self.left.items() for _ in replies]
        assert unused == [], f"replay: {self.file.name} [{self.section}] is stale, never asked: {unused}"

    def save(self) -> None:
        self.file.parent.mkdir(exist_ok=True)
        saved = json.loads(self.file.read_text()) if self.file.exists() else {}
        saved[self.section] = self.made
        self.file.write_text(json.dumps(saved, indent=1, sort_keys=True) + "\n")


@contextlib.contextmanager
def stand(mode: str, file, section: str = "run"):
    """A running Stand. In REPLAY this process cannot connect to Ollama while it is open."""
    model = Stand(mode, file, section)

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, data):
            status, reply = model.answer(self.command, self.path, data)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def do_POST(self):
            self._reply(self.rfile.read(int(self.headers["Content-Length"])))

        def do_GET(self):
            self._reply(None)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    model.url = f"http://127.0.0.1:{server.server_port}"
    if mode == REPLAY:
        block_ollama()
    try:
        yield model
    finally:
        if mode == REPLAY:
            _blocking[0] -= 1
        server.shutdown()
        server.server_close()
