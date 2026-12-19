#!/usr/bin/env python3
"""Synthetic 100-resident cohort for the All Residents view (fake data only, no simulation).

Deterministic (random.Random(100100)): 100 made-up residents of one community (last name
"Cohort"), 4 weeks of weekly aggregates (week_index 0..3; week 3 is the week of 2026-11-30,
the same Monday-to-Sunday week as the fake seed week), a handful of flag/alert-backed
exceptions and 8 celebration candidates with one short quotable fake moment each. Nothing
here calls a model or the simulator: every number comes from fixed tables and the seeded RNG,
so the output is identical on every run.

The cohort lives in its own overlay tables (cohort_residents, cohort_weeks,
cohort_exceptions, cohort_celebrations, plus the cohort_calls daily overlay: 100 residents x 7
days of the fake seed week, sub-seed 100101, derived from cohort_weeks so each resident's
completed calls equal calls_answered) so the four original fake residents and every existing
/api/v2 endpoint stay exactly as they are. Three more fake-only panel fixtures live in their
own folders, each with its own sub-seed: cohort_missions (16 missions, 100102),
cohort_pulse (5 weekly feedback items, fixed table) and cohort_family_notes (100 rows, 100104).
scripts/seed_cohort.py loads them all into the session's fake database only (DATA_MODE=fake).
Bands are NOT stored here: dashboard/portfolio.py computes each resident's band from these
weekly numbers and exception rows with plain-code thresholds.

  python db/seed/cohort_100.py            # writes db/seed/fixtures_cohort*/ (and fixtures_cohort_calls/)
  python scripts/seed_cohort.py           # loads the overlay into the fake database
"""
import argparse
import datetime as dt
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from db import contract as C  # noqa: E402
# The cohort_* overlay tables are fake-only and not in CONTRACT.md, but their vocabulary
# shares words with contract enums (checkin answers, call status, alert kinds, family
# share modes, ...). The contract lint forbids bare literals equal to an enum value, so
# every such word comes from the contract enum with the same value.

COHORT_VERSION = "seed-cohort100-v1"
RNG_SEED = 100100
CALLS_RNG_SEED = 100101                       # sub-seed for the cohort_calls overlay (same style)
FIRST_MONDAY = dt.date(2026, 11, 9)          # week_index 0
WEEKS = 4                                     # week_index 3 starts 2026-11-30 ("this week")
THIS_WEEK_INDEX = WEEKS - 1
TABLES = ("cohort_residents", "cohort_weeks", "cohort_exceptions", "cohort_celebrations")
CALLS_TABLE = "cohort_calls"                  # one row per resident per day, this week only
# Community-dashboard panels (added 2026-12-18, additive): three more fake-only overlay tables,
# each in its own fixture folder (like cohort_calls) so the locked fixture-listing checks on
# fixtures_cohort/ and fixtures_cohort_calls/ are unchanged. Sub-seeds never touch the main RNG.
MISSIONS_TABLE = "cohort_missions"
PULSE_TABLE = "cohort_pulse"
FAMILY_TABLE = "cohort_family_notes"
EXTRA_TABLES = (MISSIONS_TABLE, PULSE_TABLE, FAMILY_TABLE)
EXTRA_FIXTURE_DIRS = {MISSIONS_TABLE: "fixtures_cohort_missions",
                      PULSE_TABLE: "fixtures_cohort_pulse",
                      FAMILY_TABLE: "fixtures_cohort_family"}
MISSIONS_RNG_SEED = 100102
PULSE_RNG_SEED = 100103
FAMILY_RNG_SEED = 100104
CELEBRATE_COUNT = 8
# cohort_calls: 100 residents x 7 days of "this week" (2026-11-30 .. 2026-12-06), derived from
# cohort_weeks so the week's completed calls per resident EQUAL calls_answered. "Today" is the
# last seeded day, 2026-12-06, read at a fixed synthetic mid-morning cut-off in community local
# time (Pacific, UTC-8 in December: 10:30 local = 18:30 UTC). scheduled_at is stored in UTC.
TODAY_DAY = 7                                 # 1=Mon (Nov 30) .. 7=Sun (Dec 6)
AS_OF_LOCAL = "10:30:00"                      # synthetic morning cut-off, community local time
LOCAL_UTC_OFFSET_HOURS = 8                    # Pacific Standard Time (UTC-8)
LOCAL_TZ = dt.timezone(dt.timedelta(hours=-LOCAL_UTC_OFFSET_HOURS))
AS_OF_MINUTE = 10 * 60 + 30                   # 10:30 as minutes since midnight
CALL_WINDOW_OPEN = 8 * 60                     # 08:00 local
CALL_WINDOW_CLOSE = 11 * 60 + 29              # 11:29 local (slots run 08:00 to about 11:30)
EXTRA_MISSED_TODAY = 2                        # residents outside the Not reachable band missed today
NOT_REACHABLE_ROLES = ("unreachable_0", "unreachable_1", "unreachable_2", "missed_streak")
# Global gentle growth: prior weeks are this week's minutes times these factors (normal roles).
PRIOR_FACTORS = {0: 0.80, 1: 0.83, 2: 0.86}

UNITS = (("Sunrise Wing", "S"), ("Garden Court", "G"), ("Maple Hall", "M"))
# Floors: a 10-story building with 10 residents per floor. Derived from the existing cohort
# with no RNG: stable sort by wing (unit) then room, then 10 residents per floor in that order.
FLOOR_SIZE = 10
FLOORS = 10

NAMES = [
    "Margaret", "Harold", "Dorothy", "Walter", "Eleanor", "Frank", "Ruth", "George", "Betty",
    "Arthur", "Helen", "Robert", "Evelyn", "Charles", "Mildred", "Joseph", "Alice", "Edward",
    "Frances", "Raymond", "Marie", "Henry", "Lillian", "Albert", "Rose", "Samuel", "Doris",
    "Louis", "Jean", "Ralph", "Shirley", "Carl", "Gloria", "Eugene", "Norma", "Philip", "Irene",
    "Leonard", "Esther", "Stanley", "Joan", "Herbert", "Lorraine", "Clifford", "Mabel",
    "Bernard", "Edith", "Vernon", "Hazel", "Marvin", "Dolores", "Gerald", "Vivian", "Kenneth",
    "Audrey", "Russell", "Sylvia", "Leroy", "Wanda", "Edwin", "Phyllis", "Howard", "Marion",
    "Lloyd", "Bernice", "Floyd", "Gladys", "Milton", "Lois", "Warren", "Elaine", "Chester",
    "Rita", "Norman", "Pearl", "Elmer", "Thelma", "Alvin", "Josephine", "Otis", "Alma",
    "Delbert", "Winifred", "Lester", "Opal", "Seymour", "Velma", "Ira", "Leona", "Reuben",
    "Estelle", "Cecil", "Lucille", "Homer", "Naomi", "Sidney", "Harriet", "Julius", "Cora",
    "Amos",
]

# Role -> how many residents. Bands are derived by dashboard/portfolio.py from these roles'
# weekly numbers, so the counts below are what the band rules should reproduce:
#   Thriving 40, Steady 33, Needs a look 17 (2 clinician flags + 4 open alerts, one of them a
#   missed-call streak in Not reachable + 2 falling sentiment + 10 low pickup), Not reachable 10.
ROLE_COUNTS = [
    ("thriving", 40), ("steady", 33), ("low_pickup", 10),
    ("flag_speech", 1), ("flag_repeats", 1),
    ("alert_pickup_drop", 1), ("alert_length_drop", 1), ("alert_wrong_memory", 1),
    ("falling_sentiment", 2), ("missed_streak", 1),
    ("unreachable_0", 4), ("unreachable_1", 3), ("unreachable_2", 2),
]

# One short, family-safe fake moment per celebration card (a moment, never a finding).
QUOTES = [
    "I told my granddaughter I've started a memoir. Chapter one is about the dog.",
    "I beat the crossword in eleven minutes and I want that on the record.",
    "We sang 'Moon River' at the top of our lungs. My neighbor knocked to join in.",
    "I made soup for the whole table and nobody left a drop.",
    "I danced in the hallway with my walker. Don't tell my son.",
    "My tomato plant has a name now, and it's winning.",
    "The card game was rigged, and I was the one doing the rigging.",
    "I called my sister and we laughed for forty minutes about nothing.",
    "I finally finished the quilt. It's lopsided and it's perfect.",
    "The new aide tells the best jokes. I'm keeping her.",
    "I wrote a poem about the mailman. He's getting a copy.",
    "I told the whole dining room about my first date with my husband. They cried.",
    "I taught the bingo caller a new trick. He owes me a dollar.",
    "My grandson sent a photo of the baby and I printed it big for the mantel.",
    "I walked to the garden three times today just to check on the roses.",
    "I remembered every word of the song from 1954. Every single word.",
]


def rid(i):
    """Resident i (1..100): fake id starting fa4e, in its own b0xx block."""
    return f"fa4e0000-0000-0000-0000-b{i:03x}00000000"


def eid(i):
    return f"fa4e0000-0000-0000-0000-e{i:03x}00000000"


def week_start(wi):
    return FIRST_MONDAY + dt.timedelta(days=7 * wi)


def _days(rng, answered, max_streak=2):
    """Which days (1=Mon..7=Sun) she picked up. Nobody outside the missed-streak role ends the
    week on 3+ misses in a row, so 'Not reachable' only comes from the intended roles."""
    while True:
        days = sorted(rng.sample(range(1, 8), answered))
        if answered <= 2 or _streak(days) <= max_streak:
            return days


def _streak(days):
    streak = 0
    for day in range(7, 0, -1):
        if day not in days:
            streak += 1
        else:
            break
    return streak


def _last_call(i, ws, days):
    if not days:
        return None
    day = ws + dt.timedelta(days=max(days) - 1)
    hour = 16 + (i % 4)
    minute = (i * 7) % 60
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.UTC).isoformat()


def _clamp(value, low, high):
    return max(low, min(high, value))


# ---------- this week (week_index 3) per role ----------

def this_week(role, rng):
    """The values the band rules read, plus engagement signals. Plain numbers, seeded RNG."""
    if role == "thriving":
        answered = rng.choices([5, 6, 7], weights=[6, 14, 20])[0]
        per_call = rng.uniform(8.0, 11.0)
        return dict(answered=answered, minutes=round(answered * per_call, 1), checkin=C.CheckinAnswer.YES,
                    talk=round(rng.uniform(0.55, 0.66), 2), laughs=rng.randint(6, 18),
                    missions=rng.randint(3, 6), topics=rng.randint(3, 9),
                    sentiment=round(rng.uniform(0.5, 1.6), 1))
    if role == "steady":
        answered = rng.choices([4, 5, 6, 7], weights=[10, 10, 7, 6])[0]
        per_call = rng.uniform(5.0, 8.0)
        checkin = rng.choices([C.CheckinAnswer.YES, C.CheckinAnswer.UNSURE, C.CheckinAnswer.NO], weights=[4, 4, 2])[0]
        sentiment = round(rng.uniform(-0.4, 0.9), 1)
        if checkin == C.CheckinAnswer.YES and answered >= 5:
            sentiment = round(rng.uniform(0.0, 0.4), 1)   # said yes but not positive enough to thrive
        return dict(answered=answered, minutes=round(answered * per_call, 1), checkin=checkin,
                    talk=round(rng.uniform(0.42, 0.56), 2), laughs=rng.randint(1, 7),
                    missions=rng.randint(1, 4), topics=rng.randint(1, 5), sentiment=sentiment)
    if role == "low_pickup":
        per_call = rng.uniform(5.0, 8.0)
        return dict(answered=3, minutes=round(3 * per_call, 1),
                    checkin=rng.choices([C.CheckinAnswer.UNSURE, C.CheckinAnswer.YES, C.CheckinAnswer.NO], weights=[4, 3, 2])[0],
                    talk=round(rng.uniform(0.45, 0.56), 2), laughs=rng.randint(1, 5),
                    missions=rng.randint(0, 2), topics=rng.randint(0, 3),
                    sentiment=round(rng.uniform(0.0, 0.8), 1))
    if role == "flag_speech":
        return dict(answered=6, minutes=round(6 * rng.uniform(6.0, 8.5), 1), checkin=C.CheckinAnswer.UNSURE,
                    talk=round(rng.uniform(0.45, 0.55), 2), laughs=rng.randint(2, 5),
                    missions=rng.randint(1, 3), topics=rng.randint(1, 3),
                    sentiment=round(rng.uniform(0.0, 0.8), 1))
    if role == "flag_repeats":
        return dict(answered=7, minutes=round(7 * rng.uniform(6.0, 8.5), 1),
                    checkin=rng.choice([C.CheckinAnswer.UNSURE, C.CheckinAnswer.YES]),
                    talk=round(rng.uniform(0.45, 0.55), 2), laughs=rng.randint(2, 5),
                    missions=rng.randint(1, 3), topics=rng.randint(1, 3),
                    sentiment=round(rng.uniform(0.2, 0.8), 1))
    if role == "alert_pickup_drop":
        return dict(answered=4, minutes=round(4 * rng.uniform(5.5, 7.5), 1), checkin=C.CheckinAnswer.UNSURE,
                    talk=round(rng.uniform(0.42, 0.52), 2), laughs=rng.randint(1, 4),
                    missions=rng.randint(1, 3), topics=rng.randint(1, 3),
                    sentiment=round(rng.uniform(-0.2, 0.4), 1))
    if role == "alert_length_drop":
        return dict(answered=6, minutes=round(6 * rng.uniform(2.5, 3.8), 1), checkin=C.CheckinAnswer.UNSURE,
                    talk=round(rng.uniform(0.42, 0.50), 2), laughs=rng.randint(0, 3),
                    missions=rng.randint(0, 2), topics=rng.randint(0, 2),
                    sentiment=round(rng.uniform(-0.3, 0.3), 1))
    if role == "alert_wrong_memory":
        return dict(answered=6, minutes=round(6 * rng.uniform(5.5, 8.0), 1),
                    checkin=rng.choice([C.CheckinAnswer.UNSURE, C.CheckinAnswer.NO]),
                    talk=round(rng.uniform(0.44, 0.54), 2), laughs=rng.randint(1, 4),
                    missions=rng.randint(1, 3), topics=rng.randint(1, 3),
                    sentiment=round(rng.uniform(0.0, 0.6), 1))
    if role == "falling_sentiment":
        return dict(answered=rng.choice([6, 7]), minutes=round(6.5 * rng.uniform(5.5, 8.0), 1),
                    checkin=rng.choice([C.CheckinAnswer.NO, C.CheckinAnswer.UNSURE]),
                    talk=round(rng.uniform(0.42, 0.52), 2), laughs=rng.randint(1, 4),
                    missions=rng.randint(0, 2), topics=rng.randint(0, 2),
                    sentiment=round(rng.uniform(-0.9, -0.4), 1))
    if role == "missed_streak":
        return dict(answered=3, minutes=round(3 * rng.uniform(5.0, 6.5), 1), checkin=C.CheckinAnswer.NO,
                    talk=round(rng.uniform(0.40, 0.50), 2), laughs=rng.randint(0, 2),
                    missions=rng.randint(0, 1), topics=rng.randint(0, 1),
                    sentiment=round(rng.uniform(-0.5, -0.2), 1))
    if role == "unreachable_0":
        return dict(answered=0, minutes=0.0, checkin=None, talk=None, laughs=0, missions=0,
                    topics=0, sentiment=None)
    if role == "unreachable_1":
        return dict(answered=1, minutes=round(rng.uniform(4.0, 6.0), 1),
                    checkin=rng.choice([C.CheckinAnswer.NO, C.CheckinAnswer.UNSURE]),
                    talk=round(rng.uniform(0.35, 0.45), 2), laughs=0, missions=0, topics=0,
                    sentiment=round(rng.uniform(-0.5, 0.0), 1))
    if role == "unreachable_2":
        return dict(answered=2, minutes=round(2 * rng.uniform(4.0, 6.5), 1),
                    checkin=rng.choice([C.CheckinAnswer.UNSURE, C.CheckinAnswer.NO]),
                    talk=round(rng.uniform(0.38, 0.48), 2), laughs=rng.randint(0, 1),
                    missions=0, topics=rng.randint(0, 1),
                    sentiment=round(rng.uniform(-0.5, 0.0), 1))
    raise ValueError(role)


def prior_week(role, rng, tw, wi):
    """An earlier week for the same resident. Healthy baseline; drop roles were fine before."""
    factor = PRIOR_FACTORS[wi]
    checkin = rng.choices([C.CheckinAnswer.YES, C.CheckinAnswer.UNSURE, C.CheckinAnswer.NO], weights=[6, 2, 1])[0]
    if role in ("thriving", "steady", "flag_speech", "flag_repeats", "alert_wrong_memory"):
        answered = _clamp(tw["answered"] + rng.choice([-1, 0, 0, 1]), 4, 7)
        minutes = round(tw["minutes"] * factor * rng.uniform(0.95, 1.05), 1)
        talk = round(_clamp(tw["talk"] + rng.uniform(-0.03, 0.03), 0.35, 0.68), 2)
        laughs = rng.randint(2, max(3, tw["laughs"]))
        missions = rng.randint(1, 4)
        topics = rng.randint(1, 5)
        sentiment = round(_clamp(tw["sentiment"] + rng.uniform(-0.3, 0.3), -1.5, 1.8), 1)
    elif role == "falling_sentiment":
        answered = _clamp(tw["answered"] + rng.choice([-1, 0, 0]), 5, 7)
        minutes = round(tw["minutes"] * factor * rng.uniform(0.95, 1.05), 1)
        talk = round(rng.uniform(0.48, 0.58), 2)
        laughs = rng.randint(2, 6)
        missions = rng.randint(1, 4)
        topics = rng.randint(1, 4)
        sentiment = round(rng.uniform(0.5, 1.0), 1)
        if wi == THIS_WEEK_INDEX - 1:   # last week: at least 1.0 point above this week
            sentiment = round(min(1.8, max(sentiment, tw["sentiment"] + 1.1)), 1)
    elif role == "low_pickup":
        answered = rng.choice([4, 5])
        minutes = round(answered * (tw["minutes"] / 3) * rng.uniform(0.92, 1.04), 1)
        talk = round(rng.uniform(0.48, 0.58), 2)
        laughs = rng.randint(2, 6)
        missions = rng.randint(1, 3)
        topics = rng.randint(1, 4)
        sentiment = round(_clamp(tw["sentiment"] + rng.uniform(0.1, 0.4), -1.5, 1.8), 1)
    elif role == "alert_pickup_drop":
        answered = 7 if wi == THIS_WEEK_INDEX - 1 else rng.choice([6, 7])
        minutes = round(answered * rng.uniform(6.0, 7.5) * (1.0 if wi == 2 else factor), 1)
        talk = round(rng.uniform(0.48, 0.56), 2)
        laughs = rng.randint(3, 7)
        missions = rng.randint(2, 4)
        topics = rng.randint(2, 4)
        sentiment = round(_clamp(tw["sentiment"] + rng.uniform(-0.2, 0.3), -1.5, 1.8), 1)
    elif role == "alert_length_drop":
        answered = rng.choice([6, 7])
        minutes = round(answered * rng.uniform(6.5, 8.5) * (1.0 if wi == 2 else factor), 1)
        talk = round(rng.uniform(0.50, 0.58), 2)
        laughs = rng.randint(3, 7)
        missions = rng.randint(2, 4)
        topics = rng.randint(2, 5)
        sentiment = round(_clamp(tw["sentiment"] + rng.uniform(-0.2, 0.3), -1.5, 1.8), 1)
    elif role == "missed_streak":
        answered = rng.choice([6, 7])
        minutes = round(answered * rng.uniform(5.0, 6.5) * (1.0 if wi == 2 else factor), 1)
        talk = round(rng.uniform(0.50, 0.58), 2)
        laughs = rng.randint(2, 5)
        missions = rng.randint(1, 3)
        topics = rng.randint(1, 3)
        sentiment = round(rng.uniform(0.2, 0.4), 1)
    elif role in ("unreachable_0", "unreachable_1", "unreachable_2"):
        answered = {"unreachable_0": rng.choice([4, 5, 6]), "unreachable_1": rng.choice([5, 6, 7]),
                    "unreachable_2": rng.choice([5, 6, 7])}[role]
        minutes = round(answered * rng.uniform(5.0, 7.5) * (1.0 if wi == 2 else factor), 1)
        talk = round(rng.uniform(0.48, 0.58), 2)
        laughs = rng.randint(2, 6)
        missions = rng.randint(1, 3)
        topics = rng.randint(1, 4)
        sentiment = round(rng.uniform(0.0, 0.3), 1)
        checkin = rng.choice([C.CheckinAnswer.YES, C.CheckinAnswer.UNSURE])
    else:
        raise ValueError(role)
    return dict(answered=answered, minutes=minutes, checkin=checkin, talk=talk, laughs=laughs,
                missions=missions, topics=topics, sentiment=sentiment)


def _week_row(i, rid_, wi, values, days):
    ws = week_start(wi)
    return {
        "resident_id": rid_, "week_index": wi,
        "week_start": ws.isoformat(), "week_end": (ws + dt.timedelta(days=6)).isoformat(),
        "calls_scheduled": 7, "calls_answered": values["answered"],
        "calls_missed": 7 - values["answered"], "missed_streak": _streak(days),
        "minutes": round(float(values["minutes"]), 1),
        "checkin_answer": values["checkin"], "talk_share_avg": values["talk"],
        "laughs": int(values["laughs"]), "missions_completed": int(values["missions"]),
        "self_raised_topics": int(values["topics"]),
        "sentiment_avg": values["sentiment"],
        "last_call_at": _last_call(i, ws, days),
        "data_source": C.DataSource.FAKE,
    }


def _why(tw, k):
    """One plain-language sentence, rotated by card position so the 8 cards read differently."""
    options = []
    if tw["answered"] == 7:
        options.append(f"Talked every day this week — {tw['minutes']:.0f} minutes of conversation.")
    if tw["laughs"] >= 8:
        options.append(f"Laughing a lot — {tw['laughs']} laughs across {tw['answered']} calls.")
    if tw["talk"] >= 0.6:
        options.append(f"Did most of the talking — {round(tw['talk'] * 100)}% of every call.")
    if tw["missions"] >= 4:
        options.append(f"Finished {tw['missions']} missions and raised {tw['topics']} topics herself.")
    options.append(f"Answered {tw['answered']} of 7 calls and said yes to the check-in.")
    return options[k % len(options)]


def _durations(rng, minutes, answered):
    """Split a resident's week minutes across her answered calls: typical length +-12%, summing
    exactly to the stored week minutes (the last call absorbs the rounding)."""
    if answered == 0:
        return []
    weights = [1.0 + rng.uniform(-0.12, 0.12) for _ in range(answered)]
    total = sum(weights)
    parts = [round(float(minutes) * w / total, 1) for w in weights]
    parts[-1] = round(float(minutes) - sum(parts[:-1]), 1)
    return parts


def _slot_minutes(rng, today_status):
    """Usual call time of day in community-local minutes: 08:00 to 10:30 for a call that has
    already happened (or was tried) today, after 10:30 for one still pending."""
    if today_status == "pending":
        return rng.randint(AS_OF_MINUTE + 1, CALL_WINDOW_CLOSE)
    return rng.randint(CALL_WINDOW_OPEN, AS_OF_MINUTE)


def build_calls(residents, roles, this_days, week_minutes):
    """Deterministic cohort_calls rows (700 = 100 x 7 days of THIS_WEEK), sub-seed 100101.

    Derived from cohort_weeks: a resident's completed calls are exactly her this_days, so the
    week's completed count equals calls_answered. Today (day 7, 2026-12-06) is read mid-morning:
    - answered today (7 in this_days) -> completed (her call time is at or before 10:30 local);
    - Not reachable band residents who did not answer today -> missed (attempts 1-3);
    - EXTRA_MISSED_TODAY others who did not answer today -> missed;
    - everyone else who did not answer today -> pending (attempts 0, call time after 10:30).
    Days 1-6: completed with a duration, or missed with attempts 1-3. Nothing here touches the
    main RNG, so the four original cohort tables stay byte-identical."""
    rng = random.Random(CALLS_RNG_SEED)
    ws = week_start(THIS_WEEK_INDEX)
    by_id = sorted(residents, key=lambda r: r["resident_id"])
    non_answerers = [r["resident_id"] for r in by_id if TODAY_DAY not in this_days[r["resident_id"]]]
    others = [rid_ for rid_ in non_answerers if roles[rid_] not in NOT_REACHABLE_ROLES]
    missed_today = set(rid_ for rid_ in non_answerers
                       if roles[rid_] in NOT_REACHABLE_ROLES)
    missed_today |= set(rng.sample(others, EXTRA_MISSED_TODAY))
    rows = []
    for r in by_id:
        rid_ = r["resident_id"]
        days = this_days[rid_]
        if TODAY_DAY in days:
            today_status = C.CallStatus.COMPLETED
        elif rid_ in missed_today:
            today_status = C.CallStatus.MISSED
        else:
            today_status = "pending"
        slot = _slot_minutes(rng, today_status)
        durations = iter(_durations(rng, week_minutes[rid_], len(days)))
        for day in range(1, 8):
            call_date = ws + dt.timedelta(days=day - 1)
            local = dt.datetime(call_date.year, call_date.month, call_date.day,
                                slot // 60, slot % 60, tzinfo=LOCAL_TZ)
            if day in days:
                status, duration, attempts = C.CallStatus.COMPLETED, next(durations), 1
            elif day == TODAY_DAY and today_status == "pending":
                status, duration, attempts = "pending", None, 0
            else:
                status, duration, attempts = C.CallStatus.MISSED, None, rng.choice([1, 1, 2, 2, 3])
            rows.append({
                "resident_id": rid_, "call_date": call_date.isoformat(),
                "scheduled_at": local.astimezone(dt.UTC).isoformat(),
                "status": status, "duration_min": duration, "attempts": attempts,
                "data_source": C.DataSource.FAKE})
    return rows


# ---------- community-dashboard panels: missions, pulse, family notes (fake only) ----------

def mid(n):
    """Mission n (1..9): fake id in its own c0xx block."""
    return f"fa4e0000-0000-0000-0000-c{n:03x}00000000"


def pid(n):
    """Pulse item n (1..9): fake id in its own d0xx block."""
    return f"fa4e0000-0000-0000-0000-d{n:03x}00000000"


# 9 missions (8 active, 1 done). progress = cumulative pct at the end of each cohort week.
# The 7 missions after these are fixed, not drawn by the RNG: "Feedback on the Fireworks Nexus
# Buildathon" on 7 cohort residents across 7 floors (the first is Harold Cohort, resident b002,
# so the demo call can complete his mission).
MISSION_TEMPLATES = [
    {"title": "Recovery after a fall — gentle daily check-in", "kind": "recovery",
     "given_by": "Wellness director", "starts_on": "2026-11-23", "ends_on": "2026-12-20",
     "status": "active", "progress": [20, 45, 65, 80],
     "note": "A short daily hello while getting back to usual routines."},
    {"title": "Welcome to the community", "kind": "welcome", "given_by": "Activity coordinator",
     "starts_on": "2026-11-09", "ends_on": "2026-12-13", "status": "active",
     "progress": [25, 50, 75, 90],
     "note": "A friendly first month of hellos and small introductions."},
    {"title": "Join the garden club", "kind": C.GoalKind.SOCIAL, "given_by": "Activity coordinator",
     "starts_on": "2026-11-16", "ends_on": "2026-12-27", "status": "active",
     "progress": [10, 35, 55, 50],
     "note": "An open invitation to the Tuesday garden club."},
    {"title": "Call daughter on Sundays", "kind": C.FactCategory.FAMILY, "given_by": "Care team",
     "starts_on": "2026-11-30", "ends_on": "2026-12-27", "status": "active",
     "progress": [0, 0, 25, 25],
     "note": "A Sunday reminder to ring her daughter."},
    {"title": "Try the new dining menu", "kind": "community", "given_by": "Activity coordinator",
     "starts_on": "2026-11-16", "ends_on": "2026-12-05", "status": C.SimRunStatus.DONE,
     "progress": [30, 60, 85, 100],
     "note": "Asking for a quick word on the new soups and dishes."},
    {"title": "Walk to the morning stretch class", "kind": "activity", "given_by": "Care team",
     "starts_on": "2026-11-30", "ends_on": "2026-12-18", "status": "active",
     "progress": [0, 0, 20, 40],
     "note": "A gentle nudge toward the 9 a.m. stretch class in the lounge."},
    {"title": "Call sister on Tuesdays", "kind": C.FactCategory.FAMILY, "given_by": "Care team",
     "starts_on": "2026-11-30", "ends_on": "2026-12-22", "status": "active",
     "progress": [0, 10, 10, 10],
     "note": "A Tuesday reminder to catch up with a sister."},
    {"title": "Try the chair yoga class", "kind": "activity", "given_by": "Activity coordinator",
     "starts_on": "2026-11-23", "ends_on": "2026-12-24", "status": "active",
     "progress": [15, 35, 50, 70],
     "note": "An open invitation to Thursday chair yoga."},
    {"title": "Share a favourite recipe with the dining team", "kind": "community",
     "given_by": "Activity coordinator", "starts_on": "2026-11-30", "ends_on": "2026-12-31",
     "status": "active", "progress": [0, 0, 10, 30],
     "note": "A chance to add a family recipe to the community cookbook."},
]


# Fireworks Buildathon feedback missions (added 2026-12-18, founder-approved; widened to 7
# residents 2026-12-18, founder-approved). Fixed rows, not drawn by the RNG, on 7 cohort
# residents who are not among the 9 RNG picks, so the first 9 rows stay byte-identical. The
# first one is on Harold Cohort (resident b002): the demo call completes his mission, so it is
# active at seed time (ends after the seeded day, days_left 3). Exactly one of the 7 is done
# (Howard Cohort, Floor 3); the rest are active on distinct floors 1, 2, 3, 5, 7, 9, 10.
BUILDATHON_TITLE = "Feedback on the Fireworks Nexus Buildathon"
BUILDATHON_RESIDENTS = (
    "fa4e0000-0000-0000-0000-b00200000000",   # Harold Cohort, Floor 1, G-201 (demo call)
    "fa4e0000-0000-0000-0000-b02c00000000",   # Clifford Cohort, Floor 2, G-215
    "fa4e0000-0000-0000-0000-b03e00000000",   # Howard Cohort, Floor 3, G-221 (done)
    "fa4e0000-0000-0000-0000-b02d00000000",   # Mabel Cohort, Floor 5, M-315
    "fa4e0000-0000-0000-0000-b00100000000",   # Margaret Cohort, Floor 7, S-101
    "fa4e0000-0000-0000-0000-b03100000000",   # Hazel Cohort, Floor 9, S-117
    "fa4e0000-0000-0000-0000-b04c00000000",   # Elmer Cohort, Floor 10, S-126
)
BUILDATHON_TEMPLATES = [
    {"resident_id": BUILDATHON_RESIDENTS[0], "starts_on": "2026-11-30", "ends_on": "2026-12-09",
     "status": "active", "progress": [0, 25, 50, 75],
     "note": "Ask Harold what he thought of the Fireworks Nexus Buildathon session."},
    {"resident_id": BUILDATHON_RESIDENTS[1], "starts_on": "2026-11-30", "ends_on": "2026-12-08",
     "status": "active", "progress": [25, 25, 50, 75],
     "note": "Find out what Clifford made of the Fireworks Nexus Buildathon demos."},
    {"resident_id": BUILDATHON_RESIDENTS[2], "starts_on": "2026-11-16", "ends_on": "2026-12-05",
     "status": C.SimRunStatus.DONE, "progress": [50, 75, 75, 100],
     "note": "Howard told us what he thought of the Fireworks Nexus Buildathon session."},
    {"resident_id": BUILDATHON_RESIDENTS[3], "starts_on": "2026-11-30", "ends_on": "2026-12-13",
     "status": "active", "progress": [0, 0, 25, 50],
     "note": "Check in with Mabel about the Fireworks Nexus Buildathon she went to."},
    {"resident_id": BUILDATHON_RESIDENTS[4], "starts_on": "2026-11-23", "ends_on": "2026-12-16",
     "status": "active", "progress": [0, 25, 25, 50],
     "note": "Ask Margaret for her thoughts on the Fireworks Nexus Buildathon session."},
    {"resident_id": BUILDATHON_RESIDENTS[5], "starts_on": "2026-11-23", "ends_on": "2026-12-20",
     "status": "active", "progress": [25, 50, 50, 75],
     "note": "Hear what Hazel thought of the Fireworks Nexus Buildathon."},
    {"resident_id": BUILDATHON_RESIDENTS[6], "starts_on": "2026-11-30", "ends_on": "2026-12-27",
     "status": "active", "progress": [0, 25, 50, 50],
     "note": "Ask Elmer what he thought of the Fireworks Nexus Buildathon session."},
]


def build_missions(residents):
    """Deterministic cohort_missions rows (sub-seed 100102): 9 missions on 9 distinct
    residents (8 active, 1 done) drawn by the RNG, plus 7 fixed Fireworks Buildathon feedback
    missions (ids c00a..c010) on 7 other residents across floors 1, 2, 3, 5, 7, 9 and 10
    (1 done, 6 active; Harold's is the one the demo call completes), each with 4 weekly
    progress pcts and a plain note."""
    rng = random.Random(MISSIONS_RNG_SEED)
    picks = rng.sample(sorted(residents, key=lambda r: r["resident_id"]),
                       len(MISSION_TEMPLATES))
    rows = []
    for n, (resident, tpl) in enumerate(zip(picks, MISSION_TEMPLATES), start=1):
        rows.append({
            "id": mid(n), "resident_id": resident["resident_id"], "title": tpl["title"],
            "kind": tpl["kind"], "given_by": tpl["given_by"],
            "starts_on": tpl["starts_on"], "ends_on": tpl["ends_on"],
            "status": tpl["status"],
            "progress": [{"week_start": week_start(wi).isoformat(), "pct": pct}
                         for wi, pct in enumerate(tpl["progress"])],
            "note": tpl["note"], "data_source": C.DataSource.FAKE})
    picked = {r["resident_id"] for r in rows}
    by_id = {r["resident_id"]: r for r in residents}
    assert len(set(BUILDATHON_RESIDENTS)) == len(BUILDATHON_TEMPLATES)
    for tpl in BUILDATHON_TEMPLATES:
        assert tpl["resident_id"] in by_id and tpl["resident_id"] not in picked
        rows.append({
            "id": mid(len(rows) + 1), "resident_id": tpl["resident_id"],
            "title": BUILDATHON_TITLE, "kind": "feedback", "given_by": "Wellness director",
            "starts_on": tpl["starts_on"], "ends_on": tpl["ends_on"], "status": tpl["status"],
            "progress": [{"week_start": week_start(wi).isoformat(), "pct": pct}
                         for wi, pct in enumerate(tpl["progress"])],
            "note": tpl["note"], "data_source": C.DataSource.FAKE})
    # one Fireworks mission per floor, exactly one done, and the demo resident active
    buildathon = rows[len(MISSION_TEMPLATES):]
    assert len({by_id[r["resident_id"]]["floor"] for r in buildathon}) == len(buildathon)
    assert sum(1 for r in buildathon if r["status"] == C.SimRunStatus.DONE) == 1
    assert buildathon[0]["resident_id"] == BUILDATHON_RESIDENTS[0]
    assert buildathon[0]["status"] == "active"
    return rows


# 5 weekly community-pulse items for the seeded week (2026-11-30 .. 2026-12-06). Every quote is
# synthetic (fake data), written for this prototype, never a real resident's words.
PULSE_TEMPLATES = [
    {"type": "meal", "title": "Sunday roast lunch",
     "summary": "Warm plates and second helpings; a few asked for less salt in the gravy.",
     "responses": 24, "sentiment": "positive",
     "themes": ["food", "second helpings", "company"],
     "quote": "The roast potatoes tasted like Sunday at home."},
    {"type": C.GoalKind.EVENT, "title": "Sunday hymn sing",
     "summary": "A full room sang along to old favourites; residents asked to do it every month.",
     "responses": 18, "sentiment": "positive",
     "themes": ["music", "singing along", "monthly request"],
     "quote": "I remembered every word of 'Amazing Grace'."},
    {"type": C.GoalKind.EVENT, "title": "Chair yoga",
     "summary": "Most enjoyed the slow stretches; a few found the 9 a.m. start a little early.",
     "responses": 12, "sentiment": "mixed",
     "themes": ["slow stretches", "morning timing", "breathing"],
     "quote": "My shoulders felt looser afterward — could we start a little later?"},
    {"type": "meal", "title": "New dining menu — soup of the day",
     "summary": "The vegetable barley soup was a hit; the split pea drew mixed reviews.",
     "responses": 27, "sentiment": "mixed",
     "themes": ["soup of the day", "portion size", "new flavours"],
     "quote": "The barley soup was lovely — please keep it on the list."},
    {"type": C.GoalKind.EVENT, "title": "Movie matinee",
     "summary": "Residents liked the film, but several said the volume was too loud.",
     "responses": 11, "sentiment": C.Tone.NEGATIVE,
     "themes": ["film choice", "volume", "seating"],
     "quote": "Good picture, but I could hardly hear the quiet parts."},
]


def build_pulse():
    """Deterministic cohort_pulse rows: 5 items for the seeded week (fixed table, no RNG)."""
    ws = week_start(THIS_WEEK_INDEX)
    return [{
        "id": pid(n), "type": tpl["type"], "title": tpl["title"], "summary": tpl["summary"],
        "responses": tpl["responses"], "sentiment": tpl["sentiment"],
        "themes": list(tpl["themes"]), "quote": tpl["quote"],
        "week_start": ws.isoformat(), "week_end": (ws + dt.timedelta(days=6)).isoformat(),
        "data_source": C.DataSource.FAKE} for n, tpl in enumerate(PULSE_TEMPLATES, start=1)]


# Family notes carry moments, never findings: plain happy moments only (checked in tests with
# dashboard.family_note.banned_hits). No scores, flags, trends, health, memory or decline words.
MOMENT_TEMPLATES = [
    "Laughed telling the story about {x}.",
    "Spent a happy while describing {x}.",
    "Chuckled remembering {x}.",
    "Beamed while talking about {x}.",
    "Lit up talking about {x}.",
]
MOMENT_THINGS = [
    "a grandson's dog learning to sit", "the tomato plant on the windowsill",
    "a quilt finally finished after a year", "the card game on Tuesday afternoon",
    "a first date with a husband sixty years ago", "the roses along the garden path",
    "a poem about the mailman", "the crossword in eleven minutes",
    "singing along to a favourite song", "a photo of a new great-grandchild",
    "the soup recipe from the old neighbourhood",
    "a walk around the garden three times in one morning", "the new aide's jokes",
    "a letter from an old friend in Ohio", "the choir's rehearsal for the holiday sing",
    "a story about a first job at the bakery", "the bingo caller's new trick",
    "a memoir, chapter one", "the cat that visits the dining room",
    "a dance down the hallway with a walker", "the lilacs in the courtyard",
    "a trip to the lake years ago", "baking bread on Saturday mornings",
    "the radio show that comes on at noon", "a granddaughter's piano recital",
    "the pumpkin pie at the family table", "a bird feeder outside the window",
    "the church picnic in the summer", "a song from 1954 sung word for word",
    "the knitting circle on Thursday",
]
MOMENT_CLAUSE_TEMPLATES = [
    "Was pleased to report that {x}.", "Couldn't wait to share the news that {x}.",
    "Grinning, mentioned that {x}.",
]
MOMENT_CLAUSES = [
    "the garden club has a new bench", "a great-grandchild took a first step",
    "the choir is singing at the holiday lunch", "a granddaughter got engaged",
    "the recipe made the community cookbook", "the crossword was finished in record time",
    "a letter arrived from an old friend", "the tomatoes are finally turning red",
]
FAMILY_HELD = 10                               # share_mode hold -> status held, note null
FAMILY_QUIET = 22                              # share_mode quiet -> status draft
FAMILY_FEATURED = 12                           # rows the API lists as items (3 hold, 4 quiet, 5 sent)
FAMILY_FEATURED_MIX = {"hold": 3, "quiet": 4, "normal": 5}


def _moment_pool():
    pool = [tpl.format(x=x) for tpl in MOMENT_TEMPLATES for x in MOMENT_THINGS]
    pool += [tpl.format(x=x) for tpl in MOMENT_CLAUSE_TEMPLATES for x in MOMENT_CLAUSES]
    return pool


def build_family(residents):
    """Deterministic cohort_family_notes rows (sub-seed 100104): one row per resident for the
    seeded week. share_mode hold (10) -> status held with note null; quiet (22) -> draft;
    normal (68) -> sent. 12 featured rows (3 held, 4 draft, 5 sent) feed the panel's list."""
    rng = random.Random(FAMILY_RNG_SEED)
    assert len(residents) == 100
    assert len(_moment_pool()) >= len(residents) - FAMILY_HELD
    order = list(range(len(residents)))
    rng.shuffle(order)
    modes = [C.UpdateMode.HOLD] * FAMILY_HELD + [C.UpdateMode.QUIET] * FAMILY_QUIET \
        + [C.UpdateMode.NORMAL] * (len(residents) - FAMILY_HELD - FAMILY_QUIET)
    by_index = {idx: mode for idx, mode in zip(order, modes)}
    status_of = {"hold": "held", "quiet": C.UpdateStatus.DRAFT, "normal": C.UpdateStatus.SENT}
    notes = iter(rng.sample(_moment_pool(), len(residents) - FAMILY_HELD))
    featured = set()
    for mode, k in FAMILY_FEATURED_MIX.items():
        pool = [idx for idx, m in by_index.items() if m == mode]
        featured |= set(rng.sample(pool, k))
    assert len(featured) == FAMILY_FEATURED
    ws = week_start(THIS_WEEK_INDEX)
    rows = []
    for idx, r in enumerate(residents):
        mode = by_index[idx]
        note = None if mode == C.UpdateMode.HOLD else next(notes)
        rows.append({
            "resident_id": r["resident_id"], "week_start": ws.isoformat(),
            "week_end": (ws + dt.timedelta(days=6)).isoformat(), "share_mode": mode,
            "status": status_of[mode], "note": note, "featured": idx in featured,
            "data_source": C.DataSource.FAKE})
    rows.sort(key=lambda row: row["resident_id"])
    return rows


def build():
    """Deterministic rows for the four cohort tables plus the cohort_calls overlay."""
    rng = random.Random(RNG_SEED)
    assert len(NAMES) == 100 and len(set(NAMES)) == 100
    order = list(range(1, 101))
    rng.shuffle(order)
    roles = []
    for role, n in ROLE_COUNTS:
        roles.extend([role] * n)
    assert len(roles) == 100
    residents, weeks, exceptions = [], [], []
    thriving = []
    role_of, days_of, minutes_of = {}, {}, {}
    for i, role in zip(order, roles):
        rid_ = rid(i)
        u = (i - 1) % 3
        unit, prefix = UNITS[u]
        room = f"{prefix}-{100 * (u + 1) + (i - 1) // 3 + 1}"
        birth_year = rng.randint(1928, 1948)
        residents.append({
            "resident_id": rid_, "cohort_version": COHORT_VERSION,
            "first_name": NAMES[i - 1], "last_name": "Cohort", "birth_year": birth_year,
            "unit": unit, "room": room, "data_source": C.DataSource.FAKE})
        tw = this_week(role, rng)
        if role == "missed_streak":
            days = [1, 2, 3]
        else:
            days = _days(rng, tw["answered"])
        this_days = days
        role_of[rid_], days_of[rid_], minutes_of[rid_] = role, list(days), float(tw["minutes"])
        for wi in range(WEEKS):
            if wi == THIS_WEEK_INDEX:
                weeks.append(_week_row(i, rid_, wi, tw, this_days))
            else:
                pw = prior_week(role, rng, tw, wi)
                pdays = _days(rng, pw["answered"])
                weeks.append(_week_row(i, rid_, wi, pw, pdays))
        ws = week_start(THIS_WEEK_INDEX)
        last_day = ws + dt.timedelta(days=(max(this_days) - 1) if this_days else 6)
        if role == "flag_speech":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": C.ReasonCode.CLINICIAN_FLAG, "severity": "high",
                "reason": "Clinician flag: longer pauses and slower speech over 2 weeks.",
                "next_step": "Open the clinician flag evidence for the care team.",
                "tell": "Care team",
                "detail": {"weeks_sustained": 2,
                           "metrics": ["long_pause_count", "words_per_minute"]},
                "raised_at": "2026-12-07", "data_source": C.DataSource.FAKE})
        elif role == "flag_repeats":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": C.ReasonCode.CLINICIAN_FLAG, "severity": "high",
                "reason": "Clinician flag: repeated stories and longer reply delays over 2 weeks.",
                "next_step": "Open the clinician flag evidence for the care team.",
                "tell": "Care team",
                "detail": {"weeks_sustained": 2,
                           "metrics": ["repeats_across_days", "reply_delay_ms_median"]},
                "raised_at": "2026-12-07", "data_source": C.DataSource.FAKE})
        elif role == "alert_wrong_memory":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": C.AlertKind.WRONG_MEMORY, "severity": "high",
                "reason": "Companion called her daughter by the wrong name; she corrected it on the call.",
                "next_step": "Acknowledge the alert and fix the memory note.",
                "tell": "Care team",
                "detail": {"alert_kind": C.AlertKind.WRONG_MEMORY, "alert_level": C.AlertLevel.SAME_DAY},
                "raised_at": last_day.isoformat(), "data_source": C.DataSource.FAKE})
        elif role == "missed_streak":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": "missed_streak", "severity": "high",
                "reason": "Missed 4 calls in a row, Dec 3 to Dec 6.",
                "next_step": "Call or visit today; acknowledge the alert.",
                "tell": "Care team",
                "detail": {"alert_kind": C.AlertKind.MISSED_CALLS, "alert_level": C.AlertLevel.SAME_DAY,
                           "missed_streak": 4},
                "raised_at": "2026-12-06", "data_source": C.DataSource.FAKE})
        elif role == "alert_pickup_drop":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": C.AlertKind.PICKUP_DROP, "severity": "medium",
                "reason": "Picked up 4 of 7 calls, down from 7 of 7 last week.",
                "next_step": "Check in at the next activity and watch one more week.",
                "tell": "Activity coordinator",
                "detail": {"alert_kind": C.AlertKind.PICKUP_DROP, "alert_level": C.AlertLevel.WEEKLY_TREND},
                "raised_at": "2026-12-07", "data_source": C.DataSource.FAKE})
        elif role == "alert_length_drop":
            exceptions.append({
                "id": eid(i), "resident_id": rid_, "kind": C.AlertKind.CALL_LENGTH_DROP,
                "severity": "medium",
                "reason": f"Calls averaged {tw['minutes'] / 6:.1f} minutes, down from about 7.5 last week.",
                "next_step": "Open the alert and check for hearing or tiredness changes.",
                "tell": "Care team",
                "detail": {"alert_kind": C.AlertKind.CALL_LENGTH_DROP, "alert_level": C.AlertLevel.WEEKLY_TREND},
                "raised_at": "2026-12-07", "data_source": C.DataSource.FAKE})
        if role == "thriving":
            score = (tw["minutes"] + 2 * tw["laughs"] + 100 * tw["talk"] + 3 * tw["missions"]
                     + 2 * tw["topics"] + 4 * tw["answered"])
            thriving.append((score, i, rid_, tw, last_day))
    thriving.sort(key=lambda item: (-item[0], item[1]))
    chosen = thriving[:CELEBRATE_COUNT]
    quotes = rng.sample(QUOTES, CELEBRATE_COUNT)
    celebrations = []
    for k, ((score, i, rid_, tw, last_day), quote) in enumerate(zip(chosen, quotes)):
        signals = [f"{tw['answered']} of 7 calls answered",
                   f"{tw['minutes']:.1f} min in conversation",
                   f"{tw['laughs']} laughs", f"{tw['missions']} missions completed",
                   f"{tw['topics']} topics she raised herself",
                   f"talk share {round(tw['talk'] * 100)}%", "check-in: yes"]
        celebrations.append({
            "resident_id": rid_, "why": _why(tw, k), "signals": signals, "quote": quote,
            "quote_date": last_day.isoformat(), "data_source": C.DataSource.FAKE})
    # Floors (1..10, exactly 10 residents each): appended after every RNG draw above, so the
    # weeks, exceptions, celebrations and calls fixtures stay byte-identical.
    assert len(residents) == FLOOR_SIZE * FLOORS
    for n, r in enumerate(sorted(residents, key=lambda r: (r["unit"], r["room"]))):
        r["floor"] = n // FLOOR_SIZE + 1
        r["floor_label"] = f"Floor {r['floor']}"
    calls = build_calls(residents, role_of, days_of, minutes_of)
    # Panel fixtures (sub-seeds of their own, after every main-RNG draw, so the four original
    # cohort tables and the calls overlay stay byte-identical).
    missions = build_missions(residents)
    pulse = build_pulse()
    family = build_family(residents)
    return {"cohort_residents": residents, "cohort_weeks": weeks,
            "cohort_exceptions": exceptions, "cohort_celebrations": celebrations,
            CALLS_TABLE: calls, MISSIONS_TABLE: missions, PULSE_TABLE: pulse,
            FAMILY_TABLE: family}


def main():
    C.assert_data_mode()  # first, like every entry point
    base = pathlib.Path(__file__).parent
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(base / "fixtures_cohort"))
    p.add_argument("--out-calls", default=None,
                   help="where cohort_calls.json goes (default: fixtures_cohort_calls, or --out "
                        "when --out is a custom directory)")
    args = p.parse_args()
    out = pathlib.Path(args.out)
    custom = args.out != str(base / "fixtures_cohort")
    # The four original tables and the overlay fixtures live in separate folders so the locked
    # fixture-listing check on fixtures_cohort/ keeps seeing exactly its four files.
    calls_out = (pathlib.Path(args.out_calls) if args.out_calls else
                 (base / "fixtures_cohort_calls" if not custom else out))
    out.mkdir(parents=True, exist_ok=True)
    calls_out.mkdir(parents=True, exist_ok=True)
    tables = build()
    for name in TABLES:
        (out / f"{name}.json").write_text(json.dumps(tables[name], indent=1) + "\n")
    (calls_out / f"{CALLS_TABLE}.json").write_text(json.dumps(tables[CALLS_TABLE], indent=1) + "\n")
    extra_out = {}
    for name in EXTRA_TABLES:
        dest = out if custom else base / EXTRA_FIXTURE_DIRS[name]
        dest.mkdir(parents=True, exist_ok=True)
        (dest / f"{name}.json").write_text(json.dumps(tables[name], indent=1) + "\n")
        extra_out[name] = dest
    print(f"{len(tables['cohort_residents'])} cohort residents, {len(tables['cohort_weeks'])} week "
          f"rows, {len(tables['cohort_exceptions'])} exceptions, "
          f"{len(tables['cohort_celebrations'])} celebrations -> {out}; "
          f"{len(tables[CALLS_TABLE])} calls -> {calls_out}; "
          + ", ".join(f"{len(tables[n])} {n} -> {extra_out[n]}" for n in EXTRA_TABLES))


if __name__ == "__main__":
    main()
