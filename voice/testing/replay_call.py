"""Load a recording of both voices as one call, with its turns (milestone A2, journey J1).

    python -m voice.testing.replay_call [--reply saved_reply.json] [--resident ID]

Who speaks when comes from the speakers file (milestone 13); the words come from speech-to-text.
--reply reads a saved speech-to-text reply, so nothing is sent. Without it the audio goes to
Deepgram with DEEPGRAM_API_KEY, which must already be in the environment."""
import argparse
import datetime as dt
import json
import pathlib
import uuid
import wave

from db import contract
from voice import stt

GOLDEN = contract.ROOT / "fixtures/golden"
AUDIO = GOLDEN / "raw/sample_call.wav"
SPEAKERS = GOLDEN / "sample_call.speakers.json"
PAUSE_MS = 250
LONG_PAUSE_MS = 2000


def split_turns(segments):
    """The turns in the speakers file: back-to-back segments of one role are one turn."""
    turns = []
    for s in sorted(segments, key=lambda s: s["start"]):
        if turns and turns[-1]["role"] == s["role"]:
            turns[-1]["end_ms"] = round(s["end"] * 1000)
        else:
            turns.append({"role": contract.Speaker(s["role"]), "start_ms": round(s["start"] * 1000),
                          "end_ms": round(s["end"] * 1000), "words": [], "text": []})
    return turns


def place_words(turns, transcript):
    """Each word goes to the turn holding its middle, or to the nearest turn."""
    for word, written in zip(transcript.words, transcript.punctuated, strict=True):
        middle = (word.start_ms + word.end_ms) / 2
        turn = min(turns, key=lambda t: max(t["start_ms"] - middle, middle - t["end_ms"], 0))
        turn["words"].append(word)
        turn["text"].append(written)


def resident_columns(words, previous):
    """The columns only her turns have. `previous` is the turn before this one."""
    gaps = [b.start_ms - a.end_ms for a, b in zip(words, words[1:])]
    delay = None
    if words and previous and previous["role"] == contract.Speaker.COMPANION:
        delay = max(words[0].start_ms - previous["end_ms"], 0)
    return {"words": [w.model_dump() for w in words],
            "asr_confidence": sum(w.conf for w in words) / len(words) if words else None,
            "filler_count": sum(w.filler for w in words),
            "pause_count": sum(g > PAUSE_MS for g in gaps),
            "long_pause_count": sum(g > LONG_PAUSE_MS for g in gaps),
            "reply_delay_ms": delay}


def turn_rows(call_id, turns):
    rows, previous = [], None
    for number, turn in enumerate(turns, start=1):
        row = {"id": uuid.uuid4(), "call_id": call_id, "turn_no": number,
               "speaker": turn["role"],
               "text": " ".join(turn["text"]),
               "started_ms": turn["start_ms"], "ended_ms": turn["end_ms"]}
        if turn["role"] == contract.Speaker.RESIDENT:
            row.update(resident_columns(turn["words"], previous))
        rows.append(row)
        previous = turn
    return rows


def replay(conn, resident_id, wav=AUDIO, speakers=SPEAKERS, reply=None, transport=None,
           key_name="DEEPGRAM_API_KEY", now=None, said=None, duration=None, summary=None):
    """Saves one call and its turns, all or nothing. Returns the call's id.
    Takes the key's name; `transport` replaces the network. `said` is the companion's words when
    speech-to-text did not hear them (a call she was answered in); `duration` is the call's
    seconds when the audio is only her side; `summary` is saved as calls.summary (a replay
    marker for the demo fallback, A8).

    A saved reply that is Deepgram's error body saves status error, end_reason error and no
    turns. A reply with no words (a silent clip) saves status missed, end_reason no_answer and no
    turns. A live speech-to-text failure still raises stt.STTError and saves nothing (A2)."""
    mode = contract.data_mode()
    resident = conn.execute("select data_source from residents where id = %s", [resident_id]).fetchone()
    if resident is None or resident["data_source"] != mode:
        raise ValueError(f"no {mode} resident {resident_id}")
    turns = split_turns(json.loads(pathlib.Path(speakers).read_text()))
    if duration is None:
        with wave.open(str(wav)) as audio:
            duration = round(audio.getnframes() / audio.getframerate())
    status, end_reason = contract.CallStatus.COMPLETED, contract.EndReason.GOODBYE
    if reply:
        body = json.loads(pathlib.Path(reply).read_text())
        transcript = None if stt.is_error_reply(body) else stt.from_reply(body)
    else:
        transcript = stt.transcribe(wav, key_name=key_name, transport=transport)
    if transcript is None:
        status, end_reason, turns = contract.CallStatus.ERROR, contract.EndReason.ERROR, []
    elif not transcript.words and said is None:
        status, end_reason, turns = contract.CallStatus.MISSED, contract.EndReason.NO_ANSWER, []
    else:
        place_words(turns, transcript)
        if said is not None:
            for turn in turns:
                if turn["role"] == contract.Speaker.COMPANION:
                    turn["text"] = [said]

    ended = now or dt.datetime.now(dt.UTC)
    started = ended - dt.timedelta(seconds=duration)
    call_id = uuid.uuid4()
    with conn.transaction():
        contract.insert(conn, "calls", {
            "id": call_id, "resident_id": resident_id, "scheduled_at": started, "started_at": started,
            "ended_at": ended, "status": status, "end_reason": end_reason,
            "duration_s": duration, "summary": summary})
        for row in turn_rows(call_id, turns):
            contract.insert(conn, "turns", row)
    return call_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--audio", default=AUDIO)
    parser.add_argument("--speakers", default=SPEAKERS)
    parser.add_argument("--reply", help="a saved speech-to-text reply; nothing is sent")
    parser.add_argument("--resident", help="resident id; in fake mode, the first seeded one")
    args = parser.parse_args(argv)
    contract.assert_data_mode()
    if args.resident is None and contract.data_mode() != contract.DataSource.FAKE:
        parser.error("--resident is needed outside fake mode")
    with contract.connect() as conn:
        resident = args.resident or conn.execute(
            "select id from residents where data_source = %s order by id limit 1",
            [contract.DataSource.FAKE]).fetchone()["id"]
        call_id = replay(conn, resident, wav=args.audio, speakers=args.speakers, reply=args.reply)
        count = conn.execute("select count(*) n from turns where call_id = %s", [call_id]).fetchone()["n"]
    print(f"call {call_id}: {count} turns")


if __name__ == "__main__":
    main()
