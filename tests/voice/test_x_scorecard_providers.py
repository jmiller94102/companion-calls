"""Scorecard task 4: provider and switch values on each score line, and the grouped report.

All offline and deterministic: no network, no key, fixed seed. What is checked:
  - score_call() with the call's traffic plan (or a provider log entry) carries providers
    {listening, brain, voice}, switches {breaths, tags, filler_words} and switch_source;
    a fallback is reflected (who actually served, not who was picked first);
  - format_line() appends the providers and switches; a line without them reads as before;
  - old score lines without the new fields still parse, format and report (grouped as
    "(unknown)");
  - report() adds one summary table per provider piece and per switch, each condition apart;
  - score_saved_call() and CallSession.end() read the provider log / the call's plan;
  - the CLI (--call, --all, --record, --report) runs end to end on the fake database.
"""
import io
import json
import uuid
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest

from db import contract
from tests.contract.seeded import seeded_url
from voice import scorecard, traffic
from voice.session import CallSession

NOW = traffic.dt.datetime(2026, 12, 21, 12, 0, tzinfo=traffic.dt.UTC)

SETTINGS = ("STT_PROVIDER", "BRAIN_PROVIDER", "TTS_PROVIDER",
            "TTS_BREATHS_ENABLED", "TTS_TAGS_ENABLED", "DEEPGRAM_FILLER_WORDS",
            "TRAFFIC_LISTENING", "TRAFFIC_BRAIN", "TRAFFIC_VOICE",
            "TRAFFIC_SWITCH_BREATHS", "TRAFFIC_SWITCH_TAGS", "TRAFFIC_SWITCH_FILLER_WORDS",
            "TRAFFIC_KILL_SWITCH", "TRAFFIC_LISTENING_FALLBACK", "TRAFFIC_BRAIN_FALLBACK",
            "TRAFFIC_VOICE_FALLBACK", "TRAFFIC_FALLBACK_WAIT_MS", "TRAFFIC_ASSIGNMENT_DAYS",
            "TRAFFIC_SEED", "TRAFFIC_LOG_DIR", "SCORECARD_DIR")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)


def her(turn_no, started_ms, ended_ms, **extra):
    return {"turn_no": turn_no, "speaker": "resident", "text": "Hello there.",
            "started_ms": started_ms, "ended_ms": ended_ms, "reply_delay_ms": None,
            "interrupted": False, **extra}


def them(turn_no, started_ms, ended_ms, **extra):
    return {"turn_no": turn_no, "speaker": "companion", "text": "Oh, lovely.",
            "started_ms": started_ms, "ended_ms": ended_ms, "interrupted": False, **extra}


TURNS = [them(1, 800, 2800), her(2, 3000, 4200), them(3, 5000, 7000)]
CALL = {"id": "c-1", "status": "completed", "end_reason": "goodbye", "duration_s": 7}


# ---------- score_call carries the values ----------

def test_score_call_carries_provider_and_switch_values_from_the_call_plan():
    plan = traffic.plan_for("resident-01", now=NOW,
                            overrides={"voice": "inworld", "breaths": True})
    score = scorecard.score_call(TURNS, CALL, traffic=plan)
    assert score["providers"] == {"listening": "deepgram", "brain": "groq", "voice": "inworld"}
    assert score["switches"] == {"breaths": True, "tags": False, "filler_words": True}
    assert score["switch_source"] == {"breaths": "override", "tags": "default",
                                      "filler_words": "default"}
    line = scorecard.format_line(score)
    assert "\n" not in line
    assert line.endswith("completed/goodbye | providers listening deepgram, brain groq,"
                         " voice inworld | switches breaths on, tags off, filler words on")


def test_a_fallback_shows_who_actually_served():
    plan = traffic.plan_for("resident-01", now=NOW)
    plan.log.fallback("voice", "kokoro", "inworld", "failed with RuntimeError")
    score = scorecard.score_call(TURNS, CALL, traffic=plan)
    assert score["providers"]["voice"] == "inworld"
    assert score["providers"]["listening"] == "deepgram"
    # the provider log entry (a dict) gives the same values
    from_entry = scorecard.score_call(TURNS, CALL, traffic=plan.entry("c-1"))
    assert from_entry["providers"] == score["providers"]
    assert from_entry["switches"] == score["switches"]
    assert "voice inworld" in scorecard.format_line(from_entry)


def test_score_call_without_traffic_keeps_the_old_line_shape():
    score = scorecard.score_call(TURNS, CALL)
    assert score["providers"] == {} and score["switches"] == {}
    assert score["switch_source"] == {}
    line = scorecard.format_line(score)
    assert "providers" not in line and "switches" not in line
    assert line.endswith("3 turns (1 hers, 2 companion) | completed/goodbye")


def test_old_score_lines_without_the_new_fields_still_parse_format_and_report(tmp_path):
    old = {"v": 1, "kind": "call_score", "call_id": "old-1", "status": "completed",
           "end_reason": "goodbye", "call_length_s": 7, "turns": 3, "her_turns": 1,
           "companion_turns": 2, "first_sound_ms": 800, "replies": 1,
           "reply_latency_ms_median": 800, "reply_latency_ms_p95": 800,
           "reply_latency_ms_max": 800, "talk_overs": 0, "cut_off_turns": 0}
    path = tmp_path / "calls.jsonl"
    path.write_text(json.dumps(old) + "\n", encoding="utf-8")
    rows = scorecard.read_log(path)
    assert rows == [old]
    line = scorecard.format_line(rows[0])
    assert line.startswith("score call old-1: 7 s | first sound 0.80 s")
    assert "providers" not in line
    text = scorecard.report(rows)
    assert "calls scored: 1" in text
    assert "by listening provider:\n" in text
    assert "(unknown)" in text
    for title in ("by listening provider:", "by brain provider:", "by voice provider:",
                  "by breaths switch:", "by tags switch:", "by filler words switch:"):
        assert title in text
    # the old line lands in the unknown group of every table (1 call, 6 tables)
    assert text.count("(unknown)") == 6


# ---------- the grouped report ----------

def _scored(call_id, voice, breaths, tags, latency_ms):
    plan = traffic.plan_for("resident-01", now=NOW,
                            overrides={"voice": voice, "breaths": breaths, "tags": tags})
    turns = [them(1, 500, 1500), her(2, 1600, 2000),
             them(3, 2000 + latency_ms, 5000, interrupted=True)]
    return scorecard.score_call(turns, {"id": call_id, "duration_s": 5}, traffic=plan)


def test_report_splits_scores_by_provider_piece_and_by_switch():
    scores = [
        _scored("c-1", "cartesia", True, False, 400),
        _scored("c-2", "cartesia", True, True, 600),
        _scored("c-3", "inworld", False, False, 1000),
    ]
    text = scorecard.report(scores)
    assert "calls scored: 3" in text
    tables = text.split("\n\n")
    by_title = {block.split(":\n")[0] + ":": block.splitlines()[1:] for block in tables[1:]}
    assert set(by_title) == {
        "by listening provider:", "by brain provider:", "by voice provider:",
        "by breaths switch:", "by tags switch:", "by filler words switch:"}

    voice_rows = {row.split()[0]: row for row in by_title["by voice provider:"][1:]}
    assert set(voice_rows) == {"cartesia", "inworld"}
    assert voice_rows["cartesia"].split()[1:3] == ["2", "0.50"]  # 2 calls, reply median 0.50 s
    assert voice_rows["inworld"].split()[1:3] == ["1", "1.00"]
    # one provider per piece: listening and brain tables have one row each, all 3 calls
    assert [r.split()[0] for r in by_title["by listening provider:"][1:]] == ["deepgram"]
    assert by_title["by listening provider:"][1].split()[1] == "3"
    assert [r.split()[0] for r in by_title["by brain provider:"][1:]] == ["groq"]

    breaths_rows = {row.split()[0]: row for row in by_title["by breaths switch:"][1:]}
    assert set(breaths_rows) == {"on", "off"}
    assert breaths_rows["on"].split()[1:3] == ["2", "0.50"]
    assert breaths_rows["off"].split()[1:3] == ["1", "1.00"]
    tags_rows = {row.split()[0]: row for row in by_title["by tags switch:"][1:]}
    assert tags_rows["on"].split()[1:3] == ["1", "0.60"]
    assert tags_rows["off"].split()[1:3] == ["2", "0.70"]
    # filler words were on for every call
    filler_rows = [row.split() for row in by_title["by filler words switch:"][1:]]
    assert len(filler_rows) == 1 and filler_rows[0][0] == "on" and filler_rows[0][1] == "3"
    # every table's call counts add up to the number of lines
    for title, rows in by_title.items():
        assert sum(int(r.split()[1]) for r in rows[1:]) == 3, title


def test_report_mixes_old_and_new_lines_under_unknown():
    old = scorecard.score_call([them(1, 500, 1500)], {"id": "old", "duration_s": 2})
    new = _scored("new", "cartesia", True, True, 400)
    text = scorecard.report([old, new])
    voice_rows = {row.split()[0]: row.split()
                  for row in text.split("by voice provider:\n")[1].split("\n\n")[0].splitlines()[1:]}
    assert voice_rows["cartesia"][1] == "1" and voice_rows["(unknown)"][1] == "1"
    breaths_rows = {row.split()[0]: row.split()
                    for row in text.split("by breaths switch:\n")[1].split("\n\n")[0].splitlines()[1:]}
    assert set(breaths_rows) == {"on", "(unknown)"}


# ---------- saved calls, the call end and the CLI ----------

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


def test_score_saved_call_reads_the_provider_log_for_the_call(live_rows, tmp_path, monkeypatch):
    monkeypatch.setenv("TRAFFIC_LOG_DIR", str(tmp_path))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(her(1, 1000, 2000))
        session.on_turn(them(2, 2800, 4800))
        with redirect_stdout(io.StringIO()):
            session.end(SimpleNamespace(turns=[her(1, 1000, 2000), them(2, 2800, 4800)]))
        with contract.connect(seeded_url()) as conn:
            before = scorecard.score_saved_call(conn, call_id)  # no provider log entry yet
            plan = traffic.plan_for(resident_id, now=NOW,
                                    overrides={"voice": "inworld", "tags": True})
            plan.log.fallback("voice", "kokoro", "inworld", "no sound in 800 ms")
            traffic.record(plan.entry(str(call_id)))
            after = scorecard.score_saved_call(conn, call_id)
    finally:
        session.close()
    assert before["providers"] == {} and before["switches"] == {}
    assert after["providers"] == {"listening": "deepgram", "brain": "groq", "voice": "inworld"}
    assert after["switches"] == {"breaths": False, "tags": True, "filler_words": True}
    assert after["switch_source"]["tags"] == "override"


def test_call_end_prints_and_hands_on_the_provider_and_switch_values(
        live_rows, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    seen = []
    monkeypatch.setattr(scorecard, "record_live", lambda line, path=None: seen.append(line))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        plan = traffic.plan_for(resident_id, now=NOW,
                                overrides={"voice": "inworld", "breaths": True})
        log = SimpleNamespace(turns=[her(1, 1000, 2000), them(2, 2700, 4700)], traffic=plan)
        session.end(log)
    finally:
        session.close()
    out = capsys.readouterr().out
    assert "providers listening deepgram, brain groq, voice inworld" in out
    assert "switches breaths on, tags off, filler words on" in out
    assert len(seen) == 1
    assert seen[0]["providers"]["voice"] == "inworld"
    assert seen[0]["switches"]["breaths"] is True
    assert set(seen[0]["switch_source"]) == {"breaths", "tags", "filler_words"}


def test_call_end_without_a_plan_still_prints_the_old_line(live_rows, tmp_path, monkeypatch,
                                                          capsys):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.end(SimpleNamespace(turns=[her(1, 1000, 2000), them(2, 2700, 4700)]))
    finally:
        session.close()
    out = capsys.readouterr().out
    assert "score call " in out and "providers" not in out and "switches" not in out


def test_cli_call_and_report_run_end_to_end_on_the_fake_database(live_rows, tmp_path,
                                                                monkeypatch, capsys):
    monkeypatch.setenv("SCORECARD_DIR", str(tmp_path / "scorecard"))
    monkeypatch.setenv("TRAFFIC_LOG_DIR", str(tmp_path / "traffic"))
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(her(1, 1000, 2000))
        session.on_turn(them(2, 2800, 4800, interrupted=True))
        with redirect_stdout(io.StringIO()):
            session.end(SimpleNamespace(turns=[her(1, 1000, 2000),
                                               them(2, 2800, 4800, interrupted=True)]))
    finally:
        session.close()
    plan = traffic.plan_for(resident_id, now=NOW, overrides={"voice": "inworld"})
    traffic.record(plan.entry(str(call_id)))

    assert scorecard.main(["--call", str(call_id), "--record"]) == 0
    out = capsys.readouterr().out
    assert "providers listening deepgram, brain groq, voice inworld" in out
    assert "switches breaths off, tags off, filler words on" in out
    assert scorecard.main(["--all", "--record"]) == 0
    all_out = capsys.readouterr().out
    score_lines = [line for line in all_out.splitlines() if line.startswith("score call ")]
    assert len(score_lines) > 2  # every saved call with turns printed one line
    rows = scorecard.read_log()
    assert len(rows) > 2  # our call plus the seeded fake calls
    assert sum(1 for r in rows if r["call_id"] == str(call_id)) == 2  # --call, then --all
    ours = [r for r in rows if r["call_id"] == str(call_id)]
    assert all(r["providers"]["voice"] == "inworld" for r in ours)
    # seeded fake calls have no provider log entry: they carry empty provider/switch values
    seeded = [r for r in rows if r["call_id"] != str(call_id)]
    assert all(r["providers"] == {} and r["switches"] == {} for r in seeded)

    assert scorecard.main(["--report"]) == 0
    report_text = capsys.readouterr().out
    assert f"calls scored: {len(rows)}" in report_text
    assert "by voice provider:" in report_text and "inworld" in report_text
    assert "by breaths switch:" in report_text and "(unknown)" in report_text
