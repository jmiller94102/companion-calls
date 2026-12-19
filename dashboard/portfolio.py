"""All Residents portfolio API (/api/v2/portfolio and /api/v2/portfolio/{resident_id}).

Read-only JSON for the redesigned dashboard's "All Residents" view (persona: Dana, executive
director of a 100-resident community; redesign/01-personas-and-decisions.md §9). Every number
is plain code over the cohort overlay tables written by scripts/seed_cohort.py: no model is
called, nothing is written, nothing is diagnosed. Bands are computed here from the weekly
aggregates and flag/alert-backed exception rows, using the thresholds below, which are also
returned in every response so the screen can print its own definitions.

The `today` block (morning check-in) is built from the cohort_calls overlay (700 daily rows,
100 residents x the fake seed week); it is null in live/sim mode or when that overlay is absent.

Mode isolation: every query filters on `data_source = any(sources)` (db.contract.readable_sources).
All cohort rows are fake, so sim and live responses never include one; when the cohort tables
are absent or empty in a data mode the response is an honest empty structure with a reason.

The contract for these endpoints is redesign/02-api-contract.md, section 6.
"""
import datetime as dt
import json
import re
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse

from dashboard import api_v2
from db import contract
from db.contract import (AlertKind, AlertStatus, CallStatus, CheckinAnswer, DataSource,
                         ReasonCode, Tone, UpdateMode, UpdateStatus)

COHORT_VERSION = "seed-cohort100-v1"
CALLS_PER_WEEK = 7
THIS_WEEK_INDEX = 3
LAST_WEEK_INDEX = 2
NOT_REACHABLE_MAX_ANSWERED = 2
NOT_REACHABLE_MISSED_STREAK = 3
NEEDS_A_LOOK_MAX_ANSWERED = 3
THRIVING_MIN_ANSWERED = 5
THRIVING_MIN_SENTIMENT = 0.5
FALLING_SENTIMENT_DROP = 1.0
EXCEPTIONS_CAP = 8
CELEBRATE_CAP = 8
# "Today" block (morning check-in, panel 1): read from the cohort_calls overlay at a fixed
# synthetic mid-morning cut-off in community local time (Pacific, UTC-8 in December). The
# stored scheduled_at is UTC timestamptz; the API emits community-local naive ISO times, e.g.
# 2026-12-06T08:15:00. The cut-off is seeded, not the wall clock, so the demo is repeatable.
LOCAL_UTC_OFFSET_HOURS = 8
AS_OF_LOCAL_TIME = "10:30:00"
TODAY_AS_OF_RULE = ("fixed synthetic mid-morning cut-off of the fake seed day, community local "
                    "time (UTC-8), not the wall clock")

# "Who needs us today" attention pills (Today screen, Variant D): one pill per resident,
# mutually exclusive and collectively exhaustive. First matching pill in PILL_ORDER wins.
PILL_ORDER = ("not_reached", "not_feeling_well", "feeling_down", "memory_slip", "off_routine",
              "doing_fine")
PILL_LABELS = {"not_reached": "Not reached", "not_feeling_well": "Not feeling well",
               "feeling_down": "Feeling down", "memory_slip": "Memory slip",
               "off_routine": "Off routine", "doing_fine": "Doing fine"}
PILL_ACTIONS = {"not_reached": "call_again", "not_feeling_well": "tell_care_team",
                "feeling_down": "check_in", "memory_slip": "check_in", "off_routine": "check_in"}
PILL_RANK = {pill: n for n, pill in enumerate(PILL_ORDER)}
# Exception kinds that feed each pill. Health-type kinds are clinician flags and any future
# health/safety alert; low_pickup ("answered 3 of 7") is a watch, not a pill, so those
# residents are doing_fine unless a higher rule matches.
HEALTH_KINDS = (ReasonCode.CLINICIAN_FLAG, "health_flag", "safety_alert")
PILL_KINDS = {
    "not_feeling_well": HEALTH_KINDS,
    "feeling_down": ("falling_sentiment",),
    "memory_slip": (AlertKind.WRONG_MEMORY,),
    "off_routine": (AlertKind.PICKUP_DROP, AlertKind.CALL_LENGTH_DROP, "missed_streak"),
}
PILL_DEFINITIONS = {
    "not_reached": "Today's call was tried and not picked up (status missed). Urgent when it "
                   "took 2 or more attempts.",
    "not_feeling_well": "An open clinician flag (or health/safety alert) is on the cohort "
                        "exception list.",
    "feeling_down": "Weekly sentiment fell 1.0 point or more from last week (falling sentiment).",
    "memory_slip": "An open wrong-memory alert (the companion got a fact wrong and was "
                   "corrected).",
    "off_routine": "An open pickup-drop, call-length-drop or missed-call-streak alert.",
    "doing_fine": "None of the signals above fired.",
}

BANDS = ("thriving", "steady", "needs_a_look", "not_reachable")
BAND_LABELS = {"thriving": "Thriving", "steady": "Steady", "needs_a_look": "Needs a look",
               "not_reachable": "Not reachable"}
BAND_DEFINITIONS = {
    "thriving": "Answered at least 5 of 7 calls, said yes to the check-in, and a weekly sentiment "
                "of +0.5 or higher.",
    "steady": "Answered at least 3 of 7 calls and none of the 'needs a look' signals fired.",
    "needs_a_look": "Answered at least 3 of 7 calls, and at least one signal fired: a clinician "
                    "flag, an open alert, a wrong-memory correction, falling sentiment (down 1.0 "
                    "point or more from last week), or only 3 of 7 calls answered.",
    "not_reachable": "Answered 2 or fewer of 7 calls, or missed the last 3 or more calls in a row.",
}
RULE_ORDER = ["not_reachable", "needs_a_look", "thriving", "steady"]
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
# Enum-backed kinds come from db/contract.py (never retyped); the rest are plain labels.
KIND_RANK = {AlertKind.WRONG_MEMORY: 0, ReasonCode.CLINICIAN_FLAG: 1, "missed_streak": 2,
             AlertKind.PICKUP_DROP: 3, AlertKind.CALL_LENGTH_DROP: 4, "falling_sentiment": 5,
             "low_pickup": 6}
KIND_LABELS = {AlertKind.WRONG_MEMORY: "Wrong-memory correction",
               ReasonCode.CLINICIAN_FLAG: "Clinician flag", "missed_streak": "Missed-call streak",
               AlertKind.PICKUP_DROP: "Pickup drop", AlertKind.CALL_LENGTH_DROP: "Shorter calls",
               "falling_sentiment": "Falling sentiment", "low_pickup": "Low pickup"}
KIND_FLAGS = {AlertKind.WRONG_MEMORY: "open alert: wrong memory",
              ReasonCode.CLINICIAN_FLAG: "clinician flag",
              "missed_streak": "open alert: missed calls",
              AlertKind.PICKUP_DROP: "open alert: pickup drop",
              AlertKind.CALL_LENGTH_DROP: "open alert: call length drop",
              "falling_sentiment": "falling sentiment", "low_pickup": "low pickup"}

# Community-dashboard panels (added 2026-12-18, additive): alerts, drifting, missions, pulse,
# family, noi. Everything is plain code over the seeded cohort rows; the three fixture-backed
# blocks (missions, pulse, family) are null in live/sim mode or when their overlay table is
# absent, and every block is null without the cohort overlay.
#
# alerts: urgent = the clinician-flag family (already paged to the wellness director); soft =
# the remaining open exceptions. low_pickup is a watch, not an alert, so it is not listed here
# (it is counted in attention_counts as doing_fine unless a higher pill matched).
ALERT_OWNERS = {ReasonCode.CLINICIAN_FLAG: "Wellness director",
                "health_flag": "Wellness director", "safety_alert": "Wellness director",
                AlertKind.WRONG_MEMORY: "Care team", "missed_streak": "Care team",
                AlertKind.CALL_LENGTH_DROP: "Care team",
                AlertKind.PICKUP_DROP: "Activity coordinator",
                "falling_sentiment": "Activity coordinator"}
SOFT_ALERT_KINDS = (AlertKind.WRONG_MEMORY, "missed_streak", AlertKind.PICKUP_DROP,
                    AlertKind.CALL_LENGTH_DROP, "falling_sentiment")
# Gentle, non-clinical openers: one plain sentence staff can say, per kind, with the first name.
# No diagnosis words, no alarm words.
ALERT_OPENERS = {
    ReasonCode.CLINICIAN_FLAG: "Hi {first}, it's good to see you — I was just passing by. How "
                               "are you feeling today? Want to sit and chat for a minute?",
    "health_flag": "Hi {first}, it's good to see you — I was just passing by. How are you "
                   "feeling today? Want to sit and chat for a minute?",
    "safety_alert": "Hi {first}, I'm glad I caught you — how are you doing today? I'd like to "
                    "sit with you for a minute.",
    AlertKind.WRONG_MEMORY: "Hi {first}, how was your day? I heard you had a nice chat this "
                            "morning — did anything come up that you'd like to talk about?",
    "missed_streak": "Hi {first}, I've missed seeing you the last few days — how are you doing "
                     "today? I'd love to hear what you've been up to.",
    AlertKind.PICKUP_DROP: "Hi {first}, it's good to see you — how has your week been? Want to "
                           "tell me what you've been up to?",
    AlertKind.CALL_LENGTH_DROP: "Hi {first}, I was just passing by — how are you feeling today? "
                                "Want to sit with me for a minute?",
    "falling_sentiment": "Hi {first}, how was your day? I was thinking of you — want to tell me "
                         "about something good from this week?",
}
ALERT_PAGED_MIN_BEFORE = 40      # urgent alerts were paged 40..90 minutes before the 10:30 cut-off
ALERT_PAGED_MAX_BEFORE = 90
# Alerts desk (redesign/06-alerts-drifting-desk.md): who can record what happened next.
ALERT_HANDLERS = ("Care team", "Wellness director", "Activity coordinator")
ALERT_NOTE_MAX = 300
# drifting: latest week vs the mean of the earlier weeks; >= 20% either way is worth a look.
DRIFT_MIN_PCT = 20.0
DRIFT_CAP = 8
# Drifting desk follow-up states, in board order.
DRIFT_STATUSES = (contract.AlertStatus.OPEN, "watching", "checked_in", contract.FlagStatus.DISMISSED)
DRIFT_RANK = {s: n for n, s in enumerate(DRIFT_STATUSES)}
DRIFT_NOTE_MAX = 300
MISSION_TREND_STEP = 5           # pct points between the last two weeks: +-5 or more = up/down
FAMILY_STATUS_RANK = {"held": 0, UpdateStatus.DRAFT: 1, UpdateStatus.SENT: 2}
FAMILY_STATUSES = (UpdateStatus.SENT, UpdateStatus.DRAFT, "held")
PULSE_SENTIMENTS = ("positive", "mixed", Tone.NEGATIVE)
# noi: residents_kept = Thriving or Steady band and answered >= 5 of 7 calls this week.
RESIDENTS_KEPT_BANDS = ("thriving", "steady")
RESIDENTS_KEPT_MIN_ANSWERED = 5
RESIDENTS_KEPT_BASIS = ("Estimate: residents who stayed this quarter whose engagement suggests "
                        "they would otherwise have moved; synthetic, not a measured retention "
                        "rate.")

THRESHOLDS = {
    "calls_per_week": CALLS_PER_WEEK,
    "rule_order": RULE_ORDER,
    "rule": "first matching band in rule_order wins",
    "not_reachable": {"max_answered": NOT_REACHABLE_MAX_ANSWERED,
                      "missed_streak": NOT_REACHABLE_MISSED_STREAK},
    "needs_a_look": {"max_answered": NEEDS_A_LOOK_MAX_ANSWERED,
                     "falling_sentiment_drop": FALLING_SENTIMENT_DROP,
                     "triggers": [ReasonCode.CLINICIAN_FLAG, "open_alert", AlertKind.WRONG_MEMORY,
                                  "falling_sentiment", "low_pickup"]},
    "thriving": {"min_answered": THRIVING_MIN_ANSWERED, "checkin": CheckinAnswer.YES,
                 "min_sentiment": THRIVING_MIN_SENTIMENT},
    "steady": {"min_answered": NEEDS_A_LOOK_MAX_ANSWERED + 1},
    "sentiment_scale": {"min": -2, "max": 2},
    "exceptions_cap": EXCEPTIONS_CAP,
    "celebrate_cap": CELEBRATE_CAP,
    "bands": [{"band": b, "label": BAND_LABELS[b], "definition": BAND_DEFINITIONS[b]}
              for b in BANDS],
    "attention": {"rule": "first matching pill in priority order wins",
                  "priority": list(PILL_ORDER),
                  "pills": [{"pill": p, "label": PILL_LABELS[p],
                             "suggested_action": PILL_ACTIONS.get(p),
                             "definition": PILL_DEFINITIONS[p]} for p in PILL_ORDER],
                  "urgent": {"not_reached": "attempts >= 2",
                             "not_feeling_well": "always", "others": "never"},
                  "sort": "urgent first, then priority order, then floor asc, then name"},
    "alerts": {
        "urgent_kinds": list(HEALTH_KINDS),
        "soft_kinds": list(SOFT_ALERT_KINDS),
        "excluded_kinds": ["low_pickup"],
        "paged_minutes_before_as_of": [ALERT_PAGED_MIN_BEFORE, ALERT_PAGED_MAX_BEFORE],
        "paged_at": "community-local naive time on the seeded day (2026-12-06), 40-90 minutes "
                    "before the 10:30 check-in cut-off; null for soft alerts",
        "owners": {k: ALERT_OWNERS[k] for k in (*HEALTH_KINDS, *SOFT_ALERT_KINDS)},
        "sort": "urgent by paged_at asc then name; soft by severity, kind priority, then name",
        "opener": "one gentle plain-code sentence per kind, first name only; no diagnosis or "
                  "alarm words"},
    "drifting": {
        "min_abs_delta_pct": DRIFT_MIN_PCT, "cap": DRIFT_CAP,
        "usual_min": "mean of the earlier cohort weeks (first 3), rounded to 1 dp",
        "latest_min": "the newest cohort week (week 3), rounded to 1 dp",
        "delta_pct": "(latest_min - usual_min) / usual_min x 100, 1 dp",
        "rule": "include when |delta_pct| >= 20; direction down below -20, up above +20",
        "sort": "delta_pct asc (most negative first), then name; capped at 8"},
    "missions": {
        "days_left_as_of": "2026-12-06 (last day of the seeded week); days_left = max(0, "
                           "ends_on - as_of)",
        "trend": "last week pct minus the week before: >= +5 up, <= -5 down, else flat",
        "sort": "days_left asc, then name"},
    "pulse": {
        "sentiment": [str(s) for s in PULSE_SENTIMENTS],
        "quote": "every quote is synthetic (fake data), never a real resident's words",
        "week": "the seeded week, 2026-11-30 to 2026-12-06"},
    "family": {
        "share_modes": [str(m) for m in UpdateMode],
        "statuses": [str(s) for s in FAMILY_STATUSES],
        "rule": "hold -> held with note null; quiet -> draft; normal -> sent",
        "counts_basis": "one share_mode per resident across all 100 residents for the seeded week",
        "word_rule": "notes carry moments only: no scores, flags, trends, health, memory or "
                     "decline words",
        "items": "12 featured residents, sorted held, draft, sent, then floor, then name"},
    "noi": {
        "residents_kept": "residents in the Thriving or Steady band who answered at least 5 of "
                          "7 calls this week",
        "engagement_rate": "picked_up_count / residents_total",
        "staff_hours": "same estimate as the value block's staff hours saved this week; null "
                       "without the calls overlay",
    },
}

# "Wins / value" strip (added 2026-12-18, additive): the numbers an executive director shows a
# financial decision-maker. Plain code over the same seeded cohort rows as summary and today.
# The one assumption-based number carries its basis string in the response.
STAFF_MINUTES_PER_CHECKIN = 8
STAFF_HOURS_BASIS = ("Estimate: an 8-minute walk-and-check per call avoided; synthetic, not a "
                     "time study.")

BASIS = {
    "minutes_this_week": "sum of answered-call minutes in the newest cohort week (Monday to Sunday) "
                         "across the 100 residents",
    "minutes_last_week": "the same sum for the week before it",
    "wow_pct": "(minutes_this_week - minutes_last_week) / minutes_last_week x 100",
    "picked_up_count": "residents who answered at least one call this week",
    "avg_calls_answered": "answered calls this week / residents_total",
    "checkin_yes_rate": "check-in answers that were a yes / all check-in answers given this week",
    "engagement_bands": "one band per resident, first matching rule in thresholds.rule_order",
    "value_story": "plain-code sentence built from picked_up_count, minutes_this_week and wow_pct",
}


# ---------- plain-code band rules ----------

def falling_drop(this, last):
    """Points of sentiment lost since last week, or None when either week is missing."""
    if not this or not last:
        return None
    if this.get("sentiment_avg") is None or last.get("sentiment_avg") is None:
        return None
    drop = round(float(last["sentiment_avg"]) - float(this["sentiment_avg"]), 2)
    return drop if drop >= FALLING_SENTIMENT_DROP else None


def band_for(this, last, exc_kinds):
    """The resident's band: first matching rule in RULE_ORDER (thresholds above)."""
    if (this["calls_answered"] <= NOT_REACHABLE_MAX_ANSWERED
            or this["missed_streak"] >= NOT_REACHABLE_MISSED_STREAK):
        return "not_reachable"
    if exc_kinds or falling_drop(this, last) is not None \
            or this["calls_answered"] <= NEEDS_A_LOOK_MAX_ANSWERED:
        return "needs_a_look"
    if (this["calls_answered"] >= THRIVING_MIN_ANSWERED
            and this["checkin_answer"] == CheckinAnswer.YES
            and this["sentiment_avg"] is not None
            and float(this["sentiment_avg"]) >= THRIVING_MIN_SENTIMENT):
        return "thriving"
    return "steady"


# ---------- row shaping ----------

def _name(row):
    return " ".join(filter(None, [row["first_name"], row["last_name"]]))


def _week(row):
    return {
        "week_index": row["week_index"], "week_start": row["week_start"].isoformat(),
        "week_end": row["week_end"].isoformat(),
        "calls_scheduled": row["calls_scheduled"], "calls_answered": row["calls_answered"],
        "calls_missed": row["calls_missed"], "missed_streak": row["missed_streak"],
        "minutes": round(float(row["minutes"]), 1), "checkin_answer": row["checkin_answer"],
        "talk_share_avg": (round(float(row["talk_share_avg"]), 2)
                           if row["talk_share_avg"] is not None else None),
        "laughs": row["laughs"], "missions_completed": row["missions_completed"],
        "self_raised_topics": row["self_raised_topics"],
        "sentiment_avg": (round(float(row["sentiment_avg"]), 1)
                          if row["sentiment_avg"] is not None else None),
        "last_call_at": api_v2.iso(row["last_call_at"]),
    }


def _analyse(resident, this, last, exc_rows, suppressed=()):
    """Band, triggers, short flags, and the exception cards for one resident. `suppressed` holds
    the kinds of closed stored rows for this resident: a closed derived alert (falling
    sentiment) is not derived again from the weekly rows, so closing it sticks."""
    name = _name(resident)
    base = {"resident_id": str(resident["resident_id"]), "name": name,
            "unit": resident["unit"], "room": resident["room"],
            "href": f"/api/v2/portfolio/{resident['resident_id']}"}
    exc_kinds = {e["kind"] for e in exc_rows}
    drop = falling_drop(this, last)
    band = band_for(this, last, exc_kinds)
    items = []
    for e in exc_rows:
        items.append(dict(base, id=str(e["id"]), kind=e["kind"],
                          kind_label=KIND_LABELS.get(e["kind"], e["kind"]),
                          severity=e["severity"], reason=e["reason"], next_step=e["next_step"],
                          tell=e["tell"], raised_at=e["raised_at"].isoformat(),
                          status=e.get("status") or str(AlertStatus.OPEN),
                          detail=e["detail"] or {}, band=band))
    if band == "needs_a_look" and not exc_kinds:
        if drop is not None and "falling_sentiment" not in suppressed:
            items.append(dict(
                base, id=f"{resident['resident_id']}:falling_sentiment",
                kind="falling_sentiment", kind_label=KIND_LABELS["falling_sentiment"],
                severity="medium",
                reason=f"Weekly sentiment fell from {float(last['sentiment_avg']):+.1f} to "
                       f"{float(this['sentiment_avg']):+.1f} (down {drop:.1f} points).",
                next_step="Open her resident view and watch the next two calls.",
                tell="Care team", raised_at=this["week_end"].isoformat(),
                detail={"last_week_sentiment": round(float(last["sentiment_avg"]), 1),
                        "this_week_sentiment": round(float(this["sentiment_avg"]), 1),
                        "drop": drop}, band=band))
        elif (drop is None and this["calls_answered"] <= NEEDS_A_LOOK_MAX_ANSWERED
              and "low_pickup" not in suppressed):
            items.append(dict(
                base, id=f"{resident['resident_id']}:low_pickup",
                kind="low_pickup", kind_label=KIND_LABELS["low_pickup"], severity="low",
                reason=f"Answered {this['calls_answered']} of 7 calls this week.",
                next_step="Watch this week; no alert has been raised.",
                tell="Nobody yet — just watch.", raised_at=this["week_end"].isoformat(),
                detail={"calls_answered": this["calls_answered"],
                        "calls_scheduled": this["calls_scheduled"]}, band=band))
    flags = [KIND_FLAGS[i["kind"]] for i in items if i["kind"] in KIND_FLAGS]
    return {"band": band, "items": items, "flags": flags}


def _why_band(band, this, last, items):
    if band == "not_reachable":
        if this["missed_streak"] >= NOT_REACHABLE_MISSED_STREAK and \
                this["calls_answered"] > NOT_REACHABLE_MAX_ANSWERED:
            return f"Missed the last {this['missed_streak']} calls in a row."
        return f"Answered {this['calls_answered']} of {this['calls_scheduled']} calls this week."
    if band == "needs_a_look":
        parts = []
        for i in items:
            if i["kind"] in (ReasonCode.CLINICIAN_FLAG, AlertKind.WRONG_MEMORY, "missed_streak",
                             AlertKind.PICKUP_DROP, AlertKind.CALL_LENGTH_DROP):
                parts.append(i["reason"].rstrip("."))
        if not parts:
            parts = [i["reason"].rstrip(".") for i in items]
        return "; ".join(parts) + "."
    if band == "thriving":
        return (f"Answered {this['calls_answered']} of {this['calls_scheduled']} calls, "
                f"check-in yes, sentiment {float(this['sentiment_avg']):+.1f}.")
    return (f"Answered {this['calls_answered']} of {this['calls_scheduled']} calls, "
            "no signals raised.")


def _sort_key(item):
    return (SEVERITY_RANK.get(item["severity"], 9), KIND_RANK.get(item["kind"], 9), item["name"],
            item["resident_id"])


def _table(conn, name):
    return conn.execute("select to_regclass(%s) as t", [f"public.{name}"]).fetchone()["t"] is not None


def _read(conn, sources):
    """All cohort rows visible in this data mode, or None when the overlay is not present."""
    if not _table(conn, "cohort_residents"):
        return None
    residents = conn.execute(
        "select * from cohort_residents where data_source = any(%s) "
        "order by first_name, last_name, resident_id", [sources]).fetchall()
    if not residents:
        return None
    weeks = conn.execute("select * from cohort_weeks where data_source = any(%s) "
                         "order by resident_id, week_index", [sources]).fetchall()
    # Closed alerts are gone from the live picture: they leave the exceptions list, the
    # attention pills and the alerts panel (an acknowledged alert still counts).
    exceptions = conn.execute(
        "select * from cohort_exceptions where data_source = any(%s) "
        f"and coalesce(status, '{contract.AlertStatus.OPEN}') "
        f"<> '{contract.AlertStatus.CLOSED}' order by id",
        [sources]).fetchall()
    celebrations = conn.execute("select * from cohort_celebrations where data_source = any(%s)",
                                [sources]).fetchall()
    return residents, weeks, exceptions, celebrations


def _read_calls(conn, sources):
    """The cohort_calls overlay rows for this data mode, or [] when the table is absent/empty."""
    if not _table(conn, "cohort_calls"):
        return []
    return conn.execute(
        "select * from cohort_calls where data_source = any(%s) "
        "order by scheduled_at, resident_id", [sources]).fetchall()


def _local_naive(at):
    """Stored UTC timestamptz -> community-local naive ISO string (UTC-8, e.g. 08:15:00)."""
    local = at.astimezone(dt.timezone(dt.timedelta(hours=-LOCAL_UTC_OFFSET_HOURS)))
    return local.replace(tzinfo=None).isoformat(timespec="seconds")


def today_block(residents, calls):
    """The morning check-in "today" block, or None when no call rows are visible.

    today = the newest call_date in the overlay (2026-12-06, the fake seed day). Counts always
    satisfy completed + pending + not_reached_count == scheduled. not_reached are the residents
    whose call is over and was not picked up (status missed), most attempts first then name;
    calls is every resident's call for the day, sorted by scheduled_at then name."""
    if not calls:
        return None
    day = max(c["call_date"] for c in calls)
    people = {r["resident_id"]: r for r in residents}
    todays = [c for c in calls if c["call_date"] == day and c["resident_id"] in people]
    if not todays:
        return None
    counts = {"completed": 0, "pending": 0, "missed": 0}
    not_reached, calls_out = [], []
    for c in todays:
        r = people[c["resident_id"]]
        counts[c["status"]] = counts.get(c["status"], 0) + 1
        name = _name(r)
        if c["status"] == CallStatus.MISSED:
            not_reached.append({"resident_id": str(c["resident_id"]), "name": name,
                                "room": r["room"], "wing": r["unit"],
                                "floor": r["floor"], "floor_label": r["floor_label"],
                                "attempts": c["attempts"], "status": c["status"]})
        calls_out.append({
            "resident_id": str(c["resident_id"]), "name": name, "room": r["room"],
            "floor": r["floor"], "floor_label": r["floor_label"],
            "scheduled_at": _local_naive(c["scheduled_at"]), "status": c["status"],
            "duration_min": (round(float(c["duration_min"]), 1)
                             if c["duration_min"] is not None else None)})
    not_reached.sort(key=lambda i: (-i["attempts"], i["name"], i["resident_id"]))
    calls_out.sort(key=lambda i: (i["scheduled_at"], i["name"], i["resident_id"]))
    return {
        "date": day.isoformat(),
        "as_of": f"{day.isoformat()}T{AS_OF_LOCAL_TIME}",
        "scheduled": len(todays),
        "completed": counts["completed"],
        "pending": counts["pending"],
        "not_reached_count": counts["missed"],
        "not_reached": not_reached,
        "calls": calls_out,
    }


# ---------- attention pills ("Who needs us today") ----------

def _sentence(text):
    """Plain sentence: first letter upper, one full stop at the end."""
    text = " ".join(str(text).split()).rstrip(".")
    return (text[:1].upper() + text[1:] + ".") if text else text


def _lower_first(text):
    text = str(text).strip().rstrip(".")
    return (text[:1].lower() + text[1:]) if text else text


def _pill_detail(pill, item, attempts):
    """One plain-language sentence for the winning pill, derived only from stored facts."""
    if pill == "not_reached":
        return (f"Missed today's call after {attempts} "
                f"attempt{'s' if attempts != 1 else ''}.")
    reason = item["reason"]
    if pill == "not_feeling_well":
        return _sentence(re.sub(r"^[^:]{1,40}:\s*", "", reason))   # drop the "Clinician flag:" tag
    if pill == "feeling_down":
        drop = (item.get("detail") or {}).get("drop")
        if drop is not None:
            return f"Mood score fell {float(drop):.1f} points this week."
        return _sentence(reason)
    if pill == "memory_slip":
        return _sentence(re.sub(r"^companion\s+", "", reason, flags=re.I))
    return _sentence(reason)                                       # off_routine


def _secondary_phrase(item):
    """Short clause for another signal a resident has besides the winning pill, or None."""
    kind = item["kind"]
    if kind in HEALTH_KINDS:
        return "a clinician flag is open"
    if kind == "falling_sentiment":
        drop = (item.get("detail") or {}).get("drop")
        return (f"mood score fell {float(drop):.1f} points this week"
                if drop is not None else "mood score fell this week")
    if kind == AlertKind.WRONG_MEMORY:
        return "a wrong-memory alert is open"
    if kind in PILL_KINDS["off_routine"]:
        return _lower_first(item["reason"])
    return None                                                    # low_pickup: not a pill


def attention_for(people, not_reached):
    """The "Who needs us today" list and pill counts.

    people: rows from _by_resident() (resident, items, band, ...); not_reached: today's
    today.not_reached list (or []). Every resident in people gets exactly one pill, first
    matching rule in PILL_ORDER: not_reached (missed today's call) > not_feeling_well
    (clinician flag / health alert) > feeling_down (falling sentiment) > memory_slip
    (wrong memory) > off_routine (pickup drop, call length drop, missed streak) > doing_fine.
    Returns (rows, counts): rows holds only non-doing_fine residents, sorted urgent first,
    then pill priority, then floor asc, then name; counts has all six pills and sums to
    len(people)."""
    missed = {str(n["resident_id"]): n for n in (not_reached or [])}
    counts = {p: 0 for p in PILL_ORDER}
    rows = []
    for p in people:
        r = p["resident"]
        rid = str(r["resident_id"])
        items = p["items"]
        pill, primary, attempts = None, None, 0
        if rid in missed:
            pill = "not_reached"
            attempts = int(missed[rid]["attempts"])
        else:
            for cand in ("not_feeling_well", "feeling_down", "memory_slip", "off_routine"):
                primary = next((i for i in items if i["kind"] in PILL_KINDS[cand]), None)
                if primary is not None:
                    pill = cand
                    break
        if pill is None:
            counts["doing_fine"] += 1
            continue
        counts[pill] += 1
        detail = _pill_detail(pill, primary, attempts)
        extra = []
        for i in items:
            if i is primary:
                continue
            phrase = _secondary_phrase(i)
            if phrase and phrase not in extra:
                extra.append(phrase)
        if extra:
            detail = f"{detail} Also: {'; '.join(extra)}."
        urgent = (pill == "not_feeling_well"
                  or (pill == "not_reached" and attempts >= 2))
        rows.append({
            "resident_id": rid, "name": _name(r), "room": r["room"],
            "floor": r["floor"], "floor_label": r["floor_label"],
            "pill": pill, "pill_label": PILL_LABELS[pill], "detail": detail,
            "urgent": urgent, "suggested_action": PILL_ACTIONS[pill]})
    rows.sort(key=lambda a: (not a["urgent"], PILL_RANK[a["pill"]], a["floor"], a["name"],
                             a["resident_id"]))
    return rows, counts


def _closed_kinds(conn, sources):
    """Kinds of closed exception rows per resident id (str) -> set of kinds, or {} when the
    overlay is absent. Used so a closed derived alert is not derived again."""
    if not _table(conn, "cohort_exceptions"):
        return {}
    rows_ = conn.execute(
        "select resident_id, kind from cohort_exceptions where data_source = any(%s) "
        f"and status = '{contract.AlertStatus.CLOSED}'", [sources]).fetchall()
    out = {}
    for e in rows_:
        out.setdefault(str(e["resident_id"]), set()).add(e["kind"])
    return out


def _by_resident(residents, weeks, exceptions, celebrations, closed=None):
    wk, ex, cel = {}, {}, {}
    for w in weeks:
        wk.setdefault(w["resident_id"], {})[w["week_index"]] = w
    for e in exceptions:
        ex.setdefault(e["resident_id"], []).append(e)
    for c in celebrations:
        cel[c["resident_id"]] = c
    out = []
    for r in residents:
        mine = wk.get(r["resident_id"], {})
        this, last = mine.get(THIS_WEEK_INDEX), mine.get(LAST_WEEK_INDEX)
        if this is None:
            continue
        a = _analyse(r, this, last, ex.get(r["resident_id"], []),
                     (closed or {}).get(str(r["resident_id"]), ()))
        out.append({"resident": r, "this": this, "last": last, "weeks": mine,
                    "celebration": cel.get(r["resident_id"]), **a})
    return out


# ---------- community-dashboard panels (alerts, drifting, missions, pulse, family, noi) ----------

def _panel(conn, table, sources):
    """Rows of a panel overlay table visible in this data mode, or None when the table is
    absent or has no rows for these sources (so the block is null in live/sim mode)."""
    if not _table(conn, table):
        return None
    rows = conn.execute(f"select * from {table} where data_source = any(%s) "
                        "order by 1", [sources]).fetchall()
    return rows or None


def _paged_minutes(exception_id):
    """Deterministic 40..90 minutes before the cut-off from the exception id's hex tail."""
    hexpart = str(exception_id).replace("-", "")[-12:-8]
    try:
        n = int(hexpart, 16)
    except ValueError:
        n = sum(ord(c) for c in str(exception_id))
    return ALERT_PAGED_MIN_BEFORE + n % (ALERT_PAGED_MAX_BEFORE - ALERT_PAGED_MIN_BEFORE + 1)


def _alert_title(item):
    """Short plain title for an alert row (no diagnosis words)."""
    kind = item["kind"]
    if kind in HEALTH_KINDS:                    # e.g. "Clinician flag: longer pauses ..." -> title
        return _sentence(re.sub(r"^clinician flag:\s*", "", item["reason"], flags=re.I)).rstrip(".")
    if kind == AlertKind.WRONG_MEMORY:
        return "Wrong name used on a call"
    if kind == "missed_streak":
        n = (item.get("detail") or {}).get("missed_streak")
        return f"Missed {n} calls in a row" if n else "Missed several calls in a row"
    if kind == AlertKind.PICKUP_DROP:
        return "Picked up fewer calls this week"
    if kind == AlertKind.CALL_LENGTH_DROP:
        return "Calls got shorter this week"
    if kind == "falling_sentiment":
        drop = (item.get("detail") or {}).get("drop")
        return (f"Mood score fell {float(drop):.1f} points this week" if drop is not None
                else "Mood score fell this week")
    return item.get("kind_label") or kind


def _alert_row_parts(r, i, as_of_dt):
    """The fields every alert row shares, from a resident row r and an exception row i."""
    is_urgent = i["kind"] in HEALTH_KINDS
    paged_at = None
    if is_urgent:
        paged_at = (as_of_dt - dt.timedelta(minutes=_paged_minutes(i["id"]))
                    ).isoformat(timespec="seconds")
    return {
        "id": str(i["id"]), "resident_id": str(r["resident_id"]), "name": _name(r),
        "room": r["room"], "floor": r["floor"], "floor_label": r["floor_label"],
        "kind": i["kind"], "kind_label": KIND_LABELS.get(i["kind"], i["kind"]),
        "title": _alert_title(i), "detail": i["reason"], "paged_at": paged_at,
        "urgent": is_urgent, "severity": i["severity"],
        "owner": ALERT_OWNERS.get(i["kind"], "Care team"),
        "opener": ALERT_OPENERS.get(i["kind"], ALERT_OPENERS[ReasonCode.CLINICIAN_FLAG]
                                    ).format(first=r["first_name"]),
        "tell": i["tell"], "next_step": i["next_step"],
        "raised_at": (i["raised_at"] if isinstance(i["raised_at"], str)
                      else i["raised_at"].isoformat()),
    }


def _alert_status(item):
    """The stored status of an alert item, defaulting to open (synthetic items have none)."""
    return item.get("status") or str(AlertStatus.OPEN)


def alerts_block(people, as_of_day):
    """The Alerts panel: urgent (clinician-flag family, already paged) and soft (the other open
    exceptions). low_pickup is a watch, not an alert. Urgent rows carry paged_at (community-local
    naive ISO, 40-90 min before the 10:30 cut-off on as_of_day) and sort by paged_at asc; soft
    rows have paged_at null and sort by severity, kind priority, name. Closed alerts are not
    listed; an acknowledged alert keeps its row with status "acknowledged"."""
    as_of_dt = dt.datetime.combine(as_of_day, dt.time.fromisoformat(AS_OF_LOCAL_TIME))
    urgent, soft = [], []
    for p in people:
        r = p["resident"]
        for i in p["items"]:
            is_urgent = i["kind"] in HEALTH_KINDS
            if not is_urgent and i["kind"] not in SOFT_ALERT_KINDS:
                continue
            status = _alert_status(i)
            if status == contract.AlertStatus.CLOSED:
                continue
            c = _alert_row_parts(r, i, as_of_dt)
            row = {
                "id": c["id"], "resident_id": c["resident_id"], "name": c["name"],
                "room": c["room"], "floor": c["floor"], "floor_label": c["floor_label"],
                "kind": c["kind"], "title": c["title"], "detail": c["detail"],
                "paged_at": c["paged_at"], "status": status, "owner": c["owner"],
                "opener": c["opener"]}
            if is_urgent:
                urgent.append(row)
            else:
                soft.append(((SEVERITY_RANK.get(i["severity"], 9),
                              KIND_RANK.get(i["kind"], 9), i["name"], i["resident_id"]), row))
    urgent.sort(key=lambda a: (a["paged_at"], a["name"], a["resident_id"]))
    soft.sort(key=lambda pair: pair[0])
    soft_rows = [row for _, row in soft]
    return {"urgent": urgent, "soft": soft_rows,
            "counts": {"urgent": len(urgent), "soft": len(soft_rows)}}


def _alert_kind(kind):
    return kind in HEALTH_KINDS or kind in SOFT_ALERT_KINDS


def alerts_board_block(people, raw_rows, as_of_day):
    """The Alerts desk board, or None when there are no exception rows.

    The rows are the same alerts alerts_block shows (urgent + soft kinds, including the
    derived falling-sentiment alerts that have no stored row) plus the closed alerts, which
    alerts_block no longer lists. State (status, acknowledgement, outcome) comes from the
    cohort_exceptions rows; a derived alert with no stored row is always open. Order: open
    urgent (paged_at asc), open soft (severity, kind, name), acknowledged (acknowledged_at
    desc), closed (closed_at desc)."""
    if not raw_rows:
        return None
    as_of_dt = dt.datetime.combine(as_of_day, dt.time.fromisoformat(AS_OF_LOCAL_TIME))
    raw_by_id = {str(e["id"]): e for e in raw_rows}
    residents_by_id = {str(p["resident"]["resident_id"]): p["resident"] for p in people}
    items, seen = [], set()

    def add(r, i, raw):
        c = _alert_row_parts(r, i, as_of_dt)
        ack = raw.get("acknowledged_at") if raw is not None else None
        closed = raw.get("closed_at") if raw is not None else None
        c.update({
            "status": _alert_status(raw if raw is not None else i),
            "acknowledged_at": ack.isoformat() if ack is not None else None,
            "closed_at": closed.isoformat() if closed is not None else None,
            "outcome_note": raw.get("outcome_note") if raw is not None else None,
            "handled_by": raw.get("handled_by") if raw is not None else None,
        })
        items.append(c)
        seen.add(c["id"])

    for p in people:
        r = p["resident"]
        for i in p["items"]:
            if _alert_kind(i["kind"]):
                add(r, i, raw_by_id.get(i["id"]))
    for raw in raw_rows:
        if raw.get("status") == contract.AlertStatus.CLOSED and _alert_kind(raw["kind"]) \
                and str(raw["id"]) not in seen:
            r = residents_by_id.get(str(raw["resident_id"]))
            if r is not None:
                add(r, raw, raw)
    open_urgent = sorted([a for a in items if a["status"] == contract.AlertStatus.OPEN and a["urgent"]],
                         key=lambda a: (a["paged_at"], a["name"], a["resident_id"]))
    open_soft = sorted([a for a in items if a["status"] == contract.AlertStatus.OPEN and not a["urgent"]],
                       key=lambda a: (SEVERITY_RANK.get(a["severity"], 9),
                                      KIND_RANK.get(a["kind"], 9), a["name"], a["resident_id"]))
    acknowledged = sorted([a for a in items if a["status"] == contract.AlertStatus.ACKNOWLEDGED],
                          key=lambda a: (a["name"], a["resident_id"]))
    acknowledged.sort(key=lambda a: a["acknowledged_at"] or "", reverse=True)
    closed = sorted([a for a in items if a["status"] == contract.AlertStatus.CLOSED],
                    key=lambda a: (a["name"], a["resident_id"]))
    closed.sort(key=lambda a: a["closed_at"] or "", reverse=True)
    open_items = open_urgent + open_soft
    not_closed = [a for a in items if a["status"] != contract.AlertStatus.CLOSED]
    first = open_items[0] if open_items else None
    return {
        "items": open_items + acknowledged + closed,
        "summary": {
            "open": len(open_items),
            "urgent": sum(1 for a in not_closed if a["urgent"]),
            "urgent_open": sum(1 for a in open_items if a["urgent"]),
            "soft": sum(1 for a in not_closed if not a["urgent"]),
            "acknowledged": len(acknowledged),
            "closed": len(closed),
            "needs_a_person": len(open_items),
            "first_open_title": first["title"] if first else None,
            "first_open_name": first["name"] if first else None,
            "first_open_urgent": bool(first["urgent"]) if first else None,
        },
    }


def _as_of_day(conn, sources):
    """The overlay's as-of day: the newest week_end in cohort_weeks (2026-12-06 in the seed)."""
    if _table(conn, "cohort_weeks"):
        row = conn.execute("select max(week_end) as d from cohort_weeks "
                           "where data_source = any(%s)", [sources]).fetchone()
        if row is not None and row["d"] is not None:
            return row["d"]
    return dt.date(2026, 12, 6)


def _alerts_board(conn, sources):
    """Read both the open/acknowledged people items and every stored exception row (closed
    rows included) and build the board; None when the overlay or its exceptions are absent."""
    if not _table(conn, "cohort_exceptions"):
        return None
    raw = conn.execute("select * from cohort_exceptions where data_source = any(%s) "
                       "order by id", [sources]).fetchall()
    if not raw:
        return None
    read = _read(conn, sources)
    if read is None:
        return None
    residents, weeks, exceptions, celebrations = read
    people = _by_resident(residents, weeks, exceptions, celebrations,
                          _closed_kinds(conn, sources))
    return alerts_board_block(people, raw, _as_of_day(conn, sources))


def _materialise_derived_alert(conn, sources, alert_id):
    """The stored row for a derived falling-sentiment alert ("<resident uuid>:falling_sentiment"),
    created on its first action. Returns the row, or None when the resident does not currently
    have that derived alert. The new row keeps the derived alert's reason, detail and raised
    date, so the attention pill and exceptions list read the same before and after."""
    rid = uuid.UUID(alert_id.split(":", 1)[0])
    new_id = uuid.uuid5(uuid.NAMESPACE_URL, alert_id)
    existing = conn.execute("select * from cohort_exceptions where id = %s", [new_id]).fetchone()
    if existing is not None:
        return existing
    read = _read(conn, sources)
    if read is None:
        return None
    residents, weeks, exceptions, celebrations = read
    people = _by_resident(residents, weeks, exceptions, celebrations)
    person = next((p for p in people if str(p["resident"]["resident_id"]) == str(rid)), None)
    item = (next((i for i in person["items"]
                  if i["id"] == alert_id and i["kind"] == "falling_sentiment"), None)
            if person is not None else None)
    if item is None:
        return None
    conn.execute(
        "insert into cohort_exceptions (id, resident_id, kind, severity, reason, next_step, "
        "tell, detail, raised_at, data_source, status) values (%s, %s, %s, %s, %s, %s, %s, "
        "%s, %s, %s, "
        f"'{contract.AlertStatus.OPEN}')",
        [new_id, rid, item["kind"], item["severity"], item["reason"], item["next_step"],
         item["tell"], json.dumps(item["detail"]), item["raised_at"],
         str(contract.DataSource.FAKE)])
    return conn.execute("select * from cohort_exceptions where id = %s", [new_id]).fetchone()


def _drifting_candidates(people):
    """Every drifting candidate (up to DRIFT_CAP), before any follow-up is applied: residents
    whose newest week of talk minutes is >= 20% away from their usual (the mean of their earlier
    weeks), most negative delta_pct first."""
    out = []
    for p in people:
        rows = [p["weeks"][wi] for wi in sorted(p["weeks"])]
        if len(rows) < 2:
            continue
        earlier = [float(w["minutes"]) for w in rows[:-1]]
        baseline = sum(earlier) / len(earlier)
        if baseline <= 0:
            continue
        usual_min = round(baseline, 1)
        latest_min = round(float(rows[-1]["minutes"]), 1)
        if usual_min <= 0:
            continue
        delta_pct = round((latest_min - usual_min) / usual_min * 100, 1)
        if abs(delta_pct) < DRIFT_MIN_PCT:
            continue
        direction = "down" if delta_pct <= -DRIFT_MIN_PCT else "up"
        reason = (f"Talked {latest_min:.1f} min this week, down from their usual "
                  f"{usual_min:.1f} min." if direction == "down"
                  else f"Talked {latest_min:.1f} min this week, more than their usual "
                       f"{usual_min:.1f} min.")
        r = p["resident"]
        out.append({
            "resident_id": str(r["resident_id"]), "name": _name(r), "room": r["room"],
            "floor": r["floor"], "floor_label": r["floor_label"],
            "weeks": [{"week_start": w["week_start"].isoformat(),
                       "minutes": round(float(w["minutes"]), 1)} for w in rows],
            "usual_min": usual_min, "latest_min": latest_min, "delta_pct": delta_pct,
            "direction": direction, "reason": reason})
    out.sort(key=lambda a: (a["delta_pct"], a["name"], a["resident_id"]))
    return out[:DRIFT_CAP]


def drifting_block(people, dismissed=None):
    """The portfolio drifting panel: the drifting candidates (see _drifting_candidates) minus
    anyone whose follow-up status is dismissed. Shape and seeded result are unchanged."""
    out = _drifting_candidates(people)
    if dismissed:
        out = [d for d in out if d["resident_id"] not in dismissed]
    return out


def _drift_followups(conn, sources):
    """Follow-up rows by resident id (str), or {} when the table is absent/empty."""
    if not _table(conn, "cohort_drift_followups"):
        return {}
    rows_ = conn.execute("select * from cohort_drift_followups where data_source = any(%s)",
                         [sources]).fetchall()
    return {str(r["resident_id"]): r for r in rows_}


def drifting_board_block(candidates, followups):
    """The Drifting desk board from the drifting candidates (before dismissals) and the
    follow-up rows, or None when candidates is None. Dismissed residents stay on the board (so
    Reopen is reachable) but are not counted in summary.drifting / biggest_drop. Order: open
    (delta_pct asc), watching, checked_in, dismissed."""
    if candidates is None:
        return None
    items = []
    for c in candidates:
        f = followups.get(c["resident_id"])
        updated = f.get("updated_at") if f is not None else None
        items.append(dict(c, status=(f["status"] if f is not None else None) or contract.AlertStatus.OPEN,
                          note=(f.get("note") if f is not None else None),
                          updated_at=updated.isoformat() if updated is not None else None))
    items.sort(key=lambda a: (DRIFT_RANK.get(a["status"], 9), a["delta_pct"], a["name"],
                              a["resident_id"]))
    live = [a for a in items if a["status"] != contract.FlagStatus.DISMISSED]
    pool = live or items
    biggest = (min(pool, key=lambda a: (a["delta_pct"], a["name"], a["resident_id"]))
               if pool else None)
    return {
        "items": items,
        "summary": {
            "drifting": len(live),
            "down": sum(1 for a in live if a["direction"] == "down"),
            "up": sum(1 for a in live if a["direction"] == "up"),
            "open": sum(1 for a in items if a["status"] == contract.AlertStatus.OPEN),
            "watching": sum(1 for a in items if a["status"] == "watching"),
            "checked_in": sum(1 for a in items if a["status"] == "checked_in"),
            "dismissed": sum(1 for a in items if a["status"] == contract.FlagStatus.DISMISSED),
            "biggest_drop_name": biggest["name"] if biggest else None,
            "biggest_drop_pct": biggest["delta_pct"] if biggest else None,
            "biggest_drop_resident_id": biggest["resident_id"] if biggest else None,
        },
    }


def _drifting_board(conn, sources):
    read = _read(conn, sources)
    if read is None:
        return None
    residents, weeks, exceptions, celebrations = read
    people = _by_resident(residents, weeks, exceptions, celebrations)
    return drifting_board_block(_drifting_candidates(people), _drift_followups(conn, sources))


def missions_block(rows, residents_by_id, as_of_day):
    """Resident missions from the cohort_missions overlay, or None when the overlay is absent.
    days_left = max(0, ends_on - as_of_day); sorted days_left asc, then name."""
    if not rows:
        return None
    out = []
    for m in rows:
        r = residents_by_id.get(m["resident_id"])
        if r is None:
            continue
        days_left = max(0, (m["ends_on"] - as_of_day).days)
        progress = [{"week_start": str(p["week_start"]), "pct": int(p["pct"])}
                    for p in (m["progress"] or [])]
        pcts = [p["pct"] for p in progress]
        step = (pcts[-1] - pcts[-2]) if len(pcts) >= 2 else 0
        trend = ("up" if step >= MISSION_TREND_STEP
                 else "down" if step <= -MISSION_TREND_STEP else "flat")
        out.append({
            "id": str(m["id"]), "resident_id": str(r["resident_id"]), "name": _name(r),
            "room": r["room"], "floor": r["floor"], "floor_label": r["floor_label"],
            "title": m["title"], "kind": m["kind"], "given_by": m["given_by"],
            "starts_on": m["starts_on"].isoformat(), "ends_on": m["ends_on"].isoformat(),
            "days_left": days_left, "status": m["status"], "progress": progress,
            "trend": trend, "note": m["note"]})
    out.sort(key=lambda a: (a["days_left"], a["name"], a["id"]))
    return out


# ---------- mission desk: the mission-first board (Option 4, redesign/options/missions) ----------

# A mission is the unit of attention (title + kind + given_by); its residents are rows inside it.
# Answered / waiting is the honest health metric; the per-resident weekly pct stays a detail.
MISSION_KINDS = ("feedback", "recovery", "welcome", contract.GoalKind.SOCIAL, contract.FactCategory.FAMILY, "community", "activity")
MISSION_GIVERS = ("Wellness director", "Activity coordinator", "Care team")
MISSION_TITLE_MAX = 120
MISSION_NOTE_MAX = 400
MISSION_DUE_SOON_DAYS = 2
MISSION_EXTEND_MAX_DAYS = 60


def _mission_group_key(ids):
    """Stable mission key: the smallest row id of the group (uuid order, as text)."""
    return str(min(ids, key=str))


def mission_board_block(rows, residents_by_id, pulse_rows, as_of_day):
    """Mission-first board from the cohort_missions overlay rows, or None when absent.

    Missions are grouped by (title, kind, given_by); `key` is the smallest row id of the group.
    A mission is done when every resident row is done. Residents are sorted waiting first by
    ends_on (then name), answered last. `first_closes_on` / `first_closes_resident` are the
    earliest ends_on among waiting residents; `due_soon` is true when any waiting resident has
    2 days or fewer left. `reports` are the pulse 'report' rows that answer this mission:
    matched by mission_id == key, or (older rows without mission_id) by title."""
    if not rows:
        return None
    reports = [p for p in (pulse_rows or []) if p["type"] == "report"]
    groups = {}
    for m in rows:
        groups.setdefault((m["title"], m["kind"], m["given_by"]), []).append(m)
    missions = []
    for (title, kind, given_by), grp in groups.items():
        grp = sorted(grp, key=lambda m: str(m["id"]))
        key = _mission_group_key([m["id"] for m in grp])
        members = []
        for m in grp:
            r = residents_by_id.get(m["resident_id"])
            if r is None:
                continue
            done = str(m["status"]).lower() == contract.SimRunStatus.DONE
            members.append({
                "resident_id": str(r["resident_id"]), "name": _name(r), "room": r["room"],
                "floor": r["floor"], "floor_label": r["floor_label"], "note": m["note"],
                "status": contract.SimRunStatus.DONE if done else "active",
                "ends_on": m["ends_on"].isoformat(),
                "days_left": max(0, (m["ends_on"] - as_of_day).days),
                "progress": [{"week_start": str(p["week_start"]), "pct": int(p["pct"])}
                             for p in (m["progress"] or [])],
                "_ends_on": m["ends_on"], "_done": done})
        if not members:
            continue
        waiting = sorted([x for x in members if not x["_done"]],
                         key=lambda x: (x["_ends_on"], x["name"], x["resident_id"]))
        answered = sorted([x for x in members if x["_done"]],
                          key=lambda x: (x["_ends_on"], x["name"], x["resident_id"]))
        first = waiting[0] if waiting else None
        mine_reports = []
        for p in reports:
            mid = p.get("mission_id")
            if (mid is not None and str(mid) == key) or (mid is None and p["title"] == title):
                mine_reports.append({
                    "id": str(p["id"]), "title": p["title"], "summary": p["summary"],
                    "quote": p["quote"], "themes": list(p["themes"]),
                    "sentiment": p["sentiment"], "responses": int(p["responses"]),
                    "week_start": p["week_start"].isoformat(),
                    "week_end": p["week_end"].isoformat(),
                    "resident_id": str(p["resident_id"]) if p.get("resident_id") else None,
                    "call_date": (p.get("call_date").isoformat()
                                  if p.get("call_date") is not None else None)})
        starts = min(m["starts_on"] for m in grp)
        ends = max(m["ends_on"] for m in grp)
        for x in waiting + answered:
            x.pop("_ends_on")
            x.pop("_done")
        missions.append({
            "key": key, "title": title, "kind": kind, "given_by": given_by,
            "note": grp[0]["note"],
            "starts_on": starts.isoformat(), "ends_on": ends.isoformat(),
            "status": contract.SimRunStatus.DONE if not waiting else "active",
            "residents_total": len(waiting) + len(answered),
            "answered": len(answered), "waiting": len(waiting),
            "first_closes_on": first["ends_on"] if first else None,
            "first_closes_resident": ({"id": first["resident_id"], "name": first["name"]}
                                      if first else None),
            "due_soon": any(x["days_left"] <= MISSION_DUE_SOON_DAYS for x in waiting),
            "residents": waiting + answered,
            "reports": mine_reports,
            "_days": first["days_left"] if first else None})
    missions.sort(key=lambda m: (m["status"] == contract.SimRunStatus.DONE, m["first_closes_on"] is None,
                                 m["first_closes_on"] or "", m["title"], m["key"]))
    soon = sorted([m for m in missions if m["status"] == "active" and m["due_soon"]],
                  key=lambda m: (m["_days"], m["title"], m["key"]))
    top = soon[0] if soon else None
    asked = sum(m["residents_total"] for m in missions)
    answered_total = sum(m["answered"] for m in missions)
    summary = {
        "active": sum(1 for m in missions if m["status"] == "active"),
        "done": sum(1 for m in missions if m["status"] == contract.SimRunStatus.DONE),
        "residents_on_mission": len({x["resident_id"] for m in missions
                                     for x in m["residents"]}),
        "residents_total": len(residents_by_id),
        "asked": asked, "answered": answered_total, "waiting": asked - answered_total,
        "due_soon": len(soon),
        "due_soon_mission": top["title"] if top else None,
        "due_soon_resident": top["first_closes_resident"]["name"] if top else None,
        "due_soon_closes_on": top["first_closes_on"] if top else None,
        "due_soon_days_left": top["_days"] if top else None,
    }
    for m in missions:
        m.pop("_days", None)
    return {"missions": missions, "summary": summary}


def _mission_as_of_day(conn, sources):
    """The board's cut-off day: the seeded week's end (same day the panels use)."""
    row = conn.execute(
        "select week_end from cohort_weeks where week_index = %s and data_source = any(%s) "
        "limit 1", [THIS_WEEK_INDEX, sources]).fetchone()
    if row is not None:
        return row["week_end"]
    row = conn.execute("select max(call_date) as d from cohort_calls "
                       "where data_source = any(%s)", [sources]).fetchone()
    return row["d"] if row is not None and row["d"] is not None else dt.date(2026, 12, 6)


def _mission_board(conn, sources):
    """Read the mission rows, residents and reports for the board, or None without overlay."""
    rows = _panel(conn, "cohort_missions", sources)
    if not rows:
        return None
    res_rows = conn.execute("select * from cohort_residents where data_source = any(%s)",
                            [sources]).fetchall()
    by_id = {r["resident_id"]: r for r in res_rows}
    return mission_board_block(rows, by_id, _panel(conn, "cohort_pulse", sources),
                               _mission_as_of_day(conn, sources))


def _find_mission(board, key):
    if not board:
        return None
    for m in board["missions"]:
        if m["key"] == key:
            return m
    return None


def _parse_date(value):
    if not isinstance(value, str):
        return None
    try:
        return dt.date.fromisoformat(value.strip())
    except ValueError:
        return None


def _uuid_list(raw):
    """A list of distinct uuid.UUID from JSON strings, or None when malformed/empty."""
    if not isinstance(raw, list) or not raw:
        return None
    out = []
    for v in raw:
        if not isinstance(v, str):
            return None
        try:
            u = uuid.UUID(v)
        except ValueError:
            return None
        if u not in out:
            out.append(u)
    return out


def _mission_fields(body, partial):
    """Validate the shared mission fields. Returns (clean dict, problem or None).
    partial=True skips absent fields (PATCH edit); otherwise title/kind/given_by/dates are
    required."""
    clean = {}
    if "title" in body or not partial:
        t = body.get("title")
        if not isinstance(t, str) or not t.strip():
            return None, "Give the mission a title."
        t = t.strip()
        if len(t) > MISSION_TITLE_MAX:
            return None, f"Keep the title to {MISSION_TITLE_MAX} characters or fewer."
        clean["title"] = t
    if "note" in body:
        n = body.get("note")
        if n is None:
            n = ""
        if not isinstance(n, str):
            return None, "The ask must be text."
        n = n.strip()
        if len(n) > MISSION_NOTE_MAX:
            return None, f"Keep the ask to {MISSION_NOTE_MAX} characters or fewer."
        clean["note"] = n
    if "kind" in body or not partial:
        if body.get("kind") not in MISSION_KINDS:
            return None, "Choose a mission kind: " + ", ".join(MISSION_KINDS) + "."
        clean["kind"] = body["kind"]
    if "given_by" in body or not partial:
        if body.get("given_by") not in MISSION_GIVERS:
            return None, "Choose who gives the mission: " + ", ".join(MISSION_GIVERS) + "."
        clean["given_by"] = body["given_by"]
    starts = ends = None
    if "starts_on" in body or not partial:
        starts = _parse_date(body.get("starts_on"))
        if starts is None:
            return None, "Use a start date like 2026-12-08."
        clean["starts_on"] = starts
    if "ends_on" in body or not partial:
        ends = _parse_date(body.get("ends_on"))
        if ends is None:
            return None, "Use a due date like 2026-12-22."
        clean["ends_on"] = ends
    if starts is not None and ends is not None and ends < starts:
        return None, "The due date must be on or after the start date."
    return clean, None


def _group_rows(conn, sources, key):
    """All mission rows of the group that contains row `key`, or None when key is unknown."""
    anchor = conn.execute(
        "select title, kind, given_by, data_source from cohort_missions where id = %s "
        "and data_source = any(%s)", [key, sources]).fetchone()
    if anchor is None:
        return None
    return conn.execute(
        "select * from cohort_missions where title = %s and kind = %s and given_by = %s "
        "and data_source = any(%s) order by id", [anchor["title"], anchor["kind"],
                                                  anchor["given_by"], sources]).fetchall()


def _fake_residents(conn, ids):
    """The subset of `ids` that exist as fake cohort residents."""
    if not ids:
        return set()
    rows = conn.execute(
        "select resident_id from cohort_residents where resident_id = any(%s) "
        "and data_source = %s", [ids, contract.DataSource.FAKE]).fetchall()
    return {r["resident_id"] for r in rows}


def _insert_mission_rows(conn, rows, title, kind, given_by, starts_on, ends_on, note,
                         after=None):
    """Insert one active cohort_missions row per resident; returns the new row ids.
    `after` is the largest row id already in the mission: new ids are drawn above it so the
    mission key (the smallest row id of the group) stays the same when residents are added."""
    ids = []
    floor = after
    for resident_id in rows:
        mid = uuid.uuid4()
        while floor is not None and mid <= floor:
            mid = uuid.uuid4()
        if floor is None or mid > floor:
            floor = mid
        ids.append(mid)
        conn.execute(
            "insert into cohort_missions (id, resident_id, title, kind, given_by, starts_on, "
            "ends_on, status, progress, note, data_source) values "
            "(%s, %s, %s, %s, %s, %s, %s, 'active', %s, %s, %s)",
            [mid, resident_id, title, kind, given_by, starts_on, ends_on, json.dumps([]),
             note, contract.DataSource.FAKE])
    return ids


def pulse_block(rows):
    """Weekly community pulse (events and meals, synthetic quotes), or None when absent."""
    if not rows:
        return None
    return {
        "week": {"start": rows[0]["week_start"].isoformat(),
                 "end": rows[0]["week_end"].isoformat()},
        "synthetic": True,
        "quote_note": "Every quote is synthetic (fake data), never a real resident's words.",
        "items": [{
            "id": str(p["id"]), "type": p["type"], "title": p["title"], "summary": p["summary"],
            "responses": int(p["responses"]), "sentiment": p["sentiment"],
            "themes": list(p["themes"]), "quote": p["quote"], "quote_is_synthetic": True}
            for p in rows]}


def family_block(rows, residents_by_id):
    """Family-note status for the seeded week, or None when the overlay is absent. counts spans
    all residents (sent + draft + held == residents_total); items are the featured rows, sorted
    held, draft, sent, then floor, then name. A held row never carries a note."""
    if not rows:
        return None
    counts = {"sent": 0, "draft": 0, "held": 0}
    items = []
    for f in rows:
        if f["status"] in counts:
            counts[f["status"]] += 1
        if not f["featured"]:
            continue
        r = residents_by_id.get(f["resident_id"])
        if r is None:
            continue
        held = f["share_mode"] == UpdateMode.HOLD or f["status"] == "held"
        items.append({
            "resident_id": str(r["resident_id"]), "name": _name(r), "room": r["room"],
            "floor": r["floor"], "floor_label": r["floor_label"],
            "share_mode": f["share_mode"], "status": "held" if held else f["status"],
            "note": None if held else f["note"]})
    items.sort(key=lambda a: (FAMILY_STATUS_RANK.get(a["status"], 9), a["floor"], a["name"],
                              a["resident_id"]))
    return {"week": {"start": rows[0]["week_start"].isoformat(),
                     "end": rows[0]["week_end"].isoformat()},
            "counts": counts, "items": items}


# ---------- pulse desk and family desk (redesign/05-pulse-family-desk.md) ----------
# Same in-page grammar as the mission desk: a board read endpoint + fake-only PATCH routes.
# The portfolio's existing pulse and family blocks stay untouched (their shapes are pinned).

PULSE_ADDRESSERS = ("Activity coordinator", "Wellness director", "Care team")
PULSE_ACTION_NOTE_MAX = 300
PULSE_QUOTE_NOTE = "Every quote is synthetic (fake data), never a real resident's words."
_PULSE_SENTIMENT_RANK = {"negative": 0, "mixed": 1}
_FAMILY_BOARD_RANK = {"draft": 0, "held": 1, "sent": 2}


def _pulse_board_item(p):
    """One pulse-desk topic. `addressed` is true when addressed_at is set; the action fields
    are null until someone records what the community did about it."""
    addressed_at = p.get("addressed_at")
    mission_id = p.get("mission_id")
    resident_id = p.get("resident_id")
    call_date = p.get("call_date")
    return {
        "id": str(p["id"]), "type": p["type"], "title": p["title"], "summary": p["summary"],
        "responses": int(p["responses"]), "sentiment": p["sentiment"],
        "themes": list(p["themes"]), "quote": p["quote"], "quote_is_synthetic": True,
        "week_start": p["week_start"].isoformat(), "week_end": p["week_end"].isoformat(),
        "addressed": addressed_at is not None,
        "addressed_at": addressed_at.isoformat() if addressed_at is not None else None,
        "action_note": p.get("action_note"),
        "addressed_by": p.get("addressed_by"),
        "mission_id": str(mission_id) if mission_id else None,
        "resident_id": str(resident_id) if resident_id else None,
        "call_date": call_date.isoformat() if call_date is not None else None,
    }


def pulse_board_block(rows):
    """Pulse desk board from the cohort_pulse overlay rows, or None when absent. Order:
    needs-response first (negative before mixed, both unaddressed), then unaddressed positive,
    then addressed (most recently addressed first). Reports (type 'report') are included."""
    if not rows:
        return None
    items = [_pulse_board_item(p) for p in rows]
    needs = sorted(
        [i for i in items if not i["addressed"] and i["sentiment"] in _PULSE_SENTIMENT_RANK],
        key=lambda i: (_PULSE_SENTIMENT_RANK[i["sentiment"]], i["title"], i["id"]))
    positive = sorted(
        [i for i in items if not i["addressed"] and i["sentiment"] not in _PULSE_SENTIMENT_RANK],
        key=lambda i: (i["title"], i["id"]))
    addressed = sorted([i for i in items if i["addressed"]],
                       key=lambda i: (i["addressed_at"] or "", i["title"]), reverse=True)
    ordered = needs + positive + addressed
    return {
        "week": {"start": rows[0]["week_start"].isoformat(),
                 "end": rows[0]["week_end"].isoformat()},
        "synthetic": True,
        "quote_note": PULSE_QUOTE_NOTE,
        "items": ordered,
        "summary": {
            "topics": len(ordered),
            "responses": sum(i["responses"] for i in ordered),
            "needs_response": len(needs),
            "addressed": len(addressed),
            "needs_response_title": needs[0]["title"] if needs else None,
        },
    }


def _pulse_board(conn, sources):
    return pulse_board_block(_panel(conn, "cohort_pulse", sources))


def _family_board_item(f, r):
    """One family-desk resident note. Held rows never carry a note in the payload; a held row
    whose draft was withdrawn (held_note saved) can be restored."""
    held = f["share_mode"] == UpdateMode.HOLD or f["status"] == "held"
    return {
        "resident_id": str(r["resident_id"]), "name": _name(r), "room": r["room"],
        "floor": r["floor"], "floor_label": r["floor_label"],
        "share_mode": f["share_mode"], "status": "held" if held else f["status"],
        "note": None if held else f["note"], "held": held,
        "can_restore": bool(held and f.get("held_note") is not None),
    }


def family_board_block(rows, residents_by_id):
    """Family desk board from the cohort_family_notes overlay rows, or None when absent.
    All residents with a note row (not only the featured ones); order: drafts first, then
    held, then sent (floor, name, resident_id)."""
    if not rows:
        return None
    counts = {"sent": 0, "draft": 0, "held": 0}
    items = []
    for f in rows:
        r = residents_by_id.get(f["resident_id"])
        if r is None:
            continue
        it = _family_board_item(f, r)
        if it["status"] in counts:
            counts[it["status"]] += 1
        items.append(it)
    items.sort(key=lambda a: (_FAMILY_BOARD_RANK.get(a["status"], 9),
                              a["floor"] if a["floor"] is not None else 99,
                              a["name"], a["resident_id"]))
    return {
        "week": {"start": rows[0]["week_start"].isoformat(),
                 "end": rows[0]["week_end"].isoformat()},
        "counts": counts, "total": len(items), "items": items,
        "summary": {"drafts_waiting": counts["draft"], "held": counts["held"],
                    "sent": counts["sent"]},
    }


def _family_board(conn, sources):
    rows = _panel(conn, "cohort_family_notes", sources)
    if not rows:
        return None
    res_rows = conn.execute("select * from cohort_residents where data_source = any(%s)",
                            [sources]).fetchall()
    return family_board_block(rows, {r["resident_id"]: r for r in res_rows})


def _is_quiet_draft(f):
    """A family note waiting for a person: quiet share mode, draft status, a note to send."""
    return (f["status"] == contract.UpdateStatus.DRAFT and f["share_mode"] == UpdateMode.QUIET
            and f["note"] is not None)


def noi_block(value, people, total):
    """The 'value to the community' numbers for the financial decision-maker, or None when
    value is None (no calls overlay / live / sim). residents_kept is a plain-code estimate."""
    if value is None:
        return None
    kept = sum(1 for p in people
               if p["band"] in RESIDENTS_KEPT_BANDS
               and p["this"]["calls_answered"] >= RESIDENTS_KEPT_MIN_ANSWERED)
    return {
        "staff_hours_saved_week": value["staff_hours_saved_week"],
        "staff_hours_saved_basis": value["staff_hours_saved_basis"],
        "residents_kept": kept, "residents_kept_basis": RESIDENTS_KEPT_BASIS,
        "engagement_rate": value["engagement_rate"],
        "checkin_yes_rate": value["checkin_yes_rate"],
        "residents_total": total,
        "minutes_in_conversation": value["minutes_in_conversation"],
        "calls_completed_week": value["calls_completed_week"]}


# ---------- live-mode Today block (added 2026-12-18, additive) ----------
# In DATA_MODE=live the cohort-only blocks (today, attention, value, ...) are null, so the Today
# page reads `live_today` instead: plain-code SQL over the live tables only (residents, calls and
# the open alerts from the same reader as GET /api/v2/alerts). It is null in fake and sim mode,
# and never reads a fake or sim row (no cohort overlay, no untagged sim rows).
LIVE_TODAY_BASIS = ("Live calls table, the calendar day of as_of (community local time, UTC-8); "
                    "week = Monday–Sunday UTC week containing as_of")
# calls.status (db.contract CallStatus) -> the per-call status the Today page shows. scheduled ->
# pending; in_progress stays in_progress; dropped/error were attempted and did not complete, so
# they count as missed. Never retyped: keys come from the enum.
LIVE_CALL_STATUS = {CallStatus.COMPLETED: str(CallStatus.COMPLETED),
                    CallStatus.MISSED: str(CallStatus.MISSED),
                    CallStatus.DROPPED: str(CallStatus.MISSED),
                    CallStatus.ERROR: str(CallStatus.MISSED),
                    CallStatus.SCHEDULED: "pending",
                    CallStatus.IN_PROGRESS: str(CallStatus.IN_PROGRESS)}


def live_today_block(conn, mode, url):
    """The live-mode Today block, or None when the mode is not live.

    as_of is the latest scheduled live call (the envelope's own rule). today = the calendar day
    of as_of in community local time (UTC-8); a call belongs to the day of its scheduled_at.
    scheduled = live calls on that day; completed + missed + pending == scheduled, where pending
    counts calls still scheduled or in progress. week = the Monday-Sunday UTC week containing
    as_of: minutes of completed calls (duration_s / 60, 1 dp), completed calls, and residents
    with at least one completed call. residents has no room/unit column, so room is always null.
    With no live calls at all the block is still returned: date/as_of null and zeros."""
    if str(mode) != str(DataSource.LIVE):
        return None
    live = [str(DataSource.LIVE)]
    residents = conn.execute(
        "select id from residents where data_source = any(%s)", [live]).fetchall()
    calls = conn.execute(
        "select c.id, c.resident_id, c.scheduled_at, c.status, c.duration_s, "
        "r.first_name, r.last_name from calls c join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at, c.id", [live, live]).fetchall()
    alerts = [{"alert_id": a["alert_id"], "resident_id": a["resident_id"],
               "resident": a["resident"], "level": a["level"], "kind": a["kind"],
               "status": a["status"], "created_at": a["created_at"], "excerpt": a["excerpt"]}
              for a in api_v2.alerts_list(conn, live, mode, url)["alerts"]
              if a["status"] == str(AlertStatus.OPEN)]
    total = len(residents)
    as_of = max((c["scheduled_at"] for c in calls), default=None)
    if as_of is None:
        return {"date": None, "as_of": None, "residents_total": total,
                "scheduled": 0, "completed": 0, "missed": 0, "pending": 0,
                "calls": [], "not_reached": [], "alerts": alerts,
                "week": {"minutes_in_conversation": 0.0, "calls_completed": 0,
                         "residents_talked": 0, "residents_total": total},
                "basis": LIVE_TODAY_BASIS}
    offset = dt.timedelta(hours=LOCAL_UTC_OFFSET_HOURS)
    day = as_of.astimezone(dt.timezone(-offset)).date()
    day_start = dt.datetime.combine(day, dt.time(), dt.UTC) + offset
    day_end = day_start + dt.timedelta(days=1)
    week_start_day, week_end_day = api_v2.week_of(api_v2.utc_day(as_of))
    week_start = dt.datetime.combine(week_start_day, dt.time(), dt.UTC)
    week_end = dt.datetime.combine(week_end_day, dt.time(), dt.UTC) + dt.timedelta(days=1)
    counts = {"completed": 0, "missed": 0, "pending": 0}
    calls_out, missed = [], {}
    week_seconds, week_calls, talked = 0, 0, set()
    for c in calls:
        at, status = c["scheduled_at"], LIVE_CALL_STATUS[str(c["status"])]
        if week_start <= at < week_end and status == str(CallStatus.COMPLETED):
            week_seconds += int(c["duration_s"] or 0)
            week_calls += 1
            talked.add(c["resident_id"])
        if not (day_start <= at < day_end):
            continue
        name = api_v2.name_of(c)
        if status == str(CallStatus.COMPLETED):
            counts["completed"] += 1
            minutes = (round(float(c["duration_s"]) / 60, 1)
                       if c["duration_s"] is not None else None)
        elif status == str(CallStatus.MISSED):
            counts["missed"] += 1
            minutes = None
            seen = missed.setdefault(str(c["resident_id"]), {"resident_id": str(c["resident_id"]),
                                                             "name": name, "attempts": 0,
                                                             "room": None})
            seen["attempts"] += 1
        else:
            counts["pending"] += 1
            minutes = None
        calls_out.append({"resident_id": str(c["resident_id"]), "name": name,
                          "scheduled_at": _local_naive(at), "status": status,
                          "duration_min": minutes, "room": None, "_at": at})
    calls_out.sort(key=lambda i: (i["_at"], i["name"], i["resident_id"]))
    for item in calls_out:
        del item["_at"]
    not_reached = sorted(missed.values(),
                         key=lambda i: (-i["attempts"], i["name"], i["resident_id"]))
    return {"date": day.isoformat(), "as_of": api_v2.iso(as_of), "residents_total": total,
            "scheduled": len(calls_out), "completed": counts["completed"],
            "missed": counts["missed"], "pending": counts["pending"],
            "calls": calls_out, "not_reached": not_reached, "alerts": alerts,
            "week": {"minutes_in_conversation": round(week_seconds / 60, 1),
                     "calls_completed": week_calls, "residents_talked": len(talked),
                     "residents_total": total},
            "basis": LIVE_TODAY_BASIS}


# ---------- endpoints ----------

def portfolio(conn, sources, mode, url):
    out = dict(api_v2.envelope(conn, sources, mode, url))
    out.update({
        "data_source": str(mode),
        "cohort": {"present": False, "version": COHORT_VERSION, "residents": 0,
                   "note": "100-resident cohort overlay not loaded; run scripts/seed_cohort.py"},
        "thresholds": THRESHOLDS,
        "reason": "no cohort data in this data mode",
        "week": None, "last_week": None,
        "summary": None, "exceptions": [], "exceptions_total": 0, "exceptions_hidden": 0,
        "celebrate": [], "directory": [], "today": None,
        "attention": [], "attention_counts": None, "value": None,
        "alerts": None, "drifting": None, "missions": None, "pulse": None, "family": None,
        "noi": None, "live_today": None})
    # live mode only: the Today block from the live tables (null in fake and sim)
    out["live_today"] = live_today_block(conn, mode, url)
    read = _read(conn, sources)
    if read is None:
        return out
    residents, weeks, exceptions, celebrations = read
    people = _by_resident(residents, weeks, exceptions, celebrations,
                          _closed_kinds(conn, sources))
    total = len(people)

    counts = {b: 0 for b in BANDS}
    for p in people:
        counts[p["band"]] += 1

    this_rows = [p["this"] for p in people]
    last_rows = [p["last"] for p in people if p["last"] is not None]
    minutes_this = round(sum(float(w["minutes"]) for w in this_rows), 1)
    minutes_last = round(sum(float(w["minutes"]) for w in last_rows), 1)
    wow_pct = round((minutes_this - minutes_last) / minutes_last * 100, 1) if minutes_last else None
    picked_up = sum(1 for w in this_rows if w["calls_answered"] >= 1)
    answered_total = sum(w["calls_answered"] for w in this_rows)
    scheduled_total = sum(w["calls_scheduled"] for w in this_rows)
    avg_calls = round(answered_total / total, 2) if total else None
    checkin = {"yes": 0, "no": 0, "unsure": 0}
    for w in this_rows:
        if w["checkin_answer"] in checkin:
            checkin[w["checkin_answer"]] += 1
    answered_checkins = sum(checkin.values())
    yes_rate = round(checkin["yes"] / answered_checkins, 3) if answered_checkins else None

    week_start = this_rows[0]["week_start"]
    week_end = this_rows[0]["week_end"]
    last_start = last_rows[0]["week_start"] if last_rows else None
    last_end = last_rows[0]["week_end"] if last_rows else None

    if wow_pct is None:
        trend_words = "."
    elif abs(wow_pct) < 0.5:
        trend_words = " — about the same as last week."
    elif wow_pct > 0:
        trend_words = f" — up {abs(wow_pct):.0f}% on last week."
    else:
        trend_words = f" — down {abs(wow_pct):.0f}% on last week."
    value_story = (f"{picked_up} of {total} residents talked with their companion this week, "
                   f"for {minutes_this:,.0f} minutes of conversation{trend_words}")

    trend = []
    for wi in range(THIS_WEEK_INDEX + 1):
        rows = [p["weeks"][wi] for p in people if wi in p["weeks"]]
        if not rows:
            continue
        trend.append({
            "week_index": wi, "week_start": rows[0]["week_start"].isoformat(),
            "week_end": rows[0]["week_end"].isoformat(),
            "minutes": round(sum(float(w["minutes"]) for w in rows), 1),
            "picked_up_count": sum(1 for w in rows if w["calls_answered"] >= 1),
            "avg_calls_answered": round(sum(w["calls_answered"] for w in rows) / len(rows), 2),
            "calls_answered": sum(w["calls_answered"] for w in rows),
            "calls_scheduled": sum(w["calls_scheduled"] for w in rows)})

    all_items = sorted((i for p in people for i in p["items"]), key=_sort_key)
    shown = all_items[:EXCEPTIONS_CAP]
    exceptions_out = [{
        "resident_id": i["resident_id"], "name": i["name"], "unit": i["unit"], "room": i["room"],
        "kind": i["kind"], "kind_label": i["kind_label"], "severity": i["severity"],
        "reason": i["reason"], "next_step": i["next_step"], "tell": i["tell"],
        "raised_at": i["raised_at"], "band": i["band"], "detail": i["detail"],
        "href": i["href"]} for i in shown]

    celebrate_out = []
    for p in people:
        c = p["celebration"]
        if c is None:
            continue
        r = p["resident"]
        celebrate_out.append({
            "resident_id": str(r["resident_id"]), "name": _name(r), "unit": r["unit"],
            "room": r["room"], "why": c["why"], "signals": list(c["signals"]),
            "quote": c["quote"], "quote_date": c["quote_date"].isoformat(),
            "minutes_week": round(float(p["this"]["minutes"]), 1),
            "calls_answered": p["this"]["calls_answered"], "band": p["band"],
            "href": f"/api/v2/portfolio/{r['resident_id']}"})
        if len(celebrate_out) >= CELEBRATE_CAP:
            break

    directory = [{
        "id": str(p["resident"]["resident_id"]), "name": _name(p["resident"]),
        "unit": p["resident"]["unit"], "room": p["resident"]["room"],
        "floor": p["resident"]["floor"], "floor_label": p["resident"]["floor_label"],
        "band": p["band"], "band_label": BAND_LABELS[p["band"]],
        "minutes_week": round(float(p["this"]["minutes"]), 1),
        "calls_answered": p["this"]["calls_answered"],
        "calls_scheduled": p["this"]["calls_scheduled"],
        "last_call_at": api_v2.iso(p["this"]["last_call_at"]),
        "flags": p["flags"]} for p in people]

    today = today_block(residents, _read_calls(conn, sources))

    out.update({
        "cohort": {"present": True, "version": COHORT_VERSION, "residents": total,
                   "weeks": len(trend), "synthetic": True,
                   "note": "deterministic synthetic 100-resident cohort (fake data), "
                           "not simulation output"},
        "reason": None,
        "week": {"start": week_start.isoformat(), "end": week_end.isoformat()},
        "last_week": ({"start": last_start.isoformat(), "end": last_end.isoformat(),
                       "minutes": minutes_last} if last_rows else None),
        "summary": {
            "residents_total": total,
            "minutes_this_week": minutes_this, "minutes_last_week": minutes_last,
            "delta_minutes": round(minutes_this - minutes_last, 1),
            "wow_pct": wow_pct,
            "picked_up_count": picked_up,
            "picked_up_label": f"{picked_up} of {total} picked up at least one call",
            "avg_calls_answered": avg_calls,
            "calls_answered_total": answered_total, "calls_scheduled_total": scheduled_total,
            "checkin_yes_rate": yes_rate,
            "checkin": {"yes": checkin["yes"], "no": checkin["no"], "unsure": checkin["unsure"],
                        "answered": answered_checkins, "yes_rate": yes_rate,
                        "basis": BASIS["checkin_yes_rate"]},
            "engagement_bands": [{"band": b, "label": BAND_LABELS[b], "count": counts[b],
                                  "definition": BAND_DEFINITIONS[b]} for b in BANDS],
            "value_story": value_story,
            "trend": trend,
            "basis": BASIS},
        "exceptions": exceptions_out,
        "exceptions_total": len(all_items),
        "exceptions_hidden": max(0, len(all_items) - len(exceptions_out)),
        "celebrate": celebrate_out,
        "directory": directory,
        "today": today})
    out["attention"], out["attention_counts"] = attention_for(
        people, today["not_reached"] if today is not None else [])
    out["value"] = value_block(
        week_start, week_end, minutes_this, minutes_last, wow_pct, answered_total,
        yes_rate, picked_up, total, this_rows, today)
    by_id = {r["resident_id"]: r for r in residents}
    out["alerts"] = alerts_block(people, week_end)
    followups = _drift_followups(conn, sources)
    dismissed = {rid for rid, f in followups.items() if f["status"] == contract.FlagStatus.DISMISSED}
    out["drifting"] = drifting_block(people, dismissed)
    out["missions"] = missions_block(_panel(conn, "cohort_missions", sources), by_id, week_end)
    out["pulse"] = pulse_block(_panel(conn, "cohort_pulse", sources))
    out["family"] = family_block(_panel(conn, "cohort_family_notes", sources), by_id)
    out["noi"] = noi_block(out["value"], people, total)
    return out


def value_block(week_start, week_end, minutes_this, minutes_last, wow_pct, answered_total,
                yes_rate, picked_up, total, this_rows, today):
    """The "wins / value" strip for a financial decision-maker, or None without today's overlay.

    Every number is plain code over the seeded cohort rows already read for summary and today;
    staff_hours_saved_week is the one estimate and carries staff_hours_saved_basis."""
    if today is None:
        return None
    return {
        "week": {"start": week_start.isoformat(), "end": week_end.isoformat()},
        "minutes_in_conversation": minutes_this,
        "minutes_prev_week": minutes_last,
        "wow_pct": wow_pct,
        "calls_completed_week": answered_total,
        "avg_call_duration_min": (round(minutes_this / answered_total, 1)
                                  if answered_total else None),
        "checkins_completed_today": today["completed"],
        "checkins_completed_week": answered_total,
        "staff_hours_saved_week": round(
            answered_total * STAFF_MINUTES_PER_CHECKIN / 60, 1),
        "staff_hours_saved_basis": STAFF_HOURS_BASIS,
        "missions_completed_week": sum(int(w["missions_completed"]) for w in this_rows),
        "engagement_rate": round(picked_up / total, 3) if total else None,
        "checkin_yes_rate": yes_rate,
        "residents_talked": picked_up,
        "residents_total": total,
    }


def portfolio_resident(conn, sources, mode, url, resident_id):
    """Mini-detail for one cohort resident (what a directory row opens). None if unknown."""
    read = _read(conn, sources)
    if read is None:
        return None
    residents, weeks, exceptions, celebrations = read
    found = [r for r in residents if r["resident_id"] == resident_id]
    if not found:
        return None
    r = found[0]
    people = _by_resident(found, weeks, exceptions, celebrations,
                          _closed_kinds(conn, sources))
    if not people:
        return None
    p = people[0]
    today = today_block(residents, _read_calls(conn, sources))
    today_call = None
    if today is not None:
        mine = [c for c in today["calls"] if c["resident_id"] == str(r["resident_id"])]
        if mine:
            c = mine[0]
            attempts = next((n["attempts"] for n in today["not_reached"]
                             if n["resident_id"] == c["resident_id"]),
                            0 if c["status"] == "pending" else 1)
            today_call = {"date": today["date"], "scheduled_at": c["scheduled_at"],
                          "status": c["status"], "duration_min": c["duration_min"],
                          "attempts": attempts}
    out = dict(api_v2.envelope(conn, sources, mode, url))
    out.update({
        "data_source": str(mode),
        "cohort": {"present": True, "version": COHORT_VERSION, "synthetic": True},
        "resident": {
            "id": str(r["resident_id"]), "resident_id": str(r["resident_id"]), "name": _name(r),
            "first_name": r["first_name"], "birth_year": r["birth_year"],
            "age": int(p["this"]["week_end"].year) - r["birth_year"],
            "unit": r["unit"], "room": r["room"],
            "floor": r["floor"], "floor_label": r["floor_label"],
            "band": p["band"], "band_label": BAND_LABELS[p["band"]],
            "band_definition": BAND_DEFINITIONS[p["band"]],
            "why_band": _why_band(p["band"], p["this"], p["last"], p["items"]),
            "data_source": r["data_source"]},
        "this_week": _week(p["this"]),
        "last_week": _week(p["last"]) if p["last"] is not None else None,
        "trend": [{"week_index": wi, "week_start": w["week_start"].isoformat(),
                   "week_end": w["week_end"].isoformat(), "minutes": round(float(w["minutes"]), 1),
                   "calls_answered": w["calls_answered"], "checkin_answer": w["checkin_answer"],
                   "sentiment_avg": (round(float(w["sentiment_avg"]), 1)
                                     if w["sentiment_avg"] is not None else None),
                   "laughs": w["laughs"]}
                  for wi, w in sorted(p["weeks"].items())],
        "exceptions": [{k: i[k] for k in ("kind", "kind_label", "severity", "reason", "next_step",
                                          "tell", "raised_at", "detail")}
                       for i in sorted(p["items"], key=_sort_key)],
        "celebration": ({"why": p["celebration"]["why"], "signals": list(p["celebration"]["signals"]),
                         "quote": p["celebration"]["quote"],
                         "quote_date": p["celebration"]["quote_date"].isoformat()}
                        if p["celebration"] is not None else None),
        "today_call": today_call,
        "thresholds": THRESHOLDS,
    })
    return out


def add_routes(app, url, sources, mode):
    """Register the read-only /api/v2/portfolio routes on the existing FastAPI app."""

    def not_found():
        return JSONResponse(status_code=404, content={
            "error": "not_found", "detail": "There is no such record in this data mode.",
            "data_mode": str(mode), "sources": list(sources())})

    @app.get("/api/v2/portfolio")
    def v2_portfolio():
        with contract.connect(url) as conn:
            return portfolio(conn, sources(), mode, url)

    @app.get("/api/v2/portfolio/{resident_id}")
    def v2_portfolio_resident(resident_id: str):
        try:
            rid = uuid.UUID(resident_id)
        except ValueError:
            return not_found()
        with contract.connect(url) as conn:
            found = portfolio_resident(conn, sources(), mode, url, rid)
        if found is None:
            return not_found()
        return found

    # ---------- mission desk (/api/v2/mission-board, /api/v2/missions) ----------
    # The board is a separate read endpoint (not a key on /api/v2/portfolio) so the portfolio
    # payload keeps its exact shape. Writes are fake mode only and touch the cohort overlay.

    def mission_error(status, code, detail):
        return JSONResponse(status_code=status, content={
            "error": code, "detail": detail, "data_mode": str(mode), "sources": list(sources())})

    def mission_response(status, mission, board):
        return JSONResponse(status_code=status, content={
            "mission": mission, "mission_board": board, "data_mode": str(mode),
            "sources": list(sources())})

    @app.get("/api/v2/mission-board")
    def v2_mission_board():
        with contract.connect(url) as conn:
            board = _mission_board(conn, sources())
        return {"mission_board": board, "data_mode": str(mode), "sources": list(sources())}

    @app.post("/api/v2/missions")
    async def create_mission(request: Request):
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Missions can be created in fake data mode only.")
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with the mission fields.")
        if not isinstance(body, dict):
            return mission_error(400, "bad_request", "Send JSON with the mission fields.")
        clean, problem = _mission_fields(body, partial=False)
        if problem:
            return mission_error(400, "bad_request", problem)
        clean.setdefault("note", "")
        resident_ids = _uuid_list(body.get("resident_ids"))
        if resident_ids is None:
            return mission_error(400, "bad_request", "Choose at least one resident.")
        with contract.connect(url) as conn:
            known = _fake_residents(conn, resident_ids)
            if len(known) != len(resident_ids):
                return mission_error(400, "bad_request",
                                     "Some of the chosen residents are not in this data mode.")
            new_ids = _insert_mission_rows(
                conn, resident_ids, clean["title"], clean["kind"], clean["given_by"],
                clean["starts_on"], clean["ends_on"], clean["note"])
            conn.commit()
            board = _mission_board(conn, sources())
        key = _mission_group_key(new_ids)
        return mission_response(201, _find_mission(board, key), board)

    @app.patch("/api/v2/missions/{key}")
    async def update_mission(key: str, request: Request):
        """Change a mission in place. `key` is any row id of the mission group (the board's
        mission key is the group's smallest row id). Ops:
        - mark_done / reopen: every resident row of the mission becomes done / active.
        - extend {resident_id, days}: push that resident's own due date out by 1..60 days.
        - edit {title?, note?, given_by?, ends_on?}: shared fields change on every row; a new
          ends_on moves the mission's last window (the rows that share the current latest
          ends_on), so per-resident earlier windows are kept.
        - add_residents {resident_ids}: add rows for residents not already on the mission,
          with the mission's window (earliest start, latest due) and its shared ask note."""
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Missions can be changed in fake data mode only.")
        try:
            key_id = uuid.UUID(key)
        except ValueError:
            return not_found()
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with an op.")
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return mission_error(400, "bad_request", "Send JSON with an op.")
        op = body["op"]
        with contract.connect(url) as conn:
            group = _group_rows(conn, sources(), key_id)
            if group is None:
                return not_found()
            ids = [m["id"] for m in group]
            if op == "mark_done":
                conn.execute(
                    "update cohort_missions set status = "
                    f"'{contract.SimRunStatus.DONE}' where id = any(%s)", [ids])
            elif op == "reopen":
                conn.execute("update cohort_missions set status = 'active' where id = any(%s)",
                             [ids])
            elif op == "extend":
                try:
                    rid = uuid.UUID(str(body.get("resident_id")))
                except ValueError:
                    return mission_error(400, "bad_request", "Choose a resident on the mission.")
                days = body.get("days")
                if (not isinstance(days, int) or isinstance(days, bool)
                        or not 1 <= days <= MISSION_EXTEND_MAX_DAYS):
                    return mission_error(400, "bad_request",
                                         f"Extend by 1 to {MISSION_EXTEND_MAX_DAYS} days.")
                target = [m for m in group if m["resident_id"] == rid]
                if not target:
                    return mission_error(400, "bad_request",
                                         "That resident is not on this mission.")
                conn.execute("update cohort_missions set ends_on = ends_on + %s where id = %s",
                             [dt.timedelta(days=days), target[0]["id"]])
            elif op == "edit":
                clean, problem = _mission_fields(body, partial=True)
                if problem:
                    return mission_error(400, "bad_request", problem)
                if not clean:
                    return mission_error(400, "bad_request", "Nothing to change.")
                if "ends_on" in clean:
                    last = max(m["ends_on"] for m in group)
                    first_start = min(m["starts_on"] for m in group)
                    if clean["ends_on"] < first_start:
                        return mission_error(400, "bad_request",
                                             "The due date must be on or after the start date.")
                    conn.execute(
                        "update cohort_missions set ends_on = %s where id = any(%s) "
                        "and ends_on = %s", [clean["ends_on"], ids, last])
                for field in ("title", "note", "given_by"):
                    if field in clean:
                        conn.execute(
                            f"update cohort_missions set {field} = %s where id = any(%s)",
                            [clean[field], ids])
            elif op == "add_residents":
                resident_ids = _uuid_list(body.get("resident_ids"))
                if resident_ids is None:
                    return mission_error(400, "bad_request", "Choose at least one resident.")
                known = _fake_residents(conn, resident_ids)
                if len(known) != len(resident_ids):
                    return mission_error(400, "bad_request",
                                         "Some of the chosen residents are not in this data mode.")
                on_mission = {m["resident_id"] for m in group}
                new_people = [r for r in resident_ids if r not in on_mission]
                if new_people:
                    _insert_mission_rows(
                        conn, new_people, group[0]["title"], group[0]["kind"],
                        group[0]["given_by"], min(m["starts_on"] for m in group),
                        max(m["ends_on"] for m in group), group[0]["note"],
                        after=max(m["id"] for m in group))
            else:
                return mission_error(400, "bad_request", "Unknown op.")
            conn.commit()
            board = _mission_board(conn, sources())
        canonical = _mission_group_key([m["id"] for m in group])
        return mission_response(200, _find_mission(board, canonical), board)

    # ---------- pulse desk and family desk (/api/v2/pulse-board, /api/v2/family-board) ----------
    # Same shape as the mission desk: separate read endpoints keep the portfolio payload's
    # exact keys; writes are fake mode only and touch the cohort overlay.

    def desk_response(item, board_key, board):
        return {"item": item, board_key: board, "data_mode": str(mode),
                "sources": list(sources())}

    @app.get("/api/v2/pulse-board")
    def v2_pulse_board():
        with contract.connect(url) as conn:
            board = _pulse_board(conn, sources())
        return {"pulse_board": board, "data_mode": str(mode), "sources": list(sources())}

    @app.patch("/api/v2/pulse/{item_id}")
    async def update_pulse_item(item_id: str, request: Request):
        """Record what the community did about a pulse topic. Ops:
        - address {note, by?}: save the action note (1..300 chars) and who did it; the topic
          moves to Addressed.
        - reopen: clear the action so the topic returns to Needs a response."""
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Pulse feedback can be changed in fake data mode only.")
        try:
            pid = uuid.UUID(item_id)
        except ValueError:
            return not_found()
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with an op.")
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return mission_error(400, "bad_request", "Send JSON with an op.")
        op = body["op"]
        with contract.connect(url) as conn:
            row = conn.execute(
                "select * from cohort_pulse where id = %s and data_source = any(%s)",
                [pid, sources()]).fetchone()
            if row is None:
                return not_found()
            if op == "address":
                note = body.get("note")
                if not isinstance(note, str) or not note.strip():
                    return mission_error(400, "bad_request",
                                         "Say what the community did about it.")
                note = note.strip()
                if len(note) > PULSE_ACTION_NOTE_MAX:
                    return mission_error(
                        400, "bad_request",
                        f"Keep the note to {PULSE_ACTION_NOTE_MAX} characters or fewer.")
                by = body.get("by", PULSE_ADDRESSERS[0])
                if by is None:
                    by = PULSE_ADDRESSERS[0]
                if by not in PULSE_ADDRESSERS:
                    return mission_error(400, "bad_request",
                                         "Choose who addressed it: "
                                         + ", ".join(PULSE_ADDRESSERS) + ".")
                conn.execute(
                    "update cohort_pulse set addressed_at = now(), action_note = %s, "
                    "addressed_by = %s where id = %s and data_source = any(%s)",
                    [note, by, pid, sources()])
            elif op == "reopen":
                conn.execute(
                    "update cohort_pulse set addressed_at = null, action_note = null, "
                    "addressed_by = null where id = %s and data_source = any(%s)",
                    [pid, sources()])
            else:
                return mission_error(400, "bad_request", "Unknown op.")
            conn.commit()
            board = _pulse_board(conn, sources())
        item = next(i for i in board["items"] if i["id"] == str(pid))
        return desk_response(item, "pulse_board", board)

    @app.get("/api/v2/family-board")
    def v2_family_board():
        with contract.connect(url) as conn:
            board = _family_board(conn, sources())
        return {"family_board": board, "data_mode": str(mode), "sources": list(sources())}

    @app.patch("/api/v2/family/{resident_id}")
    async def update_family_note(resident_id: str, request: Request):
        """Move one resident's family note in place. Ops:
        - send: a quiet draft goes to the family (share mode normal, status sent).
        - hold: a quiet draft is withdrawn (its note is kept in held_note, nothing is shared).
        - restore: a held note that was withdrawn returns to a quiet draft with its note."""
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Family notes can be changed in fake data mode only.")
        try:
            rid = uuid.UUID(resident_id)
        except ValueError:
            return not_found()
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with an op.")
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return mission_error(400, "bad_request", "Send JSON with an op.")
        op = body["op"]
        with contract.connect(url) as conn:
            row = conn.execute(
                "select * from cohort_family_notes where resident_id = %s "
                "and data_source = any(%s)", [rid, sources()]).fetchone()
            if row is None:
                return not_found()
            if op == "send":
                if not _is_quiet_draft(row):
                    return mission_error(400, "bad_request",
                                         "Only a quiet draft can be sent.")
                conn.execute(
                    "update cohort_family_notes set share_mode = %s, status = %s "
                    "where resident_id = %s and data_source = any(%s)",
                    [UpdateMode.NORMAL, UpdateStatus.SENT, rid, sources()])
            elif op == contract.UpdateMode.HOLD:
                if not _is_quiet_draft(row):
                    return mission_error(400, "bad_request", "Only a draft can be held.")
                conn.execute(
                    "update cohort_family_notes set held_note = note, note = null, "
                    "share_mode = %s, status = 'held' where resident_id = %s "
                    "and data_source = any(%s)", [UpdateMode.HOLD, rid, sources()])
            elif op == "restore":
                held = row["share_mode"] == UpdateMode.HOLD or row["status"] == "held"
                if not (held and row.get("held_note") is not None):
                    return mission_error(400, "bad_request",
                                         "This note has nothing to restore.")
                conn.execute(
                    "update cohort_family_notes set share_mode = %s, status = %s, "
                    "note = held_note, held_note = null where resident_id = %s "
                    "and data_source = any(%s)",
                    [UpdateMode.QUIET, UpdateStatus.DRAFT, rid, sources()])
            else:
                return mission_error(400, "bad_request", "Unknown op.")
            conn.commit()
            board = _family_board(conn, sources())
        item = next(i for i in board["items"] if i["resident_id"] == str(rid))
        return desk_response(item, "family_board", board)

    # ---------- alerts desk and drifting desk (/api/v2/alerts-board, /api/v2/drifting-board) ----------
    # Same shape as the other desks: separate read endpoints keep the portfolio payload's exact
    # keys; writes are fake mode only and touch the cohort overlay.

    @app.get("/api/v2/alerts-board")
    def v2_alerts_board():
        with contract.connect(url) as conn:
            board = _alerts_board(conn, sources())
        return {"alerts_board": board, "data_mode": str(mode), "sources": list(sources())}

    @app.patch("/api/v2/alerts/{alert_id}")
    async def update_alert(alert_id: str, request: Request):
        """Record what happened next to one alert. Ops:
        - acknowledge {by?}: someone is on it (open -> acknowledged; stays on the attention list).
        - close {note?, by?}: the alert is done (open or acknowledged -> closed); the note is
          what was done. A closed alert leaves the alerts panel, the exceptions list and the
          attention pills.
        - reopen: back to open, clearing the acknowledgement and the outcome."""
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Alerts can be changed in fake data mode only.")
        synthetic = re.fullmatch(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
                                 r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}):falling_sentiment",
                                 alert_id)
        try:
            aid = None if synthetic else uuid.UUID(alert_id)
        except ValueError:
            return not_found()
        if synthetic:
            try:
                uuid.UUID(synthetic.group(1))
            except ValueError:
                return not_found()
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with an op.")
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return mission_error(400, "bad_request", "Send JSON with an op.")
        op = body["op"]
        with contract.connect(url) as conn:
            if aid is not None:
                row = conn.execute(
                    "select * from cohort_exceptions where id = %s and data_source = any(%s)",
                    [aid, sources()]).fetchone()
                if row is None or not _alert_kind(row["kind"]):
                    return not_found()
            else:
                # A derived falling-sentiment alert has no stored row yet: the first action on
                # it writes one, so the acknowledgement or outcome is remembered from then on.
                row = _materialise_derived_alert(conn, sources(), alert_id)
                if row is None:
                    return not_found()
                aid = row["id"]
            status = row.get("status") or str(AlertStatus.OPEN)
            if op == "acknowledge":
                if status != contract.AlertStatus.OPEN:
                    return mission_error(400, "bad_request",
                                         "Only an open alert can be acknowledged.")
                by = body.get("by") or ALERT_HANDLERS[0]
                if by not in ALERT_HANDLERS:
                    return mission_error(400, "bad_request",
                                         "Choose who is handling it: "
                                         + ", ".join(ALERT_HANDLERS) + ".")
                conn.execute(
                    "update cohort_exceptions set status = "
                    f"'{contract.AlertStatus.ACKNOWLEDGED}', "
                    "acknowledged_at = now(), handled_by = %s where id = %s "
                    "and data_source = any(%s)", [by, aid, sources()])
            elif op == "close":
                if status == contract.AlertStatus.CLOSED:
                    return mission_error(400, "bad_request", "This alert is already closed.")
                note = body.get("note")
                if note is not None and not isinstance(note, str):
                    return mission_error(400, "bad_request", "The note must be text.")
                note = (note or "").strip() or None
                if note is not None and len(note) > ALERT_NOTE_MAX:
                    return mission_error(
                        400, "bad_request",
                        f"Keep the note to {ALERT_NOTE_MAX} characters or fewer.")
                by = body.get("by")
                if by is not None and by not in ALERT_HANDLERS:
                    return mission_error(400, "bad_request",
                                         "Choose who handled it: "
                                         + ", ".join(ALERT_HANDLERS) + ".")
                by = by or row.get("handled_by") or ALERT_HANDLERS[0]
                conn.execute(
                    "update cohort_exceptions set status = "
                    f"'{contract.AlertStatus.CLOSED}', closed_at = now(), "
                    "outcome_note = %s, handled_by = %s where id = %s "
                    "and data_source = any(%s)", [note, by, aid, sources()])
            elif op == "reopen":
                conn.execute(
                    "update cohort_exceptions set status = "
                    f"'{contract.AlertStatus.OPEN}', acknowledged_at = null, "
                    "closed_at = null, outcome_note = null, handled_by = null where id = %s "
                    "and data_source = any(%s)", [aid, sources()])
            else:
                return mission_error(400, "bad_request", "Unknown op.")
            conn.commit()
            board = _alerts_board(conn, sources())
        item = next(i for i in board["items"] if i["id"] == str(aid))
        return desk_response(item, "alerts_board", board)

    @app.get("/api/v2/drifting-board")
    def v2_drifting_board():
        with contract.connect(url) as conn:
            board = _drifting_board(conn, sources())
        return {"drifting_board": board, "data_mode": str(mode), "sources": list(sources())}

    @app.patch("/api/v2/drifting/{resident_id}")
    async def update_drifting(resident_id: str, request: Request):
        """Record what the community did about one drifting resident. Ops:
        - watch: keeping an eye on it; - checked_in {note?}: someone checked in with them;
        - dismiss {note?}: nothing to worry about (drops out of the drifting panel);
        - reopen: back to open, note cleared."""
        if mode != contract.DataSource.FAKE:
            return mission_error(403, "not_allowed",
                                 "Drifting follow-ups can be changed in fake data mode only.")
        try:
            rid = uuid.UUID(resident_id)
        except ValueError:
            return not_found()
        try:
            body = await request.json()
        except Exception:
            return mission_error(400, "bad_request", "Send JSON with an op.")
        if not isinstance(body, dict) or not isinstance(body.get("op"), str):
            return mission_error(400, "bad_request", "Send JSON with an op.")
        op = body["op"]
        targets = {"watch": "watching", "checked_in": "checked_in", "dismiss": contract.FlagStatus.DISMISSED,
                   "reopen": contract.AlertStatus.OPEN}
        if op not in targets:
            return mission_error(400, "bad_request", "Unknown op.")
        note = body.get("note")
        if note is not None and not isinstance(note, str):
            return mission_error(400, "bad_request", "The note must be text.")
        note = (note or "").strip() or None
        if note is not None and len(note) > DRIFT_NOTE_MAX:
            return mission_error(400, "bad_request",
                                 f"Keep the note to {DRIFT_NOTE_MAX} characters or fewer.")
        if op == "reopen":
            note = None
        with contract.connect(url) as conn:
            read = _read(conn, sources())
            if read is None:
                return not_found()
            residents, weeks, exceptions, celebrations = read
            people = _by_resident(residents, weeks, exceptions, celebrations)
            if str(rid) not in {c["resident_id"] for c in _drifting_candidates(people)}:
                return not_found()
            conn.execute(
                "insert into cohort_drift_followups (resident_id, status, note, updated_at, "
                "data_source) values (%s, %s, %s, now(), %s) on conflict (resident_id) do "
                "update set status = excluded.status, note = excluded.note, "
                "updated_at = now(), data_source = excluded.data_source",
                [rid, targets[op], note, str(contract.DataSource.FAKE)])
            conn.commit()
            board = _drifting_board(conn, sources())
        item = next(i for i in board["items"] if i["resident_id"] == str(rid))
        return desk_response(item, "drifting_board", board)
