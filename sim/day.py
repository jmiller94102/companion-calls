"""One simulated resident, one call a day, saved in the contract's shape."""
import datetime as dt
import random
import sys
import uuid

from db import contract
from sim import companion, llm, resident, speech
from sim.persona import draw_persona

CALL_TIME = dt.time(17, 0, tzinfo=dt.UTC)
CONSENT_TIME = dt.time(12, 0, tzinfo=dt.UTC)
SIM_CONSENT_TEXT = "sim-v1"
# A line she says again, word for word, when the decline profile repeats a story.
FILLER_PREFIXES = ["Um, uh, ", "Uh, um, "]
MIN_REPEAT_WORDS = 8  # a repeated line is a story, not a yes or a hello
# Added to the prompt when a reply had no spoken words after cleaning (sim/day.py ask).
RETRY_HINT = ("Reply with the words you say aloud only: no stage directions, no speaker "
              "labels, no quotation marks.")


def earlier_lines(conn, resident_id, day_no: int) -> list[str]:
    """Her own lines from calls 3 to 10 days before day_no, long enough to be a story."""
    rows = conn.execute(
        "select t.text from turns t join calls c on c.id = t.call_id "
        "where c.resident_id = %s and c.sim_day between %s and %s and t.speaker = %s",
        [resident_id, day_no - 10, day_no - 3, contract.Speaker.RESIDENT]).fetchall()
    return [r["text"] for r in rows if len(r["text"].split()) >= MIN_REPEAT_WORDS]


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


def talk(card: dict, resident_id: str, call_id: str, seed: int, day: int,
         her_earlier_lines: list[str] = (), mission_goals: list[dict] = ()) -> list[dict]:
    """The call itself. Each turn carries its director move (companion) or words (resident).
    mission_goals are the open goals of this call's mission (missions on), or none."""
    rng = random.Random(f"call:{seed}:{day}")
    context = companion.load_context(resident_id, call_id)
    context["sim_seed"] = seed
    context["mission_goals"] = list(mission_goals)
    profile = card["decline"]
    step_after = profile.get("step_after_calls")
    declining = step_after is not None and day > step_after
    long_pause_chance = 0.01 + profile["long_pause_per_day"] * (day - 1)
    if declining:
        long_pause_chance = profile["long_pause_chance_after"]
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

    def ask(model_line, base_seed: int) -> str:
        """The model's line, asked again while it has no spoken words after cleaning: an
        empty answer, a bare stage direction or a lone speaker label is not a line. Each
        retry uses a fresh seed and asks for spoken words only (the same request is not fixed
        across the model's cache states), and nothing is ever canned: the last answer goes
        back to speech.clean, which raises on it."""
        line = ""
        for attempt in range(llm.EMPTY_ATTEMPTS):
            line = model_line(base_seed + attempt, RETRY_HINT if attempt else "")
            try:
                speech.clean(line)
                return line
            except ValueError:
                print(f"sim: the reply for seed {base_seed + attempt} had no spoken words "
                      f"({line[:60]!r}), asking again", file=sys.stderr, flush=True)
        return line

    def companion_line(at_seed: int, hint: str) -> str:
        context["sim_seed"] = at_seed
        context["retry_hint"] = hint
        return companion.reply(context, turns, move)

    def resident_line(at_seed: int, hint: str) -> str:
        nudge = " ".join(part for part in (rng.choice(resident.NUDGES), hint) if part)
        return resident.say(card, turns, nudge, at_seed)

    exchanges = rng.randint(5, 6)
    for i in range(exchanges + 1):
        context["closing"] = i == exchanges
        move = companion.pick_move(context, turns)
        add(contract.Speaker.COMPANION, ask(companion_line, seed), 400, (220, 420), 0.0,
            move=move)
        if i == exchanges:
            return turns
        delay = rng.randint(500, 1600)
        if declining and her_earlier_lines and rng.random() < profile["repeat_chance_after"]:
            line = rng.choice(her_earlier_lines)  # she tells the same story again
        else:
            line = ask(resident_line, seed)
            if declining and rng.random() < profile["filler_chance_after"]:
                line = rng.choice(FILLER_PREFIXES) + line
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


def _consent(conn, resident_id, starts_on: dt.date) -> None:
    """The simulated resident's speech-analysis consent, shared with a clinician."""
    exists = conn.execute("select 1 from consents where resident_id = %s and kind = %s",
                          [resident_id, contract.ConsentKind.SPEECH_ANALYSIS]).fetchone()
    if not exists:
        contract.insert(conn, "consents", {
            "resident_id": resident_id, "kind": contract.ConsentKind.SPEECH_ANALYSIS,
            "consented": True, "share_with": contract.ShareWith.CLINICIAN,
            "consent_text_version": SIM_CONSENT_TEXT,
            "consented_at": dt.datetime.combine(starts_on, CONSENT_TIME)})


def start_mission(resident_id: str, call_id: str) -> list[dict]:
    """Plan the mission for one call (B8 planner) and return its open goals."""
    from scoring import missions as planner
    mission_id = planner.plan_mission(resident_id, call_id)
    with contract.connect() as conn:
        rows = conn.execute(
            "select id, kind, text from mission_goals where mission_id = %s and status = %s"
            " order by id", [mission_id, contract.GoalStatus.OPEN]).fetchall()
    return [dict(r) for r in rows]


def run(conn, seed: int, days: int, starts_on: dt.date, kind: str | None = None,
        analyze: bool = False, missions: bool = False) -> str:
    """One sim run: a new resident from the seed and one call per day. Returns the run id.

    kind picks a planted future (sim/persona.py DECLINE_KINDS). With analyze, each saved call
    is measured (call_speech_metrics), the baselines are refreshed and a clinician flag is
    raised when the sustained rule holds (scoring/flags.py). With missions, a mission is
    planned before each call (scoring.missions.plan_mission), the companion may steer to an
    open goal, and the goal a steer aimed at is covered after the call (update_mission)."""
    mode = contract.data_mode()
    card = draw_persona(seed, kind)
    person = contract.insert(conn, "residents", resident_row(card, mode))
    label = (f"{card['name'].lower()}-{days}d-seed{seed}" + (f"-{kind}" if kind else "")
             + ("-missions" if missions else ""))
    run_id = contract.insert(conn, "sim_runs", {
        "id": new_id(mode), "resident_id": person["id"],
        "label": label, "missions_on": missions,
        "days": days, "starts_on": starts_on, "model": f"ollama/{llm.model_name()}",
        "seed": seed, "status": contract.SimRunStatus.RUNNING})["id"]
    if analyze:
        _consent(conn, person["id"], starts_on)
    conn.commit()
    repeats = card["decline"].get("repeat_chance_after")
    if analyze:
        from scoring import flags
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
            mission_goals = []
            if missions:
                mission_goals = start_mission(str(person["id"]), call_id)
            lines = earlier_lines(conn, str(person["id"]), day) if repeats else []
            turns = talk(card, str(person["id"]), call_id, seed, day, lines, mission_goals)
            rating = resident.rate(card, turns, seed)
            save_call(conn, call_id, started, turns, rating)
            conn.commit()
            if mission_goals:
                from scoring import postcall
                postcall.update_mission(conn, call_id)
                conn.commit()
            who = f" persona={kind}" if kind else ""
            print(f"sim: seed={seed}{who} day={day} call={call_id} turns={len(turns)}", flush=True)
            if analyze:
                flag = flags.process_call(conn, call_id)["flag"]
                conn.commit()
                if flag:
                    print(f"sim: seed={seed}{who} day={day} clinician flag {flag['id']} "
                          f"({len(flag['metrics'])} metrics, {flag['weeks_sustained']} weeks)",
                          flush=True)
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
