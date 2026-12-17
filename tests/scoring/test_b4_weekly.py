"""B4 follow-up: the weekly flag job check_resident, the interface the J4 journey calls.

DECISIONS 2026-12-16 "B-sim: scoring/flags.py the J4 journey needs": plain code over
call_speech_metrics and speech_baselines; a metric has moved when its weekly median (calendar
weeks Monday to Sunday that ended before now) is past the threshold from the baseline median
and spread in the same direction; a flag when at least 2 metrics moved the same way for
SUSTAINED_WEEKS (2) consecutive weeks. No model, no network, no database here: the numbers are
the J4 journey's planted ones, worked out by hand.
"""
import datetime as dt
import inspect

from scoring import flags

UTC = dt.UTC
NOW = dt.datetime(2026, 12, 7, 9, 0, tzinfo=UTC)  # a Monday morning, after the week Dec 6 ended
MONDAY = dt.date(2026, 11, 30)                     # the last complete week: Nov 30 to Dec 6
WEEK1 = dt.date(2026, 11, 16)                      # three complete weeks after the baseline
BASE_START, BASE_END = dt.date(2026, 11, 2), dt.date(2026, 11, 13)

# speech_baselines as the J4 journey stores them: (metric, median, spread)
BASELINES = [("long_pause_count", 2.0, 0.5), ("fillers_per_100w", 1.0, 0.25),
             ("repeats_across_days", 0.0, 0.5)]
BASE = {m: {"median": med, "spread": spread} for m, med, spread in BASELINES}
FLAT = dict(pauses=2, fillers=1.0, repeats=0.0)
MOVED = dict(pauses=8, fillers=3.5, repeats=2.0)
PAUSE_ONLY = dict(pauses=8, fillers=1.0, repeats=0.0)


def call(day, quality=True, pauses=2, fillers=1.0, repeats=0.0):
    return {"call_started_at": dt.datetime.combine(day, dt.time(18, 0), tzinfo=UTC),
            "quality_ok": quality, "long_pause_count": pauses, "fillers_per_100w": fillers,
            "repeats_across_days": repeats, "words_per_minute": None,
            "reply_delay_ms_median": None}


def baseline_calls():
    return [call(BASE_START + dt.timedelta(days=n), **FLAT)
            for n in range((BASE_END - BASE_START).days + 1)
            if (BASE_START + dt.timedelta(days=n)).weekday() < 5]


def week(week_no, **values):
    return [call(WEEK1 + dt.timedelta(days=7 * week_no + n), **values) for n in range(7)]


def series(*weeks):
    return baseline_calls() + [c for w in weeks for c in w]


def test_the_j4_interface_and_sustained_weeks():
    assert flags.SUSTAINED_WEEKS == 2
    assert flags.WEEKLY_MIN_METRICS == 2
    params = inspect.signature(flags.check_resident).parameters
    assert list(params) == ["conn", "resident_id", "now", "write"]
    assert params["write"].default is True


def test_three_moved_weeks_are_sustained_and_the_controls_are_not():
    # three metrics moved for three weeks in a row: three weeks, all three named
    calls = series(week(0, **MOVED), week(1, **MOVED), week(2, **MOVED))
    weeks, first, moving = flags.weekly_sustained(calls, BASE, NOW)
    assert weeks == 3
    assert first == WEEK1
    assert set(moving) == {"long_pause_count", "fillers_per_100w", "repeats_across_days"}
    assert moving["long_pause_count"]["baseline"] == 2.0 and moving["long_pause_count"]["now"] == 8.0
    # one moved week after two flat ones is a blip: not sustained
    calls = series(week(0, **FLAT), week(1, **FLAT), week(2, **MOVED))
    assert flags.weekly_sustained(calls, BASE, NOW)[0] == 1
    # one metric moved, even for three weeks, is not several
    calls = series(week(0, **PAUSE_ONLY), week(1, **PAUSE_ONLY), week(2, **PAUSE_ONLY))
    assert flags.weekly_sustained(calls, BASE, NOW)[0] == 0
    # nothing moves: no week
    calls = series(week(0, **FLAT), week(1, **FLAT), week(2, **FLAT))
    assert flags.weekly_sustained(calls, BASE, NOW)[0] == 0


def test_two_moved_metrics_for_two_weeks_is_enough():
    two = dict(pauses=8, fillers=3.5, repeats=0.0)
    calls = series(week(0, **FLAT), week(1, **two), week(2, **two))
    weeks, first, moving = flags.weekly_sustained(calls, BASE, NOW)
    assert weeks == 2
    assert first == dt.date(2026, 11, 23)
    assert set(moving) == {"long_pause_count", "fillers_per_100w"}


def test_calendar_weeks_are_monday_to_sunday_that_ended_before_now():
    assert flags.last_complete_monday(NOW) == MONDAY
    # a Sunday night is still inside the week that ends that day: it has not ended yet
    sunday_night = dt.datetime(2026, 12, 6, 23, 0, tzinfo=UTC)
    assert flags.last_complete_monday(sunday_night) == dt.date(2026, 11, 23)
    # a call on the Monday morning of this week is not in last week's window
    calls = series(week(0, **MOVED), week(1, **MOVED), week(2, **MOVED))
    calls.append(call(dt.date(2026, 12, 7), **FLAT))
    assert flags.weekly_sustained(calls, BASE, NOW)[0] == 3
    # a Sunday call belongs to the week that ends that Sunday
    sunday = dt.date(2026, 12, 6)
    sunday_moved = [call(sunday, **MOVED) for _ in range(4)]
    assert len(flags.week_moves(sunday_moved, BASE, MONDAY)) == 3
    assert flags.week_moves(sunday_moved, BASE, MONDAY - dt.timedelta(days=7)) == {}


def test_a_week_with_too_few_good_calls_breaks_the_streak():
    middle = week(1, **MOVED)
    for one in middle[:4]:
        one["quality_ok"] = False  # only three good calls left in that week
    calls = series(week(0, **MOVED), middle, week(2, **MOVED))
    assert flags.week_moves(calls, BASE, dt.date(2026, 11, 23)) == {}
    assert flags.weekly_sustained(calls, BASE, NOW)[0] == 1


def test_the_stored_baseline_sets_the_threshold():
    # long pauses: median 2, spread 0.5 -> max(2 * 0.5, floor 2) = 2: 4.0 is not past, 4.01 is
    assert not flags.moved("long_pause_count", 4.0, BASE["long_pause_count"])
    assert flags.moved("long_pause_count", 4.01, BASE["long_pause_count"])
    # fillers: median 1.0, spread 0.25 -> max(0.5, floor 1.5) = 1.5: 2.5 is not past, 2.6 is
    assert not flags.moved("fillers_per_100w", 2.5, BASE["fillers_per_100w"])
    assert flags.moved("fillers_per_100w", 2.6, BASE["fillers_per_100w"])
    # repeats: median 0.0, spread 0.5 -> max(1.0, floor 1.0) = 1.0: 1.0 is not past, 1.5 is
    assert not flags.moved("repeats_across_days", 1.0, BASE["repeats_across_days"])
    assert flags.moved("repeats_across_days", 1.5, BASE["repeats_across_days"])
    # a metric with no stored baseline is never compared
    only_pauses = {"long_pause_count": BASE["long_pause_count"]}
    moving = flags.week_moves(week(0, **MOVED), only_pauses, WEEK1)
    assert set(moving) == {"long_pause_count"}
