"""B4: baselines and clinician flags, in plain code. No model, no network, no database.

The rows here are call_speech_metrics rows (call_started_at, quality_ok and the five tracked
metrics) with hand-picked values. The rules under test, as scoring/flags.py states them:
- the baseline is the first 10 good-quality calls: median and spread (median absolute deviation)
- a metric moved when the 7-day median is past the baseline, in the direction that concerns,
  by more than max(2 spreads, the metric's floor)
- a flag on the first day the move holds in 2 weekly windows in a row (this week and last week)
- only with speech_analysis consent shared with a clinician; never a diagnosis; one per episode
"""
import datetime as dt

from db import contract
from scoring import flags, metrics

STARTS = dt.date(2026, 12, 1)
GOAT = "The goat got into the church picnic."


def call(day, quality=True, pauses=1, fillers=1.5, repeats=0.0, wpm=115.0, delay=1050):
    return {"call_started_at": dt.datetime(STARTS.year, STARTS.month, STARTS.day + day - 1,
                                           17, 0, tzinfo=dt.UTC),
            "quality_ok": quality, "long_pause_count": pauses, "fillers_per_100w": fillers,
            "repeats_across_days": repeats, "words_per_minute": wpm,
            "reply_delay_ms_median": delay}


def day_of(day):
    return STARTS + dt.timedelta(days=day - 1)


def steady(days):
    return [call(d) for d in range(1, days + 1)]


def changed(day, **extra):
    """A call after the change: long pauses, fillers and repeats up, speech slower."""
    return call(day, pauses=10, fillers=8.0, repeats=3.0, wpm=85.0, **extra)


def declined(days):
    return steady(10) + [changed(d) for d in range(11, days + 1)]


# ---------- the baseline ----------

def test_the_baseline_is_the_first_ten_good_calls():
    rows = declined(21)
    base = flags.baselines(rows)
    assert set(base) == set(flags.TRACKED)
    assert all(b["n_calls"] == 10 for b in base.values())
    assert base["long_pause_count"]["median"] == 1.0
    assert base["words_per_minute"]["median"] == 115.0
    assert base["long_pause_count"]["window_start_on"] == day_of(1)
    assert base["long_pause_count"]["window_end_on"] == day_of(10)
    # fewer than 10 good calls: no baseline yet
    assert flags.baselines(steady(9)) == {}
    # a poor-quality call is left out, so the baseline reaches the next good call instead
    rows = steady(11)
    rows[4] = call(5, quality=False, pauses=99, fillers=99.0, repeats=99.0, wpm=99.0,
                   delay=9999)
    base = flags.baselines(rows)
    assert base["long_pause_count"]["n_calls"] == 10
    assert base["long_pause_count"]["median"] == 1.0
    assert base["long_pause_count"]["window_end_on"] == day_of(11)


def test_median_and_spread_are_hand_computed():
    # ten values: median (2 + 2) / 2 = 2; deviations [2,1,1,1,0,0,0,1,1,2] -> median 1
    rows = [call(d, pauses=v) for d, v in zip(range(1, 11), [0, 1, 1, 1, 2, 2, 2, 3, 3, 4])]
    base = flags.baselines(rows)["long_pause_count"]
    assert base["median"] == 2.0
    assert base["spread"] == 1.0


def test_the_five_tracked_metrics_are_the_trend_lines_and_real_columns():
    # the five /trends draws (DECISIONS 2026-12-14, C3), each a column of call_speech_metrics
    assert set(flags.TRACKED) == {"words_per_minute", "long_pause_count", "fillers_per_100w",
                                  "reply_delay_ms_median", "repeats_across_days"}
    for metric in flags.TRACKED:
        assert metric in contract.TABLES["call_speech_metrics"], metric


# ---------- what counts as moved ----------

def test_a_metric_moved_only_just_past_its_threshold():
    # long pauses: median 2, spread 1 -> max(2 * 1, floor 2) = 2: 4.0 is not past, 4.001 is
    rows = [call(d, pauses=v) for d, v in zip(range(1, 11), [0, 1, 1, 1, 2, 2, 2, 3, 3, 4])]
    base = flags.baselines(rows)["long_pause_count"]
    assert not flags.moved("long_pause_count", 4.0, base)
    assert flags.moved("long_pause_count", 4.001, base)
    assert not flags.moved("long_pause_count", 0.0, base)  # fewer pauses is not a concern
    # speech rate: median 115, spread 0 -> floor 10: slower by 10 is not past, 10.1 is
    base = flags.baselines(steady(10))["words_per_minute"]
    assert not flags.moved("words_per_minute", 105.0, base)
    assert flags.moved("words_per_minute", 104.9, base)
    assert not flags.moved("words_per_minute", 130.0, base)  # faster is not a concern
    # reply delay: median 1050, spread 0 -> floor 300
    base = flags.baselines(steady(10))["reply_delay_ms_median"]
    assert not flags.moved("reply_delay_ms_median", 1350.0, base)
    assert flags.moved("reply_delay_ms_median", 1350.1, base)
    # repeats: median 0, spread 0 -> floor 1: a weekly median of 1 is not past, 1.5 is
    base = flags.baselines(steady(10))["repeats_across_days"]
    assert not flags.moved("repeats_across_days", 1.0, base)
    assert flags.moved("repeats_across_days", 1.5, base)


# ---------- when a flag is raised ----------

def test_three_metrics_moving_for_two_weeks_flags_on_day_21_and_only_then():
    rows = declined(22)
    assert flags.decision(rows[:10], day_of(10)) is None  # no baseline yet
    assert flags.decision(rows[:14], day_of(14)) is None  # one week only
    assert flags.decision(rows[:20], day_of(20)) is None  # last week's window is half baseline
    got = flags.decision(rows, day_of(21))
    assert got is not None
    assert got["weeks_sustained"] == 2
    assert set(got["metrics"]) == {"long_pause_count", "fillers_per_100w",
                                   "repeats_across_days", "words_per_minute"}
    assert got["metrics"]["long_pause_count"]["baseline"] == 1.0
    assert got["metrics"]["long_pause_count"]["now"] == 10.0
    assert [c["call_started_at"].date() for c in got["window"]] == \
        [day_of(d) for d in range(15, 22)]
    assert flags.decision(rows, day_of(22)) is None  # the same episode, already flagged


def test_two_metrics_or_one_week_or_the_better_direction_flags_nothing():
    # only two metrics move, every day from day 11
    rows = steady(10) + [call(d, pauses=10, repeats=3.0) for d in range(11, 22)]
    assert flags.decision(rows, day_of(21)) is None
    # three metrics move, but only in the last week: last week's window was steady
    rows = steady(14) + [changed(d) for d in range(15, 22)]
    assert flags.decision(rows, day_of(21)) is None
    # three metrics move the other way (better): no flag
    rows = steady(10) + [call(d, pauses=0, fillers=0.0, repeats=0.0, wpm=140.0)
                         for d in range(11, 22)]
    assert flags.decision(rows, day_of(21)) is None


def test_poor_quality_calls_are_left_out():
    # one unusable day in last week's window: the other six still show the move
    rows = declined(21)
    rows[11]["quality_ok"] = False  # day 12
    assert flags.decision(rows, day_of(21)) is not None
    # last week's window has only three good calls (days 8, 9, 10): too few to compare
    rows = steady(10) + [changed(d, quality=False) for d in range(11, 15)] + \
        [changed(d) for d in range(15, 22)]
    assert flags.decision(rows, day_of(21)) is None
    # a poor call is never the day a flag is raised on
    rows = declined(21)
    rows[-1]["quality_ok"] = False
    assert flags.decision(rows, day_of(21)) is None


# ---------- the flag's words, quotes and consent ----------

def test_summary_names_only_the_metrics_that_moved():
    got = flags.decision(declined(21), day_of(21))
    assert flags.summary(got["weeks_sustained"], got["metrics"]) == (
        "Changes in conversation over 2 weeks: longer pauses, more fillers, "
        "repeated stories and slower speech. Research prototype, not a diagnosis.")
    two = {"long_pause_count": got["metrics"]["long_pause_count"],
           "repeats_across_days": got["metrics"]["repeats_across_days"]}
    assert flags.summary(3, two) == (
        "Changes in conversation over 3 weeks: longer pauses and repeated stories. "
        "Research prototype, not a diagnosis.")


def words_of(text, gap_ms=100):
    out, at = [], 0
    for word in text.split():
        out.append({"word": word, "start_ms": at, "end_ms": at + 200, "conf": 1.0,
                    "filler": word.lower().strip(".,") in {"um", "uh"}})
        at += 200 + gap_ms
    return out


def test_excerpt_signs_are_a_long_pause_a_repeated_story_or_fillers():
    long_pause = {"text": "We walked home.", "words": words_of("We walked home.", gap_ms=3000)}
    assert flags.signs(long_pause, []) == ["long pause"]
    plain = {"text": "We walked home.", "words": words_of("We walked home.")}
    assert flags.signs(plain, []) == []
    earlier = [metrics.content(s) for s in metrics.sentences(GOAT)]
    assert flags.signs({"text": GOAT, "words": words_of(GOAT)}, earlier) == ["repeated story"]
    assert flags.signs({"text": "Um, uh, we walked home.",
                        "words": words_of("Um, uh, we walked home.")}, []) == ["filler"]
    # a different story is not a repeat
    other = [metrics.content(s)
             for s in metrics.sentences("The cat slept on the warm couch all afternoon.")]
    assert flags.signs({"text": GOAT, "words": words_of(GOAT)}, other) == []


def test_flags_are_only_shared_as_her_consent_allows():
    def consent(consented=True, withdrawn=None, share=contract.ShareWith.CLINICIAN):
        return {"consented": consented, "withdrawn_at": withdrawn, "share_with": share}

    assert flags.consent_allows(consent())
    assert flags.consent_allows(consent(share=contract.ShareWith.CLINICIAN_AND_FAMILY))
    assert not flags.consent_allows(consent(share=contract.ShareWith.FAMILY))
    assert not flags.consent_allows(consent(consented=False))
    assert not flags.consent_allows(consent(withdrawn=dt.datetime(2026, 12, 2, tzinfo=dt.UTC)))
    assert not flags.consent_allows(None)
