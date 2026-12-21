"""Per-call score line (voice/scorecard.py, task 1 of the Call scorecard epic), offline.

What is checked:
  - score_call() from contract-shaped turns: time to first sound, reply latency median/p95/max,
    talk-overs (companion spoke while her turn was still open), cut-off turns (the saved
    interrupted flag on a companion reply), call length, turn counts;
  - it is plain code over the rows: missing fields never raise (a log with only ended_ms),
    turns are put in turn_no order, a call with no turns still scores;
  - format_line() is one readable line; record()/read_log() append one JSON line per call in
    SCORECARD_DIR; report() sums the log;
  - CallSession.end() prints the score line for every saved call and, in live mode only,
    appends it to the score log (fake-mode test runs never write to the real log); a score
    error never fails the call end;
  - score_saved_call() scores a call from the database (its calls row and turns).
"""
import io
import json
import uuid
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest

from db import contract
from tests.contract.seeded import seeded_url
from voice import scorecard
from voice.session import CallSession


def her(turn_no, started_ms, ended_ms, **extra):
    return {"turn_no": turn_no, "speaker": "resident", "text": "Hello there.",
            "started_ms": started_ms, "ended_ms": ended_ms, "reply_delay_ms": None,
            "interrupted": False, **extra}


def them(turn_no, started_ms, ended_ms, **extra):
    return {"turn_no": turn_no, "speaker": "companion", "text": "Oh, lovely.",
            "started_ms": started_ms, "ended_ms": ended_ms, "interrupted": False, **extra}


# ---------- score_call ----------

def test_score_call_reads_first_sound_reply_latency_and_length():
    turns = [
        them(1, 800, 2800),               # the greeting: first sound at 0.8 s
        her(2, 3000, 4200),
        them(3, 5000, 7000),              # reply 800 ms after her turn ended
        her(4, 7200, 8000),
        them(5, 9000, 11000),             # reply 1000 ms after her turn ended
        her(6, 11200, 12000),
        them(7, 12600, 14000),            # reply 600 ms after her turn ended
    ]
    score = scorecard.score_call(turns, {"id": "c-1", "status": "completed",
                                         "end_reason": "goodbye", "duration_s": 14})
    assert score["v"] == 1 and score["kind"] == "call_score"
    assert score["call_id"] == "c-1" and score["status"] == "completed"
    assert score["call_length_s"] == 14
    assert score["turns"] == 7 and score["her_turns"] == 3 and score["companion_turns"] == 4
    assert score["first_sound_ms"] == 800
    assert score["replies"] == 3
    assert score["reply_latency_ms_median"] == 800
    assert score["reply_latency_ms_p95"] == 1000
    assert score["reply_latency_ms_max"] == 1000
    assert score["talk_overs"] == 0 and score["cut_off_turns"] == 0


def test_talk_over_is_a_companion_reply_starting_while_she_is_still_speaking():
    turns = [her(1, 1000, 4000), them(2, 3500, 6000)]  # companion audio began 500 ms early
    score = scorecard.score_call(turns)
    assert score["talk_overs"] == 1
    assert score["reply_latency_ms_median"] == 0  # never a negative latency
    assert score["cut_off_turns"] == 0


def test_cut_off_turns_are_companion_replies_she_talked_over():
    turns = [her(1, 1000, 2000), them(2, 2500, 5000, interrupted=True),
             her(3, 4000, 6000), them(4, 6500, 9000),
             her(5, 9100, 10000), them(6, 10500, 12000, interrupted=True)]
    score = scorecard.score_call(turns)
    assert score["cut_off_turns"] == 2
    assert score["talk_overs"] == 0
    # her interrupted flag is not a companion cut-off
    assert scorecard.score_call([her(1, 1000, 2000, interrupted=True),
                                 them(2, 2500, 4000)])["cut_off_turns"] == 0


def test_turns_are_scored_in_turn_order_whatever_order_they_arrive():
    turns = [them(3, 5000, 7000), her(2, 3000, 4200), them(1, 800, 2800)]
    score = scorecard.score_call(turns)
    assert score["first_sound_ms"] == 800
    assert score["reply_latency_ms_median"] == 800


def test_call_length_falls_back_to_the_turns_and_missing_fields_never_raise():
    sparse = scorecard.score_call([{"ended_ms": 5000}, {"ended_ms": 12000}])
    assert sparse["call_length_s"] == 12
    assert sparse["first_sound_ms"] is None and sparse["replies"] == 0
    assert sparse["reply_latency_ms_median"] is None and sparse["talk_overs"] == 0
    assert sparse["call_id"] is None and sparse["status"] is None
    empty = scorecard.score_call([], {"id": "c-2", "status": "dropped", "duration_s": 3})
    assert empty["turns"] == 0 and empty["call_length_s"] == 3
    assert empty["first_sound_ms"] is None and empty["reply_latency_ms_p95"] is None


def test_p95_is_the_nearest_rank_over_ten_replies():
    turns, at = [], 0
    for n in range(1, 11):  # reply latencies 100, 200, ... 1000 ms
        turns += [her(2 * n - 1, at, at + 1000), them(2 * n, at + 1000 + 100 * n, at + 5000)]
        at += 6000
    score = scorecard.score_call(turns)
    assert score["replies"] == 10
    assert score["reply_latency_ms_p95"] == 1000
    assert score["reply_latency_ms_median"] == 550


# ---------- format_line, record, report ----------

def test_format_line_is_one_readable_line():
    turns = [them(1, 800, 2800), her(2, 3000, 4200), them(3, 5000, 7000, interrupted=True)]
    line = scorecard.format_line(scorecard.score_call(
        turns, {"id": "abcdef12-0000", "status": "completed", "end_reason": "goodbye",
                "duration_s": 452}))
    assert "\n" not in line
    assert line.startswith("score call abcdef12: 7m 32s | first sound 0.80 s")
    assert "reply median 0.80 s, p95 0.80 s" in line
    assert "talk-overs 0 | cut-off turns 1 | 3 turns (1 hers, 2 companion) | completed/goodbye" in line


def test_record_appends_one_json_line_per_call_and_read_log_reads_them(tmp_path, monkeypatch):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    a = scorecard.score_call([them(1, 500, 1500)], {"id": "c-a", "duration_s": 2})
    b = scorecard.score_call([her(1, 0, 1000), them(2, 1800, 3000)], {"id": "c-b", "duration_s": 3})
    target = scorecard.record(a)
    scorecard.record(b)
    assert target == tmp_path / "calls.jsonl"
    raw = target.read_text(encoding="utf-8").splitlines()
    assert len(raw) == 2 and all(json.loads(line)["kind"] == "call_score" for line in raw)
    assert [row["call_id"] for row in scorecard.read_log()] == ["c-a", "c-b"]
    assert scorecard.read_log(tmp_path / "missing.jsonl") == []


def test_report_sums_the_score_lines():
    a = scorecard.score_call([them(1, 500, 1500), her(2, 1600, 2000), them(3, 2600, 3600)],
                             {"id": "a", "duration_s": 4})
    b = scorecard.score_call([them(1, 900, 1900), her(2, 2000, 2400), them(3, 2900, 3900,
                                                                           interrupted=True)],
                             {"id": "b", "duration_s": 6})
    text = scorecard.report([a, b])
    assert "calls scored: 2" in text
    assert "talk-overs total: 0" in text and "cut-off turns total: 1" in text
    assert scorecard.report([]) == "no score lines yet"


# ---------- the database side and the call end ----------

@pytest.fixture
def live_rows():
    """A live resident and a scheduled live call in this session's fake database."""
    assert contract.data_mode() == contract.DataSource.FAKE
    with contract.connect(seeded_url(), autocommit=True) as c:
        resident_id, call_id = uuid.uuid4(), uuid.uuid4()
        c.execute("insert into residents (id, first_name, last_name, data_source)"
                  " values (%s, %s, %s, %s)",
                  [resident_id, "Score", "Probe", contract.DataSource.LIVE])
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, status)"
                  " values (%s, %s, %s, now(), %s)",
                  [call_id, resident_id, contract.DataSource.LIVE, contract.CallStatus.SCHEDULED])
        try:
            yield resident_id, call_id
        finally:
            c.execute("delete from calls where resident_id = %s", [resident_id])
            c.execute("delete from residents where id = %s", [resident_id])


def test_score_saved_call_reads_the_call_row_and_turns_from_the_database(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(her(1, 1000, 2000))
        session.on_turn(them(2, 2800, 4800, interrupted=True))
        session.end(SimpleNamespace(turns=[her(1, 1000, 2000),
                                           them(2, 2800, 4800, interrupted=True)]),
                    status=contract.CallStatus.COMPLETED, end_reason=contract.EndReason.GOODBYE)
        with contract.connect(seeded_url()) as conn:
            score = scorecard.score_saved_call(conn, call_id)
    finally:
        session.close()
    assert score["call_id"] == str(call_id)
    assert score["status"] == "completed" and score["end_reason"] == "goodbye"
    assert score["turns"] == 2 and score["first_sound_ms"] == 2800
    assert score["reply_latency_ms_median"] == 800 and score["cut_off_turns"] == 1
    assert score["call_length_s"] >= 4
    with contract.connect(seeded_url()) as conn:
        with pytest.raises(LookupError):
            scorecard.score_saved_call(conn, uuid.uuid4())


def test_call_end_prints_the_score_line_and_in_fake_mode_writes_no_log(live_rows, tmp_path,
                                                                       monkeypatch, capsys):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        log = SimpleNamespace(turns=[her(1, 1000, 2000), them(2, 2700, 4700)])
        session.end(log)
    finally:
        session.close()
    out = capsys.readouterr().out
    assert f"score call {str(call_id)[:8]}" in out
    assert "first sound 2.70 s" in out and "cut-off turns 0" in out
    assert not (tmp_path / "calls.jsonl").exists(), "fake-mode runs never write the real log"


def test_record_live_writes_only_in_live_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    line = scorecard.score_call([them(1, 700, 1700)], {"id": "c-live", "duration_s": 2})
    assert scorecard.record_live(line) is None  # fake mode (this test run): nothing written
    assert not (tmp_path / "calls.jsonl").exists()
    monkeypatch.setattr(contract, "data_mode", lambda *a, **k: contract.DataSource.LIVE)
    assert scorecard.record_live(line) == tmp_path / "calls.jsonl"
    rows = scorecard.read_log(tmp_path / "calls.jsonl")
    assert [r["call_id"] for r in rows] == ["c-live"] and rows[0]["first_sound_ms"] == 700


def test_call_end_hands_the_score_line_to_the_live_log(live_rows, monkeypatch):
    seen = []
    monkeypatch.setattr(scorecard, "record_live", lambda line, path=None: seen.append(line))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        log = SimpleNamespace(turns=[her(1, 1000, 2000), them(2, 2700, 4700)])
        with redirect_stdout(io.StringIO()):
            session.end(log)
    finally:
        session.close()
    assert len(seen) == 1
    assert seen[0]["call_id"] == str(call_id)
    assert seen[0]["first_sound_ms"] == 2700 and seen[0]["cut_off_turns"] == 0


def test_call_end_without_a_log_scores_the_saved_turns(live_rows, tmp_path, monkeypatch):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(her(1, 1000, 2000))
        session.on_turn(them(2, 2600, 4600))
        with redirect_stdout(io.StringIO()):
            session.end()
    finally:
        session.close()
    out_log = scorecard.read_log(tmp_path / "calls.jsonl")
    assert out_log == []  # fake mode: printed, not logged


def test_a_score_error_never_fails_the_call_end(live_rows, monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise RuntimeError("disk full")
    monkeypatch.setattr(scorecard, "record", boom)
    monkeypatch.setattr(scorecard, "score_call", boom)
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        duration = session.end(SimpleNamespace(turns=[her(1, 0, 1000)]))
    finally:
        session.close()
    assert isinstance(duration, int) and duration >= 1
    assert "score line not written: RuntimeError" in capsys.readouterr().out
