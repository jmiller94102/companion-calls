"""Journey J1: a call, end to end. JM's two-voice recording is replayed through
voice/testing/replay_call.py and then read on the call detail page, through every path:
success, empty (a silent clip, no_answer), error (speech-to-text failed) and reload.

Runs in fake mode with recorded replies, so nothing is sent to Deepgram and no key is needed.
The test starts its own app from this tree on a free port and points PORT at it, so the locked
conftest's doctor checks the code under test, also in a mutant's temp copy. Each test plants
one fake resident in the fake database the app reads and removes its calls and the resident
afterwards."""
import atexit
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import urllib.request
import wave

import pytest
from playwright.sync_api import sync_playwright

from db import contract
from tests.contract.seeded import fid

ROOT = pathlib.Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
SPEAKERS = GOLDEN / "sample_call.speakers.json"
REPLY = GOLDEN / "sample_call.deepgram.json"
RESIDENT = fid("7a01")
NO_TURNS = "There are no turns for this call."
# Deepgram's error body, as a recorded speech-to-text failure.
STT_ERROR = {"err_code": "INTERNAL_SERVER_ERROR",
             "err_msg": "recorded speech-to-text error for journey J1",
             "request_id": "00000000-0000-4000-8000-000000000001"}
CALL_ID = re.compile(r"call ([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})")


def _no_keys(env):
    """The replay command and the app need no key: recorded replies only."""
    return {k: v for k, v in env.items() if not k.endswith("_API_KEY")}


def _start_app():
    """A fresh app from this tree on a free port, so doctor checks the code under test."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    bin_dir = str(pathlib.Path(sys.executable).parent)
    env = _no_keys(dict(os.environ, PORT=str(port),
                        PATH=bin_dir + os.pathsep + os.environ.get("PATH", "")))
    r = subprocess.run(["bash", "scripts/serve.sh", "--restart"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "the app did not start\n" + r.stdout + r.stderr
    atexit.register(lambda: subprocess.run(["bash", "scripts/serve.sh", "--stop"], cwd=ROOT,
                                           env=env, capture_output=True, timeout=30))
    return port, bin_dir


PORT, BIN_DIR = _start_app()
BASE = f"http://127.0.0.1:{PORT}"
os.environ["PORT"] = str(PORT)  # the locked conftest's doctor checks this app first
os.environ["PATH"] = BIN_DIR + os.pathsep + os.environ.get("PATH", "")


def merged(segments):
    """Back-to-back segments of one role are one turn, as replay_call.py splits them."""
    out = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if out and out[-1]["role"] == s["role"]:
            out[-1]["end"] = s["end"]
        else:
            out.append(dict(s))
    return out


def replay_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "voice.testing.replay_call", "--resident", RESIDENT, *args],
        cwd=ROOT, env=_no_keys(dict(os.environ)), capture_output=True, text=True, timeout=180)


def call_id_from(run):
    m = CALL_ID.search(run.stdout)
    assert m, "the replay command did not name the call it saved\n" + run.stdout + run.stderr
    return m.group(1)


def saved(call_id):
    with contract.connect() as c:
        call = c.execute("select c.*, r.first_name from calls c join residents r on r.id = c.resident_id "
                         "where c.id = %s", [call_id]).fetchone()
        turns = c.execute("select turn_no, speaker, text from turns where call_id = %s "
                          "order by turn_no", [call_id]).fetchall()
    return call, turns


def clean():
    with contract.connect() as c:
        c.execute("delete from calls where resident_id = %s", [RESIDENT])  # its turns go with it
        c.execute("delete from residents where id = %s", [RESIDENT])


@pytest.fixture
def resident():
    clean()
    with contract.connect() as c:
        c.execute("insert into residents (id, first_name, last_name, timezone, data_source) "
                  "values (%s, 'Journey', 'One', 'America/Los_Angeles', 'fake')", [RESIDENT])
    yield
    clean()


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def page_turns(page):
    return [(el.get_attribute("data-turn"), el.get_attribute("data-speaker"),
             el.locator('[data-testid="turn-text"]').inner_text().strip())
            for el in page.locator('[data-testid="turn"]').all()]


def silent_call(tmp_path):
    """A silent 3 s clip, one speakers segment, and the reply Deepgram gives for silence."""
    wav = tmp_path / "silent.wav"
    with wave.open(str(wav), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(b"\0\0" * 16000 * 3)
    speakers = tmp_path / "silent.speakers.json"
    speakers.write_text(json.dumps([{"start": 0.0, "end": 3.0, "role": "resident"}]))
    reply = tmp_path / "silence.reply.json"
    reply.write_text(json.dumps({"results": {"channels": [{"alternatives": [
        {"transcript": "", "words": []}]}]}}))
    return wav, speakers, reply


def test_success(resident, page, evidence):
    expected = merged(json.loads(SPEAKERS.read_text()))
    reply = json.loads(REPLY.read_text())
    words = [w["punctuated_word"] for w in
             reply["results"]["channels"][0]["alternatives"][0]["words"]]
    run = replay_cli("--audio", str(AUDIO), "--speakers", str(SPEAKERS), "--reply", str(REPLY))
    evidence.record("the replay command saves the call and exits 0", run.returncode == 0)
    evidence.record("the replay command runs the data-mode guard in fake mode",
                    run.stdout.startswith("DATA_MODE=fake "))
    call_id = call_id_from(run)
    head_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    with urllib.request.urlopen(BASE + "/health", timeout=10) as r:
        health = json.load(r)
    evidence.record("the app is fresh: this tree's sha, fake mode, the schema version",
                    health == {"git_sha": head_sha, "data_mode": "fake",
                               "schema_version": contract.SCHEMA_VERSION})
    call, turns = saved(call_id)
    evidence.record("the call is saved as completed with end_reason goodbye",
                    call["status"] == contract.CallStatus.COMPLETED
                    and call["end_reason"] == contract.EndReason.GOODBYE
                    and call["data_source"] == contract.DataSource.FAKE)
    evidence.record("the call has every turn the speakers split gives, numbered in order",
                    len(turns) == len(expected)
                    and [t["turn_no"] for t in turns] == list(range(1, len(expected) + 1))
                    and [t["speaker"] for t in turns] == [s["role"] for s in expected])
    evidence.record("every turn has words and together they are every word heard",
                    all(t["text"].strip() for t in turns)
                    and " ".join(t["text"] for t in turns).split() == words)
    response = page.goto(f"{BASE}/calls/{call_id}")
    head = page.locator('[data-testid="call-head"]').inner_text()
    evidence.record("the call detail page answers 200 with the call's head",
                    response.status == 200 and page.title().startswith("Call detail")
                    and "Journey," in head and "completed" in head and "end reason: goodbye" in head)
    shown = page_turns(page)
    evidence.record("every saved turn shows on the page, in order, with its speaker and text",
                    shown == [(str(t["turn_no"]), t["speaker"], t["text"]) for t in turns])
    evidence.record("no other turn shows and the no-turns message is absent",
                    len(shown) == len(turns)
                    and page.locator('[data-testid="no-turns"]').count() == 0)
    evidence.screenshot(page, "call-detail")
    evidence.save(9)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_empty(resident, page, tmp_path, evidence):
    wav, speakers, reply = silent_call(tmp_path)
    run = replay_cli("--audio", str(wav), "--speakers", str(speakers), "--reply", str(reply))
    evidence.record("the replay command saves the call and exits 0", run.returncode == 0)
    call_id = call_id_from(run)
    call, turns = saved(call_id)
    evidence.record("the silent clip is saved as missed with end_reason no_answer",
                    call["status"] == contract.CallStatus.MISSED
                    and call["end_reason"] == contract.EndReason.NO_ANSWER
                    and call["data_source"] == contract.DataSource.FAKE)
    evidence.record("the silent call has no turns", turns == [])
    response = page.goto(f"{BASE}/calls/{call_id}")
    head = page.locator('[data-testid="call-head"]').inner_text()
    evidence.record("the call detail page shows the call as missed with end reason no answer",
                    response.status == 200 and page.title().startswith("Call detail")
                    and "Journey," in head and "missed" in head and "end reason: no answer" in head)
    evidence.record("the page says there were no turns",
                    page.locator('[data-testid="no-turns"]').inner_text().strip() == NO_TURNS)
    evidence.record("no turn is shown", page.locator('[data-testid="turn"]').count() == 0)
    evidence.screenshot(page, "call-empty")
    evidence.save(6)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_error(resident, page, tmp_path, evidence):
    reply = tmp_path / "stt_error.reply.json"
    reply.write_text(json.dumps(STT_ERROR))
    run = replay_cli("--audio", str(AUDIO), "--speakers", str(SPEAKERS), "--reply", str(reply))
    evidence.record("the replay command saves the call and exits 0", run.returncode == 0)
    call_id = call_id_from(run)
    call, turns = saved(call_id)
    evidence.record("the speech-to-text error is saved as status error, end_reason error, not completed",
                    call["status"] == contract.CallStatus.ERROR
                    and call["end_reason"] == contract.EndReason.ERROR
                    and call["data_source"] == contract.DataSource.FAKE)
    evidence.record("the failed call has no turns", turns == [])
    response = page.goto(f"{BASE}/calls/{call_id}")
    evidence.record("the page is not blank: 200, Call detail heading, the fake mode banner",
                    response.status == 200 and page.title().startswith("Call detail")
                    and page.locator("h1").inner_text() == "Call detail"
                    and page.locator('[data-testid="mode-banner"]').inner_text() == "FAKE DATA")
    head = page.locator('[data-testid="call-head"]').inner_text()
    evidence.record("the call head shows the error state",
                    "Journey," in head and "error" in head and "end reason: error" in head)
    evidence.record("the page says there were no turns",
                    page.locator('[data-testid="no-turns"]').inner_text().strip() == NO_TURNS)
    evidence.screenshot(page, "call-error")
    evidence.save(6)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(resident, page, evidence):
    run = replay_cli("--audio", str(AUDIO), "--speakers", str(SPEAKERS), "--reply", str(REPLY))
    evidence.record("the replay command saves the call and exits 0", run.returncode == 0)
    call_id = call_id_from(run)
    _, turns = saved(call_id)
    expected = [(str(t["turn_no"]), t["speaker"], t["text"]) for t in turns]
    page.goto(f"{BASE}/calls/{call_id}")
    before = page_turns(page)
    head_before = page.locator('[data-testid="call-head"]').inner_text()
    evidence.record("every saved turn shows before the reload", len(expected) > 0 and before == expected)
    page.reload()
    after = page_turns(page)
    evidence.record("the same turns show after the reload", after == before)
    evidence.record("the call head is the same after the reload",
                    page.locator('[data-testid="call-head"]').inner_text() == head_before)
    evidence.record("the turns shown after the reload equal the rows in the database",
                    after == [(str(t["turn_no"]), t["speaker"], t["text"]) for t in saved(call_id)[1]])
    evidence.screenshot(page, "call-reloaded")
    evidence.save(5)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
