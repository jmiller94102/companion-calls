"""B4 review follow-up: the consent gate at the two call sites, and check_resident(write=False).

The B4 reviewer found that the consent predicate was tested offline (test_b4_flags.py) but
deleting the gate at raise_flag_if_new or at check_resident left every check green, and that
check_resident's write=False branch was never run. These tests put a resident's rows in this
folder's fake database (companion_fake_b), call the real functions, and delete the rows again.
"""
import datetime as dt
import os
import uuid

import pytest

from db import contract
from scoring import flags

UTC = dt.UTC
NOW = dt.datetime(2026, 12, 7, 9, 0, tzinfo=UTC)  # Monday morning; the week Dec 6 has ended
BASE_START = dt.date(2026, 11, 2)                  # ten weekday baseline calls, Nov 2 to Nov 13
WEEK1 = dt.date(2026, 11, 16)                      # moved calls: Nov 16 to Dec 6, three weeks


def fake_id():
    return contract.FAKE_ID_PREFIX + str(uuid.uuid4())[4:]


def new_resident(conn):
    rid = fake_id()
    contract.insert(conn, "residents", {
        "id": rid, "first_name": "Gate", "last_name": contract.FAKE_LAST_NAME,
        "is_simulated": True})
    return rid


def add_day(conn, rid, started, *, pauses=1, fillers=1.5, repeats=0.0, wpm=115.0, delay=1050):
    call_id = fake_id()
    contract.insert(conn, "calls", {
        "id": call_id, "resident_id": rid, "scheduled_at": started, "started_at": started,
        "ended_at": started + dt.timedelta(minutes=6), "status": contract.CallStatus.COMPLETED})
    contract.insert(conn, "call_speech_metrics", {
        "call_id": call_id, "resident_id": rid, "call_started_at": started,
        "features_version": "test", "quality_ok": True, "long_pause_count": pauses,
        "fillers_per_100w": fillers, "repeats_across_days": repeats,
        "words_per_minute": wpm, "reply_delay_ms_median": delay})
    return call_id


def give_consent(conn, rid, *, consented=True, share=contract.ShareWith.CLINICIAN, withdrawn=None):
    contract.insert(conn, "consents", {
        "resident_id": rid, "kind": contract.ConsentKind.SPEECH_ANALYSIS, "consented": consented,
        "share_with": share, "consent_text_version": "test",
        "consented_at": dt.datetime(2026, 11, 1, tzinfo=UTC), "withdrawn_at": withdrawn})


def change_consent(conn, rid, **values):
    sets = ", ".join(f"{k} = %s" for k in values)
    conn.execute(f"update consents set {sets} where resident_id = %s and kind = %s",
                 [*values.values(), rid, contract.ConsentKind.SPEECH_ANALYSIS])


def flag_rows(conn, rid):
    return conn.execute("select * from clinician_flags where resident_id = %s", [rid]).fetchall()


@pytest.fixture
def db():
    conn = contract.connect(contract.db_url(os.environ["FAKE_DB"]))
    made = []
    yield conn, made
    with conn.cursor() as cur:
        for rid in made:
            for table in ("clinician_flags", "call_speech_metrics", "speech_baselines",
                          "consents", "calls"):
                cur.execute(f"delete from {table} where resident_id = %s", [rid])
            cur.execute("delete from residents where id = %s", [rid])
    conn.commit()
    conn.close()


def test_raise_flag_if_new_writes_nothing_without_clinician_consent(db):
    conn, made = db
    rid = new_resident(conn)
    made.append(rid)
    # ten steady days, then eleven days of the change: the sustained rule holds on day 21
    for n in range(21):
        started = dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC) + dt.timedelta(days=n)
        if n < 10:
            add_day(conn, rid, started)
        else:
            add_day(conn, rid, started, pauses=10, fillers=8.0, repeats=3.0, wpm=85.0)
    flags.write_baselines(conn, rid)
    as_of = dt.date(2026, 12, 21)
    assert flags.decision(flags._metrics_rows(conn, rid), as_of) is not None, \
        "the rows must hold the rule, or this test proves nothing about the gate"
    # no consent row at all: no flag written
    assert flags.raise_flag_if_new(conn, rid, as_of) is None
    assert flag_rows(conn, rid) == []
    # shared with family only: no flag written
    give_consent(conn, rid, share=contract.ShareWith.FAMILY)
    assert flags.raise_flag_if_new(conn, rid, as_of) is None
    assert flag_rows(conn, rid) == []
    # shared with a clinician, but not consented (or withdrawn): no flag written
    change_consent(conn, rid, share_with=contract.ShareWith.CLINICIAN, consented=False)
    assert flags.raise_flag_if_new(conn, rid, as_of) is None
    change_consent(conn, rid, consented=True,
                   withdrawn_at=dt.datetime(2026, 12, 10, tzinfo=UTC))
    assert flags.raise_flag_if_new(conn, rid, as_of) is None
    assert flag_rows(conn, rid) == []
    # consented and shared with a clinician: the one flag is written
    change_consent(conn, rid, withdrawn_at=None)
    raised = flags.raise_flag_if_new(conn, rid, as_of)
    assert raised is not None
    rows = flag_rows(conn, rid)
    assert len(rows) == 1
    assert rows[0]["status"] == contract.FlagStatus.NEW
    assert rows[0]["data_source"] == contract.DataSource.FAKE
    assert raised["id"] == rows[0]["id"]


def test_check_resident_write_false_writes_nothing_and_consent_gates_the_write(db):
    conn, made = db
    rid = new_resident(conn)
    made.append(rid)
    for n in range((dt.date(2026, 11, 13) - BASE_START).days + 1):
        day = BASE_START + dt.timedelta(days=n)
        if day.weekday() < 5:
            add_day(conn, rid, dt.datetime.combine(day, dt.time(18, 0), tzinfo=UTC),
                    pauses=2, fillers=1.0, repeats=0.0)
    for n in range(21):
        day = WEEK1 + dt.timedelta(days=n)
        add_day(conn, rid, dt.datetime.combine(day, dt.time(18, 0), tzinfo=UTC),
                pauses=8, fillers=3.5, repeats=2.0)
    flags.write_baselines(conn, rid)
    # no consent row: check_resident raises nothing and writes nothing
    assert flags.check_resident(conn, rid, NOW, write=True) == []
    assert flag_rows(conn, rid) == []
    # shared with family only: nothing raised, nothing written
    give_consent(conn, rid, share=contract.ShareWith.FAMILY)
    assert flags.check_resident(conn, rid, NOW, write=True) == []
    assert flag_rows(conn, rid) == []
    # consented and shared with a clinician
    change_consent(conn, rid, share_with=contract.ShareWith.CLINICIAN)
    # write=False: the flag it would raise comes back, but no row is written
    would = flags.check_resident(conn, rid, NOW, write=False)
    assert len(would) == 1
    assert would[0]["resident_id"] == rid
    assert would[0]["weeks_sustained"] == 3
    assert set(would[0]["metrics"]) == {"long_pause_count", "fillers_per_100w",
                                        "repeats_across_days"}
    assert would[0]["status"] == contract.FlagStatus.NEW
    assert "Research prototype, not a diagnosis" in would[0]["summary"]
    assert flag_rows(conn, rid) == []
    # write=True writes that one flag, and running again writes no second
    written = flags.check_resident(conn, rid, NOW, write=True)
    assert len(written) == 1
    rows = flag_rows(conn, rid)
    assert len(rows) == 1
    assert rows[0]["id"] == written[0]["id"]
    assert rows[0]["data_source"] == contract.DataSource.FAKE
    assert flags.check_resident(conn, rid, NOW, write=True) == []
    assert len(flag_rows(conn, rid)) == 1
