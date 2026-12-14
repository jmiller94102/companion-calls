"""B1: a persona and one simulated day, on local Ollama at temperature 0 with SIM_SEED=7.

Runs the real entry point (python -m sim.run) in its own process against this folder's fake
database, which is rebuilt before and after. Ollama is reached through a recording proxy, so
the requests themselves prove the model, temperature and seed.
"""
import hashlib
import json
import os
import random
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from db import contract

OLLAMA = "http://127.0.0.1:11434"
MODEL = "llama3.1:8b"
WRITES = {"residents", "sim_runs", "calls", "turns", "director_moves", "resident_ratings"}
CARD_KEYS = {"name", "age", "history", "family", "friends", "favorite_story", "hearing_problem",
             "habits", "decline"}


class Proxy(BaseHTTPRequestHandler):
    seen = []

    def _forward(self, body):
        req = urllib.request.Request(OLLAMA + self.path, data=body, method=self.command,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.seen.append((self.path, json.loads(body)))
        self._forward(body)

    def do_GET(self):
        self._forward(None)

    def log_message(self, *args):
        pass


def env_with(**extra):
    env = dict(os.environ, DATA_MODE="fake", SIM_SEED="7", OLLAMA_URL=OLLAMA)
    env.pop("DATABASE_URL", None)
    env.update(extra)
    return env


def reset_db():
    subprocess.run([sys.executable, "scripts/seed.py", "--reset"], cwd=contract.ROOT,
                   env=env_with(), check=True, capture_output=True, timeout=120)


def sim(**extra):
    return subprocess.run([sys.executable, "-m", "sim.run", "--days", "1"], cwd=contract.ROOT,
                          env=env_with(**extra), capture_output=True, text=True, timeout=1500)


def db():
    return contract.connect(contract.db_url(os.environ["FAKE_DB"]))


def snapshot():
    """Every row of every table, so a write anywhere shows."""
    with db() as c:
        return {t: {json.dumps(r, sort_keys=True, default=str)
                    for r in c.execute(f"select * from {t}").fetchall()} for t in contract.TABLES}


def run_once(**extra):
    before = snapshot()
    done = sim(**extra)
    after = snapshot()
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-4000:]
    new = {t: [json.loads(r) for r in after[t] - before[t]] for t in contract.TABLES}
    gone = {t for t in contract.TABLES if before[t] - after[t]}
    new["turns"].sort(key=lambda r: r["turn_no"])
    new["director_moves"].sort(key=lambda r: r["turn_no"])
    return {"new": new, "gone": gone, "stdout": done.stdout}


def transcript_hash(run):
    lines = [[t["turn_no"], t["speaker"], t["text"]] for t in run["new"]["turns"]]
    assert lines, "no transcript was saved"
    return hashlib.sha256(json.dumps(lines).encode()).hexdigest()


@pytest.fixture(scope="module")
def runs():
    assert os.environ.get("FAKE_DB", "").startswith("companion_fake"), "FAKE_DB must be a fake db"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proxy = f"http://127.0.0.1:{server.server_port}"
    reset_db()
    try:
        first = run_once(OLLAMA_URL=proxy)
        requests = list(Proxy.seen)
        yield {"first": first, "requests": requests, "second": run_once(),
               "other_seed": run_once(SIM_SEED="8")}
    finally:
        server.shutdown()
        reset_db()


def test_exactly_one_call_and_only_b_sim_tables(runs):
    new = runs["first"]["new"]
    assert len(new["calls"]) == 1
    assert len(new["sim_runs"]) == 1
    assert len(new["residents"]) == 1
    assert {t for t, r in new.items() if r} == WRITES
    # nothing that existed was changed or removed
    assert runs["first"]["gone"] == set()


def test_startup_line_comes_first(runs):
    first_line = runs["first"]["stdout"].splitlines()[0]
    assert first_line.startswith(f"DATA_MODE=fake db={os.environ['FAKE_DB']} rows: ")


def test_call_run_and_resident_rows(runs):
    new = runs["first"]["new"]
    call, run, resident = new["calls"][0], new["sim_runs"][0], new["residents"][0]
    assert call["resident_id"] == resident["id"] == run["resident_id"]
    assert call["sim_run_id"] == run["id"]
    assert (call["sim_day"], call["status"], call["end_reason"]) == (1, "completed", "goodbye")
    assert call["data_source"] == "fake"
    assert (run["status"], run["seed"], run["days"], run["model"]) == ("done", 7, 1,
                                                                     f"ollama/{MODEL}")
    assert resident["is_simulated"] is True
    assert resident["data_source"] == "fake"
    assert resident["last_name"] == "Test Resident"
    assert resident["id"].startswith("fa4e") and call["id"].startswith("fa4e")
    last_ms = new["turns"][-1]["ended_ms"]
    assert call["duration_s"] == round(last_ms / 1000) > 0
    assert call["started_at"] < call["ended_at"]


def test_at_least_six_turns_in_the_contract_shape(runs):
    turns = runs["first"]["new"]["turns"]
    assert len(turns) >= 6
    assert [t["turn_no"] for t in turns] == list(range(1, len(turns) + 1))
    speakers = [t["speaker"] for t in turns]
    assert speakers.count("resident") >= 3 and speakers.count("companion") >= 3
    assert speakers[0] == "companion"
    assert all(t["call_id"] == runs["first"]["new"]["calls"][0]["id"] for t in turns)
    assert all(t["text"].strip() for t in turns)
    previous_end = 0
    for t in turns:
        assert previous_end <= t["started_ms"] < t["ended_ms"]
        previous_end = t["ended_ms"]
        if t["speaker"] == "resident":
            words = [contract.Word.model_validate(w) for w in t["words"]]
            assert [w.word for w in words] == t["text"].split()
            edges = [e for w in words for e in (w.start_ms, w.end_ms)]
            assert edges == sorted(edges)
            assert t["started_ms"] == edges[0] and t["ended_ms"] == edges[-1]


def test_a_director_move_on_every_companion_turn(runs):
    new = runs["first"]["new"]
    companion = [t["turn_no"] for t in new["turns"] if t["speaker"] == "companion"]
    assert [m["turn_no"] for m in new["director_moves"]] == companion
    assert {m["move"] for m in new["director_moves"]} <= set(contract.Move)


def test_private_rating_is_1_to_5_with_a_why(runs):
    ratings = runs["first"]["new"]["resident_ratings"]
    assert len(ratings) == 1
    rating = ratings[0]
    assert rating["source"] == "sim_private"
    assert rating["call_id"] == runs["first"]["new"]["calls"][0]["id"]
    for key in ("felt_heard", "enjoyed", "felt_pushed"):
        assert rating[key] in (1, 2, 3, 4, 5), key
    assert rating["why"].strip()


def test_every_model_request_is_local_temperature_0_with_the_seed(runs):
    calls = [(path, body) for path, body in runs["requests"]
             if path in ("/api/chat", "/api/generate")]
    chats = [body for path, body in calls if path == "/api/chat"]
    turns = runs["first"]["new"]["turns"]
    # one request per spoken turn and one for the rating: the lines are the model's, not canned
    assert len(chats) >= len(turns) + 1
    # the unload (empty prompt cache) comes before the first chat
    assert calls[0][0] == "/api/generate" and calls[0][1]["keep_alive"] == 0
    for _, body in calls:
        assert body["model"] == MODEL
        assert body["options"]["temperature"] == 0
        assert body["options"]["seed"] == 7


def test_same_seed_gives_the_same_transcript_hash(runs):
    assert transcript_hash(runs["first"]) == transcript_hash(runs["second"])
    first, second = (runs[k]["new"]["residents"][0] for k in ("first", "second"))
    assert first["sim_persona"] == second["sim_persona"]
    assert len(runs["second"]["new"]["calls"]) == 1


def test_another_seed_gives_another_day(runs):
    assert transcript_hash(runs["first"]) != transcript_hash(runs["other_seed"])
    assert runs["other_seed"]["new"]["sim_runs"][0]["seed"] == 8


def test_persona_comes_from_the_seed_alone(runs):
    from sim.persona import draw_persona
    random.seed(1)
    one = draw_persona(7)
    random.seed(2)
    two = draw_persona(7)
    assert one == two
    assert CARD_KEYS <= set(one)
    assert runs["first"]["new"]["residents"][0]["sim_persona"] == one
    assert len({json.dumps(draw_persona(s), sort_keys=True) for s in range(20)}) >= 18


def test_sim_mode_residents_have_ordinary_names():
    from sim.day import resident_row
    from sim.persona import draw_persona
    card = draw_persona(7)
    row = resident_row(card, contract.DataSource.SIM)
    assert row["is_simulated"] is True
    assert not str(row["id"]).startswith("fa4e")
    assert row["last_name"] and not row["last_name"].startswith("Test Resident")
    assert row["first_name"] == card["name"]


def test_wrong_data_mode_refuses_before_writing():
    before = snapshot()
    done = sim(DATA_MODE="sim", DATABASE_URL=contract.db_url(os.environ["FAKE_DB"]))
    assert done.returncode != 0
    assert "DataModeError" in done.stderr
    assert snapshot() == before


def test_no_model_means_no_completed_call():
    before = snapshot()
    done = sim(OLLAMA_URL="http://127.0.0.1:1")
    assert done.returncode != 0
    after = snapshot()
    new = {t: [json.loads(r) for r in after[t] - before[t]] for t in contract.TABLES}
    assert [c for c in new["calls"] if c["status"] == "completed"] == []
    assert new["turns"] == []
    assert [r["status"] for r in new["sim_runs"]] == ["failed"]
