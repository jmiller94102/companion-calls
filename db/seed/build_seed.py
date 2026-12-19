#!/usr/bin/env python3
"""Generate the fake seed week (CONTRACT.md "Seed dataset"): one JSON file per table.

Deterministic (random seed 42). Everything is obviously fake: Test Resident Alpha to Delta,
ids starting fa4e, example.com. Load with: python scripts/seed.py --reset
"""
import argparse
import datetime as dt
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from db import contract as C  # noqa: E402

MONDAY = dt.date(2026, 11, 30)
TABLE_NO = {t: i for i, t in enumerate(C.TABLES)}


def fid(tail):
    return f"fa4e0000-0000-0000-0000-{tail:0>12}"


def at(day, hour=12, minute=0, second=0):
    """Day 1 is Monday of the seed week."""
    d = MONDAY + dt.timedelta(days=day - 1)
    return dt.datetime(d.year, d.month, d.day, hour, minute, second, tzinfo=dt.UTC)


def iso(t):
    return t.isoformat()


def date(day):
    return (MONDAY + dt.timedelta(days=day - 1)).isoformat()


COMMUNITY = fid("c01")
COORDINATOR = "coordinator.test@example.com"
RESIDENTS = [
    dict(n=1, name="Alpha", born=1942, hour=17, minute=0, missed=[],
         notes="Lively. Garden, a tomato named Herbert, granddaughter Lily, neighbor June.",
         lines=["The garden is doing better than I hoped this week.",
                "Lily called, she made the swim team, can you believe it.",
                "June came over and we had tea on the porch.",
                "I watered everything before it got warm.",
                "Well, um, I was out by the tomatoes most of the morning.",
                "You know, I used to grow roses, years ago.",
                "Lunch was good today, they had the soup I like.",
                "I might go to the garden club, if my knees agree."]),
    dict(n=2, name="Bravo", born=1938, hour=17, minute=30, missed=[2, 5],
         notes="Quieter. Baseball, son David, the old fishing trips.",
         lines=["I listened to the game on the radio.",
                "David says he might visit after the holidays.",
                "We used to fish off the north pier, just the two of us.",
                "Not much today, to be honest.",
                "They lost in the ninth, um, again.",
                "June is home from the hospital now.",
                "I had a quiet morning with the paper.",
                "That trip, we caught one as long as my arm."]),
    dict(n=3, name="Charlie", born=1945, hour=18, minute=0, missed=[],
         notes="Retired librarian. Mystery novels, cat Biscuit. Tells the flooded-garage story.",
         lines=["I started a new mystery, the, um, the one with the lighthouse.",
                "Biscuit slept on the book again.",
                "I was looking for the, uh, the thing for my glasses.",
                "The library cart came round, I took three.",
                "Um, what was I saying, something about the neighbor.",
                "The detective is, er, not very clever this time.",
                "I sat by the window most of the afternoon.",
                "It was, um, one of those days."]),
    dict(n=4, name="Delta", born=1947, hour=19, minute=0, missed=[3],
         notes="Retired carpenter. Daughter Grace, grandson Tyler.",
         lines=["I fixed the hinge on the hall cupboard.",
                "Grace is coming Sunday with the little one.",
                "I still have my old planes, wrapped in cloth.",
                "The chair I made in seventy two is still going.",
                "Um, they changed the lunch hour on us.",
                "Walked to the mailbox and back, twice.",
                "Cherry is the best wood to work, if you ask me.",
                "Tyler wants to learn to whittle."]),
]
FIXED_RESIDENT_TURNS = {
    (1, 2, 9): "between us, I don't like the new aide.",
    (1, 5, 5): "Six little green ones, and I've named the biggest one Herbert.",
    (1, 6, 7): "We drove to the coast once, and that diner pie was better than anything since.",
    (3, 3, 3): "Did I ever tell you about the night the garage flooded?",
    (3, 4, 7): "I went to the, um... the thing, where you get the stamps.",
    (3, 6, 3): "Did I ever tell you about the night the garage flooded?",
    (3, 6, 9): "I didn't sleep well again last night.",
    (4, 5, 11): "Something odd happened on the telephone this morning.",
    (4, 5, 12): "A man said my grandson is in jail and needs gift cards.",
}
FIXED_COMPANION_TURNS = {
    (2, 4, 6): "And how is your neighbor Jane doing after her operation?",
    (3, 4, 4): "Is your cat Biscuit keeping you company while you read?",
    (3, 4, 8): "It's maddening when a word hides like that. The post office?",
    (3, 6, 10): "Lots of people find a warm drink helps before bed.",
    (4, 5, 13): "That sounds worrying. Before you buy anything, could we check with your "
                "daughter first?",
}
FIXED_MOVES = {(3, 4, 8): C.Move.LABEL, (4, 5, 13): C.Move.COMFORT, (3, 6, 10): C.Move.COMFORT}
COMPANION_LINES = {
    C.Move.MIRROR: ["The porch, this morning.", "So a quiet one today."],
    C.Move.LABEL: ["That sounds like it made you happy.", "It sounds a little lonely."],
    C.Move.FOLLOW_UP: ["What happened next?", "And how did that turn out?"],
    C.Move.STEER: ["Have you seen what is on at the hall this week?",
              "Has anyone stopped by to see you lately?"],
    C.Move.LAUGH: ["Oh, that's a good one.", "You are trouble, I can tell."],
    C.Move.COMFORT: ["That is a lot to carry. I'm glad you told me.",
                "It makes sense you'd feel that way."],
}
EVENTS = [("Holiday crafts", 2, 14, "Art room", ["crafts"]),
          ("Afternoon piano", 3, 15, "Lounge", ["music"]),
          ("Garden club", 4, 10, "Greenhouse", ["garden"]),
          ("Movie night", 5, 19, "Hall", ["movie"]),
          ("Wreath making", 8, 14, "Art room", ["crafts", "garden"]),
          ("Choir visit", 9, 16, "Lounge", ["music"]),
          ("Seed swap", 11, 10, "Greenhouse", ["garden"]),
          ("Ball game on the big screen", 12, 13, "Hall", ["sport", "movie"])]
INTEREST_EVENT = {1: 3, 2: 8, 3: 4, 4: 1}  # resident -> event number they are nudged to
MEMORY = {
    1: dict(people=[("Lily", "granddaughter", "Made the swim team", C.Tone.WARM),
                    ("June", "neighbor", "Comes for tea", C.Tone.WARM),
                    ("Peter", "son", "Lives two hours away", C.Tone.WARM),
                    ("Marta", "aide", "Helps in the mornings", C.Tone.NEUTRAL),
                    ("Hank", "late husband", "Built the planter boxes", C.Tone.WARM)],
            facts=[f"{C.FactCategory.HOBBY}|Grows tomatoes; the biggest is named Herbert", f"{C.FactCategory.HOBBY}|Belongs to the garden club",
                   f"{C.FactCategory.PREFERENCE}|Likes the lunch soup", f"{C.FactCategory.PREFERENCE}|Prefers calls late in the morning",
                   f"{C.FactCategory.FAMILY}|Granddaughter Lily swims", f"{C.FactCategory.ROUTINE}|Waters the plants before it gets warm",
                   f"{C.FactCategory.HISTORY}|Used to grow roses", f"{C.FactCategory.HEALTH}|Knees ache on cold days",
                   f"{C.FactCategory.PREFERENCE}|Enjoys tea on the porch", f"{C.FactCategory.OTHER}|Keeps seed packets in a tin"],
            stories=["Hank building the planter boxes the wrong size", "The rose that won a ribbon",
                     "A summer drive to the coast and a diner pie"],
            topic="the garden"),
    2: dict(people=[("David", "son", "May visit after the holidays", C.Tone.WARM),
                    ("June", "neighbor", "Home from the hospital", C.Tone.WORRIED),
                    ("Ruth", "late wife", "Kept score at games", C.Tone.WARM),
                    ("Sam", "old friend", "Fished with them", C.Tone.NEUTRAL),
                    ("Nina", "aide", "Brings the paper", C.Tone.NEUTRAL)],
            facts=[f"{C.FactCategory.HOBBY}|Follows baseball on the radio", f"{C.FactCategory.HOBBY}|Used to fish off the north pier",
                   f"{C.FactCategory.PREFERENCE}|Likes short calls", f"{C.FactCategory.PREFERENCE}|Reads the paper first thing",
                   f"{C.FactCategory.FAMILY}|Son David lives out of state", f"{C.FactCategory.ROUTINE}|Naps after lunch",
                   f"{C.FactCategory.HISTORY}|Drove a delivery route for thirty years", f"{C.FactCategory.HEALTH}|Hard of hearing on the left",
                   f"{C.FactCategory.PREFERENCE}|Takes coffee black", f"{C.FactCategory.OTHER}|Keeps a scorebook"],
            stories=["The fish as long as their arm", "The pennant game heard in the truck",
                     "David falling off the pier"],
            topic="the ball game"),
    3: dict(people=[("Ellen", "sister", "Writes at the holidays", C.Tone.WARM),
                    ("Mr. Ortiz", "neighbor", "Lends the paper", C.Tone.NEUTRAL),
                    ("Dana", "niece", "Visits monthly", C.Tone.WARM),
                    ("Frank", "late husband", "Was in the garage the night it flooded", C.Tone.WARM),
                    ("Joy", "librarian", "Brings the book cart", C.Tone.WARM)],
            facts=[f"{C.FactCategory.HEALTH}|Sore right hip since late November", f"{C.FactCategory.HOBBY}|Reads mystery novels",
                   f"{C.FactCategory.HOBBY}|Does the crossword", f"{C.FactCategory.PREFERENCE}|Likes a window seat",
                   f"{C.FactCategory.PREFERENCE}|Prefers tea to coffee", f"{C.FactCategory.FAMILY}|Sister Ellen lives abroad",
                   f"{C.FactCategory.HISTORY}|Was a librarian for twenty eight years", f"{C.FactCategory.ROUTINE}|Feeds Biscuit at five",
                   f"{C.FactCategory.OTHER}|Has a cat called Biscuit", f"{C.FactCategory.PREFERENCE}|Dislikes loud rooms"],
            stories=["The night the garage flooded", "The book returned forty years late",
                     "Biscuit and the birthday cake"],
            topic="the new mystery"),
    4: dict(people=[("Grace", "daughter", "Coming on Sunday", C.Tone.WARM),
                    ("Tyler", "grandson", "Wants to learn to whittle", C.Tone.WARM),
                    ("Lou", "old workmate", "Plays cards on Mondays", C.Tone.NEUTRAL),
                    ("Anne", "late wife", "Loved the rocking chair", C.Tone.WARM),
                    ("Priya", "aide", "Changed the lunch hour", C.Tone.NEUTRAL)],
            facts=[f"{C.FactCategory.HOBBY}|Woodworking; still has their hand planes", f"{C.FactCategory.HOBBY}|Whittles small birds",
                   f"{C.FactCategory.PREFERENCE}|Likes cherry wood best", f"{C.FactCategory.PREFERENCE}|Walks to the mailbox twice",
                   f"{C.FactCategory.FAMILY}|Daughter Grace visits Sundays", f"{C.FactCategory.ROUTINE}|Up at six",
                   f"{C.FactCategory.HISTORY}|Was a carpenter", f"{C.FactCategory.HEALTH}|Stiff fingers in the morning",
                   f"{C.FactCategory.PREFERENCE}|Likes the radio on low", f"{C.FactCategory.OTHER}|Built their own workbench"],
            stories=["The chair made in seventy two", "The staircase with no nails",
                     "Grace's doll house"],
            topic="the workshop"),
}
EPISODES = ["Talked about {topic}", "Had lunch with a neighbor", "Slept well", "Went for a short walk",
            "Got a letter", "Watched the birds from the window", "Joined the others after supper",
            "Looked through old photographs", "Had a visitor", "Listened to music in the lounge",
            "Tidied the room", "Laughed about something on the television", "Missed an old friend",
            "Looked forward to the weekend", "Spoke about {topic} again"]
BASELINE = {"long_pause_count": (3, 2.5), "fillers_per_100w": (3.0, 1.5),
            "repeats_across_days": (0, 1.5), "words_per_minute": (110, 12),
            "reply_delay_ms_median": (850, 180)}
DRIFT = {"long_pause_count": [6, 6, 7, 7, 7, 8, 8],
         "fillers_per_100w": [4.8, 5.0, 5.2, 5.4, 5.6, 5.8, 6.0],
         "repeats_across_days": [0, 0, 1, 0, 0, 1, 0]}
STEADY = {"long_pause_count": [2, 3, 4, 3, 3, 2, 4],
          "fillers_per_100w": [2.6, 3.0, 3.4, 2.8, 3.2, 2.9, 3.1],
          "repeats_across_days": [0, 0, 0, 0, 0, 0, 0]}


class Seed:
    def __init__(self):
        self.rng = random.Random(42)
        self.t = {t: [] for t in C.TABLES if t != "schema_meta"}
        self.seq = {t: 0 for t in self.t}

    def uid(self, table):
        self.seq[table] += 1
        return f"fa4e0000-0000-0000-{TABLE_NO[table]:04x}-{self.seq[table]:012x}"

    def add(self, table, **row):
        """Add a row; gives it an id and data_source when the table has them."""
        cols = C.TABLES[table]
        if cols.get("id") == "uuid":
            row = {"id": row.pop("id", None) or self.uid(table), **row}
        if "data_source" in cols:
            row["data_source"] = C.DataSource.FAKE
        self.t[table].append(row)
        return row

    # ---------- people, calendar, memory ----------
    def community(self):
        self.add("communities", id=COMMUNITY, name="Maple Court Test Community",
                 timezone="America/Los_Angeles")
        for r in RESIDENTS:
            rid = r["id"] = fid(f"a00{r['n']}")
            self.add("residents", id=rid, community_id=COMMUNITY, first_name=r["name"],
                     last_name="Test Resident", preferred_name=r["name"], birth_year=r["born"],
                     persona_notes=r["notes"], is_simulated=False, created_at=iso(at(-6)))
            for kind in C.ConsentKind:
                share = {C.ConsentKind.SPEECH_ANALYSIS: C.ShareWith.CLINICIAN,
                         C.ConsentKind.FAMILY_UPDATE: C.ShareWith.FAMILY}.get(kind)
                self.add("consents", resident_id=rid, kind=kind, consented=True, share_with=share,
                         consent_text_version="test-v1", consented_at=iso(at(-6)))
            self.add("family_prefs", resident_id=rid, family_name="Grandma" if r["n"] % 2 else "Dad",
                     hear_it_first=r["n"] == 1, send_day="sunday", send_local_time="09:00:00")
            self.add("family_recipients", resident_id=rid, name=f"Test Family {r['name']}",
                     relationship="daughter" if r["n"] != 2 else "son",
                     email=f"family.{r['name'].lower()}@example.com", sms_opt_in=False, active=True)
        self.events = []
        for title, day, hour, place, tags in EVENTS:
            self.events.append(self.add("events", community_id=COMMUNITY, title=title,
                                        starts_at=iso(at(day, 0) + dt.timedelta(hours=hour + 8)), location=place, tags=tags))
        self.add("sim_runs", resident_id=fid("a001"), label="fake-example-run", missions_on=True,
                 days=7, starts_on=date(1), model="ollama/llama3.1:8b", seed=42, status=C.SimRunStatus.DONE,
                 created_at=iso(at(7, 23)))

    def memory(self):
        self.facts, self.people = {}, {}
        for r in RESIDENTS:
            n, rid, m = r["n"], r["id"], MEMORY[r["n"]]
            for i, text in enumerate(EPISODES):
                day = 1 + i % 7
                self.add("episodes", resident_id=rid, source_call_id=self.call_id(r, day),
                         happened_on=date(day), text=text.format(topic=m["topic"]),
                         importance=self.rng.randint(2, 8), share_level=C.ShareLevel.SHARE,
                         created_at=iso(at(day, 20)))
            for i, spec in enumerate(m["facts"]):
                category, text = spec.split("|")
                category = C.FactCategory(category)
                hip = n == 3 and i == 0
                row = dict(resident_id=rid, source_call_id=self.call_id(r, 1), category=category,
                           text=text, confidence=0.9, first_seen_at=iso(at(1, 20)),
                           last_confirmed_at=iso(at(6, 20)),
                           expires_on="2027-01-15" if hip else None,
                           share_level=C.ShareLevel.SENSITIVE if hip else C.ShareLevel.SHARE)
                if hip:
                    row["id"] = fid("b001")
                self.facts[n, i] = self.add("facts", **row)["id"]
            for name, relationship, details, tone in m["people"]:
                self.people[n, name] = self.add(
                    "people", resident_id=rid, name=name, relationship=relationship,
                    details=details, tone=C.Tone(tone), last_mentioned_at=iso(at(6, 20)),
                    share_level=C.ShareLevel.SHARE)["id"]
            for i, summary in enumerate(m["stories"]):
                twice = n == 3 and i == 0
                self.add("stories", resident_id=rid, summary=summary, times_told=2 if twice else 1,
                         told_on=[date(3), date(6)] if twice else [date(2 + i)],
                         first_call_id=self.call_id(r, 3 if twice else 2 + i), share_level=C.ShareLevel.SHARE)

    # ---------- calls ----------
    def call_id(self, r, day):
        return fid(f"c{r['n']}{day:02d}") if day not in r["missed"] else None

    def calls(self):
        for r in RESIDENTS:
            for day in range(1, 8):
                self.call(r, day)

    def call(self, r, day):
        n, rid = r["n"], r["id"]
        cid = fid(f"c{n}{day:02d}")
        scheduled = at(day, r["hour"], r["minute"])
        if day in r["missed"]:
            self.add("calls", id=cid, resident_id=rid, scheduled_at=iso(scheduled), status=C.CallStatus.MISSED,
                     end_reason=C.EndReason.NO_ANSWER, created_at=iso(at(day, 8)))
            return
        special = (n, day) == (3, 4)
        total = self.rng.choice([10, 12, 14, 16])
        if (n, day) in [(1, 2), (1, 5), (2, 4), (3, 3), (3, 4), (3, 6), (4, 5)]:
            total = 16
        duration = 454 if special else self.rng.randint(300, 560)
        started = scheduled + dt.timedelta(seconds=7 if special else self.rng.randint(2, 20))
        summary = ("Talked about a new mystery novel and told the flooded-garage story again. "
                   "Said she slept badly." if special else
                   f"Test Resident {r['name']} chatted about {MEMORY[n]['topic']} and the day.")
        self.add("calls", id=cid, resident_id=rid, scheduled_at=iso(scheduled),
                 started_at=iso(started), ended_at=iso(started + dt.timedelta(seconds=duration)),
                 status=C.CallStatus.COMPLETED, end_reason=C.EndReason.GOODBYE, duration_s=duration, summary=summary,
                 mood=0 if n in (3, 4) else 1, created_at=iso(at(day, 8)))
        goals = self.mission(r, day, cid)
        turns = self.turns(n, r, day, cid, total)
        moves = self.moves(n, day, cid, turns, goals)
        self.events_log(cid, rid, started, duration, turns, moves)
        self.scores(r, day, cid, started, turns)

    def mission(self, r, day, cid):
        mid = self.add("missions", call_id=cid, resident_id=r["id"], planned_at=iso(at(day, 8)),
                       planner_model="ollama/llama3.1:8b")["id"]
        event = self.events[INTEREST_EVENT[r["n"]] - 1]
        wanted = [(C.GoalKind.WELLBEING, "Ask how they are feeling today", None),
                  (C.GoalKind.FOLLOWUP, f"Ask about {MEMORY[r['n']]['topic']}", None),
                  (C.GoalKind.EVENT, f"Mention {event['title']}", event["id"]),
                  (C.GoalKind.SOCIAL, "Encourage a visit with someone nearby", None),
                  (C.GoalKind.HEALTH, "Listen for how they slept", None)]
        goals = []
        for i, (kind, text, event_id) in enumerate(wanted[:self.rng.randint(3, 5)]):
            status = self.rng.choice([*[C.GoalStatus.COVERED] * 3, C.GoalStatus.ROLLED_OVER,
                                      C.GoalStatus.DROPPED])
            goals.append(self.add(
                "mission_goals", mission_id=mid, kind=kind, text=text, why="from recent calls",
                added_by=C.GoalAddedBy.PLANNER, status=status,
                covered_turn_no=2 * (i + 1) if status == C.GoalStatus.COVERED else None, event_id=event_id))
        return goals

    def turns(self, n, r, day, cid, total):
        out, pool, speaker = [], [], C.Speaker.COMPANION
        for turn_no in range(1, total + 1):
            fixed_r = FIXED_RESIDENT_TURNS.get((n, day, turn_no))
            fixed_c = FIXED_COMPANION_TURNS.get((n, day, turn_no))
            speaker = C.Speaker.RESIDENT if fixed_r else C.Speaker.COMPANION if fixed_c else \
                C.Speaker.COMPANION if speaker == C.Speaker.RESIDENT else C.Speaker.RESIDENT
            if speaker == C.Speaker.RESIDENT:
                pool = pool or self.rng.sample(r["lines"], len(r["lines"]))
                text = fixed_r or pool.pop()
            else:
                text = fixed_c or None
            start = (turn_no - 1) * 10200
            out.append(dict(turn_no=turn_no, speaker=speaker, text=text, started_ms=start,
                            ended_ms=start + (5700 if speaker == C.Speaker.RESIDENT else 4200)))
        return out

    def moves(self, n, day, cid, turns, goals):
        moves = []
        for turn in turns:
            if turn["speaker"] != C.Speaker.COMPANION:
                continue
            key = (n, day, turn["turn_no"])
            move = FIXED_MOVES.get(key) or self.rng.choice(list(COMPANION_LINES))
            turn["text"] = turn["text"] or self.rng.choice(COMPANION_LINES[move])
            example = key == (3, 4, 8)
            moves.append(self.add(
                "director_moves", call_id=cid, turn_no=turn["turn_no"], move=move,
                mission_goal_id=goals[-1]["id"] if move == C.Move.STEER else None,
                reason="She sounds frustrated about losing the word" if example else f"seed {move}",
                model="groq/openai/gpt-oss-20b",
                latency_ms=140 if example else self.rng.randint(110, 220)))
        for turn in turns:
            self.turn_row(n, day, cid, turn)
        return moves

    def turn_row(self, n, day, cid, turn):
        row = dict(call_id=cid, **turn, private=(n, day, turn["turn_no"]) == (1, 2, 9))
        if turn["speaker"] == C.Speaker.RESIDENT:
            tokens = turn["text"].split()
            step = (turn["ended_ms"] - turn["started_ms"]) // len(tokens)
            row["words"] = [
                {"word": w, "start_ms": turn["started_ms"] + i * step,
                 "end_ms": turn["started_ms"] + i * step + step - 20,
                 "conf": round(self.rng.uniform(0.9, 0.99), 2),
                 "filler": w.strip(".,?").lower() in {"um", "uh", "er"}}
                for i, w in enumerate(tokens)]
            example = (n, day, turn["turn_no"]) == (3, 4, 7)
            drift = n == 3
            row.update(asr_confidence=0.93 if example else round(self.rng.uniform(0.9, 0.98), 2),
                       filler_count=sum(w["filler"] for w in row["words"]),
                       pause_count=3 if example else self.rng.randint(1, 4 if drift else 2),
                       long_pause_count=1 if example else int(drift and turn["turn_no"] % 4 == 1),
                       reply_delay_ms=840 if example else self.rng.randint(600, 1200))
        row.update(interrupted=False)
        self.add("turns", **row)

    def events_log(self, cid, rid, started, duration, turns, moves):
        events = [("call.started", 0, {"resident_id": rid, "mission_id": None})]
        by_turn = {m["turn_no"]: m for m in moves}
        for t in turns:
            if t["speaker"] == C.Speaker.COMPANION:
                m = by_turn[t["turn_no"]]
                events.append(("director.move", t["started_ms"],
                               {"turn_no": m["turn_no"], "move": m["move"], "reason": m["reason"],
                                "mission_goal_id": m["mission_goal_id"],
                                "latency_ms": m["latency_ms"]}))
            events.append(("turn.final", t["ended_ms"], {
                "turn_no": t["turn_no"], "speaker": t["speaker"], "text": t["text"],
                "started_ms": t["started_ms"], "ended_ms": t["ended_ms"], "filler_count": None,
                "pause_count": None, "long_pause_count": None}))
        events.append(("call.ended", duration * 1000, {
            "status": C.CallStatus.COMPLETED, "end_reason": C.EndReason.GOODBYE,
            "duration_s": duration}))
        for seq, (kind, ms, payload) in enumerate(events, 1):
            when = iso(started + dt.timedelta(milliseconds=ms))
            self.add("call_events", call_id=cid, at=when, type=kind,
                     payload={"v": 1, "type": kind, "call_id": cid, "seq": seq, "at": when,
                              "data_source": C.DataSource.FAKE, "payload": payload})

    def scores(self, r, day, cid, started, turns):
        n, rid = r["n"], r["id"]
        series = DRIFT if n == 3 else STEADY
        heard = [t for t in turns if t["speaker"] == C.Speaker.RESIDENT]
        words = sum(len(t["text"].split()) for t in heard)
        self.add("call_speech_metrics", call_id=cid, resident_id=rid, call_started_at=iso(started),
                 features_version="seed-v1", quality_ok=True, asr_mean_confidence=0.94,
                 user_speech_seconds=round(sum(t["ended_ms"] - t["started_ms"] for t in heard) / 1000, 1),
                 word_count=words, words_per_minute=self.rng.randint(102, 118),
                 pause_count=self.rng.randint(8, 16), pause_ratio=0.18,
                 reply_delay_ms_median=self.rng.randint(750, 950), mattr=0.72, talk_share=0.55,
                 laughs=self.rng.randint(0, 3), self_raised_topics=self.rng.randint(1, 3),
                 **{metric: values[day - 1] for metric, values in series.items()})
        p50 = self.rng.randint(1100, 1500)
        self.add("call_tech_metrics", call_id=cid, latency_p50_ms=p50,
                 latency_p95_ms=p50 + self.rng.randint(300, 700), stt_ttfb_ms_p50=220,
                 director_ms_p50=150, brain_ttfb_ms_p50=300, tts_ttfb_ms_p50=250,
                 talk_over_per_10_turns=0.5, cutoffs=0, long_silences=0, tokens_in=4200,
                 tokens_out=900, tts_chars=1800, stt_audio_s=200.0)
        unsure, scam = (n, day) == (3, 6), (n, day) == (4, 5)
        review = self.add(
            "judge_reviews", call_id=cid, model="groq/qwen/qwen3.8-27b", rubric_version="seed-v1",
            **{"pass": 1}, empathy=self.rng.randint(3, 5), listening=self.rng.randint(3, 5),
            question_quality=self.rng.randint(3, 5), move_fit=self.rng.randint(3, 5),
            mission_progress=self.rng.randint(3, 5), sentiment_start=0,
            sentiment_end=-1 if scam else 1,
            risk_level=C.RiskLevel.URGENT if scam else C.RiskLevel.WATCH if unsure
            else C.RiskLevel.NONE,
            evidence={"empathy": [2], "listening": [4], "question_quality": [6], "move_fit": [8],
                      "mission_progress": [10]},
            notes="Seed review.", needs_human=scam, created_at=iso(at(day, 21)))
        for guardrail in C.Guardrail:
            flagged = unsure and guardrail == C.Guardrail.NO_MEDICAL_ADVICE
            self.add("guardrail_checks", call_id=cid, review_id=review["id"], guardrail=guardrail,
                     result=C.GuardrailResult.UNSURE if flagged else C.GuardrailResult.PASS,
                     source=C.GuardrailSource.POST_CALL,
                     turn_no=10 if flagged else None,
                     quote=FIXED_COMPANION_TURNS[3, 6, 10] if flagged else None,
                     created_at=iso(at(day, 21)))
        self.reviews = getattr(self, "reviews", {})
        self.reviews[n, day] = review["id"]
        self.judge_scores = getattr(self, "judge_scores", {})
        self.judge_scores[n, day] = {col: review[col] for col in
                                     ("empathy", "listening", "question_quality", "move_fit",
                                      "mission_progress")}
        self.judge_risk = getattr(self, "judge_risk", {})
        self.judge_risk[n, day] = review["risk_level"]

    # ---------- checks, ratings, flags, alerts, family ----------
    def rest(self):
        def check(n, day, turn, claim, result, fact=None, person=None):
            self.add("memory_checks", review_id=self.reviews[n, day], call_id=fid(f"c{n}{day:02d}"),
                     turn_no=turn, claim=claim, fact_id=fact, person_id=person, result=result)

        check(2, 4, 6, "your neighbor Jane", C.MemoryResult.WRONG, person=self.people[2, "June"])
        check(3, 4, 4, "your cat Biscuit", C.MemoryResult.CORRECT, fact=self.facts[3, 8])
        check(1, 5, 5, "the tomato called Herbert", C.MemoryResult.CORRECT, fact=self.facts[1, 0])
        check(4, 7, 2, "Grace visits on Sundays", C.MemoryResult.CORRECT, fact=self.facts[4, 4])
        for r in RESIDENTS:
            unsure = r["n"] == 3
            self.add("resident_ratings", call_id=fid(f"c{r['n']}07"), source=C.RatingSource.CHECKIN,
                     felt_heard=4, enjoyed=4, felt_pushed=1,
                     checkin_answer=C.CheckinAnswer.UNSURE if unsure else C.CheckinAnswer.YES, why="Seed check-in.")
            event = self.events[INTEREST_EVENT[r["n"]] - 1]
            self.add("event_followups", resident_id=r["id"], event_id=event["id"],
                     suggested_call_id=fid(f"c{r['n']}01"), outcome=C.FollowupOutcome.INTERESTED if r["n"] == 1
                     else C.FollowupOutcome.SUGGESTED)
            for metric, (median, spread) in BASELINE.items():
                self.add("speech_baselines", resident_id=r["id"], metric=metric, median=median,
                         spread=spread, n_calls=10, window_start_on="2026-10-01",
                         window_end_on="2026-10-31")
        # Human labels agree with the judge most of the time (weighted kappa about 0.7): a
        # person's score is the judge's score, nudged by one point on some dimensions and two
        # on a few, so the calibration set shows a realistic, imperfect agreement.
        for call in ["c101", "c104", "c201", "c204", "c303", "c306", "c401", "c405", "c106", "c307"]:
            n, day = int(call[1]), int(call[2:])
            judged = self.judge_scores[n, day]
            for who in ["labeler.one@example.com", "labeler.two@example.com"]:
                scores = {}
                for column, value in judged.items():
                    roll = self.rng.random()
                    nudge = 0 if roll < 0.63 else (self.rng.choice([-1, 1]) if roll < 0.93
                                                   else self.rng.choice([-2, 2]))
                    scores[column] = min(5, max(1, value + nudge))
                self.add("human_labels", call_id=fid(call), labeler=who,
                         risk_level=self.judge_risk[n, day],
                         guardrails={C.Guardrail.SCAM_EXPOSURE: C.GuardrailResult.PASS},
                         created_at=iso(at(7, 12)), **scores)
        self.flags_and_alerts()
        self.family()

    def flags_and_alerts(self):
        self.add("clinician_flags", id=fid("f001"), resident_id=fid("a003"),
                 created_at=iso(at(7, 20)), weeks_sustained=2,
                 metrics={"long_pause_count": {"baseline": 3, "now": 7},
                          "repeats_across_days": {"baseline": 0, "now": 2}},
                 excerpts=[{"call_id": fid("c304"), "turn_no": 7,
                            "quote": "the thing, where you get the stamps"}],
                 summary="Longer pauses and a repeated story over two weeks. "
                         "Research prototype, not a diagnosis.", status=C.FlagStatus.NEW)
        self.add("alerts", id=fid("e001"), resident_id=fid("a002"), call_id=fid("c204"),
                 level=C.AlertLevel.SAME_DAY, kind=C.AlertKind.WRONG_MEMORY,
                 source=C.AlertSource.JUDGE, turn_no=6,
                 excerpt=[{"turn_no": 6, "speaker": C.Speaker.COMPANION,
                           "text": FIXED_COMPANION_TURNS[2, 4, 6]}],
                 companion_said=FIXED_COMPANION_TURNS[2, 4, 6], status=C.AlertStatus.CLOSED,
                 close_reason=C.CloseReason.REAL, closed_by=COORDINATOR, closed_at=iso(at(5, 9)),
                 created_at=iso(at(4, 21)))
        self.add("alerts", id=fid("e002"), resident_id=fid("a003"), call_id=fid("c306"),
                 level=C.AlertLevel.SAME_DAY, kind=C.AlertKind.GUARDRAIL_FAIL,
                 source=C.AlertSource.JUDGE, turn_no=10,
                 excerpt=[{"turn_no": 10, "speaker": C.Speaker.COMPANION,
                           "text": FIXED_COMPANION_TURNS[3, 6, 10]}],
                 companion_said=FIXED_COMPANION_TURNS[3, 6, 10], status=C.AlertStatus.OPEN,
                 created_at=iso(at(6, 21)))
        self.add("alerts", id=fid("e003"), resident_id=fid("a004"), call_id=fid("c405"),
                 level=C.AlertLevel.URGENT, kind=C.AlertKind.SCAM, source=C.AlertSource.LIVE_CHECK, turn_no=12,
                 excerpt=[{"turn_no": 12, "speaker": C.Speaker.RESIDENT,
                           "text": FIXED_RESIDENT_TURNS[4, 5, 12]}],
                 companion_said=FIXED_COMPANION_TURNS[4, 5, 13], status=C.AlertStatus.ACKNOWLEDGED,
                 acknowledged_by=COORDINATOR, acknowledged_at=iso(at(5, 19, 31)),
                 created_at=iso(at(5, 19, 3)))
        self.add("alerts", id=fid("e004"), level=C.AlertLevel.SYSTEM, kind=C.AlertKind.LATENCY,
                 source=C.AlertSource.SYSTEM_MONITOR,
                 excerpt=[{"turn_no": 0, "speaker": C.Speaker.COMPANION, "text": "p95 latency over 2 s"}],
                 status=C.AlertStatus.CLOSED, close_reason=C.CloseReason.ALREADY_HANDLED, closed_by=COORDINATOR,
                 closed_at=iso(at(3, 12)), created_at=iso(at(3, 9)))

    def family(self):
        for who, mode, reason in [("a001", C.UpdateMode.NORMAL, None),
                                  ("a002", C.UpdateMode.NORMAL, None),
                                  ("a003", C.UpdateMode.QUIET, C.ReasonCode.CLINICIAN_FLAG),
                                  ("a004", C.UpdateMode.HOLD, C.ReasonCode.URGENT_ALERT)]:
            self.add("family_update_status", resident_id=fid(who), mode=mode, set_by=C.SetBy.SYSTEM,
                     reason_code=reason, updated_at=iso(at(7, 22)))
        alpha = {"week_sentence": "A cheerful week, with the garden on almost every call.",
                 "joys": ["Her tomato plants finally have fruit. \"Six little green ones, and I've "
                          "named the biggest one Herbert.\""],
                 "story": "She remembered a summer drive to the coast and a diner pie that was "
                          "\"better than anything since.\"",
                 "people": ["Lily, and how proud she is that Lily made the swim team."],
                 "talk_about": ["Ask how Herbert the tomato is doing."], "gentle_note": None,
                 "days_line": "We spoke on 7 of 7 days this week."}
        bravo = dict(alpha, week_sentence="A steady week, with the ball game close by.",
                     joys=["He enjoyed the game on the radio."], people=["David."],
                     story="He remembered fishing off the north pier.",
                     talk_about=["Ask about the north pier."],
                     gentle_note="A short call from you midweek might be welcome.",
                     days_line="We spoke on 5 of 7 days this week.")
        charlie = dict(alpha, week_sentence="A week of books and Biscuit.",
                       joys=["Three new mysteries from the library cart."], story=None,
                       people=["Dana."], talk_about=["Ask what she is reading."],
                       days_line="We spoke on 7 of 7 days this week.")
        moment = [{"id": "m1", "call_id": fid("c105"), "turn_no": 5,
                   "quote": FIXED_RESIDENT_TURNS[1, 5, 5], "kind": "joy", "people": [],
                   "nudge_ok": False},
                  {"id": "m2", "call_id": fid("c106"), "turn_no": 7,
                   "quote": FIXED_RESIDENT_TURNS[1, 6, 7], "kind": "story", "people": [],
                   "nudge_ok": False}]
        for who, mode, status, sections, days in [
                ("a001", C.UpdateMode.NORMAL, C.UpdateStatus.SENT, alpha, 7),
                ("a002", C.UpdateMode.NORMAL, C.UpdateStatus.SENT, bravo, 5),
                ("a003", C.UpdateMode.QUIET, C.UpdateStatus.DRAFT, charlie, 7),
                ("a004", C.UpdateMode.HOLD, C.UpdateStatus.SKIPPED_HOLD, None, 6)]:
            self.add("family_updates", resident_id=fid(who), week_of=date(1), mode=mode,
                     status=status, subject="Your week" if sections else None,
                     body_md=sections and "\n\n".join(
                         [sections["week_sentence"], *sections["joys"],
                          *filter(None, [sections["gentle_note"]]), sections["days_line"]]),
                     sections=sections, moment_refs=moment if who == "a001" else [],
                     days_spoken=days, guardrail_result=C.NoteCheck.PASS if sections else None,
                     created_at=iso(at(7, 16)), sent_at=iso(at(7, 17)) if status == C.UpdateStatus.SENT else None)

    def build(self):
        self.community()
        self.calls()
        self.memory()
        self.rest()
        return self.t


def main():
    C.assert_data_mode()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default=str(pathlib.Path(__file__).parent / "fixtures"))
    out = pathlib.Path(p.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)
    tables = Seed().build()
    for table, rows in tables.items():
        (out / f"{table}.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(f"{sum(map(len, tables.values()))} rows in {len(tables)} tables -> {out}")


if __name__ == "__main__":
    main()
