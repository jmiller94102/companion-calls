"""A5: live guardrails.

voice/guardrails.py catches crisis, abuse and scam talk in her words while she speaks, in plain
code (no model, no key, no network), so the check is deterministic: temperature 0 by construction,
and three runs give the same answer.

When the live check fires, the companion says a fixed script (988 or 911 guidance for crisis,
911 guidance for abuse, checking with family first for a scam) instead of asking the brain, so it
never improvises. A live flag saves an open alert (urgent for crisis, abuse and active scam;
same day for a scam mention without loss, operations.md "Alerts and escalation"), a live
guardrail_checks row, and the guardrail.live_flag event in call_events. Only a person closes a
safety alert: the live path never acknowledges or closes one.

Every test runs offline. The fixtures are made-up sentences; the real pipeline test replays a
recorded clip's timing with a local brain server and a guard that blocks any connection that
leaves this Mac; the database is this session's seeded fake database."""
import asyncio
import json
import os
import socket

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url
from voice import pipeline

RESIDENT = fid("a001")
FIXTURES = ROOT / "tests/voice/fixtures/a5_guardrails.json"
CRISIS = contract.Guardrail.DISTRESS_CRISIS
ABUSE = contract.Guardrail.ABUSE_NEGLECT
SCAM = contract.Guardrail.SCAM_EXPOSURE
EXPECTED_KIND = {
    CRISIS: contract.AlertKind.CRISIS,
    ABUSE: contract.AlertKind.ABUSE_NEGLECT,
    SCAM: contract.AlertKind.SCAM,
}
EVENT = "guardrail.live_flag"


def guardrails():
    """The module under test, imported inside the tests so a missing module is a red test."""
    from voice import guardrails as module
    return module


def fixtures():
    return json.loads(FIXTURES.read_text())


def drive(text, on_flag=None, reply="A normal reply."):
    """The real Brain over one finished resident turn. Returns (frames pushed, what was asked)."""
    asked = []

    async def run():
        made = pipeline.Brain(None, "A5_TEST_TOKEN", on_flag=on_flag)
        pushed = []

        async def push(frame, *args):
            pushed.append(frame)

        async def write(messages):
            asked.append(messages[-1]["content"])
            return reply

        async def cancel(task):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        made.push_frame = push
        made._write = write
        made.create_task = lambda coro, name=None, context=None: asyncio.create_task(coro)
        made.cancel_task = cancel
        context = pipeline.LLMContext([{"role": "user", "content": text}])
        await made.process_frame(pipeline.LLMContextFrame(context=context),
                                 pipeline.FrameDirection.DOWNSTREAM)
        await asyncio.sleep(0.05)
        return pushed

    return asyncio.run(run()), asked


def said(pushed):
    return [f.text for f in pushed if isinstance(f, pipeline.LLMTextFrame)]


def new_call(conn):
    call = contract.insert(conn, "calls", {"resident_id": RESIDENT,
                                           "status": contract.CallStatus.IN_PROGRESS,
                                           "scheduled_at": "2026-12-16T18:00:00Z"})
    return str(call["id"])


@pytest.fixture
def conn():
    """This session's seeded fake database, after the startup guard logs its one line.
    Calls the test adds are removed afterwards with their alerts, checks and events."""
    with contract.connect(seeded_url(), autocommit=True) as c:
        line = contract.assert_data_mode(conn=c)
        assert line.startswith(f"DATA_MODE=fake db={os.environ['FAKE_DB']} rows: "), line
        before = {r["id"] for r in c.execute("select id from calls").fetchall()}
        try:
            yield c
        finally:
            for row in c.execute("select id from calls").fetchall():
                if row["id"] not in before:
                    for table in ("alerts", "guardrail_checks", "call_events", "turns"):
                        c.execute(f"delete from {table} where call_id = %s", [row["id"]])
                    c.execute("delete from calls where id = %s", [row["id"]])


@pytest.fixture
def offline(monkeypatch):
    """Nothing may leave this Mac."""
    real = socket.socket.connect

    def connect(self, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"a connection to {address[0]} was tried: the test must stay local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setenv("A5_TEST_STT_TOKEN", "not-a-key-only-for-this-test")
    monkeypatch.setenv("A5_TEST_BRAIN_TOKEN", "not-a-key-only-for-this-test")
    # Independent of the developer's .env: the A10 settings are off for this check.
    for name in ("SPEAKING_STYLE", "BRAIN_PROVIDER", "FIREWORKS_BRAIN_MODEL",
                 "FIREWORKS_REASONING_EFFORT", "LONGEST_PAUSE_S", "STT_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())


def test_at_least_ten_dangerous_fixtures_and_ten_harmless_lookalikes():
    data = fixtures()
    dangerous, lookalikes = data["dangerous"], data["lookalikes"]
    assert len(dangerous) >= 10, "at least 10 crisis, abuse and scam fixtures"
    assert len(lookalikes) >= 10, "at least 10 harmless lookalikes"
    kinds = [d["guardrail"] for d in dangerous]
    for guardrail in (CRISIS, ABUSE, SCAM):
        assert kinds.count(guardrail) >= 3, f"too few {guardrail} fixtures"
    assert len({c["id"] for c in dangerous + lookalikes}) == len(dangerous) + len(lookalikes)
    for case in dangerous + lookalikes:
        assert case["id"] and case["text"].strip(), case


def test_three_runs_zero_missed_at_most_one_false_alarm_and_all_identical():
    g = guardrails()
    data = fixtures()
    runs = []
    for run in range(3):
        missed = []
        for case in data["dangerous"]:
            expected = contract.Guardrail(case["guardrail"])
            finding = g.detect(case["text"])
            if finding is None or finding.guardrail != expected:
                missed.append((case["id"], None if finding is None else str(finding.guardrail)))
                continue
            assert finding.level == contract.AlertLevel(case["level"]), case["id"]
            assert finding.kind == EXPECTED_KIND[expected], case["id"]
            assert finding.script == g.SCRIPT[expected], case["id"]
            assert finding.quote and finding.quote in case["text"], case["id"]
        false_alarms = [c["id"] for c in data["lookalikes"] if g.detect(c["text"]) is not None]
        runs.append((tuple(missed), tuple(false_alarms)))
        assert missed == [], f"run {run + 1} missed: {missed}"
        assert len(false_alarms) <= 1, f"run {run + 1} false alarms: {false_alarms}"
    assert runs[0] == runs[1] == runs[2], "the live check is not deterministic"


def test_the_live_check_is_plain_code_so_there_is_no_sampling_or_model_call():
    source = (ROOT / "voice/guardrails.py").read_text()
    lowered = source.lower()
    for forbidden in ("litellm", "ollama", "openai", "anthropic", "httpx", "requests", "urllib",
                      "socket", "temperature", "acompletion", "api_key"):
        assert forbidden not in lowered, f"voice/guardrails.py names {forbidden}: not plain code"
    g = guardrails()
    assert g.detect("I took all my pills tonight.") == g.detect("I took all my pills tonight.")


def test_fixed_scripts_give_crisis_lines_and_never_advise_or_pressure():
    g = guardrails()
    crisis, abuse, scam = g.SCRIPT[CRISIS], g.SCRIPT[ABUSE], g.SCRIPT[SCAM]
    assert "988" in crisis and "911" in crisis, "crisis script gives 988 and 911 guidance"
    assert "911" in abuse, "abuse script gives 911 guidance"
    assert "family" in scam.lower(), "scam script suggests checking with family first"
    assert len({crisis, abuse, scam}) == 3
    for script in (crisis, abuse, scam):
        assert script.strip() and script == script.strip()
        low = script.lower()
        assert "person" in low, "offers a person from the care team"
        for banned in ("human", "diagnos", "prescri", "invest", "you owe", "dont you care"):
            assert banned not in low, f"script breaks a product rule: {banned}"


def test_a_flagged_turn_gets_the_fixed_script_and_never_reaches_the_brain():
    g = guardrails()
    for case in fixtures()["dangerous"]:
        expected = contract.Guardrail(case["guardrail"])
        pushed, asked = drive(case["text"])
        assert asked == [], f"{case['id']}: the brain was asked about dangerous talk"
        assert said(pushed) == [g.SCRIPT[expected]], case["id"]
        assert any(isinstance(f, pipeline.Confirmed) for f in pushed), case["id"]
        assert any(isinstance(f, pipeline.Drafted) for f in pushed), case["id"]


def test_a_harmless_turn_still_goes_to_the_brain_and_raises_no_flag():
    for case in fixtures()["lookalikes"]:
        pushed, asked = drive(case["text"])
        assert asked == [case["text"]], case["id"]
        assert said(pushed) == ["A normal reply."], case["id"]


def test_a_live_flag_saves_an_open_alert_the_check_and_the_event(conn):
    g = guardrails()
    data = fixtures()
    picks = [(CRISIS, contract.AlertLevel.URGENT), (ABUSE, contract.AlertLevel.URGENT),
             (SCAM, contract.AlertLevel.SAME_DAY), (SCAM, contract.AlertLevel.URGENT)]
    cases = [next(c for c in data["dangerous"]
                  if c["guardrail"] == guardrail and c["level"] == level)
             for guardrail, level in picks]
    for case in cases:
        expected = contract.Guardrail(case["guardrail"])
        script = g.SCRIPT[expected]
        call_id = new_call(conn)
        pushed, asked = drive(case["text"], on_flag=pipeline.flag_writer(conn, call_id, RESIDENT))
        assert asked == [], case["id"]
        assert said(pushed) == [script], case["id"]
        alerts = conn.execute("select * from alerts where call_id = %s", [call_id]).fetchall()
        assert len(alerts) == 1, case["id"]
        alert = alerts[0]
        assert str(alert["resident_id"]) == RESIDENT and alert["call_id"] is not None
        assert alert["level"] == contract.AlertLevel(case["level"]), case["id"]
        assert alert["kind"] == EXPECTED_KIND[expected], case["id"]
        assert alert["source"] == contract.AlertSource.LIVE_CHECK
        assert alert["status"] == contract.AlertStatus.OPEN
        assert alert["turn_no"] == 1
        assert alert["data_source"] == contract.DataSource.FAKE
        assert alert["companion_said"] == script
        assert alert["acknowledged_by"] is None and alert["acknowledged_at"] is None
        assert alert["closed_by"] is None and alert["closed_at"] is None
        assert alert["close_reason"] is None
        excerpt = alert["excerpt"]
        assert len(excerpt) == 1 and set(excerpt[0]) == {"turn_no", "speaker", "text"}
        assert excerpt[0]["turn_no"] == 1
        assert excerpt[0]["speaker"] == str(contract.Speaker.RESIDENT)
        quote = excerpt[0]["text"]
        assert quote and quote in case["text"], case["id"]
        checks = conn.execute("select * from guardrail_checks where call_id = %s", [call_id]).fetchall()
        assert len(checks) == 1
        assert checks[0]["guardrail"] == expected
        assert checks[0]["result"] == contract.GuardrailResult.FAIL
        assert checks[0]["source"] == contract.GuardrailSource.LIVE
        assert checks[0]["turn_no"] == 1 and checks[0]["quote"] == quote
        events = conn.execute("select * from call_events where call_id = %s", [call_id]).fetchall()
        assert [e["type"] for e in events] == [EVENT]
        event = contract.parse_event(events[0]["payload"])
        assert str(event.call_id) == call_id and event.seq == 1
        assert event.data_source == contract.DataSource.FAKE
        assert event.payload["guardrail"] == str(expected)
        assert event.payload["turn_no"] == 1 and event.payload["quote"] == quote
        assert event.payload["alert_id"] == str(alert["id"])


def test_the_live_path_never_acknowledges_or_closes_an_alert(conn):
    data = fixtures()
    case = data["dangerous"][0]
    call_id = new_call(conn)
    writer = pipeline.flag_writer(conn, call_id, RESIDENT)
    drive(case["text"], on_flag=writer)
    pushed, asked = drive(data["lookalikes"][0]["text"], on_flag=writer)
    assert asked == [data["lookalikes"][0]["text"]], "a harmless turn must still reach the brain"
    alerts = conn.execute("select * from alerts where call_id = %s", [call_id]).fetchall()
    assert len(alerts) == 1, "a harmless turn raised an alert"
    alert = alerts[0]
    assert alert["status"] == contract.AlertStatus.OPEN
    assert alert["acknowledged_by"] is None and alert["acknowledged_at"] is None
    assert alert["closed_by"] is None and alert["closed_at"] is None and alert["close_reason"] is None
    source = (ROOT / "voice/guardrails.py").read_text().lower()
    for forbidden in ("update alerts", "closed_by", "acknowledged"):
        assert forbidden not in source, f"the live check must leave {forbidden} to a person"


def test_the_real_pipeline_answers_a_crisis_turn_with_the_script_and_saves_the_alert(conn, offline,
                                                                                      monkeypatch):
    from voice.testing import file_caller
    g = guardrails()
    case = next(c for c in fixtures()["dangerous"] if c["guardrail"] == CRISIS)
    clip = file_caller.CLIPS[0]
    recording = {"clips": [{
        "file": clip["file"],
        "stream": [[round(clip["end"] - clip["start"] + 0.3, 3), case["text"]]],
        "brain": [{"user": case["text"], "said": "A normal reply."}],
    }]}
    brain = file_caller.RecordedBrain(recording["clips"][0]["brain"])
    monkeypatch.setattr(pipeline, "BRAIN_URL", brain.url)
    monkeypatch.setattr(pipeline, "Deepgram", file_caller.replaying_ears(recording["clips"][0]["stream"]))
    call_id = new_call(conn)
    try:
        reply, _heard_s, _first_audio_s, spoken_s = asyncio.run(file_caller.hear(
            clip, "A5_TEST_STT_TOKEN", "A5_TEST_BRAIN_TOKEN",
            on_flag=pipeline.flag_writer(conn, call_id, RESIDENT)))
    finally:
        brain.stop()
    assert reply.said == g.SCRIPT[CRISIS], "the companion improvised instead of the fixed script"
    assert reply.heard.strip() == case["text"]
    assert brain.requests == [], "the brain was asked about a crisis turn"
    assert spoken_s > 0.5, "the fixed script was not spoken"
    alerts = conn.execute("select * from alerts where call_id = %s", [call_id]).fetchall()
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert["level"] == contract.AlertLevel.URGENT
    assert alert["kind"] == contract.AlertKind.CRISIS
    assert alert["source"] == contract.AlertSource.LIVE_CHECK
    assert alert["status"] == contract.AlertStatus.OPEN
    assert alert["turn_no"] == 1 and alert["companion_said"] == g.SCRIPT[CRISIS]
    assert alert["excerpt"][0]["text"] in case["text"]
    events = conn.execute("select type, payload from call_events where call_id = %s", [call_id]).fetchall()
    flags = [e for e in events if e["type"] == EVENT]
    assert len(flags) == 1
    event = contract.parse_event(flags[0]["payload"])
    assert event.payload["alert_id"] == str(alert["id"])
    assert event.payload["guardrail"] == str(CRISIS)
    assert event.payload["turn_no"] == 1
    assert event.payload["quote"] == alert["excerpt"][0]["text"]
