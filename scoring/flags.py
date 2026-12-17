"""Baselines and clinician flags from call_speech_metrics, in plain code: no model, no network.

A resident's baseline is the median and spread (median absolute deviation) of the first
BASELINE_CALLS good-quality calls for each tracked metric. After each good call, the trailing
WINDOW_DAYS days of good calls are compared with the baseline: a metric has moved when their
median is past the baseline, in the direction that concerns, by more than
max(SPREAD_MULTIPLE * spread, the metric's floor). A flag is raised on the first day the move
holds in WEEKS_SUSTAINED weekly windows in a row (the window ending today and the one ending
WINDOW_DAYS days earlier): "several metrics move the same way for 2 weeks in a row".

Flags report changes in conversation for a clinician to review. They are never a diagnosis,
never told to the resident, and raised only when her speech_analysis consent allows sharing
with a clinician. The limits below are this prototype's choices, not validated ones.

Two ways in: process_call() runs the sim's daily rule (decision, trailing 7-day windows, at
least MIN_METRICS_MOVED metrics), and check_resident() is the weekly flag job (calendar weeks
Monday to Sunday, at least WEEKLY_MIN_METRICS metrics, SUSTAINED_WEEKS in a row) that the J4
journey and the dashboard's flag job call.
"""
import datetime as dt
import statistics

from db import contract
from scoring import metrics as speech
from sim.speech import LONG_PAUSE_MS

BASELINE_CALLS = 10      # the first 10 good-quality calls make the baseline
WINDOW_DAYS = 7          # trailing days for the weekly comparison
WINDOW_MIN_CALLS = 4     # fewer good calls than this in a window: nothing to compare
WEEKS_SUSTAINED = 2      # weekly windows in a row the move must hold
# "several metrics move the same way"
MIN_METRICS_MOVED = 3
SPREAD_MULTIPLE = 2.0    # past the baseline by this many spreads (MAD)

# metric -> (direction that concerns, smallest change that counts)
TRACKED = {
    "long_pause_count": ("higher", 2.0),
    "fillers_per_100w": ("higher", 1.5),
    "repeats_across_days": ("higher", 1.0),
    "words_per_minute": ("lower", 10.0),
    "reply_delay_ms_median": ("higher", 300.0),
}
# How the summary names each moved metric. Changes in conversation only: no diagnosis.
WORSE = {
    "long_pause_count": "longer pauses",
    "fillers_per_100w": "more fillers",
    "repeats_across_days": "repeated stories",
    "words_per_minute": "slower speech",
    "reply_delay_ms_median": "longer reply delays",
}
MAX_EXCERPTS = 5


def _day(value) -> dt.date:
    """The UTC date of a call_started_at (a datetime) or a date itself."""
    if isinstance(value, dt.datetime):
        return value.astimezone(dt.UTC).date() if value.tzinfo else value.date()
    return value


def median(values) -> float:
    return float(statistics.median(values))


def mad(values, centre) -> float:
    return float(statistics.median(abs(v - centre) for v in values))


# ---------- the rules, as plain functions over call_speech_metrics rows ----------

def good_calls(calls) -> list[dict]:
    """The calls whose speech can be measured (quality_ok), oldest first."""
    return sorted((c for c in calls if c["quality_ok"]),
                  key=lambda c: c["call_started_at"])


def baselines(calls) -> dict:
    """{metric: {median, spread, n_calls, window_start_on, window_end_on}} from the first
    BASELINE_CALLS good-quality calls; {} until there are that many."""
    good = good_calls(calls)
    if len(good) < BASELINE_CALLS:
        return {}
    first = good[:BASELINE_CALLS]
    out = {}
    for metric in TRACKED:
        values = [float(c[metric]) for c in first if c[metric] is not None]
        if len(values) < BASELINE_CALLS:
            continue  # a good call without this metric: it cannot be tracked
        med = median(values)
        out[metric] = {"median": med, "spread": mad(values, med), "n_calls": len(values),
                       "window_start_on": _day(first[0]["call_started_at"]),
                       "window_end_on": _day(first[-1]["call_started_at"])}
    return out


def threshold(metric: str, base: dict) -> float:
    return max(SPREAD_MULTIPLE * base["spread"], TRACKED[metric][1])


def moved(metric: str, now: float, base: dict) -> bool:
    """True when now is past the baseline, in the direction that concerns, by more than
    max(SPREAD_MULTIPLE * spread, the metric's floor). Strictly past."""
    direction, _ = TRACKED[metric]
    change = now - base["median"]
    past = threshold(metric, base)
    return change > past if direction == "higher" else -change > past


def window(calls, ends_on: dt.date) -> list[dict]:
    """The good-quality calls in the WINDOW_DAYS days ending on ends_on, that day included."""
    start = ends_on - dt.timedelta(days=WINDOW_DAYS - 1)
    return [c for c in good_calls(calls) if start <= _day(c["call_started_at"]) <= ends_on]


def moved_in(calls, base: dict, ends_on: dt.date) -> dict:
    """The metrics that moved in the weekly window ending on ends_on: {metric: {...}}."""
    rows = window(calls, ends_on)
    if len(rows) < WINDOW_MIN_CALLS:
        return {}
    out = {}
    for metric in TRACKED:
        if metric not in base:
            continue
        values = [float(c[metric]) for c in rows if c[metric] is not None]
        if not values:
            continue
        now = median(values)
        if moved(metric, now, base[metric]):
            out[metric] = {"baseline": base[metric]["median"], "now": now,
                           "change": round(now - base[metric]["median"], 3),
                           "threshold": round(threshold(metric, base[metric]), 3)}
    return out


def weeks_sustained(calls, base: dict, ends_on: dt.date) -> int:
    """Weekly windows in a row that show the move: the one ending on ends_on, then the one
    WINDOW_DAYS earlier, and so on, stopping at the first that does not."""
    weeks = 0
    while len(moved_in(calls, base, ends_on - dt.timedelta(days=WINDOW_DAYS * weeks))) \
            >= MIN_METRICS_MOVED:
        weeks += 1
    return weeks


def decision(calls, ends_on: dt.date) -> dict | None:
    """The flag to raise on the call of ends_on, or None.

    None until there is a baseline; only on the day of a good-quality call; only the first
    day the sustained rule holds (it did not already hold on the previous good call's day),
    so one sustained episode raises one flag.
    """
    good = [c for c in good_calls(calls) if _day(c["call_started_at"]) <= ends_on]
    if not good or _day(good[-1]["call_started_at"]) != ends_on:
        return None
    base = baselines(good)
    if not base:
        return None
    weeks = weeks_sustained(good, base, ends_on)
    if weeks < WEEKS_SUSTAINED:
        return None
    if len(good) > 1 and weeks_sustained(good, base, _day(good[-2]["call_started_at"])) \
            >= WEEKS_SUSTAINED:
        return None  # the same episode, already flagged
    moving = moved_in(good, base, ends_on)
    if len(moving) < MIN_METRICS_MOVED:
        return None
    return {"weeks_sustained": weeks, "metrics": moving, "window": window(good, ends_on)}


def summary(weeks: int, moving: dict) -> str:
    """One line in plain words, from the numbers alone. Never a diagnosis."""
    phrases = [WORSE[m] for m in TRACKED if m in moving]
    if len(phrases) == 1:
        listed = phrases[0]
    else:
        listed = ", ".join(phrases[:-1]) + " and " + phrases[-1]
    return (f"Changes in conversation over {weeks} weeks: {listed}. "
            "Research prototype, not a diagnosis.")


def consent_allows(row: dict | None) -> bool:
    """Her speech_analysis consent allows sharing with a clinician."""
    return bool(row and row["consented"] and row["withdrawn_at"] is None
                and row["share_with"] in (contract.ShareWith.CLINICIAN,
                                          contract.ShareWith.CLINICIAN_AND_FAMILY))


def signs(turn: dict, earlier_sentences: list[set]) -> list[str]:
    """What a turn of hers shows a clinician, if anything: a long pause, a repeated story,
    fillers. earlier_sentences are content-word sets from her calls 3 to 10 days before."""
    found = []
    words = turn["words"] or []
    if any(b["start_ms"] - a["end_ms"] > LONG_PAUSE_MS for a, b in zip(words, words[1:])):
        found.append("long pause")
    if any(speech.same_story(speech.content(s), old)
           for s in speech.sentences(turn["text"]) for old in earlier_sentences):
        found.append("repeated story")
    if any(w["filler"] for w in words):
        found.append("filler")
    return found


# ---------- writing the rows (the only part that touches the database) ----------

def _turns(conn, call_id) -> list[dict]:
    return conn.execute(
        "select turn_no, speaker, text, started_ms, ended_ms, words, reply_delay_ms "
        "from turns where call_id = %s order by turn_no", [call_id]).fetchall()


def _metrics_rows(conn, resident_id) -> list[dict]:
    return conn.execute(
        "select * from call_speech_metrics where resident_id = %s order by call_started_at",
        [resident_id]).fetchall()


def store_call_metrics(conn, call_id) -> dict:
    """Measure one saved call (B3's call_metrics) and write its call_speech_metrics row."""
    call = conn.execute("select id, resident_id, started_at from calls where id = %s",
                        [call_id]).fetchone()
    said_on = _day(call["started_at"])
    earlier = [(_day(row["started_at"]), _turns(conn, row["id"]))
               for row in conn.execute(
                   "select id, started_at from calls where resident_id = %s and id <> %s "
                   "and started_at < %s order by started_at",
                   [call["resident_id"], call["id"], call["started_at"]]).fetchall()]
    got = speech.call_metrics(_turns(conn, call["id"]), said_on, earlier=earlier)
    return contract.insert(conn, "call_speech_metrics", {
        "call_id": call["id"], "resident_id": call["resident_id"],
        "call_started_at": call["started_at"], **got})


def write_baselines(conn, resident_id) -> dict:
    """Write (or refresh) the resident's speech_baselines rows from the first 10 good calls."""
    base = baselines(_metrics_rows(conn, resident_id))
    for metric, b in base.items():
        exists = conn.execute(
            "select 1 from speech_baselines where resident_id = %s and metric = %s",
            [resident_id, metric]).fetchone()
        if exists:
            conn.execute(
                "update speech_baselines set median = %s, spread = %s, n_calls = %s, "
                "window_start_on = %s, window_end_on = %s where resident_id = %s and metric = %s",
                [b["median"], b["spread"], b["n_calls"], b["window_start_on"],
                 b["window_end_on"], resident_id, metric])
        else:
            contract.insert(conn, "speech_baselines",
                            {"resident_id": resident_id, "metric": metric, **b})
    return base


def _clinician_consent(conn, resident_id) -> bool:
    row = conn.execute("select consented, withdrawn_at, share_with from consents "
                       "where resident_id = %s and kind = %s",
                       [resident_id, contract.ConsentKind.SPEECH_ANALYSIS]).fetchone()
    return consent_allows(row)


def _excerpts(conn, window_calls, resident_id) -> list[dict]:
    """Up to MAX_EXCERPTS of her turns from the window that show a sign, quotes verbatim."""
    picked = []
    for index, row in enumerate(window_calls):
        day = _day(row["call_started_at"])
        earlier = [speech.content(s)
                   for c in conn.execute(
                       "select id, started_at from calls where resident_id = %s and id <> %s "
                       "and started_at < %s", [resident_id, row["call_id"],
                                               row["call_started_at"]]).fetchall()
                   if (day - _day(c["started_at"])).days in speech.REPEAT_DAYS
                   for t in speech.hers(_turns(conn, c["id"]))
                   for s in speech.sentences(t["text"])]
        for turn in speech.hers(_turns(conn, row["call_id"])):
            found = signs(turn, earlier)
            if found:
                picked.append((0 if "long pause" in found else
                               1 if "repeated story" in found else 2,
                               index, turn["turn_no"], row["call_id"], turn["text"]))
    picked.sort(key=lambda item: item[:3])
    chosen = sorted(picked[:MAX_EXCERPTS], key=lambda item: item[1:3])
    return [{"call_id": str(call_id), "turn_no": turn_no, "quote": text}
            for _, _, turn_no, call_id, text in chosen]


def raise_flag_if_new(conn, resident_id, as_of: dt.date) -> dict | None:
    """Write a clinician_flags row if the sustained rule first holds on as_of and her
    consent allows sharing with a clinician. Returns the row, or None."""
    rows = _metrics_rows(conn, resident_id)
    got = decision(rows, as_of)
    if not got or not _clinician_consent(conn, resident_id):
        return None
    call = conn.execute("select ended_at from calls where id = %s",
                        [rows[-1]["call_id"]]).fetchone()
    return contract.insert(conn, "clinician_flags", {
        "resident_id": resident_id, "created_at": call["ended_at"],
        "weeks_sustained": got["weeks_sustained"], "metrics": got["metrics"],
        "excerpts": _excerpts(conn, got["window"], resident_id),
        "summary": summary(got["weeks_sustained"], got["metrics"]),
        "status": contract.FlagStatus.NEW})


def process_call(conn, call_id) -> dict:
    """Measure a saved call, refresh the resident's baselines, and raise a flag if due."""
    row = store_call_metrics(conn, call_id)
    resident_id = row["resident_id"]
    write_baselines(conn, resident_id)
    flag = raise_flag_if_new(conn, resident_id, _day(row["call_started_at"]))
    return {"metrics": row, "flag": flag}


# ---------- the weekly flag job: check_resident (the J4 journey's interface) ----------
# DECISIONS 2026-12-16 "B-sim: scoring/flags.py the J4 journey needs": calendar weeks Monday
# to Sunday that ended before now, compared with the baselines stored in speech_baselines;
# a flag when at least WEEKLY_MIN_METRICS metrics moved the same way for SUSTAINED_WEEKS
# consecutive weeks. Plain code, no model; one flag per sustained episode.

SUSTAINED_WEEKS = 2
WEEKLY_MIN_METRICS = 2


def _utc(now: dt.datetime) -> dt.datetime:
    return now.astimezone(dt.UTC) if now.tzinfo else now.replace(tzinfo=dt.UTC)


def _monday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def last_complete_monday(now: dt.datetime) -> dt.date:
    """The Monday of the latest Monday-to-Sunday week that ended before now."""
    at = _utc(now)
    monday = _monday(at.date())
    while dt.datetime.combine(monday + dt.timedelta(days=7), dt.time(0), tzinfo=dt.UTC) > at:
        monday -= dt.timedelta(days=7)
    return monday


def week_moves(calls, base: dict, monday: dt.date) -> dict:
    """The metrics that moved in the calendar week Monday..Sunday starting on monday:
    their weekly median against the stored baseline, past the threshold in the same way."""
    sunday = monday + dt.timedelta(days=6)
    rows = [c for c in good_calls(calls) if monday <= _day(c["call_started_at"]) <= sunday]
    if len(rows) < WINDOW_MIN_CALLS:
        return {}
    out = {}
    for metric in TRACKED:
        if metric not in base:
            continue
        values = [float(c[metric]) for c in rows if c[metric] is not None]
        if not values:
            continue
        now = median(values)
        if moved(metric, now, base[metric]):
            out[metric] = {"baseline": base[metric]["median"], "now": now,
                           "change": round(now - base[metric]["median"], 3),
                           "threshold": round(threshold(metric, base[metric]), 3)}
    return out


def weekly_sustained(calls, base: dict, now: dt.datetime) -> tuple[int, dt.date, dict]:
    """(consecutive moved weeks ending with the last complete week, its first Monday, the
    metrics that moved in the last complete week)."""
    last = last_complete_monday(now)
    weeks, moved_last, monday = 0, {}, last
    while True:
        moving = week_moves(calls, base, monday)
        if len(moving) < WEEKLY_MIN_METRICS:
            break
        if weeks == 0:
            moved_last = moving
        weeks += 1
        monday -= dt.timedelta(days=7)
    return weeks, last - dt.timedelta(weeks=weeks - 1) if weeks else last, moved_last


def check_resident(conn, resident_id, now: dt.datetime, write: bool = True) -> list[dict]:
    """The weekly flag job for one resident, as of now. Returns the flags raised ([] if none).

    Plain code over call_speech_metrics and speech_baselines, no model. A metric has moved when
    its weekly median (calendar weeks Monday to Sunday that ended before now) is past the
    threshold from its baseline median and spread, in the direction that concerns. A flag is
    raised only when at least WEEKLY_MIN_METRICS metrics moved the same way for at least
    SUSTAINED_WEEKS consecutive weeks, and only with speech_analysis consent shared with a
    clinician. Running again for the same episode raises no second flag; write=False writes
    nothing and returns the flag it would raise.
    """
    if not _clinician_consent(conn, resident_id):
        return []
    stored = conn.execute("select metric, median, spread from speech_baselines "
                          "where resident_id = %s", [resident_id]).fetchall()
    base = {r["metric"]: {"median": float(r["median"]), "spread": float(r["spread"])}
            for r in stored
            if r["metric"] in TRACKED and r["median"] is not None and r["spread"] is not None}
    if not base:
        return []
    calls = _metrics_rows(conn, resident_id)
    weeks, first_monday, moving = weekly_sustained(calls, base, now)
    if weeks < SUSTAINED_WEEKS or len(moving) < WEEKLY_MIN_METRICS:
        return []
    at = _utc(now)
    already = conn.execute(
        "select 1 from clinician_flags where resident_id = %s and created_at >= %s",
        [resident_id, dt.datetime.combine(first_monday, dt.time(0), tzinfo=dt.UTC)]).fetchone()
    if already:
        return []
    last = last_complete_monday(at)
    window_calls = [c for c in calls if c["quality_ok"]
                    and last <= _day(c["call_started_at"]) <= last + dt.timedelta(days=6)]
    row = {"resident_id": resident_id, "created_at": at, "weeks_sustained": weeks,
           "metrics": moving, "excerpts": _excerpts(conn, window_calls, resident_id),
           "summary": summary(weeks, moving), "status": contract.FlagStatus.NEW}
    if not write:
        return [row]
    return [contract.insert(conn, "clinician_flags", row)]
