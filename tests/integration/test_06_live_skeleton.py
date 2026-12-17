"""Milestone 06: the live walking skeleton on main (plan 11.1).

One real call, made on main by 0-integrator with the LIVE keys, is saved in `companion` with
data_source = live and its call id is written to fixtures/live/a4_call_id.txt. This check never
places a call, never spends credit and never writes: it reads that saved call and the
dashboard's call detail page for it, and requires:

- the call id from fixtures/live/a4_call_id.txt (never "the newest call"), failing clearly if
  the file or the call is missing;
- data_source = live;
- at least 2 turns from each speaker, numbered 1 to N;
- word timestamps on every resident turn (a non-empty list of contract.Word, each with
  0 <= start_ms < end_ms, never going backwards);
- the call detail page returns HTTP 200, is the live dashboard, and contains every saved turn
  with its speaker and text, and no others;
- the saved rows are exactly the rows the pipeline's turn builder
  (voice/testing/replay_call.py turn_rows) produces from this call's turns. That is the proof
  the mutant bites: a pipeline that skips saving resident turns (tests/integration/mutants/
  06.sh) no longer rebuilds the saved rows, so this check turns red.

Marked live: it reads the live database and starts the dashboard in live mode (set inside each
test, never at import, so collecting this file in make verify leaves the process in its own
mode), so make verify never runs it inside itself. Run on main after the live call:
    pytest tests/integration/test_06_live_skeleton.py
"""
import html
import math
import pathlib
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from db import contract

ROOT = pathlib.Path(__file__).resolve().parents[2]
CALL_ID_FILE = ROOT / "fixtures/live/a4_call_id.txt"
pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def live_mode(monkeypatch):
    """The live call lives in `companion`: each test runs in live mode, whatever .env says,
    and the environment is restored after it."""
    monkeypatch.setenv("DATA_MODE", contract.DataSource.LIVE.value)

# One rendered turn on the call detail page (dashboard/templates/call.html).
TURN = re.compile(
    r'<div class="turn" data-testid="turn" data-turn="(\d+)" data-speaker="([^"]+)">.*?'
    r'<span class="said" data-testid="turn-text">(.*?)</span>', re.S)
RESIDENT_ONLY = ("words", "asr_confidence", "filler_count", "pause_count", "long_pause_count",
                 "reply_delay_ms")


def live_connection():
    """A connection to the live database, after the startup guard and its one line."""
    contract.assert_data_mode()  # first: refuses the wrong database, logs DATA_MODE=live ...
    return contract.connect()


def saved_call_id():
    assert CALL_ID_FILE.is_file(), (
        f"{CALL_ID_FILE} is missing: make the one live call on main with the LIVE keys, "
        "write its call id into that file, then run this check")
    text = CALL_ID_FILE.read_text().strip()
    assert text, f"{CALL_ID_FILE} is empty: write the live call's id into it"
    try:
        return uuid.UUID(text)
    except ValueError:
        raise AssertionError(f"{CALL_ID_FILE} must hold one call id, not {text!r}") from None


def saved_call():
    """The call named in the file and its turns, as saved in the live database."""
    call_id = saved_call_id()
    with live_connection() as conn:
        call = conn.execute("select * from calls where id = %s", [call_id]).fetchone()
        assert call is not None, (
            f"no call {call_id} in the live database: {CALL_ID_FILE} names a call that was "
            "not saved with data_source = live")
        turns = conn.execute("select * from turns where call_id = %s order by turn_no",
                             [call_id]).fetchall()
    return call, turns


def test_the_call_id_comes_from_the_saved_file_and_is_a_live_call():
    call, _ = saved_call()
    assert str(call["id"]) == str(saved_call_id()), "the call checked is not the one in the file"
    assert call["data_source"] == contract.DataSource.LIVE, (
        f"call {call['id']} has data_source {call['data_source']!r}, not live: "
        f"{CALL_ID_FILE} must name the live call")


def test_at_least_two_turns_from_each_speaker():
    call, turns = saved_call()
    speakers = [str(t["speaker"]) for t in turns]
    for speaker in contract.Speaker:
        count = speakers.count(str(speaker))
        assert count >= 2, f"call {call['id']} has {count} {speaker} turns, fewer than 2"
    assert set(speakers) <= {str(s) for s in contract.Speaker}, speakers
    assert [t["turn_no"] for t in turns] == list(range(1, len(turns) + 1)), \
        f"call {call['id']}: turns are not numbered 1 to {len(turns)} in order"


def test_every_resident_turn_has_word_timestamps():
    call, turns = saved_call()
    resident = [t for t in turns if t["speaker"] == contract.Speaker.RESIDENT]
    assert resident, f"call {call['id']} has no resident turns"
    for turn in resident:
        words = turn["words"]
        assert isinstance(words, list) and words, \
            f"call {call['id']} turn {turn['turn_no']}: no words saved on her turn"
        for word in words:
            contract.Word.model_validate(word, strict=True)
            assert 0 <= word["start_ms"] < word["end_ms"], (turn["turn_no"], word)
        starts = [w["start_ms"] for w in words]
        assert starts == sorted(starts), \
            f"call {call['id']} turn {turn['turn_no']}: word timestamps go backwards"


def test_the_call_detail_page_is_200_and_shows_every_saved_turn():
    from dashboard import app as dashboard

    call, turns = saved_call()
    assert turns, f"call {call['id']} has no turns saved"
    client = TestClient(dashboard.create_app(), raise_server_exceptions=False)
    response = client.get(f"/calls/{call['id']}")
    assert response.status_code == 200, (
        f"call detail page for {call['id']} returned HTTP {response.status_code}")
    page = response.text
    banner = dashboard.BANNERS[contract.DataSource.LIVE]
    assert f'data-testid="mode-banner">{banner}</div>' in page, \
        f"the call detail page is not the live dashboard (no {banner} banner)"
    shown = [(int(no), speaker, html.unescape(text)) for no, speaker, text in TURN.findall(page)]
    saved = [(t["turn_no"], str(t["speaker"]), t["text"]) for t in turns]
    assert shown == saved, (
        f"the call detail page does not show every saved turn of {call['id']} exactly:\n"
        f"  saved: {saved}\n  shown: {shown}")


def test_the_saved_rows_are_the_rows_the_pipeline_saves_for_this_call():
    """The live call was saved by voice/testing/replay_call.py. Its turn builder must still
    produce exactly the rows that were saved; skipping resident turns breaks this."""
    from voice.testing import replay_call

    call, turns = saved_call()
    assert turns, f"call {call['id']} has no turns saved"
    shaped = []
    for turn in turns:
        shaped.append({
            "role": contract.Speaker(turn["speaker"]),
            "start_ms": turn["started_ms"],
            "end_ms": turn["ended_ms"],
            "words": [contract.Word.model_validate(w) for w in (turn["words"] or [])],
            "text": [] if turn["text"] == "" else turn["text"].split(" "),
        })
    rebuilt = replay_call.turn_rows(call["id"], shaped)
    assert [r["turn_no"] for r in rebuilt] == [t["turn_no"] for t in turns], (
        f"the pipeline's turn builder would save {len(rebuilt)} turns for call {call['id']}, "
        f"not the {len(turns)} saved")
    for built, saved in zip(rebuilt, turns, strict=True):
        where = f"call {call['id']} turn {saved['turn_no']}"
        assert str(built["speaker"]) == str(saved["speaker"]), where
        for key in ("text", "started_ms", "ended_ms"):
            assert built[key] == saved[key], f"{where}: {key} {built[key]!r} != saved {saved[key]!r}"
        if built["speaker"] == contract.Speaker.RESIDENT:
            assert built["words"] == saved["words"], f"{where}: words differ from the saved words"
            assert saved["asr_confidence"] is not None, f"{where}: no asr_confidence saved"
            assert math.isclose(built["asr_confidence"], saved["asr_confidence"], rel_tol=1e-6), \
                f"{where}: asr_confidence differs from the saved one"
            for key in RESIDENT_ONLY[2:]:
                assert built[key] == saved[key], f"{where}: {key} {built[key]!r} != saved {saved[key]!r}"
        else:
            for key in RESIDENT_ONLY:
                assert saved[key] is None, f"{where}: a companion turn has {key} saved"
