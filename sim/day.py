"""One simulated resident, one call a day, saved in the contract's shape."""
import datetime as dt
import random
import uuid

from db import contract
from sim import companion, llm, resident, speech
from sim.persona import draw_persona

CALL_TIME = dt.time(17, 0, tzinfo=dt.UTC)


def new_id(mode: contract.DataSource) -> str:
    """Fake ids start fa4e, so fake rows can never pass for sim ones."""
    value = str(uuid.uuid4())
    return contract.FAKE_ID_PREFIX + value[4:] if mode == contract.DataSource.FAKE else value


def resident_row(card: dict, mode: contract.DataSource) -> dict:
    fake = mode == contract.DataSource.FAKE
    return {"id": new_id(mode), "first_name": card["name"],
            "last_name": contract.FAKE_LAST_NAME if fake else card["last_name"],
            "preferred_name": card["name"], "birth_year": dt.date.today().year - card["age"],
            "persona_notes": f"Enjoys {' and '.join(card['hobbies'])}.",
            "is_simulated": True, "sim_persona": card}


def talk(card: dict, resident_id: str, call_id: str, seed: int, day: int) -> list[dict]:
    """The call itself. Each turn carries its director move (companion) or words (resident)."""
    rng = random.Random(f"call:{seed}:{day}")
    context = companion.load_context(resident_id, call_id)
    context["sim_seed"] = seed
    long_pause_chance = 0.01 + card["decline"]["long_pause_per_day"] * (day - 1)
    turns: list[dict] = []
    clock = 0

    def add(speaker, line, gap_ms, word_ms, pause_chance, **extra):
        nonlocal clock
        text = speech.clean(line)
        words = speech.time_words(text, clock + gap_ms, rng, word_ms, pause_chance)
        clock = words[-1]["end_ms"]
        turns.append({"turn_no": len(turns) + 1, "speaker": speaker, "text": text,
                      "started_ms": words[0]["start_ms"], "ended_ms": clock, **extra})
        return words

    exchanges = rng.randint(5, 6)
    for i in range(exchanges + 1):
        context["closing"] = i == exchanges
        move = companion.pick_move(context, turns)
        add(contract.Speaker.COMPANION, companion.reply(context, turns, move), 400, (220, 420), 0.0,
            move=move)
        if i == exchanges:
            return turns
        delay = rng.randint(500, 1600)
        line = resident.say(card, turns, rng.choice(resident.NUDGES), seed)
        words = add(contract.Speaker.RESIDENT, line, delay, (240, 520), long_pause_chance,
                    reply_delay_ms=delay)
        turns[-1].update(words=words, **speech.counts(words))


def save_call(conn, call_id: str, started: dt.datetime, turns: list[dict],
              rating: resident.Rating) -> None:
    for turn in turns:
        move = turn.pop("move", None)
        contract.insert(conn, "turns", {"call_id": call_id, **turn})
        if move:
            contract.insert(conn, "director_moves",
                            {"call_id": call_id, **move.model_dump(), "model": "sim-stub"})
    contract.insert(conn, "resident_ratings",
                    {"call_id": call_id, "source": contract.RatingSource.SIM_PRIVATE,
                     **rating.model_dump()})
    ms = turns[-1]["ended_ms"]
    conn.execute("update calls set status = %s, end_reason = %s, ended_at = %s, duration_s = %s "
                 "where id = %s",
                 [contract.CallStatus.COMPLETED, contract.EndReason.GOODBYE,
                  started + dt.timedelta(milliseconds=ms), round(ms / 1000), call_id])


def run(conn, seed: int, days: int, starts_on: dt.date) -> str:
    """One sim run: a new resident from the seed and one call per day. Returns the run id."""
    mode = contract.data_mode()
    card = draw_persona(seed)
    person = contract.insert(conn, "residents", resident_row(card, mode))
    run_id = contract.insert(conn, "sim_runs", {
        "id": new_id(mode), "resident_id": person["id"],
        "label": f"{card['name'].lower()}-{days}d-seed{seed}", "missions_on": False,
        "days": days, "starts_on": starts_on, "model": f"ollama/{llm.model_name()}",
        "seed": seed, "status": contract.SimRunStatus.RUNNING})["id"]
    conn.commit()
    try:
        llm.reset(seed)
        for day in range(1, days + 1):
            started = dt.datetime.combine(starts_on + dt.timedelta(days=day - 1), CALL_TIME)
            call_id = new_id(mode)
            contract.insert(conn, "calls", {
                "id": call_id, "resident_id": person["id"], "sim_run_id": run_id,
                "sim_day": day, "scheduled_at": started, "started_at": started,
                "status": contract.CallStatus.IN_PROGRESS})
            conn.commit()  # load_context reads on its own connection
            turns = talk(card, str(person["id"]), call_id, seed, day)
            rating = resident.rate(card, turns, seed)
            save_call(conn, call_id, started, turns, rating)
            conn.commit()
            print(f"sim: seed={seed} day={day} call={call_id} turns={len(turns)}", flush=True)
    except BaseException:
        conn.rollback()
        conn.execute("update calls set status = %s, end_reason = %s "
                     "where sim_run_id = %s and status = %s",
                     [contract.CallStatus.ERROR, contract.EndReason.ERROR, run_id,
                      contract.CallStatus.IN_PROGRESS])
        conn.execute("update sim_runs set status = %s where id = %s",
                     [contract.SimRunStatus.FAILED, run_id])
        conn.commit()
        raise
    conn.execute("update sim_runs set status = %s where id = %s",
                 [contract.SimRunStatus.DONE, run_id])
    conn.commit()
    return str(run_id)
