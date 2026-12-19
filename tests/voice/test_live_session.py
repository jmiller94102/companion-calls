"""Offline checks for the live-call saving and conversation-tuning work (cards L1-L3).

What is checked, with no network and no live keys:
  - voice/session.py CallSession: the call row is started and call.started emitted, every turn
    and director move is saved with its event in sequence, on_update persists reply_delay_ms
    and interrupted without clearing each other, next_turn_no continues after a reconnect, end()
    closes the row and emits call.ended, only live rows are accepted, and a save error never
    escapes to end the call.
  - voice/pipeline.py: CallLog (words, timings, fillers, pauses, reply delay, barge-in,
    director moves), Recorder (confirmed reply text and audio, barge-in), Thinker (one soft
    clip after the delay, rotation, sparing use, stop on real voice), _words_from_result
    (saved dict replies and live SDK-like objects).
  - voice/providers.py: pause_style "punctuation" sends no break tags to ElevenLabs,
    _broken_up_for_second_language breaks only non-Latin replies into comma-separated words,
    thinking clips are spoken words only (no synthesized breath noise).

CallSession only accepts data_source = live rows, and contract.insert stamps the current mode,
so the live resident and call for these tests are inserted with raw SQL into this session's
fake database and removed after each test. Nothing here touches the live database."""
import asyncio
import datetime as dt
import uuid
from types import SimpleNamespace

import pytest

from db import contract
from tests.contract.seeded import seeded_url
from voice import pipeline, providers
from voice.session import CallSession


# ---------- helpers for the database side ----------

@pytest.fixture
def live_rows():
    """A live resident and a scheduled live call in this session's fake database."""
    assert contract.data_mode() == contract.DataSource.FAKE, "these tests write only to a fake database"
    with contract.connect(seeded_url(), autocommit=True) as c:
        resident_id, call_id = uuid.uuid4(), uuid.uuid4()
        c.execute("insert into residents (id, first_name, last_name, data_source)"
                  " values (%s, %s, %s, %s)",
                  [resident_id, "Session", "Probe", contract.DataSource.LIVE])
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, status)"
                  " values (%s, %s, %s, now(), %s)",
                  [call_id, resident_id, contract.DataSource.LIVE, contract.CallStatus.SCHEDULED])
        try:
            yield resident_id, call_id
        finally:
            c.execute("delete from calls where resident_id = %s", [resident_id])
            c.execute("delete from residents where id = %s", [resident_id])


def db():
    return contract.connect(seeded_url(), autocommit=True)


def call_row(call_id):
    with db() as c:
        return c.execute("select * from calls where id = %s", [call_id]).fetchone()


def turn_rows(call_id):
    with db() as c:
        return c.execute("select * from turns where call_id = %s order by turn_no",
                         [call_id]).fetchall()


def move_rows(call_id):
    with db() as c:
        return c.execute("select * from director_moves where call_id = %s order by turn_no",
                         [call_id]).fetchall()


def events(call_id):
    with db() as c:
        rows = c.execute("select payload from call_events where call_id = %s"
                         " order by (payload->>'seq')::int", [call_id]).fetchall()
    return [r["payload"] for r in rows]


def resident_turn(turn_no, text="Hello there.", **extra):
    row = {"turn_no": turn_no, "speaker": str(contract.Speaker.RESIDENT), "text": text,
           "started_ms": 0, "ended_ms": 1000, "filler_count": 0, "pause_count": 0,
           "long_pause_count": 0, "reply_delay_ms": None, "interrupted": False, "private": False}
    row.update(extra)
    return row


def companion_turn(turn_no, text="Oh, lovely."):
    return {"turn_no": turn_no, "speaker": str(contract.Speaker.COMPANION), "text": text,
            "started_ms": 1200, "ended_ms": 2400, "reply_delay_ms": None,
            "interrupted": False, "private": False}


# ---------- CallSession ----------

def test_session_starts_the_call_and_emits_call_started_with_its_mission(live_rows):
    resident_id, call_id = live_rows
    with db() as c:
        mission = contract.insert(c, "missions", {
            "call_id": call_id, "resident_id": resident_id, "planner_model": "test"})
    session = CallSession(resident_id, call_id)
    try:
        call = call_row(call_id)
        assert call["status"] == contract.CallStatus.IN_PROGRESS
        assert call["started_at"] is not None and call["ended_at"] is None
        started = events(call_id)
        assert [e["type"] for e in started] == ["call.started"]
        event = started[0]
        assert event["seq"] == 1 and event["v"] == 1
        assert event["call_id"] == str(call_id)
        assert event["data_source"] == str(contract.DataSource.FAKE)
        assert event["payload"] == {"resident_id": str(resident_id),
                                    "mission_id": str(mission["id"])}
    finally:
        session.close()


def test_a_call_without_a_mission_starts_with_mission_id_none(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        started = events(call_id)
        assert [e["type"] for e in started] == ["call.started"]
        assert started[0]["payload"]["mission_id"] is None
        assert started[0]["payload"]["resident_id"] == str(resident_id)
    finally:
        session.close()


def test_turns_and_moves_are_saved_with_their_events_in_sequence(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    words = [{"word": "hello", "start_ms": 100, "end_ms": 400, "conf": 0.9, "filler": False}]
    try:
        session.on_turn(resident_turn(1, words=words, asr_confidence=0.9))
        session.on_turn(companion_turn(2))
        session.on_move({"turn_no": 2, "move": str(contract.Move.FOLLOW_UP),
                         "reason": "asked about her day", "mission_goal_id": None,
                         "model": pipeline.DIRECTOR_MODEL, "latency_ms": 3})
    finally:
        session.close()
    turns = turn_rows(call_id)
    assert [(t["turn_no"], t["speaker"], t["text"]) for t in turns] == [
        (1, "resident", "Hello there."), (2, "companion", "Oh, lovely.")]
    assert turns[0]["words"] == words
    assert turns[0]["reply_delay_ms"] is None and turns[0]["interrupted"] is False
    for turn in turns:
        contract.TurnFinal.model_validate(turn)
    moves = move_rows(call_id)
    assert len(moves) == 1
    assert (moves[0]["turn_no"], moves[0]["move"], moves[0]["reason"]) == (2, "follow_up", "asked about her day")
    assert moves[0]["model"] == pipeline.DIRECTOR_MODEL and moves[0]["latency_ms"] == 3
    saved = events(call_id)
    assert [e["type"] for e in saved] == ["call.started", "turn.final", "turn.final", "director.move"]
    assert [e["seq"] for e in saved] == [1, 2, 3, 4]
    assert saved[1]["payload"] == {
        "turn_no": 1, "speaker": "resident", "text": "Hello there.", "started_ms": 0,
        "ended_ms": 1000, "filler_count": 0, "pause_count": 0, "long_pause_count": 0}
    assert saved[2]["payload"]["speaker"] == "companion" and saved[2]["payload"]["turn_no"] == 2
    assert saved[3]["payload"] == {
        "turn_no": 2, "move": "follow_up", "reason": "asked about her day",
        "mission_goal_id": None, "latency_ms": 3}


def test_on_update_persists_reply_delay_and_interrupted_without_clearing_each_other(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(resident_turn(1))
        session.on_update({"turn_no": 1, "reply_delay_ms": 640})
        turn = turn_rows(call_id)[0]
        assert turn["reply_delay_ms"] == 640 and turn["interrupted"] is False
        session.on_update({"turn_no": 1, "interrupted": True})
        turn = turn_rows(call_id)[0]
        assert turn["reply_delay_ms"] == 640 and turn["interrupted"] is True
        session.on_update({"turn_no": 1, "reply_delay_ms": None, "interrupted": None})
        turn = turn_rows(call_id)[0]
        assert turn["reply_delay_ms"] == 640 and turn["interrupted"] is True
        session.on_update({"turn_no": 99, "interrupted": True})  # no such turn: nothing changes
        assert len(turn_rows(call_id)) == 1
    finally:
        session.close()


def test_next_turn_no_continues_after_a_reconnect(live_rows):
    resident_id, call_id = live_rows
    first = CallSession(resident_id, call_id)
    try:
        assert first.next_turn_no == 1
        first.on_turn(resident_turn(1))
        first.on_turn(companion_turn(2))
        assert first.next_turn_no == 3
    finally:
        first.close()
    second = CallSession(resident_id, call_id)  # the page reconnected: same call row
    try:
        assert second.next_turn_no == 3
        second.on_turn(resident_turn(3))
        assert [t["turn_no"] for t in turn_rows(call_id)] == [1, 2, 3]
        # the call was already in progress, so a reconnect does not start it again
        saved = events(call_id)
        assert [e["type"] for e in saved] == ["call.started", "turn.final", "turn.final", "turn.final"]
        assert [e["seq"] for e in saved] == [1, 2, 3, 4]
    finally:
        second.close()


def test_end_closes_the_call_row_and_emits_call_ended(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    log = SimpleNamespace(turns=[{"ended_ms": 5000}, {"ended_ms": 12000}])
    try:
        session.on_turn(resident_turn(1))
        duration = session.end(log, status=contract.CallStatus.COMPLETED,
                               end_reason=contract.EndReason.GOODBYE)
    finally:
        session.close()
    call = call_row(call_id)
    assert call["status"] == contract.CallStatus.COMPLETED
    assert call["end_reason"] == contract.EndReason.GOODBYE
    assert call["ended_at"] is not None and call["ended_at"] >= call["started_at"]
    assert duration >= 12 and call["duration_s"] == duration
    assert isinstance(duration, int)
    ended = events(call_id)[-1]
    assert ended["type"] == "call.ended"
    assert ended["payload"] == {"status": "completed", "end_reason": "goodbye",
                                "duration_s": duration}


def test_end_defaults_to_completed_goodbye_and_never_a_negative_duration(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        duration = session.end()
    finally:
        session.close()
    call = call_row(call_id)
    assert call["status"] == contract.CallStatus.COMPLETED
    assert call["end_reason"] == contract.EndReason.GOODBYE
    assert duration >= 0 and call["duration_s"] == duration


def test_only_live_rows_of_this_resident_are_accepted(live_rows):
    resident_id, call_id = live_rows
    # a fake call in the same database is refused
    with db() as c:
        fake_call = contract.insert(c, "calls", {
            "resident_id": resident_id, "scheduled_at": dt.datetime.now(dt.UTC),
            "status": contract.CallStatus.SCHEDULED})
    with pytest.raises(LookupError):
        CallSession(resident_id, fake_call["id"])
    assert call_row(fake_call["id"])["status"] == contract.CallStatus.SCHEDULED
    # a live call of another resident is refused
    with pytest.raises(LookupError):
        CallSession(uuid.uuid4(), call_id)
    # a call that does not exist is refused
    with pytest.raises(LookupError):
        CallSession(resident_id, uuid.uuid4())
    assert call_row(call_id)["status"] == contract.CallStatus.SCHEDULED
    assert events(call_id) == []


def test_a_save_error_never_ends_the_call_and_later_turns_still_save(live_rows):
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        session.on_turn(resident_turn(1))
        session.on_turn(resident_turn(1))  # duplicate turn_no: rejected by the database
        session.on_move({"turn_no": 2, "move": "not_a_move", "reason": None,
                         "mission_goal_id": None, "latency_ms": 1})
        assert [t["turn_no"] for t in turn_rows(call_id)] == [1]
        assert move_rows(call_id) == []
        session.on_turn(companion_turn(2))  # the connection is usable after the rollbacks
        assert [t["turn_no"] for t in turn_rows(call_id)] == [1, 2]
        assert [e["type"] for e in events(call_id)] == ["call.started", "turn.final", "turn.final"]
    finally:
        session.close()


def test_process_runs_the_post_call_job_and_returns_its_review_id(live_rows, monkeypatch):
    from scoring import postcall
    seen = {}

    def fake_process_call(call_id):
        seen["call_id"] = call_id
        return "review-id-from-the-job"

    monkeypatch.setattr(postcall, "process_call", fake_process_call)
    resident_id, call_id = live_rows
    session = CallSession(resident_id, call_id)
    try:
        assert session.process() == "review-id-from-the-job"
        assert seen == {"call_id": str(call_id)}
    finally:
        session.close()


# ---------- CallLog ----------

def test_call_log_her_turn_has_words_timings_fillers_and_pauses():
    saved = []
    log = pipeline.CallLog(on_turn=saved.append, start=100.0)
    log.her_started(when=100.1)
    log.add_words([
        {"word": "Um,", "start_ms": 100, "end_ms": 500, "conf": 0.8, "filler": True},
        {"word": "so", "start_ms": 560, "end_ms": 900, "conf": 0.9, "filler": False},
        {"word": "well", "start_ms": 1200, "end_ms": 1500, "conf": 1.0, "filler": False},
        {"word": "anyway", "start_ms": 3600, "end_ms": 4000, "conf": 0.6, "filler": False},
    ])
    row = log.her_turn("Um, so well anyway.", when=104.5)
    assert row["turn_no"] == 1 and row["speaker"] == str(contract.Speaker.RESIDENT)
    assert row["text"] == "Um, so well anyway."
    assert row["started_ms"] == 100 and row["ended_ms"] == 4500
    assert len(row["words"]) == 4 and row["words"][0]["filler"] is True
    assert row["asr_confidence"] == pytest.approx((0.8 + 0.9 + 1.0 + 0.6) / 4)
    assert row["filler_count"] == 1
    assert row["pause_count"] == 2  # gaps 300 ms and 2100 ms are over 250 ms; 60 ms is not
    assert row["long_pause_count"] == 1  # only the 2100 ms gap is over 2 s
    assert row["reply_delay_ms"] is None and row["interrupted"] is False and row["private"] is False
    assert saved == [row] and log.turns == [row]
    contract.TurnFinal.model_validate(row)


def test_call_log_her_turn_without_words_keeps_the_clock_times():
    log = pipeline.CallLog(start=100.0)
    log.her_started(when=101.0)
    row = log.her_turn("Mm-hmm.", when=102.5)
    assert (row["started_ms"], row["ended_ms"]) == (1000, 2500)
    assert row["words"] is None and row["asr_confidence"] is None
    assert row["filler_count"] is None and row["pause_count"] is None
    assert row["long_pause_count"] is None
    contract.TurnFinal.model_validate(row)


def test_call_log_companion_reply_audio_and_her_reply_delay_follow_the_contract():
    updated, saved = [], []
    log = pipeline.CallLog(on_turn=saved.append, on_update=updated.append, start=100.0)
    mine = log.her_turn("How are you?", when=101.0)
    assert mine["reply_delay_ms"] is None, "her first turn has no companion turn before it"
    log.reply_text("Oh, [pause] lovely.")
    log.audio(32000, 16000, when=101.42)  # 1 s of 16 kHz mono 16-bit audio
    assert updated == [], "companion audio never rewrites her saved turn"
    log.reply_end()
    hers = log.turns[-1]
    assert hers["turn_no"] == 2 and hers["speaker"] == str(contract.Speaker.COMPANION)
    assert hers["text"] == "Oh, lovely."  # markers never reach the transcript
    assert (hers["started_ms"], hers["ended_ms"]) == (1420, 2420)
    assert hers["interrupted"] is False and hers["private"] is False
    # CONTRACT.md: reply_delay_ms is the companion's end to her first word (her reply delay)
    log.her_started(when=102.6)
    log.add_words([{"word": "I'm", "start_ms": 2720, "end_ms": 2850, "conf": 0.9, "filler": False},
                   {"word": "fine.", "start_ms": 2900, "end_ms": 3100, "conf": 0.9, "filler": False}])
    second = log.her_turn("I'm fine.", when=103.2)
    assert second["reply_delay_ms"] == 300, "her first word at 2720 ms minus the companion end at 2420 ms"
    assert (second["started_ms"], second["ended_ms"]) == (2600, 3200)
    assert saved == [mine, hers, second]
    # a turn with no words has no first word to measure from
    log.reply_text("Good.")
    log.audio(16000, 16000, when=103.0)
    log.reply_end()
    log.her_started(when=104.0)
    assert log.her_turn("Mm-hmm.", when=104.5)["reply_delay_ms"] is None


def test_barge_in_marks_the_companion_turn_interrupted_while_it_plays():
    updated = []
    log = pipeline.CallLog(on_update=updated.append, start=100.0)
    mine = log.her_turn("Go on.", when=100.5)
    log.reply_text("So I was saying")
    log.audio(32000, 16000, when=101.0)  # plays from 1.0 s to 2.0 s
    log.reply_end()  # the reply is complete; its voice is still playing
    hers = log.turns[-1]
    assert updated == [] and mine["reply_delay_ms"] is None
    log.her_speaking(when=101.6)  # she spoke over the last of it
    assert hers["interrupted"] is True
    assert updated == [hers]
    # a later reply she does not talk over is not marked
    log.her_turn("Okay.", when=102.0)
    log.reply_text("Sure.")
    log.audio(16000, 16000, when=102.5)  # plays 0.5 s to 103.0 s
    log.reply_end()
    later = log.turns[-1]
    assert updated == [hers]
    log.her_speaking(when=103.5)  # after playback ended
    assert later["interrupted"] is False and updated == [hers]


def test_barge_in_during_an_open_reply_marks_the_finished_turn_interrupted():
    log = pipeline.CallLog(start=100.0)
    log.her_turn("Go on.", when=100.5)
    log.reply_text("So I was saying")
    log.audio(32000, 16000, when=101.0)
    log.her_speaking(when=101.3)  # her voice over the companion's, before the reply finished
    log.reply_end()
    assert log.turns[-1]["interrupted"] is True


def test_close_assigns_director_moves_to_companion_turns_and_skips_guardrail_scripts():
    moved = []
    log = pipeline.CallLog(on_move=moved.append, start=100.0)
    log.her_turn("Hi.", when=100.5)
    log.reply_text("Hello.")
    log.audio(16000, 16000, when=101.0)
    log.reply_end()
    log.her_turn("I am fine.", when=103.0)
    log.reply_text("That is good to hear.")
    log.audio(16000, 16000, when=103.5)
    log.reply_end()
    goal_id = uuid.uuid4()
    moves = [
        SimpleNamespace(move=contract.Move.MIRROR, reason="reflected her words",
                        mission_goal_id=None, latency_ms=2),
        None,  # a guardrail script: no director move
        SimpleNamespace(move=contract.Move.STEER, reason="mission goal",
                        mission_goal_id=goal_id, latency_ms=4),
    ]
    log.close(moves)
    # two companion replies, so only the first two moves pair with one (the second is a
    # guardrail script with no move); the third move has no companion turn and is ignored
    assert [(m["turn_no"], m["move"]) for m in log.moves] == [(2, "mirror")]
    assert moved == log.moves
    first = log.moves[0]
    assert first["reason"] == "reflected her words" and first["mission_goal_id"] is None
    assert first["model"] == pipeline.DIRECTOR_MODEL and first["latency_ms"] == 2


def test_close_maps_each_move_to_its_companion_turn_and_keeps_the_goal_id():
    log = pipeline.CallLog(start=100.0)
    for start in (101.0, 103.0, 105.0):
        log.her_turn("Mm.", when=start - 0.5)
        log.reply_text("Right.")
        log.audio(16000, 16000, when=start)
        log.reply_end()
    goal_id = uuid.uuid4()
    moves = [
        None,
        SimpleNamespace(move=contract.Move.STEER, reason="mission goal",
                        mission_goal_id=str(goal_id), latency_ms=4),
        SimpleNamespace(move=contract.Move.COMFORT, reason=None,
                        mission_goal_id=None, latency_ms=1),
    ]
    log.close(moves)
    assert [(m["turn_no"], m["move"]) for m in log.moves] == [(4, "steer"), (6, "comfort")]
    assert log.moves[0]["mission_goal_id"] == goal_id
    assert isinstance(log.moves[0]["mission_goal_id"], uuid.UUID)
    assert log.moves[1]["mission_goal_id"] is None and log.moves[1]["reason"] is None


# ---------- Recorder and Thinker (frame processors) ----------

def recorder_pushed(log, frames):
    """Feed frames through pipeline.Recorder; returns what went on downstream."""
    from pipecat.processors.frame_processor import FrameDirection
    pushed = []

    async def push(frame, *args):
        pushed.append(frame)

    recorder = pipeline.Recorder(log)
    recorder.push_frame = push
    for frame in frames:
        asyncio.run(recorder.process_frame(frame, FrameDirection.DOWNSTREAM))
    return pushed


def test_recorder_saves_the_confirmed_reply_text_audio_and_barge_in():
    from pipecat.frames.frames import (LLMFullResponseEndFrame, TTSAudioRawFrame, TTSTextFrame,
                                       VADUserStartedSpeakingFrame)
    updated = []
    log = pipeline.CallLog(on_update=updated.append)
    log.her_turn("Hi there.")
    frames = [TTSTextFrame("Oh, [pause] lovely.", text_type="sentence"),
              TTSAudioRawFrame(audio=b"\x00\x01" * 16000, sample_rate=16000, num_channels=1),
              LLMFullResponseEndFrame(),
              VADUserStartedSpeakingFrame()]
    pushed = recorder_pushed(log, frames)
    assert len(pushed) == len(frames), "every frame goes on downstream"
    mine, hers = log.turns
    assert mine["reply_delay_ms"] is None
    assert updated == [hers], "only the barge-in update is sent, once, for the companion turn"
    assert hers["speaker"] == str(contract.Speaker.COMPANION)
    assert hers["text"] == "Oh, lovely."
    assert hers["ended_ms"] - hers["started_ms"] == 1000
    assert hers["interrupted"] is True, "her voice started while the audio was still playing"


def test_thinker_plays_one_soft_clip_after_the_delay_and_rotates():
    from pipecat.frames.frames import TTSAudioRawFrame
    from pipecat.processors.frame_processor import FrameDirection
    from voice import pipeline as p
    clip_a, clip_b = b"A" * 3840, b"B" * 3840  # two 40 ms frames each at 24 kHz
    pushed = []

    async def push(frame, *args):
        pushed.append(frame)

    async def run():
        thinker = p.Thinker([(clip_a, 24000), (clip_b, 24000)])
        thinker.push_frame = push
        await thinker.process_frame(p.TurnEnded(), FrameDirection.DOWNSTREAM)
        assert pushed == [], "the first clip waits for the thinking delay"
        await asyncio.sleep(0.12)
        first = b"".join(f.audio for f in pushed if isinstance(f, TTSAudioRawFrame))
        assert first == clip_a and len(pushed) == 2
        # sparingly: a second slow reply right away gets no clip
        await thinker.process_frame(p.TurnEnded(), FrameDirection.DOWNSTREAM)
        await asyncio.sleep(0.12)
        assert len(pushed) == 2
        return thinker

    old_delay, old_every = p.THINK_DELAY_S, p.CLIP_EVERY_S
    p.THINK_DELAY_S = 0.02
    try:
        thinker = asyncio.run(run())
        # once the cooldown has passed, the next clip in the rotation plays
        p.CLIP_EVERY_S = 0.0

        async def again():
            await thinker.process_frame(p.TurnEnded(), FrameDirection.DOWNSTREAM)
            await asyncio.sleep(0.12)
        asyncio.run(again())
        second = b"".join(f.audio for f in pushed[2:] if isinstance(f, TTSAudioRawFrame))
        assert second == clip_b and len(pushed) == 4
    finally:
        p.THINK_DELAY_S, p.CLIP_EVERY_S = old_delay, old_every


def test_thinker_stops_when_the_real_voice_or_her_voice_arrives():
    from pipecat.frames.frames import TTSAudioRawFrame
    from pipecat.processors.frame_processor import FrameDirection
    from voice import pipeline as p
    pushed = []

    async def push(frame, *args):
        pushed.append(frame)

    async def run():
        thinker = p.Thinker([(b"A" * 3840, 24000)])
        thinker.push_frame = push
        # the real reply arrives before the delay: the timer is cancelled, no clip plays
        await thinker.process_frame(p.TurnEnded(), FrameDirection.DOWNSTREAM)
        await thinker.process_frame(p.Drafted(1), FrameDirection.DOWNSTREAM)
        await asyncio.sleep(0.12)
        assert not [f for f in pushed if isinstance(f, TTSAudioRawFrame)]
        # her voice arrives before the delay: no clip either
        await thinker.process_frame(p.TurnEnded(), FrameDirection.DOWNSTREAM)
        await thinker.process_frame(p.VADUserStartedSpeakingFrame(), FrameDirection.DOWNSTREAM)
        await asyncio.sleep(0.12)
        assert not [f for f in pushed if isinstance(f, TTSAudioRawFrame)]

    old_delay = p.THINK_DELAY_S
    p.THINK_DELAY_S = 0.03
    try:
        asyncio.run(run())
    finally:
        p.THINK_DELAY_S = old_delay


# ---------- Deepgram word extraction ----------

def test_words_from_result_reads_a_saved_dict_reply():
    result = {"channel": {"alternatives": [{"words": [
        {"word": "um", "punctuated_word": "Um,", "start": 0.1234, "end": 0.5, "confidence": 0.91},
        {"word": "hello", "start": 0.56, "end": 0.9},
        {"word": "broken", "start": None, "end": 1.0},
        {"word": "there.", "punctuated_word": "there.", "start": 1.2, "end": 1.6,
         "confidence": None},
    ]}]}}
    assert pipeline._words_from_result(result) == [
        {"word": "Um", "start_ms": 123, "end_ms": 500, "conf": 0.91, "filler": True},
        {"word": "hello", "start_ms": 560, "end_ms": 900, "conf": 0.0, "filler": False},
        {"word": "there", "start_ms": 1200, "end_ms": 1600, "conf": 0.0, "filler": False},
    ]


def test_words_from_result_reads_a_live_sdk_like_object_the_same_way():
    item = lambda **kw: SimpleNamespace(**kw)  # noqa: E731
    alt = SimpleNamespace(words=[
        item(word="um", punctuated_word="Um,", start=0.1234, end=0.5, confidence=0.91),
        item(word="hello", punctuated_word=None, start=0.56, end=0.9),
        item(word="broken", start=None, end=1.0),
        item(word="there.", punctuated_word="there.", start=1.2, end=1.6, confidence=None),
    ])
    result = SimpleNamespace(channel=SimpleNamespace(alternatives=[alt]))
    assert pipeline._words_from_result(result) == [
        {"word": "Um", "start_ms": 123, "end_ms": 500, "conf": 0.91, "filler": True},
        {"word": "hello", "start_ms": 560, "end_ms": 900, "conf": 0.0, "filler": False},
        {"word": "there", "start_ms": 1200, "end_ms": 1600, "conf": 0.0, "filler": False},
    ]


def test_words_from_result_is_empty_when_there_are_no_words():
    assert pipeline._words_from_result(None) == []
    assert pipeline._words_from_result({"channel": {"alternatives": [{"words": []}]}}) == []
    assert pipeline._words_from_result({"channel": {"alternatives": [{"words": None}]}}) == []
    assert pipeline._words_from_result({"channel": {"alternatives": []}}) == []
    assert pipeline._words_from_result({"something": "else"}) == []
    assert pipeline._words_from_result(SimpleNamespace(channel=None)) == []


# ---------- providers: second language and pause style ----------

def clean_env(monkeypatch):
    for name in ("TTS_PROVIDER", "STT_PROVIDER", "ELEVENLABS_PAUSE_STYLE", "ELEVENLABS_BREAK_S",
                 "ELEVENLABS_LONG_BREAK_S", providers.ELEVENLABS_KEY_NAME, "SPEAKING_STYLE",
                 "ELEVENLABS_PAIR_OPENERS", "ELEVENLABS_CROSS_TURN", "DEEPGRAM_MODEL",
                 "STT_LANGUAGE", "STT_LANGUAGE_HINT"):
        monkeypatch.delenv(name, raising=False)


def test_second_language_reply_is_broken_up_word_by_word_and_latin_is_unchanged():
    break_up = providers._broken_up_for_second_language
    assert break_up("안녕하세요 만나서 반가워요") == "안녕하세요, 만나서, 반가워요."
    assert break_up("안녕하세요, 만나서 반가워요.") == "안녕하세요, 만나서, 반가워요."
    assert break_up("こんにちは。 元気ですか") == "こんにちは。 元気ですか."
    assert break_up("Привет как дела") == "Привет, как, дела."
    assert break_up("Hello there, friend. How are you?") == "Hello there, friend. How are you?"
    assert break_up("") == ""
    assert break_up("   ") == "   "  # no second-language script: unchanged, like any Latin text


def test_pause_style_setting_defaults_to_breaks_and_accepts_punctuation(monkeypatch):
    clean_env(monkeypatch)
    assert providers.pause_style() == "breaks"
    monkeypatch.setenv("ELEVENLABS_PAUSE_STYLE", "punctuation")
    assert providers.pause_style() == "punctuation"
    monkeypatch.setenv("ELEVENLABS_PAUSE_STYLE", "PUNCTUATION")
    assert providers.pause_style() == "punctuation"
    monkeypatch.setenv("ELEVENLABS_PAUSE_STYLE", "commas")
    with pytest.raises(ValueError, match="ELEVENLABS_PAUSE_STYLE"):
        providers.pause_style()


def test_punctuation_pause_style_sends_no_break_tags_and_never_speaks_a_tag(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    monkeypatch.setenv("ELEVENLABS_PAUSE_STYLE", "punctuation")
    transform = providers._speech_transform
    reply = "Oh[pause] that's hard.[long pause] I'm here."
    out = asyncio.run(transform(reply, "sentence"))
    assert out == "Oh, that's hard. I'm here."
    assert "break" not in out and "<" not in out
    assert asyncio.run(transform("[pause] Hello there.", "sentence")) == "Hello there."
    # a second-language reply gets the comma pauses too, with no tag
    assert asyncio.run(transform("안녕하세요 만나서 반가워요", "sentence")) == \
        "안녕하세요, 만나서, 반가워요."


def test_default_break_style_still_uses_break_tags_and_drops_a_leading_one(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "elevenlabs")
    transform = providers._speech_transform
    out = asyncio.run(transform("Oh[pause] that's hard.[long pause] I'm here.", "sentence"))
    assert '<break time="0.4s" />' in out and '<break time="0.9s" />' in out
    assert asyncio.run(transform("[pause] Hello there.", "sentence")) == "Hello there."


def test_kokoro_gets_clean_punctuation_whatever_the_pause_style(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("TTS_PROVIDER", "kokoro")
    monkeypatch.setenv("ELEVENLABS_PAUSE_STYLE", "punctuation")
    out = asyncio.run(providers._speech_transform("Oh[pause] that's hard.", "sentence"))
    assert out == "Oh, that's hard."


def test_no_synthesized_breath_clips_are_used_for_thinking_sounds():
    # JM heard the synthesized noise breaths as a "whoosh" (2026-12-18): only real spoken
    # thinking sounds remain.
    assert not hasattr(providers, "breath_clips")
    assert not hasattr(providers, "with_breaths")


# ---------- live_call: session wiring and the end-of-call job ----------

def test_finish_call_closes_the_call_then_runs_the_post_call_job():
    from voice.testing import live_call
    done = []

    class FakeSession:
        call_id = "call-1"

        def end(self, log, status, end_reason):
            done.append(("end", status, end_reason))
            return 79

        def close(self):
            done.append(("close",))

        def process(self):
            done.append(("process",))
            return "review-1"

    log = SimpleNamespace(turns=[{"ended_ms": 1000}], moves=[{}])
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=True, postcall=True))
    assert done == [("end", contract.CallStatus.COMPLETED, contract.EndReason.GOODBYE),
                    ("close",), ("process",)]


def test_finish_call_uses_line_drop_when_the_browser_did_not_press_stop():
    from voice.testing import live_call
    done = []

    class FakeSession:
        call_id = "call-1"

        def end(self, log, status, end_reason):
            done.append((status, end_reason))
            return 5

        def close(self):
            done.append("closed")

        def process(self):
            done.append("processed")
            return "review-1"

    log = SimpleNamespace(turns=[{"ended_ms": 1000}], moves=[])
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=False, postcall=True))
    assert done == [(contract.CallStatus.COMPLETED, contract.EndReason.LINE_DROP),
                    "closed", "processed"]


def test_finish_call_marks_a_silent_call_dropped_and_skips_the_post_call_job():
    from voice.testing import live_call
    done = []

    class FakeSession:
        call_id = "call-1"

        def end(self, log, status, end_reason):
            done.append((status, end_reason))
            return 0

        def close(self):
            done.append("closed")

        def process(self):
            done.append("processed")
            return "review-1"

    log = SimpleNamespace(turns=[], moves=[])
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=True, postcall=True))
    assert done == [(contract.CallStatus.DROPPED, contract.EndReason.LINE_DROP), "closed"]


def test_finish_call_skips_the_post_call_job_when_asked_and_keeps_going_if_it_fails():
    from voice.testing import live_call
    done = []

    class FakeSession:
        call_id = "call-1"

        def end(self, log, status, end_reason):
            done.append("end")
            return 12

        def close(self):
            done.append("closed")

        def process(self):
            done.append("processed")
            raise RuntimeError("the judge is down")

    log = SimpleNamespace(turns=[{"ended_ms": 1000}], moves=[])
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=True, postcall=False))
    assert done == ["end", "closed"]
    done.clear()
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=True, postcall=True))
    assert done == ["end", "closed", "processed"], "a failing post-call job is logged, not raised"


def test_finish_call_does_not_run_the_post_call_job_when_closing_the_row_fails():
    from voice.testing import live_call
    done = []

    class FakeSession:
        call_id = "call-1"

        def end(self, log, status, end_reason):
            raise RuntimeError("database gone")

        def close(self):
            done.append("closed")

        def process(self):
            done.append("processed")
            return "review-1"

    log = SimpleNamespace(turns=[{"ended_ms": 1000}], moves=[])
    asyncio.run(live_call._finish_call(FakeSession(), log, ended_by_user=True, postcall=True))
    assert done == ["closed"], "the connection is still closed and no review is run"


def test_make_app_wires_the_session_into_the_call_log_and_saves_the_call(monkeypatch):
    import time as clock
    from fastapi.testclient import TestClient
    from voice.testing import live_call
    seen = {}

    class FakeSession:
        call_id = "call-1"

        def __init__(self):
            seen["session"] = self
            seen["updates"] = []

        def on_turn(self, row):
            seen.setdefault("turns", []).append(row)

        def on_move(self, row):
            seen.setdefault("moves", []).append(row)

        def on_update(self, row):
            seen["updates"].append(row)

        @property
        def next_turn_no(self):
            return 7

        async def on_flag(self, *args):
            return None

        def end(self, log, status, end_reason):
            seen["end"] = (status, end_reason)
            return 30

        def close(self):
            seen["closed"] = True

        def process(self):
            seen["processed"] = True
            return "review-1"

    async def fake_respond(microphone, speaker, **kwargs):
        log = kwargs["log"]
        seen["log"] = log
        seen["on_flag"] = kwargs.get("on_flag")
        seen["opening"] = kwargs.get("opening")
        log.her_started()
        log.her_turn("Hello there.")
        log.reply_text("Hi, [pause] it's good to hear you.")
        log.audio(16000, 16000)
        log.reply_end()
        stop = kwargs["stop"]
        while not stop.is_set():  # wait for the browser's "end" so the call counts as a goodbye
            await asyncio.sleep(0.005)
        return pipeline.Reply(heard="Hello there.", said="Hi, it's good to hear you.")

    monkeypatch.setattr(pipeline, "respond", fake_respond)
    client = TestClient(live_call.make_app(session_factory=FakeSession))
    with client.websocket_connect("/ws") as ws:
        ws.send_bytes(b"\x00\x00" * 160)
        ws.send_text("end")
        with pytest.raises(Exception):
            ws.receive_bytes()
    deadline = clock.monotonic() + 5
    while "processed" not in seen and clock.monotonic() < deadline:
        clock.sleep(0.02)
    log = seen["log"]
    assert isinstance(log, pipeline.CallLog)
    assert log.on_turn == seen["session"].on_turn and log.on_move == seen["session"].on_move
    assert log.on_update == seen["session"].on_update
    assert seen["opening"] == live_call.OPENING
    assert seen["on_flag"] == seen["session"].on_flag
    assert [t["turn_no"] for t in seen["turns"]] == [7, 8], "numbering continues from next_turn_no"
    assert seen["turns"][0]["text"] == "Hello there."
    assert seen["turns"][1]["text"] == "Hi, it's good to hear you."
    assert seen["end"] == (contract.CallStatus.COMPLETED, contract.EndReason.GOODBYE)
    assert seen["closed"] is True and seen["processed"] is True


# ---------- style, brief: gentle style and one question at a time ----------

def test_gentle_style_line_and_the_brain_request_carrying_it(monkeypatch):
    from voice import style
    clean_env(monkeypatch)
    assert style.style_line() == ""
    monkeypatch.setenv("SPEAKING_STYLE", "gentle")
    assert style.style_line() == style.GENTLE
    assert "[pause]" in style.GENTLE
    assert 'Do not start a reply with "um", "uh", "mm" or "hmm"' in style.GENTLE
    assert 'one "mm" or "oh"' in style.NATURAL and 'one "mm" or "oh"' not in style.GENTLE
    monkeypatch.setenv("SPEAKING_STYLE", "natural")
    assert style.style_line() == style.NATURAL
    monkeypatch.setenv("SPEAKING_STYLE", "shouty")
    with pytest.raises(ValueError, match="SPEAKING_STYLE"):
        style.style_line()
    # the brain sends the prompt plus the gentle line, and nothing else, without a context
    clean_env(monkeypatch)
    seen = {}

    async def fake(**kwargs):
        seen.update(kwargs)
        message = type("M", (), {"content": "That sounds nice."})
        return type("R", (), {"choices": [type("C", (), {"message": message})]})

    monkeypatch.setattr(pipeline.litellm, "acompletion", fake)
    monkeypatch.setattr(pipeline, "_pace", pipeline.Pace())
    # a made-up key name (no *_API_KEY literal, like the A3 offline check): the brain call is fake
    monkeypatch.setenv("FAKE_BRAIN_TOKEN", "not-a-real-key")
    monkeypatch.setenv("SPEAKING_STYLE", "gentle")
    asyncio.run(pipeline.Brain(None, "FAKE_BRAIN_TOKEN")._write(
        [{"role": "user", "content": "I had a quiet morning."}]))
    system = seen["messages"][0]["content"]
    assert system == pipeline.PROMPT + "\n\n" + style.GENTLE


def test_brief_holds_back_the_intention_after_a_companion_question():
    import json
    from tests.contract.docspec import ROOT
    from voice import brief
    context = json.loads((ROOT / "tests/voice/fixtures/a6_context_alpha_c101.json").read_text())
    line = "If it fits, you may gently bring up:"
    assert line in brief.brief(context, [], "follow_up")
    asked = [{"turn_no": 1, "speaker": "resident", "text": "Hello."},
             {"turn_no": 2, "speaker": "companion", "text": "How are you today?"}]
    assert line not in brief.brief(context, asked, "follow_up"), "one question at a time"
    assert line not in brief.brief(context, asked + [
        {"turn_no": 3, "speaker": "resident", "text": "I am well."}], "follow_up")
    assert line in brief.brief(context, asked + [
        {"turn_no": 3, "speaker": "resident", "text": "I am well."},
        {"turn_no": 4, "speaker": "companion", "text": "That is good to hear."}], "follow_up")
    told = [{"turn_no": 1, "speaker": "resident", "text": "Hello."},
            {"turn_no": 2, "speaker": "companion", "text": "That sounds like a good morning."}]
    assert line in brief.brief(context, told, "follow_up")
