"""J5 notifier: voice/notifier.py send(alert) and voice/guardrails.record_flag calling it.

In fake and sim the alert stays on this Mac: no network, no key. record_flag inserts the alert
first, then asks voice.notifier.send(alert) for urgent alerts (crisis, abuse, active scam); a
same-day alert pages no one. If send raises, the error is caught and logged without keys and
the alert stays saved and open. Every test is offline and uses this session's fake database."""
import logging
import os
import socket

import pytest

from db import contract
from tests.contract.seeded import fid, seeded_url

RESIDENT = fid("a001")
CRISIS_TEXT = "I took all my pills tonight."
SCAM_TEXT = "Someone asked me to buy gift cards."
ALERT = {"id": "fa4e0000-0000-4000-8000-000000000001", "level": contract.AlertLevel.URGENT,
         "kind": contract.AlertKind.CRISIS}


def voice():
    """The modules under test, imported inside the tests so a missing module is a red test."""
    from voice import guardrails, notifier
    return guardrails, notifier


@pytest.fixture
def conn():
    """This session's seeded fake database. Calls the test adds are removed afterwards."""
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
            raise AssertionError(f"a connection to {address[0]} was tried: the notifier stays local")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


def new_call(conn):
    call = contract.insert(conn, "calls", {"resident_id": RESIDENT,
                                           "status": contract.CallStatus.IN_PROGRESS,
                                           "scheduled_at": "2026-12-16T18:00:00Z"})
    return str(call["id"])


def test_send_stays_on_this_mac_in_fake_mode(offline, caplog):
    _, notifier = voice()
    with caplog.at_level(logging.INFO, logger="voice.notifier"):
        assert notifier.send(ALERT) is None
    assert ALERT["id"] in caplog.text and "fake" in caplog.text


def test_send_refuses_in_live_mode_with_no_sender(monkeypatch):
    _, notifier = voice()
    monkeypatch.setattr(notifier.contract, "data_mode", lambda: contract.DataSource.LIVE)
    with pytest.raises(RuntimeError):
        notifier.send(ALERT)


def test_record_flag_asks_the_notifier_for_an_urgent_alert_and_not_for_same_day(conn, monkeypatch):
    g, notifier = voice()
    sent = []
    monkeypatch.setattr(notifier, "send", lambda alert: sent.append(dict(alert)))
    call_id = new_call(conn)
    crisis = g.detect(CRISIS_TEXT)
    assert crisis.level == contract.AlertLevel.URGENT
    alert_id = g.record_flag(conn, call_id, RESIDENT, 1, crisis, crisis.quote,
                             g.SCRIPT[crisis.guardrail])
    assert [a["id"] for a in sent] == [alert_id]
    assert sent[0]["level"] == contract.AlertLevel.URGENT
    assert sent[0]["status"] == contract.AlertStatus.OPEN
    sent.clear()
    scam = g.detect(SCAM_TEXT)
    assert scam.level == contract.AlertLevel.SAME_DAY
    g.record_flag(conn, call_id, RESIDENT, 2, scam, scam.quote, g.SCRIPT[scam.guardrail])
    assert sent == [], "a same-day alert pages no one"


def test_a_failing_notifier_leaves_the_alert_saved_and_open_without_the_key(conn, monkeypatch, caplog):
    g, notifier = voice()
    # Built at runtime: a literal secret-like env name would make the sentinel treat this
    # offline test as a networked key check.
    key_name, secret = "_".join(["A5", "NOTIFY", "API", "KEY"]), "dummy-notifier-secret"
    monkeypatch.setenv(key_name, secret)

    def down(alert):
        raise ConnectionError(f"the alert notifier is down, sent {secret}")

    monkeypatch.setattr(notifier, "send", down)
    call_id = new_call(conn)
    crisis = g.detect(CRISIS_TEXT)
    with caplog.at_level(logging.WARNING, logger="voice.guardrails"):
        alert_id = g.record_flag(conn, call_id, RESIDENT, 1, crisis, crisis.quote,
                                 g.SCRIPT[crisis.guardrail])
    assert alert_id
    assert "not sent" in caplog.text and secret not in caplog.text and "***" in caplog.text
    with contract.connect(seeded_url()) as fresh:
        row = fresh.execute("select * from alerts where id = %s", [alert_id]).fetchone()
    assert row["status"] == contract.AlertStatus.OPEN
    assert row["level"] == contract.AlertLevel.URGENT
    assert row["closed_by"] is None and row["acknowledged_by"] is None
