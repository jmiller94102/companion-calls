#!/usr/bin/env python3
"""Synthetic 60-day story dataset for the redesigned dashboard (fake data only, no simulation).

Produces 53 synthetic daily calls (2026-10-08 to 2026-11-29) for two fake residents, Test
Resident Charlie (a gradual decline) and Test Resident Alpha (a healthy contrast), plus the
tail values that bring the existing fake week (2026-11-30 to 2026-12-06, days 54 to 60) into
the same curve. Nothing here calls a model or the simulator: every number comes from fixed
tables and a seeded random.Random(6060), so the output is identical on every run.

The curve is built so the real weekly flag rule in scoring/flags.py fires for Charlie on the
last complete week and for no other week, and never for Alpha. The existing fake week's
fixtures stay untouched for the locked tests; scripts/seed_story.py overlays these rows on
the session's fake database (DATA_MODE=fake only) and updates the final week's speech
measures, mood and judge sentiment to match the curve.

  python db/seed/story_60d.py            # writes db/seed/fixtures_story60/
  python scripts/seed_story.py           # loads the overlay into the fake database
"""
import argparse
import datetime as dt
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from db import contract as C  # noqa: E402

START = dt.date(2026, 10, 8)                 # day 1 of the 60-day window
DAYS = 60
END = START + dt.timedelta(days=DAYS - 1)    # 2026-12-06, the last day of the fake week
BASE_START = dt.date(2026, 11, 30)           # first day of the existing fake week (day 54)
SYNTHETIC_DAYS = (BASE_START - START).days   # 53 synthetic days before the fake week
STORY_VERSION = "seed-story60-v1"
RNG_SEED = 6060
# resident number -> (first name, hour, minute) of the daily call
STORY_RESIDENTS = {1: ("Alpha", 17, 0), 3: ("Charlie", 18, 0)}


def fid(tail):
    return f"fa4e0000-0000-0000-0000-{tail:0>12}"


def day_of(i):
    return START + dt.timedelta(days=i)


def at(i, hour, minute, second=0):
    d = day_of(i)
    return dt.datetime(d.year, d.month, d.day, hour, minute, second, tzinfo=dt.UTC)


def iso(t):
    return t.isoformat()


# The 10-call baseline window is the first 10 good calls, days 0 to 9 (Oct 8 to Oct 17).
# Fixed values, so the baseline median and MAD are the same on every run. Both story
# residents start from the same stable baseline.
BASELINE = {
    "long_pause_count": [2, 4, 3, 2, 4, 3, 2, 4, 3, 2],            # median 3, MAD 1
    "repeats_across_days": [0, 1, 0, 1, 0, 1, 0, 1, 0, 1],          # median 0.5, MAD 0.5
    "words_per_minute": [104, 116, 110, 98, 122, 110, 104, 116, 110, 110],  # median 110, MAD 6
    "reply_delay_ms_median": [760, 940, 850, 1000, 820, 850, 880, 840, 880, 780],  # 850, MAD 30
    "fillers_per_100w": [2.6, 3.4, 3.0, 2.8, 3.6, 3.0, 3.2, 2.8, 3.2, 3.0],   # 3.0, MAD 0.2
}
# Fixed baseline values for the engagement fields too (not tracked by the flag rule).
BASELINE_EXTRA = {
    "mood_words_per_100w": [4.4, 4.6, 4.5, 4.3, 4.7, 4.5, 4.4, 4.6, 4.5, 4.5],
    "talk_share": [0.55, 0.54, 0.56, 0.53, 0.57, 0.55, 0.54, 0.56, 0.55, 0.55],
    "laughs": [2, 1, 2, 3, 2, 2, 1, 2, 2, 3],
    "self_raised_topics": [2, 1, 2, 2, 3, 2, 2, 1, 2, 2],
    "short_answer_ratio": [0.2, 0.22, 0.18, 0.2, 0.22, 0.2, 0.18, 0.22, 0.2, 0.2],
}

# Charlie's gradual decline, by week. Weeks are Monday to Sunday: W1 = Oct 12, ..., W6 = Nov 16,
# W7 = Nov 23 (first week past the band on two metrics), W8 = Nov 30 (the existing fake week,
# where slower speech and longer reply delays join). Before W7 every weekly median stays inside
# the baseline's max(2 x MAD, floor) threshold; W7 and W8 both cross on at least two metrics.
CHARLIE_WEEKS = {
    "W1": dict(long_pause_count=(2.8, 0.5), repeats_across_days=(0.4, 0.3),
               words_per_minute=(110, 3), reply_delay_ms_median=(855, 30),
               fillers_per_100w=(3.0, 0.15), mood_words_per_100w=(4.45, 0.15),
               talk_share=(0.55, 0.02), laughs=(2, 0.6), self_raised_topics=(2, 0.5),
               short_answer_ratio=(0.2, 0.03), duration_s=(510, 30), mood=1),
    "W2": dict(long_pause_count=(3.0, 0.5), repeats_across_days=(0.4, 0.3),
               words_per_minute=(109, 3), reply_delay_ms_median=(860, 30),
               fillers_per_100w=(3.0, 0.15), mood_words_per_100w=(4.4, 0.15),
               talk_share=(0.55, 0.02), laughs=(2, 0.6), self_raised_topics=(2, 0.5),
               short_answer_ratio=(0.2, 0.03), duration_s=(505, 30), mood=1),
    "W3": dict(long_pause_count=(3.2, 0.5), repeats_across_days=(0.5, 0.3),
               words_per_minute=(108, 3), reply_delay_ms_median=(870, 30),
               fillers_per_100w=(3.05, 0.15), mood_words_per_100w=(4.35, 0.15),
               talk_share=(0.54, 0.02), laughs=(2, 0.6), self_raised_topics=(2, 0.5),
               short_answer_ratio=(0.21, 0.03), duration_s=(500, 30), mood=1),
    "W4": dict(long_pause_count=(3.3, 0.5), repeats_across_days=(0.5, 0.3),
               words_per_minute=(108, 3), reply_delay_ms_median=(880, 30),
               fillers_per_100w=(3.1, 0.15), mood_words_per_100w=(4.3, 0.15),
               talk_share=(0.54, 0.02), laughs=(2, 0.6), self_raised_topics=(1.7, 0.5),
               short_answer_ratio=(0.22, 0.03), duration_s=(495, 30), mood=1),
    "W5": dict(long_pause_count=(3.6, 0.5), repeats_across_days=(0.7, 0.3),
               words_per_minute=(107, 3), reply_delay_ms_median=(890, 30),
               fillers_per_100w=(3.15, 0.15), mood_words_per_100w=(4.2, 0.15),
               talk_share=(0.53, 0.02), laughs=(1.6, 0.6), self_raised_topics=(1.5, 0.5),
               short_answer_ratio=(0.23, 0.03), duration_s=(490, 30), mood=1),
    "W6": dict(long_pause_count=(3.9, 0.4), repeats_across_days=(0.9, 0.25),
               words_per_minute=(106, 3), reply_delay_ms_median=(910, 30),
               fillers_per_100w=(3.2, 0.15), mood_words_per_100w=(4.05, 0.15),
               talk_share=(0.52, 0.02), laughs=(1.4, 0.5), self_raised_topics=(1.3, 0.5),
               short_answer_ratio=(0.25, 0.03), duration_s=(485, 25), mood=1),
}
# The two crossing weeks, fixed values day by day (Mon..Sun) so the medians are exact.
CHARLIE_W7 = dict(                       # Nov 23 to Nov 29
    long_pause_count=[5, 6, 6, 7, 6, 6, 7],              # median 6 (baseline 3, +3 > 2)
    repeats_across_days=[2, 1, 2, 2, 3, 2, 2],           # median 2 (baseline 0.5, +1.5 > 1)
    words_per_minute=[100, 102, 104, 98, 101, 103, 99],  # median 101 (baseline 110, -9 <= 12)
    reply_delay_ms_median=[1040, 1060, 1080, 1020, 1050, 1070, 1010],  # 1050 (+200 <= 300)
    fillers_per_100w=[3.5, 3.6, 3.7, 3.5, 3.6, 3.7, 3.6],  # 3.6 (+0.6 <= 1.5)
    mood_words_per_100w=[3.1, 3.0, 2.9, 3.0, 2.8, 3.0, 2.9],
    talk_share=[0.5, 0.49, 0.48, 0.5, 0.49, 0.48, 0.49],
    laughs=[1, 1, 0, 1, 1, 0, 1], self_raised_topics=[1, 1, 1, 0, 1, 1, 0],
    short_answer_ratio=[0.32, 0.34, 0.33, 0.35, 0.32, 0.34, 0.33],
    duration_s=[470, 460, 455, 465, 450, 460, 455], mood=[0, 0, 0, -1, 0, 0, -1])
CHARLIE_W8 = dict(                       # Nov 30 to Dec 6, the existing fake week's 7 calls
    long_pause_count=[6, 6, 7, 7, 7, 8, 8],              # median 7 (+4 > 2)
    repeats_across_days=[2, 2, 1, 2, 3, 2, 2],           # median 2 (+1.5 > 1)
    words_per_minute=[94, 92, 90, 93, 91, 88, 92],       # median 92 (-18 > 12)
    reply_delay_ms_median=[1200, 1290, 1240, 1280, 1250, 1310, 1250],  # 1250 (+400 > 300)
    fillers_per_100w=[4.0, 4.1, 4.2, 4.3, 4.2, 4.1, 4.3],  # 4.2 (+1.2 <= 1.5)
    mood_words_per_100w=[1.5, 1.4, 1.3, 1.5, 1.2, 1.3, 1.4],
    talk_share=[0.44, 0.43, 0.42, 0.43, 0.42, 0.41, 0.43],
    laughs=[0, 1, 0, 0, 1, 0, 0], self_raised_topics=[1, 0, 1, 0, 0, 1, 0],
    short_answer_ratio=[0.44, 0.45, 0.46, 0.43, 0.45, 0.47, 0.44],
    mood=[0, 0, -1, -1, -1, -1, -1])
# Judge sentiment at call end for the existing fake week's calls (start is 0 every day).
CHARLIE_SENTIMENT_END = [0, 0, -1, -1, -1, -1, -1]

# Alpha stays inside the baseline all 60 days.
ALPHA_WEEK = dict(long_pause_count=(3.0, 0.6), repeats_across_days=(0.2, 0.3),
                  words_per_minute=(110, 3), reply_delay_ms_median=(855, 30),
                  fillers_per_100w=(3.0, 0.15), mood_words_per_100w=(4.5, 0.15),
                  talk_share=(0.55, 0.02), laughs=(2, 0.6), self_raised_topics=(2, 0.5),
                  short_answer_ratio=(0.2, 0.03), duration_s=(515, 30), mood=1)
ALPHA_W8 = dict(                         # the existing fake week's 7 calls, stable
    long_pause_count=[2, 3, 4, 3, 3, 2, 4], repeats_across_days=[0, 0, 0, 1, 0, 0, 0],
    words_per_minute=[106, 112, 108, 114, 110, 112, 106],
    reply_delay_ms_median=[860, 830, 850, 870, 840, 820, 860],
    fillers_per_100w=[2.6, 3.0, 3.4, 2.8, 3.2, 2.9, 3.1],
    mood_words_per_100w=[4.5, 4.6, 4.4, 4.5, 4.6, 4.4, 4.5],
    talk_share=[0.55, 0.56, 0.54, 0.55, 0.56, 0.54, 0.55],
    laughs=[2, 3, 2, 1, 2, 3, 2], self_raised_topics=[2, 2, 3, 2, 2, 1, 2],
    short_answer_ratio=[0.2, 0.18, 0.21, 0.2, 0.19, 0.21, 0.2],
    mood=[1, 1, 1, 1, 1, 1, 1])
ALPHA_SENTIMENT_END = [1, 1, 1, 1, 1, 1, 1]

# Monday-start calendar weeks inside the 60-day window (week label -> first day index).
WEEK_STARTS = {}
_d = dt.date(2026, 10, 12)
_w = 1
while _d <= BASE_START:
    WEEK_STARTS[f"W{_w}"] = (_d - START).days
    _d += dt.timedelta(days=7)
    _w += 1
# W1 = Oct 12, W2 = Oct 19, W3 = Oct 26, W4 = Nov 2, W5 = Nov 9, W6 = Nov 16, W7 = Nov 23,
# W8 = Nov 30 (the existing fake week).


def _round(value, places):
    return round(value, places)


def _metric_row(i, n, resident_id, call_id, started, values):
    """One call_speech_metrics row from the curve values for day i."""
    heard_s = values["talk_share"] * values["duration_s"]
    words = max(1, int(values["words_per_minute"] * heard_s / 60))
    return {
        "call_id": call_id, "resident_id": resident_id, "call_started_at": iso(started),
        "features_version": STORY_VERSION, "quality_ok": True, "asr_mean_confidence": 0.93,
        "user_speech_seconds": _round(heard_s, 1), "word_count": words,
        "words_per_minute": _round(float(values["words_per_minute"]), 1),
        "pause_count": int(round(8 + 1.5 * values["long_pause_count"])),
        "long_pause_count": int(values["long_pause_count"]),
        "pause_ratio": _round(0.16 + 0.01 * values["long_pause_count"], 2),
        "fillers_per_100w": _round(float(values["fillers_per_100w"]), 1),
        "reply_delay_ms_median": int(values["reply_delay_ms_median"]),
        "mattr": 0.72, "pronoun_noun_ratio": 0.9, "vague_words_per_100w": 2.4,
        "idea_density": 0.42, "mean_utterance_words": 9.0,
        "repeats_within_call": int(values["repeats_across_days"]),
        "repeats_across_days": int(values["repeats_across_days"]),
        "recall_hits": 1, "recall_misses": 0,
        "mood_words_per_100w": _round(float(values["mood_words_per_100w"]), 1),
        "clarification_requests": 0,
        "talk_share": _round(float(values["talk_share"]), 2),
        "laughs": int(values["laughs"]), "self_raised_topics": int(values["self_raised_topics"]),
        "short_answer_ratio": _round(float(values["short_answer_ratio"]), 2),
    }


def _noisy(rng, spec):
    out = {}
    for key, value in spec.items():
        centre, spread = value if isinstance(value, tuple) else (value, 0)
        if key == "mood":
            out[key] = int(centre)
        elif key in ("long_pause_count", "repeats_across_days", "laughs", "self_raised_topics"):
            out[key] = max(0, int(round(rng.gauss(centre, spread))))
        elif key in ("words_per_minute", "reply_delay_ms_median", "duration_s"):
            out[key] = int(round(rng.gauss(centre, spread)))
        else:
            out[key] = rng.gauss(centre, spread)
    return out


def _week_of(i):
    for label, start in WEEK_STARTS.items():
        if start <= i < start + 7:
            return label
    return None


def build():
    """Deterministic rows: synthetic calls and metrics, and the fake week's tail values."""
    rng = random.Random(RNG_SEED)
    calls, metrics = [], []
    week_updates = {}
    for n, (name, hour, minute) in STORY_RESIDENTS.items():
        rid = fid(f"a00{n}")
        resident_rows = []
        for i in range(DAYS):
            cid = fid(f"d{n}{i + 1:03d}")
            if i < 10:  # the baseline window
                values = {k: v[i] for k, v in BASELINE.items()}
                values.update({k: v[i] for k, v in BASELINE_EXTRA.items()})
                values["duration_s"] = [520, 500, 515, 510, 525, 505, 510, 520, 500, 515][i]
                values["mood"] = 1
            elif i < SYNTHETIC_DAYS:
                label = _week_of(i)
                if n == 3 and label == "W7":
                    j = i - WEEK_STARTS["W7"]
                    values = {k: v[j] for k, v in CHARLIE_W7.items()}
                elif n == 3 and label == "W8":
                    j = i - WEEK_STARTS["W8"]
                    values = {k: v[j] for k, v in CHARLIE_W8.items()}
                elif n == 1 and label == "W8":
                    j = i - WEEK_STARTS["W8"]
                    values = {k: v[j] for k, v in ALPHA_W8.items()}
                elif n == 3:
                    values = _noisy(rng, CHARLIE_WEEKS[label])
                else:
                    values = _noisy(rng, ALPHA_WEEK)
            else:  # the existing fake week: overrides only, calls stay as seeded
                continue
            scheduled = at(i, hour, minute)
            started = scheduled + dt.timedelta(seconds=8 + (i * 7 + n) % 12)
            ended = started + dt.timedelta(seconds=int(values["duration_s"]))
            summary = (f"Test Resident {name} chatted about the day." if n == 1 else
                       "Talked about a new mystery novel and the day.")
            calls.append({
                "id": cid, "resident_id": rid, "data_source": C.DataSource.FAKE,
                "scheduled_at": iso(scheduled), "started_at": iso(started),
                "ended_at": iso(ended), "status": C.CallStatus.COMPLETED,
                "end_reason": C.EndReason.GOODBYE, "duration_s": int(values["duration_s"]),
                "summary": summary, "mood": int(values["mood"]),
                "created_at": iso(at(i, 8, 0))})
            metrics.append(_metric_row(i, n, rid, cid, started, values))
        # The existing fake week's 7 calls: tail values applied by the loader.
        if n == 3:
            tail = {k: v for k, v in CHARLIE_W8.items() if k != "mood"}
            week_updates[f"a00{n}"] = {
                "call_ids": [fid(f"c{n}{d:02d}") for d in range(1, 8)],
                "metrics": tail, "mood": CHARLIE_W8["mood"],
                "sentiment_start": [0] * 7, "sentiment_end": CHARLIE_SENTIMENT_END}
        else:
            tail = {k: v for k, v in ALPHA_W8.items() if k != "mood"}
            week_updates[f"a00{n}"] = {
                "call_ids": [fid(f"c{n}{d:02d}") for d in range(1, 8)],
                "metrics": tail, "mood": ALPHA_W8["mood"],
                "sentiment_start": [0] * 7, "sentiment_end": ALPHA_SENTIMENT_END}
        week_updates[f"a00{n}"]["resident_id"] = rid
    return {"calls": calls, "call_speech_metrics": metrics, "week_updates": week_updates}


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(pathlib.Path(__file__).parent / "fixtures_story60"))
    out = pathlib.Path(p.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    tables = build()
    for name, rows in tables.items():
        (out / f"{name}.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(f"{len(tables['calls'])} synthetic calls, {len(tables['call_speech_metrics'])} metric "
          f"rows, {len(tables['week_updates'])} week updates -> {out}")


if __name__ == "__main__":
    main()
