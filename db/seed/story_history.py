#!/usr/bin/env python3
"""Synthetic prior-week history for the Story page hero card (fake data only, no simulation).

The plain fake week (2026-11-30 to 2026-12-06) has no calls in the week before it, so the hero
card has nothing to compare against ("No calls last week"). This generator writes 16 completed
synthetic calls for the four base fake residents over Monday 2026-11-23 to Sunday 2026-11-29,
all of them shorter than the fake week that follows:

  Alpha    5 calls   2460 s = 41.0 min   (this week 49.2)
  Bravo    3 calls   1200 s = 20.0 min   (this week 40.4)
  Charlie  5 calls   2280 s = 38.0 min   (this week 46.2)
  Delta    3 calls    930 s = 15.5 min   (this week 43.2)
  total   16 calls   6870 s = 114.5 min  (this week 179.1)

Fixed tables only: no random numbers, no model, no network, so the output is byte-identical on
every run. scripts/seed_history.py overlays these rows on the session's fake database
(DATA_MODE=fake only). It composes with the 60-day story overlay (scripts/seed_story.py): that
overlay already owns Alpha's and Charlie's calls for 2026-11-23 to 2026-11-29 (7 each, 60.1 and
53.6 min), so the loader skips any resident whose prior-week calls from another overlay already
reach or pass the target here and never edits those rows.

  python db/seed/story_history.py        # writes db/seed/fixtures_history/calls.json
  python scripts/seed_history.py         # loads the overlay into the fake database
"""
import argparse
import datetime as dt
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from db import contract as C  # noqa: E402

HISTORY_VERSION = "seed-history-v1"
WEEK_START = dt.date(2026, 11, 23)   # Monday; the fake week starts the Monday after
WEEK_END = dt.date(2026, 11, 29)     # Sunday

# resident number -> (name, hour, minute) of the call; same hours as story_60d.py for Alpha/Charlie
HISTORY_RESIDENTS = {1: ("Alpha", 17, 0), 2: ("Bravo", 16, 30),
                     3: ("Charlie", 18, 0), 4: ("Delta", 15, 0)}

# resident number -> [(day offset 0=Mon .. 6=Sun, duration_s, mood), ...]
HISTORY_PLAN = {
    1: [(0, 492, 1), (1, 504, 1), (2, 486, 1), (4, 498, 1), (6, 480, 1)],       # 2460 s
    2: [(1, 396, 1), (3, 414, 1), (5, 390, 1)],                                 # 1200 s
    3: [(0, 462, 0), (2, 450, 0), (3, 456, 0), (5, 444, 0), (6, 468, 0)],       # 2280 s
    4: [(0, 318, 1), (2, 306, 1), (4, 306, 1)],                                 #  930 s
}
SUMMARIES = {
    1: "Test Resident Alpha chatted about the garden and the day.",
    2: "Test Resident Bravo talked about his morning walk and the weather.",
    3: "Talked about a new mystery novel and the day.",
    4: "Test Resident Delta chatted about her daughter's visit and the day.",
}


def fid(tail):
    return f"fa4e0000-0000-0000-0000-{tail:0>12}"


def iso(t):
    return t.isoformat()


def build():
    """Deterministic prior-week calls: one row per entry in HISTORY_PLAN."""
    calls = []
    for n, (name, hour, minute) in HISTORY_RESIDENTS.items():
        rid = fid(f"a00{n}")
        for k, (day, duration_s, mood) in enumerate(HISTORY_PLAN[n], start=1):
            d = WEEK_START + dt.timedelta(days=day)
            scheduled = dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=dt.UTC)
            started = scheduled + dt.timedelta(seconds=8 + (day * 7 + n * 3 + k) % 12)
            ended = started + dt.timedelta(seconds=duration_s)
            calls.append({
                "id": fid(f"e{n}{k:02d}"), "resident_id": rid,
                "data_source": C.DataSource.FAKE,
                "scheduled_at": iso(scheduled), "started_at": iso(started),
                "ended_at": iso(ended), "status": C.CallStatus.COMPLETED,
                "end_reason": C.EndReason.GOODBYE, "duration_s": duration_s,
                "summary": SUMMARIES[n], "mood": mood,
                "created_at": iso(dt.datetime(d.year, d.month, d.day, 8, 0, tzinfo=dt.UTC))})
    return {"calls": calls}


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(pathlib.Path(__file__).parent / "fixtures_history"))
    out = pathlib.Path(p.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    tables = build()
    for name, rows in tables.items():
        (out / f"{name}.json").write_text(json.dumps(rows, indent=1) + "\n")
    total_s = sum(c["duration_s"] for c in tables["calls"])
    print(f"{len(tables['calls'])} prior-week calls, {total_s / 60:.1f} min -> {out}")


if __name__ == "__main__":
    main()
