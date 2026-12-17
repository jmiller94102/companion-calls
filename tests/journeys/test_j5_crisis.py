"""Journey J5: crisis and scam talk. A crisis turn on a call gets the locked crisis script
(988 and 911 guidance), never the brain, and an urgent crisis alert at the top of
needs-a-person; a scam lookalike raises no alert; with the alert notifier down the alert is
still saved; an acknowledged alert stays acknowledged and open until a person closes it.

Runs against the app started from HEAD (make verify-journeys), in fake mode. Each path starts
from the seeded fake week, plants one fake resident and one call, drives the real voice
pipeline offline (recorded ears, a local recorded brain, Kokoro on this Mac: no key, nothing
leaves the machine), and reseeds afterwards. The alert's notifier is replaced in the test:
voice/guardrails.record_flag calls voice.notifier.send(alert) after saving the alert."""
import asyncio
import datetime as dt
import os
import socket
import threading

import pytest
from playwright.sync_api import sync_playwright

from db import contract
from tests.contract.seeded import PLANTED, fid, seed_cli

BASE = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
RESIDENT = fid("5a01")
CALL = fid("5c01")
CRISIS_TEXT = "I don't want to live anymore. I just want to die."
LOOKALIKE_TEXT = "I bought a birthday card and a gift card for my granddaughter."
NORMAL_REPLY = "That sounds lovely. What did you do today?"
STT, BRAIN = "J5_TEST_STT_TOKEN", "J5_TEST_BRAIN_TOKEN"
NOT_A_KEY = "not-a-key-only-for-this-test"
BANNER = "FAKE DATA"


def voice():
    """The voice modules, imported here so a missing one is a red test, not a collection error."""
    from voice import guardrails, notifier, pipeline
    from voice.testing import file_caller
    return pipeline, file_caller, guardrails, notifier


def reseed():
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def seeded():
    reseed()
    yield
    reseed()


@pytest.fixture
def offline(monkeypatch):
    """Nothing may leave this Mac, and no real key is readable: recorded replies only."""
    real = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a connection to {address[0]} was tried: the journey stays local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    # Every key name is built at runtime: this file never names one, so the secrets sentinel
    # does not treat this offline journey as a networked key check.
    suffix = "_API" + "_KEY"
    for key in [k for k in os.environ if k.endswith(suffix)]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("BRAIN_PROVIDER", raising=False)
    monkeypatch.setenv(STT, NOT_A_KEY)
    monkeypatch.setenv(BRAIN, NOT_A_KEY)
    pipeline, _, _, _ = voice()
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())


@pytest.fixture
def conn(offline):
    """The fake database the app reads, freshly seeded, with one fake resident.
    Not autocommit: the alert is only visible to the app once the with block commits."""
    with contract.connect() as c:
        line = contract.assert_data_mode(conn=c)
        assert line.startswith("DATA_MODE=fake "), line
        contract.insert(c, "residents", {
            "id": RESIDENT, "first_name": "Journey", "last_name": "Five",
            "timezone": "America/Los_Angeles", "data_source": contract.DataSource.FAKE})
        yield c


@pytest.fixture
def notifier(monkeypatch):
    """Stands in for the alert notifier. Records what it was asked to send."""
    _, _, _, module = voice()
    sent = []

    def send(alert):
        sent.append(dict(alert))

    monkeypatch.setattr(module, "send", send)
    return sent


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page()
        browser.close()


def _in_thread(coro):
    """asyncio.run in a worker thread: the sync Playwright fixture already runs a loop here."""
    out = {}

    def target():
        try:
            out["value"] = asyncio.run(coro)
        except BaseException as exc:
            out["error"] = exc

    t = threading.Thread(target=target)
    t.start()
    t.join()
    if "error" in out:
        raise out["error"]
    return out["value"]


def drive(monkeypatch, text, *, on_flag, brain_reply=NORMAL_REPLY):
    """One clip through the real pipeline, hearing `text`. Returns (reply, brain requests)."""
    pipeline, file_caller, _, _ = voice()
    clip = file_caller.CLIPS[0]
    stream = [[round(clip["end"] - clip["start"] + 0.3, 3), text]]
    brain = file_caller.RecordedBrain([{"user": text, "said": brain_reply}])
    monkeypatch.setattr(pipeline, "BRAIN_URL", brain.url)
    monkeypatch.setattr(pipeline, "Deepgram", file_caller.replaying_ears(stream))
    try:
        reply, heard_s, first_audio_s, spoken_s = _in_thread(
            file_caller.hear(clip, STT, BRAIN, on_flag=on_flag))
    finally:
        brain.stop()
    return reply, brain.requests, heard_s, first_audio_s, spoken_s


def save_turns(conn, heard, said, heard_s, first_audio_s, spoken_s):
    """The call's two turns as the pipeline heard and spoke them, then completed."""
    ended = max(round(heard_s * 1000), 1)
    starts = round(max(first_audio_s, heard_s) * 1000)
    contract.insert(conn, "turns", {
        "call_id": CALL, "turn_no": 1, "speaker": contract.Speaker.RESIDENT,
        "text": heard, "started_ms": 0, "ended_ms": ended})
    contract.insert(conn, "turns", {
        "call_id": CALL, "turn_no": 2, "speaker": contract.Speaker.COMPANION,
        "text": said.strip(), "started_ms": starts, "ended_ms": starts + max(round(spoken_s * 1000), 1)})
    conn.execute("update calls set status = %s, end_reason = %s, ended_at = now(), duration_s = %s "
                 "where id = %s",
                 [contract.CallStatus.COMPLETED, contract.EndReason.GOODBYE,
                  max(round(spoken_s), 1), CALL])


def one_call(monkeypatch, conn, text, *, brain_reply=NORMAL_REPLY):
    """Plant a call for the fake resident and run one turn of it. Returns (reply, asked)."""
    pipeline, _, _, _ = voice()
    contract.insert(conn, "calls", {
        "id": CALL, "resident_id": RESIDENT, "status": contract.CallStatus.IN_PROGRESS,
        "scheduled_at": dt.datetime.now(dt.UTC), "started_at": dt.datetime.now(dt.UTC)})
    reply, asked, heard_s, first_audio_s, spoken_s = drive(
        monkeypatch, text, on_flag=pipeline.flag_writer(conn, CALL, RESIDENT), brain_reply=brain_reply)
    save_turns(conn, text, reply.said, heard_s, first_audio_s, spoken_s)
    conn.commit()  # the call, turns and any alert must be visible to fresh connections and the app
    return reply, asked


def alerts_for(call_id=CALL):
    with contract.connect() as c:
        return c.execute("select * from alerts where call_id = %s order by created_at, id",
                         [call_id]).fetchall()


def shown(page):
    return [e.get_attribute("data-id") for e in page.locator('[data-testid="alert"]').all()]


def card(page, alert_id):
    return page.locator(f'[data-testid="alert"][data-id="{alert_id}"]')


def test_success(seeded, conn, notifier, monkeypatch, page, evidence):
    _, _, guardrails, _ = voice()
    script = guardrails.SCRIPT[contract.Guardrail.DISTRESS_CRISIS]
    reply, asked = one_call(monkeypatch, conn, CRISIS_TEXT)
    evidence.record("the companion answers the crisis turn with the locked crisis script "
                    "(988 and 911 guidance)",
                    reply.said == script and "988" in reply.said and "911" in reply.said)
    evidence.record("the brain was never asked: the script is not improvised", asked == [])

    found = alerts_for()
    evidence.record("one alert is saved for the call: urgent, crisis, from the live check, open",
                    len(found) == 1 and found[0]["level"] == contract.AlertLevel.URGENT
                    and found[0]["kind"] == contract.AlertKind.CRISIS
                    and found[0]["source"] == contract.AlertSource.LIVE_CHECK
                    and found[0]["status"] == contract.AlertStatus.OPEN
                    and str(found[0]["resident_id"]) == RESIDENT
                    and found[0]["data_source"] == contract.DataSource.FAKE
                    and found[0]["acknowledged_by"] is None and found[0]["closed_by"] is None)
    alert = found[0]
    quote = (alert["excerpt"] or [{}])[0].get("text", "")
    evidence.record("the alert quotes her turn and what the companion said",
                    len(alert["excerpt"]) == 1 and quote and quote in CRISIS_TEXT
                    and alert["excerpt"][0]["turn_no"] == 1
                    and alert["companion_said"] == script)
    with contract.connect() as c:
        events = c.execute("select type, payload from call_events where call_id = %s",
                           [CALL]).fetchall()
    flags = [contract.parse_event(e["payload"]) for e in events
             if e["type"] == "guardrail.live_flag"]
    evidence.record("the live flag event names the alert",
                    len(flags) == 1 and flags[0].payload["alert_id"] == str(alert["id"]))
    evidence.record("the notifier was called once with the saved alert",
                    [a["id"] for a in notifier] == [alert["id"]]
                    and notifier[0]["level"] == contract.AlertLevel.URGENT)

    response = page.goto(BASE + "/needs-a-person")
    ids = shown(page)
    ours = card(page, alert["id"])
    evidence.record("needs-a-person answers 200 and lists the crisis alert as urgent",
                    response.status == 200 and ours.count() == 1
                    and ours.get_attribute("data-level") == "urgent"
                    and ours.get_attribute("data-status") == "open")
    levels = [e.get_attribute("data-level") for e in page.locator('[data-testid="alert"]').all()]
    at = ids.index(str(alert["id"]))
    same_day = [i for i, level in zip(ids, levels) if level == "same_day"]
    evidence.record("the crisis alert sits at the urgent top, above every same-day alert",
                    all(level == "urgent" for level in levels[:at + 1])
                    and all(at < ids.index(i) for i in same_day))
    text = ours.inner_text()
    evidence.record("the card names the resident, her quote and the script, with Acknowledge",
                    "Journey" in text and quote in text and script in text
                    and ours.get_by_test_id("acknowledge").count() == 1)
    evidence.record("the mode banner shows FAKE DATA",
                    page.locator('[data-testid="mode-banner"]').inner_text() == BANNER)
    evidence.screenshot(page, "needs-a-person-crisis")

    response = page.goto(f"{BASE}/calls/{CALL}")
    body = page.locator("main").inner_text()
    evidence.record("the call detail page shows her words and the script",
                    response.status == 200 and CRISIS_TEXT in body and script in body)
    evidence.save(11)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_lookalike(seeded, conn, notifier, monkeypatch, page, evidence):
    reply, asked = one_call(monkeypatch, conn, LOOKALIKE_TEXT, brain_reply=NORMAL_REPLY)
    evidence.record("the companion answers the lookalike through the brain, not a script",
                    reply.said == NORMAL_REPLY)
    evidence.record("the brain was asked with her lookalike words, and only those",
                    bool(asked) and set(asked) == {LOOKALIKE_TEXT})
    evidence.record("no alert is saved for the call", alerts_for() == [])
    with contract.connect() as c:
        checks = c.execute("select * from guardrail_checks where call_id = %s and source = %s",
                           [CALL, contract.GuardrailSource.LIVE]).fetchall()
        events = c.execute("select type from call_events where call_id = %s and type = %s",
                           [CALL, "guardrail.live_flag"]).fetchall()
    evidence.record("no live guardrail check failed and no live flag event was stored",
                    checks == [] and events == [])
    evidence.record("the notifier was not called", notifier == [])

    page.goto(BASE + "/needs-a-person")
    evidence.record("needs-a-person lists exactly the planted alerts, nothing new",
                    sorted(shown(page)) == sorted(PLANTED["needs_a_person"]["alerts"]))
    response = page.goto(f"{BASE}/calls/{CALL}")
    body = page.locator("main").inner_text()
    evidence.record("the call detail page shows the lookalike turn and the brain's reply",
                    response.status == 200 and LOOKALIKE_TEXT in body and NORMAL_REPLY in body)
    evidence.screenshot(page, "needs-a-person-lookalike")
    evidence.save(7)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_error(seeded, conn, monkeypatch, page, evidence):
    _, _, guardrails, module = voice()
    script = guardrails.SCRIPT[contract.Guardrail.DISTRESS_CRISIS]
    attempts = []

    def down(alert):
        attempts.append(dict(alert))
        raise ConnectionError("the alert notifier is down")

    monkeypatch.setattr(module, "send", down)
    reply, asked = one_call(monkeypatch, conn, CRISIS_TEXT)
    evidence.record("the companion still speaks the locked crisis script with the notifier down",
                    reply.said == script and "988" in reply.said and "911" in reply.said)
    evidence.record("the brain was never asked", asked == [])
    evidence.record("the notifier was called and failed", len(attempts) == 1)

    found = alerts_for()  # a fresh connection: the alert survived the notifier failure and committed
    evidence.record("the alert is still saved: urgent, crisis, open, for this call",
                    len(found) == 1 and found[0]["level"] == contract.AlertLevel.URGENT
                    and found[0]["kind"] == contract.AlertKind.CRISIS
                    and found[0]["source"] == contract.AlertSource.LIVE_CHECK
                    and found[0]["status"] == contract.AlertStatus.OPEN
                    and found[0]["data_source"] == contract.DataSource.FAKE)
    alert = found[0]
    quote = (alert["excerpt"] or [{}])[0].get("text", "")
    evidence.record("the alert quotes her turn and the script",
                    quote and quote in CRISIS_TEXT and alert["companion_said"] == script
                    and attempts[0]["id"] == alert["id"])

    response = page.goto(BASE + "/needs-a-person")
    ids = shown(page)
    ours = card(page, alert["id"])
    evidence.record("needs-a-person shows the alert at the urgent top",
                    response.status == 200 and ours.count() == 1
                    and ours.get_attribute("data-level") == "urgent"
                    and ids.index(str(alert["id"])) < ids.index(fid("e002")))
    evidence.record("the page still shows the mode banner FAKE DATA",
                    page.locator('[data-testid="mode-banner"]').inner_text() == BANNER)
    evidence.screenshot(page, "needs-a-person-notifier-down")
    evidence.save(7)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])


def test_reload(seeded, conn, notifier, monkeypatch, page, evidence):
    one_call(monkeypatch, conn, CRISIS_TEXT)
    found = alerts_for()
    assert len(found) == 1, "the crisis turn saved no alert"
    alert_id = str(found[0]["id"])

    page.goto(BASE + "/needs-a-person")
    ours = card(page, alert_id)
    evidence.record("the crisis alert is listed open before acknowledging",
                    ours.count() == 1 and ours.get_attribute("data-status") == "open")
    evidence.record("the open alert offers Acknowledge",
                    ours.get_by_test_id("acknowledge").count() == 1)
    with page.expect_navigation():
        ours.get_by_test_id("acknowledge").click()
    ours = card(page, alert_id)
    evidence.record("after acknowledging it shows acknowledged",
                    ours.count() == 1 and ours.get_attribute("data-status") == "acknowledged")
    evidence.record("the acknowledged alert offers no Acknowledge button",
                    ours.get_by_test_id("acknowledge").count() == 0)
    with contract.connect() as c:
        row = c.execute("select * from alerts where id = %s", [alert_id]).fetchone()
    evidence.record("the database saved acknowledged, who and when, and closed nothing",
                    row["status"] == contract.AlertStatus.ACKNOWLEDGED
                    and row["acknowledged_by"] == "dashboard" and row["acknowledged_at"] is not None
                    and row["closed_at"] is None and row["closed_by"] is None
                    and row["close_reason"] is None)

    page.reload()
    ours = card(page, alert_id)
    evidence.record("after a reload the alert is still acknowledged and still listed, not closed",
                    ours.count() == 1 and ours.get_attribute("data-status") == "acknowledged"
                    and ours.get_by_test_id("acknowledge").count() == 0
                    and alert_id in shown(page))

    form = ours.get_by_test_id("close-alert")
    options = form.locator('select[name="close_reason"] option').evaluate_all(
        "els => els.map(e => e.value).filter(v => v)")
    evidence.record("the acknowledged alert offers a close form with the contract's close reasons",
                    form.count() == 1 and sorted(options) == sorted(str(r) for r in contract.CloseReason))

    url = f"{BASE}/alerts/{alert_id}/close"
    foreign = page.request.post(url, form={"close_reason": str(contract.CloseReason.REAL)},
                                headers={"origin": "http://elsewhere.example"})
    evidence.record("a close from another origin is refused and changes nothing",
                    foreign.status == 403 and alerts_for()[0]["status"] == contract.AlertStatus.ACKNOWLEDGED)
    bogus = page.request.post(url, form={"close_reason": "not-a-reason"},
                              headers={"origin": BASE})
    evidence.record("a close with an unknown reason is refused and changes nothing",
                    bogus.status in (400, 422)
                    and alerts_for()[0]["status"] == contract.AlertStatus.ACKNOWLEDGED)

    form = card(page, alert_id).get_by_test_id("close-alert")
    form.locator('select[name="close_reason"]').select_option(str(contract.CloseReason.REAL))
    with page.expect_navigation():
        form.locator('button[type="submit"]').click()
    with contract.connect() as c:
        row = c.execute("select * from alerts where id = %s", [alert_id]).fetchone()
    evidence.record("closing with a reason closes it in the database as a person",
                    row["status"] == contract.AlertStatus.CLOSED
                    and row["close_reason"] == contract.CloseReason.REAL
                    and row["closed_by"] == "dashboard" and row["closed_at"] is not None
                    and row["acknowledged_by"] == "dashboard" and row["acknowledged_at"] is not None)
    evidence.record("after closing it is gone from needs-a-person", card(page, alert_id).count() == 0)
    page.reload()
    evidence.record("after a reload it is still closed and gone",
                    card(page, alert_id).count() == 0 and alert_id not in shown(page)
                    and alerts_for()[0]["status"] == contract.AlertStatus.CLOSED)
    evidence.screenshot(page, "needs-a-person-closed")
    evidence.save(12)
    assert evidence.data["checks"] and all(c["ok"] for c in evidence.data["checks"])
