"""The CRM-style views: the caseload overview (home) and one resident's account page, plus the
small visuals on the call review. Read only.

Every query takes the sources this mode may show (db.contract.readable_sources) and filters on
them, so a fake row never reaches a live page. Every number, warning and coordinate is worked
out here, in plain code: a warning only restates a row that already exists, and nothing is
scored, guessed or diagnosed."""
import datetime as dt
import re
import zoneinfo

from dashboard import family, panels, queries
from db import contract
from db.contract import (AlertLevel, CallStatus, CheckinAnswer, GoalKind, GoalStatus, Move,
                         RatingSource, Speaker, Tone, UpdateMode)

# What a call bubble looks like: its tone and words, from the call's own status.
TONE = {CallStatus.COMPLETED: "good", CallStatus.MISSED: "bad", CallStatus.DROPPED: "warn",
        CallStatus.ERROR: "warn", CallStatus.SCHEDULED: "idle", CallStatus.IN_PROGRESS: "idle"}
PENDING = (CallStatus.SCHEDULED, CallStatus.IN_PROGRESS)
FAILED = (CallStatus.MISSED, CallStatus.DROPPED, CallStatus.ERROR)
WEEK = dt.timedelta(days=7)
RECENT_DUE = 3  # "no recent activity": none of the last 3 due calls was answered
MAX_BUBBLE_S = 300


def words(value):
    return str(value).replace("_", " ")


def when(at, timezone):
    return at.astimezone(zoneinfo.ZoneInfo(timezone or "UTC")).strftime("%Y-%m-%d %H:%M")


def day(at, timezone):
    return at.astimezone(zoneinfo.ZoneInfo(timezone or "UTC")).strftime("%Y-%m-%d")


def resident_calls(conn, sources, resident_id):
    """One resident's calls, newest first."""
    return conn.execute(
        "select * from calls where data_source = any(%s) and resident_id = %s "
        "order by scheduled_at desc, id", [sources, resident_id]).fetchall()


def resident_flags(conn, sources, resident_id):
    """One resident's clinician flags of every status, only while her speech-analysis consent
    allows it (the same consent rule the needs-a-person list and the trends page use)."""
    return conn.execute(
        "select f.* from clinician_flags f where f.data_source = any(%s) "
        "and f.resident_id = %s and " + queries.CONSENTED + " order by f.created_at desc, f.id",
        [sources, resident_id]).fetchall()


def resident_consents(conn, sources, resident_id):
    """Her consent rows as plain chips: kind, whether it is granted now, and a plain state."""
    rows = conn.execute(
        "select c.kind, c.consented, c.withdrawn_at from consents c "
        "join residents r on r.id = c.resident_id "
        "where r.data_source = any(%s) and c.resident_id = %s order by c.kind",
        [sources, resident_id]).fetchall()
    out = []
    for row in rows:
        granted = bool(row["consented"]) and row["withdrawn_at"] is None
        state = "granted" if granted else ("withdrawn" if row["withdrawn_at"] else "not granted")
        out.append({"kind": row["kind"], "label": words(row["kind"]), "granted": granted,
                    "state": state})
    return out


def community(conn, sources, resident_id):
    row = conn.execute(
        "select m.name from residents r join communities m on m.id = r.community_id "
        "where r.data_source = any(%s) and r.id = %s", [sources, resident_id]).fetchone()
    return row["name"] if row else None


def bubbles(calls, timezone, width=260, height=40):
    """One dot per call, time left to right, radius from how long the call lasted (capped), and
    a tone from the call's status. None when there are no calls."""
    if not calls:
        return None
    ordered = sorted(calls, key=lambda c: (c["scheduled_at"], str(c["id"])))
    first, last = ordered[0]["scheduled_at"], ordered[-1]["scheduled_at"]
    span = (last - first).total_seconds()
    dots = []
    for c in ordered:
        share = 0.5 if not span else (c["scheduled_at"] - first).total_seconds() / span
        cx = round(14 + share * (width - 28), 1)
        seconds = min(max(c["duration_s"] or 0, 0), MAX_BUBBLE_S)
        r = round(3.2 + seconds / MAX_BUBBLE_S * 5.3, 1)
        status = c["status"]
        said = f"{when(c['scheduled_at'], timezone)} · {words(status)}"
        if c["duration_s"] is not None:
            said += f" · {c['duration_s'] // 60} min {c['duration_s'] % 60} s"
        dots.append({"cx": cx, "cy": round(height / 2, 1), "r": r,
                     "tone": TONE.get(status, "idle"), "label": said, "call_id": str(c["id"])})
    return {"width": width, "height": height, "dots": dots, "count": len(dots),
            "label": f"{len(dots)} call{'' if len(dots) == 1 else 's'}"}


def warnings_of(resident, calls, alerts, flags, hold, note, window_end):
    """Every warning a person should see about one resident, each restating one stored fact.
    None of these is a judgement: an alert, a flag, a hold, a missed call, or no answered call
    among the last three that were due."""
    tz = resident["timezone"]
    out = []
    for a in alerts:
        out.append({"kind": "alert", "tone": "red" if a["level"] == AlertLevel.URGENT else "amber",
                    "title": f"Alert: {words(a['kind'])}",
                    "detail": f"{words(a['level'])} · {words(a['status'])} · "
                              f"{when(a['created_at'], tz)}",
                    "href": f"/calls/{a['call_id']}" if a["call_id"]
                            else f"/residents/{resident['id']}#warnings",
                    "call_id": str(a["call_id"]) if a["call_id"] else None})
    for f in flags:
        out.append({"kind": "flag", "tone": "violet",
                    "title": "Changes in conversation",
                    "detail": "For a clinician to review. Research prototype, not a diagnosis.",
                    "href": f"/residents/{resident['id']}#changes", "call_id": None})
    if hold and hold["mode"] == UpdateMode.HOLD:
        reason = family.hold_reason(hold)
        out.append({"kind": "family-hold", "tone": "amber", "title": "Family update on hold",
                    "detail": reason["text"] if reason else
                    "No email goes to the family until a care coordinator has spoken with them.",
                    "href": "/family", "call_id": None})
    for c in calls:
        if c["status"] in FAILED and c["scheduled_at"] > window_end - WEEK \
                and c["scheduled_at"] <= window_end:
            out.append({"kind": "missed-call", "tone": "amber",
                        "title": f"Call {words(c['status'])}",
                        "detail": f"Scheduled {when(c['scheduled_at'], tz)}",
                        "href": f"/calls/{c['id']}", "call_id": str(c["id"])})
    due = [c for c in calls if c["status"] not in PENDING]
    recent = due[:RECENT_DUE]
    if len(recent) == RECENT_DUE and all(c["status"] != CallStatus.COMPLETED for c in recent):
        out.append({"kind": "no-activity", "tone": "amber", "title": "No recent activity",
                    "detail": f"None of the last {RECENT_DUE} due calls was answered.",
                    "href": f"/residents/{resident['id']}#calls", "call_id": None})
    return out


def _load(conn, sources):
    """Every source-filtered row the overview needs, read once."""
    residents = queries.residents(conn, sources)
    calls = queries.calls(conn, sources)
    alerts = queries.alerts(conn, sources)
    flags = queries.new_flags(conn, sources)
    answers = {c["resident_id"]: c["checkin_answer"] for c in queries.checkins(conn, sources)}
    notes = {n["resident_id"]: n for n in queries.family_notes(conn, sources)}
    holds = {h["resident_id"]: h for h in queries.family_holds(conn, sources)}
    window_end = max((c["scheduled_at"] for c in calls), default=None)
    return residents, calls, alerts, flags, answers, notes, holds, window_end


def resident_rows(conn, sources):
    """One entry per resident; every number is counted here, in code (the /residents page)."""
    residents, calls, alerts, flags, answers, notes, _, _ = _load(conn, sources)
    updates = {u["resident_id"]: u for u in queries.family_updates(conn, sources)}
    rows = []
    for r in residents:
        mine = [c for c in calls if c["resident_id"] == r["id"]]
        done = [c for c in mine if c["status"] == CallStatus.COMPLETED]
        due = len([c for c in mine if c["status"] not in PENDING])
        rows.append({
            "resident": r, "calls": mine, "answered": len(done), "due": due,
            "answered_pct": round(100 * len(done) / due) if due else 0,
            "mood": next((c["mood"] for c in done if c["mood"] is not None), None),
            "checkin": answers.get(r["id"]), "note": updates.get(r["id"]),
            "new_flags": len([f for f in flags if f["resident_id"] == r["id"]]),
            "open_alerts": len([a for a in alerts if a["resident_id"] == r["id"]])})
    return rows


def overview(conn, sources):
    """The home page: totals, each resident's warnings, and a bubble strip of their calls."""
    residents, calls, alerts, flags, answers, notes, holds, window_end = _load(conn, sources)
    rows = []
    totals = {"residents": len(residents), "answered": 0, "due": 0, "open_alerts": 0,
              "new_flags": 0, "warnings": 0}
    for r in residents:
        mine = [c for c in calls if c["resident_id"] == r["id"]]
        done = [c for c in mine if c["status"] == CallStatus.COMPLETED]
        due = [c for c in mine if c["status"] not in PENDING]
        mine_alerts = [a for a in alerts if a["resident_id"] == r["id"]]
        mine_flags = [f for f in flags if f["resident_id"] == r["id"]]
        found = warnings_of(r, mine, mine_alerts, mine_flags, holds.get(r["id"]),
                            notes.get(r["id"]), window_end) if window_end else []
        answered = len(done)
        rows.append({
            "resident": r, "name": " ".join(filter(None, [r["first_name"], r["last_name"]])),
            "calls": mine, "answered": answered, "due": len(due),
            "answered_pct": round(100 * answered / len(due)) if due else 0,
            "mood": next((c["mood"] for c in done if c["mood"] is not None), None),
            "checkin": answers.get(r["id"]), "note": notes.get(r["id"]),
            "new_flags": len(mine_flags), "open_alerts": len(mine_alerts),
            "family_mode": r["family_mode"], "warnings": found,
            "timeline": bubbles(mine, r["timezone"])})
        totals["answered"] += answered
        totals["due"] += len(due)
        totals["open_alerts"] += len(mine_alerts)
        totals["new_flags"] += len(mine_flags)
        totals["warnings"] += len(found)
    return {"rows": rows, "totals": totals}


def account(conn, sources, resident_id):
    """One resident's account page, or None when there is no such resident in this mode."""
    found = [r for r in queries.residents(conn, sources) if r["id"] == resident_id]
    if not found:
        return None
    r = found[0]
    tz = r["timezone"]
    calls = resident_calls(conn, sources, resident_id)
    alerts = [a for a in queries.alerts(conn, sources) if a["resident_id"] == resident_id]
    consented = resident_id in {s["id"] for s in queries.speech_consents(conn, sources)}
    flags = resident_flags(conn, sources, resident_id) if consented else []
    holds = {h["resident_id"]: h for h in queries.family_holds(conn, sources)}
    hold = holds.get(resident_id)
    note = next((n for n in queries.family_notes(conn, sources) if n["resident_id"] == resident_id),
                None)
    all_calls = queries.calls(conn, sources)
    window_end = max((c["scheduled_at"] for c in all_calls), default=None)
    found_warnings = warnings_of(r, calls, alerts, flags, hold, note, window_end) \
        if window_end else []
    trend_row = next((row for row in panels.resident_trends(conn, sources)
                      if row["resident"]["id"] == resident_id), None)
    by_call = models_for(conn, sources, resident_id=resident_id)
    checkins = {row["call_id"]: row for row in conn.execute(
        "select r.* from resident_ratings r join calls c on c.id = r.call_id "
        "where c.data_source = any(%s) and c.resident_id = %s and r.source = %s",
        [sources, resident_id, RatingSource.CHECKIN]).fetchall()}
    judged = {row["call_id"]: round(float(row["avg"]), 1) for row in conn.execute(
        "select j.call_id, (j.empathy + j.listening + j.question_quality + j.move_fit "
        "+ j.mission_progress) / 5.0 as avg from judge_reviews j join calls c on c.id = j.call_id "
        "where c.data_source = any(%s) and c.resident_id = %s and j.pass = 1 "
        "and j.empathy is not null and j.listening is not null and j.question_quality is not null "
        "and j.move_fit is not null and j.mission_progress is not null",
        [sources, resident_id]).fetchall()}
    shown_calls = [{"id": c["id"], "at": when(c["scheduled_at"], tz), "status": c["status"],
                    "status_words": words(c["status"]), "duration_s": c["duration_s"],
                    "mood": c["mood"], "summary": c["summary"], "data_source": c["data_source"],
                    "models_line": models_line(by_call.get(c["id"], {})),
                    "feedback_line": feedback_line(feedback_of(
                        c["mood"], checkins.get(c["id"]), judged.get(c["id"])))}
                   for c in calls]
    return {"account": {
        "resident": r, "name": " ".join(filter(None, [r["first_name"], r["last_name"]])),
        "community": community(conn, sources, resident_id),
        "consents": resident_consents(conn, sources, resident_id),
        "consented": consented, "calls": shown_calls, "alerts": alerts, "flags": flags,
        "hold": hold, "hold_reason": family.hold_reason(hold), "note": note,
        "family_mode": r["family_mode"], "warnings": found_warnings,
        "timeline": bubbles(calls, tz, width=640, height=64),
        "trends": trend_row}}


# The timeline's colours: speaker tracks, the companion's stored director moves and the judge's
# stored start and end sentiment. Every label and colour is chosen here, in code, from the
# contract's own enums and the stored values; nothing is scored or guessed.
MOVE_LABELS = {Move.MIRROR: "Mirror", Move.LABEL: "Label", Move.FOLLOW_UP: "Follow up",
               Move.STEER: "Steer", Move.LAUGH: "Laugh", Move.COMFORT: "Comfort"}
MOVE_TONES = {Move.MIRROR: "violet", Move.LABEL: "blue", Move.FOLLOW_UP: "cyan",
              Move.STEER: "amber", Move.LAUGH: "pink", Move.COMFORT: "green"}
MOVE_HEX = {Move.MIRROR: "#7c3aed", Move.LABEL: "#2563eb", Move.FOLLOW_UP: "#0891b2",
            Move.STEER: "#d97706", Move.LAUGH: "#db2777", Move.COMFORT: "#16a34a"}
SPEAKER_LABELS = {Speaker.RESIDENT: "Resident", Speaker.COMPANION: "Companion"}
SPEAKER_TONES = {Speaker.RESIDENT: "indigo", Speaker.COMPANION: "teal"}
SENTIMENT_LABELS = {-2: "very negative", -1: Tone.NEGATIVE, 0: Tone.NEUTRAL, 1: "positive",
                    2: "very positive"}
SENTIMENT_TONES = {-2: "red", -1: "amber", 0: "grey", 1: "green", 2: "deep-green"}

# Chapter topics: a short plain-code keyword list matched to each turn's own words, so a
# chapter strip reads like a table of contents (Family, Weather, Food, ...). It is a reading
# aid, not a finding: every label is 1 to 3 words and unmatched turns read Small talk. The
# words carry a leading space so they match whole words only (low text is space-padded).
SMALL_TALK = "Small talk"
TOPICS = (
    ("Phone call", (" gift card", " gift cards", " in jail", " telephone", " phone")),
    ("Family", (" grandson", " granddaughter", " grandchild", " daughter", " son", " sister",
                " brother", " niece", " nephew", " family", " mother", " father", " aunt",
                " uncle", " wife", " husband", " little one", " holidays")),
    ("Pets", (" cat", " dog", " pet", " puppy", " kitten")),
    ("Garden", (" garden", " tomato", " tomatoes", " rose", " roses", " watered", " plant",
                " plants", " flower", " flowers", " lawn", " weeds")),
    ("Health", (" hospital", " operation", " surgery", " knee", " knees", " glasses", " doctor",
                " medicine", " nurse", " aide", " pain", " ache", " checkup")),
    ("Visitors", (" visitor", " visitors", " neighbor", " neighbour", " came over",
                  " stopped by", " called", " visit", " company", " friend", " friends")),
    ("Home", (" porch", " cupboard", " hinge", " garage", " kitchen", " house", " window",
              " room", " door", " roof", " floor")),
    ("Woodworking", (" wood", " whittle", " planes", " chair", " tool", " tools", " sanding",
                     " carving")),
    ("Reading", (" book", " read", " reading", " mystery", " detective", " library", " paper",
                 " story", " stories")),
    ("Sleep", (" sleep", " slept", " bed", " nap", " tired", " night")),
    ("Sports", (" game", " team", " ninth", " ball", " swim", " golf", " bowling", " match",
                " score", " radio")),
    ("Fishing", (" fish", " fishing", " pier", " caught", " hook", " rod", " lake")),
    ("Outings", (" walk", " walked", " mailbox", " trip", " drove", " coast", " stamps",
                 " post office", " went to", " out by", " hall", " bus", " train", " park",
                 " shop", " shops", " store", " church")),
    ("Food", (" lunch", " dinner", " breakfast", " soup", " tea", " pie", " diner",
              " eat", " ate", " meal", " food", " cook", " baking", " coffee", " drink",
              " recipe")),
    ("Weather", (" weather", " warm", " cold", " rain", " snow", " sunny", " storm", " wind",
                 " hot", " chilly", " flood", " flooded", " forecast")),
    ("Feelings", (" lonely", " happy", " sad", " worried", " worrying", " glad", " feel",
                  " feeling", " feelings", " sense", " love", " miss")),
    ("Memories", (" used to", " years ago", " remember", " when i was", " ever tell",
                  " that trip", " seventy two", " back then")),
)


def topic_of(text):
    """The short topic label for one turn's words: the first keyword group with a whole-word
    match, else Small talk. Punctuation is treated as a space."""
    low = " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()) + " "
    for label, words in TOPICS:
        if any(word + " " in low for word in words):
            return label
    return SMALL_TALK


def clock(seconds):
    """A length of time as a person reads it: '6 min 54 s' or '40 s'."""
    seconds = int(round(seconds))
    return f"{seconds} s" if seconds < 60 else f"{seconds // 60} min {seconds % 60} s"


def call_tracks(turns, duration_s=None):
    """The call's timeline from its stored rows: two speaker tracks across the call, the three
    speaking-time metrics, a chapter strip (each turn from its start to the next turn's start,
    coloured by who spoke and named by its topic words), the companion's stored director moves
    as counts and timeline markers, and the judge's stored start and end sentiment. None when
    the call has no turns."""
    if not turns:
        return None
    width, height, pad = 640, 76, 10
    total = max((t["ended_ms"] or 0) for t in turns) or 1
    tracks, markers = [], []
    for who, label, y in ((Speaker.RESIDENT, "Resident", 14), (Speaker.COMPANION, "Companion", 46)):
        segments = []
        for t in turns:
            if t["speaker"] != who:
                continue
            start, end = t["started_ms"] or 0, t["ended_ms"] or 0
            x = round(pad + start / total * (width - 2 * pad), 1)
            w = round(max(3.0, (end - start) / total * (width - 2 * pad)), 1)
            segments.append({"x": x, "w": w, "y": y, "turn_no": t["turn_no"],
                             "private": bool(t["private"]), "move": t["move"]})
            if who == Speaker.COMPANION and t["move"] in MOVE_LABELS:
                markers.append({"cx": round(x + w / 2, 1), "cy": y - 5, "turn_no": t["turn_no"],
                                "label": MOVE_LABELS[t["move"]], "hex": MOVE_HEX[t["move"]]})
        tracks.append({"who": str(who), "label": label, "segments": segments})
    spoken = {Speaker.RESIDENT: 0, Speaker.COMPANION: 0}
    for t in turns:
        spoken[t["speaker"]] += max(0, (t["ended_ms"] or 0) - (t["started_ms"] or 0))
    total_s = duration_s if duration_s else round(total / 1000)
    metrics = [
        {"label": "Total call time", "value": clock(total_s)},
        {"label": "Resident speaking time", "value": clock(spoken[Speaker.RESIDENT] / 1000)},
        {"label": "Companion speaking time", "value": clock(spoken[Speaker.COMPANION] / 1000)},
    ]
    chapters, seen_tones = [], {}
    for i, t in enumerate(turns):
        start = t["started_ms"] or 0
        end = turns[i + 1]["started_ms"] if i + 1 < len(turns) else total
        if end <= start:
            end = max(start + 1, t["ended_ms"] or start + 1)
        label, tone = topic_of(t["text"]), SPEAKER_TONES[t["speaker"]]
        chapters.append({"turn_no": t["turn_no"], "label": label, "tone": tone,
                         "who": str(t["speaker"]),
                         "pct": round((end - start) / total * 100, 2),
                         "seconds": round((end - start) / 1000, 1)})
        entry = seen_tones.setdefault(tone, {"tone": tone, "label": SPEAKER_LABELS[t["speaker"]],
                                             "count": 0, "ms": 0})
        entry["count"] += 1
        entry["ms"] += end - start
    legend = [{"tone": v["tone"], "label": v["label"], "count": v["count"],
               "time": clock(v["ms"] / 1000)} for v in seen_tones.values()]
    moves, seen_moves = [], {}
    for t in turns:
        if t["speaker"] != Speaker.COMPANION or t["move"] not in MOVE_LABELS:
            continue
        entry = seen_moves.setdefault(t["move"], {
            "move": str(t["move"]), "label": MOVE_LABELS[t["move"]], "tone": MOVE_TONES[t["move"]],
            "count": 0, "ms": 0})
        entry["count"] += 1
        entry["ms"] += max(0, (t["ended_ms"] or 0) - (t["started_ms"] or 0))
    for v in seen_moves.values():
        moves.append({"label": v["label"], "tone": v["tone"], "count": v["count"],
                      "time": clock(v["ms"] / 1000)})
    return {"width": width, "height": height, "tracks": tracks,
            "seconds": round(total / 1000), "metrics": metrics,
            "chapters": chapters, "chapter_legend": legend,
            "moves": moves, "markers": markers}


def sentiment_of(reviews):
    """The judge's stored start and end sentiment for the call (first pass), as words and tones.
    Absent values stay absent: nothing is filled in."""
    first = reviews[0] if reviews else None
    start = first["sentiment_start"] if first else None
    end = first["sentiment_end"] if first else None
    return {"recorded": start is not None and end is not None, "pass": first["pass"] if first else None,
            "start": start, "end": end,
            "start_label": SENTIMENT_LABELS.get(start, "not recorded"),
            "end_label": SENTIMENT_LABELS.get(end, "not recorded"),
            "start_tone": SENTIMENT_TONES.get(start, "grey"),
            "end_tone": SENTIMENT_TONES.get(end, "grey")}


SCORE_COLUMNS = (("empathy", "Empathy"), ("listening", "Listening"),
                 ("question_quality", "Question quality"), ("move_fit", "Move fit"),
                 ("mission_progress", "Mission progress"))


def score_rows(reviews):
    """Each judge pass as star rows, 1 to 5, from the stored scores only."""
    out = []
    for review in reviews:
        rows = []
        for column, label in SCORE_COLUMNS:
            value = review[column]
            rows.append({"label": label, "value": value,
                         "stars": [1 <= n <= (value or 0) for n in range(1, 6)]})
        out.append({"model": review["model"], "risk_level": review["risk_level"],
                    "needs_human": review["needs_human"], "rows": rows})
    return out


# Resident feedback, simulated: a follow-up survey call whose lines and score are worked out in
# plain code from what is already stored for the call (its post-call mood, her check-in row and
# the judge's scores). No call is placed, nothing is saved, and the card says it is simulated.
MOOD_FEEDBACK = {-2: ("It was a hard chat today.", 1), -1: ("It was not great today.", 2),
                 0: ("It was okay.", 3), 1: ("It was a good chat.", 4),
                 2: ("It was a lovely chat.", 5)}
CHECKIN_FEEDBACK = {CheckinAnswer.YES: "Yes, it went well.",
                    CheckinAnswer.UNSURE: "I'm not sure.",
                    CheckinAnswer.NO: "No, not really."}


def judge_average(review):
    """The mean of the five stored judge scores for one pass, 1 decimal; None if any is missing."""
    if not review:
        return None
    values = [review[column] for column, _ in SCORE_COLUMNS]
    return round(sum(values) / len(values), 1) if all(v is not None for v in values) else None


# Overall 0-10 (NPS-style, simulated) and the open-ended simulated answers: plain rules over the
# same stored signals (check-in answer, felt heard / enjoyed / felt pushed, post-call mood).
NPS_CHECKIN = {CheckinAnswer.YES: 9, CheckinAnswer.UNSURE: 6, CheckinAnswer.NO: 3}
NPS_MOOD = {-2: 2, -1: 4, 0: 6, 1: 8, 2: 10}
AGAIN_CHECKIN = {CheckinAnswer.YES: "Yes", CheckinAnswer.UNSURE: "Not sure", CheckinAnswer.NO: "No"}
AGAIN_MOOD = {-2: "No", -1: "No", 0: "Not sure", 1: "Yes", 2: "Yes"}
TELL_MOOD = {-2: "It was a hard chat to talk about.", -1: "It was not the easiest chat.",
             0: "We talked about this and that.", 1: "We had a nice chat about my day.",
             2: "We had a lovely chat about my day."}


def feedback_of(mood, checkin, judge):
    """The simulated survey: her feedback score (1 to 5) from the check-in row when there is one,
    else from the post-call mood; the judge's mean; the gap and who rates higher; the overall
    0-10 score; and the survey questions with her simulated answers. A missing signal stays
    missing (not simulated / not comparable)."""
    heard = checkin["felt_heard"] if checkin else None
    enjoyed = checkin["enjoyed"] if checkin else None
    pushed = checkin["felt_pushed"] if checkin else None
    if None not in (heard, enjoyed, pushed):
        score = round((heard + enjoyed + (6 - pushed)) / 3, 1)
        basis = f"Check-in: felt heard {heard}, enjoyed {enjoyed}, felt pushed {pushed}"
    elif mood is not None:
        score = float(mood + 3)
        basis = f"Post-call mood {mood:+d}"
    else:
        score, basis = None, "No mood or check-in stored"
    if score is not None and judge is not None:
        gap = round(score - judge, 1)
        verdict = ("agree" if abs(gap) <= 0.5
                   else ("resident rates higher" if gap > 0 else "resident rates lower"))
    else:
        gap, verdict = None, "not comparable"
    answer = checkin["checkin_answer"] if checkin else None
    if answer in CHECKIN_FEEDBACK:
        first = CHECKIN_FEEDBACK[answer]
    elif mood in MOOD_FEEDBACK:
        first = MOOD_FEEDBACK[mood][0]
    else:
        first = "I'd rather not say."
    why = checkin["why"] if checkin and checkin["why"] else "Nothing else to add."
    overall = NPS_CHECKIN.get(answer, NPS_MOOD.get(mood))
    again = AGAIN_CHECKIN.get(answer, AGAIN_MOOD.get(mood, "Not sure"))
    tell = TELL_MOOD.get(mood, "I'd rather not say.")
    if (enjoyed is not None and enjoyed >= 4) or (enjoyed is None and mood is not None and mood >= 1):
        most = "The company, mostly."
    elif enjoyed is not None or (mood is not None and mood <= -1):
        most = "Not much, to be honest." if enjoyed is None else "I'm not sure."
    else:
        most = "I'm not sure."
    if pushed is not None and pushed >= 3:
        least = "Feeling pushed on a few questions."
    elif pushed is None and mood is not None and mood <= -1:
        least = "It felt a bit long."
    else:
        least = "Nothing really."
    return {"score": score, "score_text": f"{score} of 5" if score is not None else "not simulated",
            "basis": basis, "judge": judge,
            "judge_text": f"{judge} of 5" if judge is not None else "not judged",
            "gap": gap, "verdict": verdict,
            "overall": overall, "overall_text": f"{overall} of 10" if overall is not None else "not simulated",
            "again": again,
            "checkin": None if checkin is None else {"heard": heard, "enjoyed": enjoyed,
                                                     "pushed": pushed, "pushed_safe": 6 - pushed
                                                     if pushed is not None else None},
            "mood": mood, "lines": [
                {"who": "Survey agent", "text": "How did today's chat go for you?"},
                {"who": "Resident (simulated)", "text": first},
                {"who": "Survey agent",
                 "text": "Was there anything you'd change, or anything you want us to know?"},
                {"who": "Resident (simulated)", "text": why},
                {"who": "Survey agent", "text": "Would you like to speak to the companion again?"}],
            "open": [
                {"who": "Resident (simulated)", "text": f"{again}, I would." if again == "Yes"
                 else ("Not really." if again == "No" else "I'm not sure yet.")},
                {"who": "Survey agent", "text": "Tell me about your conversation."},
                {"who": "Resident (simulated)", "text": tell},
                {"who": "Survey agent", "text": "What did you enjoy the most?"},
                {"who": "Resident (simulated)", "text": most},
                {"who": "Survey agent", "text": "What did you enjoy the least?"},
                {"who": "Resident (simulated)", "text": least},
                {"who": "Survey agent", "text": "Thank you. That helps us improve."}]}


def feedback_line(found):
    """One line for a resident's call list: feedback, judge and who rates higher."""
    if found["score"] is None:
        return ""
    return (f"Resident feedback (simulated) {found['score_text']} · "
            f"Judge {found['judge_text']} · {found['verdict']}")


# Missions: the goals stored for a call's mission, whether each was covered, and the labeled
# transcript segment (turns from the steering move, or the turn before, up to the covered turn).
GOAL_LABELS = {GoalKind.WELLBEING: "Wellbeing", GoalKind.FOLLOWUP: "Follow up",
               GoalKind.EVENT: "Event", GoalKind.SOCIAL: "Social", GoalKind.HEALTH: "Health",
               GoalKind.SAFETY: "Safety"}
GOAL_TONES = {GoalStatus.COVERED: "good", GoalStatus.ROLLED_OVER: "warn",
              GoalStatus.DROPPED: "idle", GoalStatus.OPEN: "idle"}


def goal_segment(goal, steer_turn, turns):
    """The turns labeled with one goal: from the steering turn (when it is on or before the
    covered turn) or the turn before the covered turn, up to the covered turn."""
    covered = goal["covered_turn_no"]
    if covered is None:
        return []
    start = steer_turn if steer_turn and steer_turn <= covered else max(1, covered - 1)
    return [{"turn_no": t["turn_no"],
             "who": "Companion" if t["speaker"] == Speaker.COMPANION else "Resident",
             "text": t["text"], "private": bool(t["private"])}
            for t in turns if start <= t["turn_no"] <= covered]


def call_mission(conn, sources, call_id):
    """The mission that came into this call: its goals, how many were covered, and each
    covered goal's labeled segment from the call's own turns. Reads only."""
    goals = conn.execute(
        "select g.id, g.kind, g.text, g.why, g.status, g.covered_turn_no "
        "from mission_goals g join missions m on m.id = g.mission_id "
        "join calls c on c.id = m.call_id where c.data_source = any(%s) and c.id = %s "
        "order by g.covered_turn_no nulls last, g.text, g.id", [sources, call_id]).fetchall()
    if not goals:
        return {"present": False, "goals": [],
                "counts": {"total": 0, "covered": 0, "not_covered": 0}}
    turns = conn.execute("select turn_no, speaker, text, private from turns "
                         "where call_id = %s order by turn_no", [call_id]).fetchall()
    steers = {row["mission_goal_id"]: row["turn_no"] for row in conn.execute(
        "select mission_goal_id, min(turn_no) as turn_no from director_moves "
        "where call_id = %s and mission_goal_id is not null group by mission_goal_id",
        [call_id]).fetchall()}
    out = []
    for g in goals:
        out.append({"id": g["id"], "kind_label": GOAL_LABELS.get(g["kind"], words(g["kind"])),
                    "text": g["text"], "why": g["why"], "status_words": words(g["status"]),
                    "status_tone": GOAL_TONES.get(g["status"], "idle"),
                    "covered": g["status"] == GoalStatus.COVERED,
                    "covered_turn_no": g["covered_turn_no"],
                    "segment": goal_segment(g, steers.get(g["id"]), turns)})
    covered = sum(1 for g in out if g["covered"])
    return {"present": True, "goals": out,
            "counts": {"total": len(out), "covered": covered, "not_covered": len(out) - covered}}


def mission_feedback(conn, sources):
    """Every covered mission goal across this mode's residents, grouped by the goal's words,
    each entry carrying its labeled segment. Plain rows only."""
    goals = conn.execute(
        "select g.id, g.kind, g.text, g.status, g.covered_turn_no, c.id as call_id, "
        "c.scheduled_at, r.first_name, r.timezone, (select min(d.turn_no) from director_moves d "
        "where d.call_id = c.id and d.mission_goal_id = g.id) as steer_turn_no "
        "from mission_goals g join missions m on m.id = g.mission_id "
        "join calls c on c.id = m.call_id join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and g.status = %s "
        "order by g.text, c.scheduled_at desc, c.id", [sources, GoalStatus.COVERED]).fetchall()
    if not goals:
        return {"groups": [], "counts": {"covered": 0, "residents": 0, "goals": 0}}
    call_ids = sorted({g["call_id"] for g in goals}, key=str)
    turns = {}
    for t in conn.execute("select call_id, turn_no, speaker, text, private from turns "
                          "where call_id = any(%s) order by call_id, turn_no",
                          [call_ids]).fetchall():
        turns.setdefault(t["call_id"], []).append(t)
    groups, by_text = [], {}
    for g in goals:
        group = by_text.get(g["text"])
        if group is None:
            group = {"kind_label": GOAL_LABELS.get(g["kind"], words(g["kind"])), "text": g["text"],
                     "entries": [], "residents": set()}
            by_text[g["text"]] = group
            groups.append(group)
        group["entries"].append({
            "call_id": g["call_id"], "resident": g["first_name"],
            "at": when(g["scheduled_at"], g["timezone"]), "status_words": words(g["status"]),
            "status_tone": GOAL_TONES.get(g["status"], "idle"),
            "covered_turn_no": g["covered_turn_no"],
            "segment": goal_segment(g, g["steer_turn_no"], turns.get(g["call_id"], []))})
        group["residents"].add(g["call_id"])
    for group in groups:
        group["residents"] = len({e["resident"] for e in group["entries"]})
    return {"groups": groups,
            "counts": {"covered": len(goals), "residents": len({g["first_name"] for g in goals}),
                       "goals": len(groups)}}


MODEL_ROLES = ("Planner", "Director", "Judge", "Sim run", "Speech features version")
MODEL_QUERIES = (
    ("Planner", "select m.call_id, m.planner_model as model from missions m "
     "join calls c on c.id = m.call_id where c.data_source = any(%s) and {by} order by 1"),
    ("Director", "select distinct d.call_id, d.model as model from director_moves d "
     "join calls c on c.id = d.call_id where c.data_source = any(%s) and {by} order by 1"),
    ("Judge", "select distinct j.call_id, j.model as model from judge_reviews j "
     "join calls c on c.id = j.call_id where c.data_source = any(%s) and {by} order by 1"),
    ("Sim run", "select distinct c.id as call_id, s.model as model from calls c "
     "join sim_runs s on s.id = c.sim_run_id where c.data_source = any(%s) and {by} order by 1"),
    ("Speech features version", "select distinct m.call_id, m.features_version as model "
     "from call_speech_metrics m join calls c on c.id = m.call_id "
     "where c.data_source = any(%s) and {by} order by 1"),
)


def models_for(conn, sources, call_id=None, resident_id=None):
    """call_id -> {role: sorted models} from the rows stored for that call. Read only: the
    planner, director, judge and sim run name their own models, and the speech metrics row
    names the features version."""
    by, key = ("c.id = %s", call_id) if call_id is not None else ("c.resident_id = %s", resident_id)
    found = {}
    for role, query in MODEL_QUERIES:
        for row in conn.execute(query.format(by=by), [sources, key]).fetchall():
            if row["model"]:
                found.setdefault(row["call_id"], {}).setdefault(role, set()).add(row["model"])
    return {cid: {role: sorted(models) for role, models in roles.items()}
            for cid, roles in found.items()}


def call_models(conn, sources, call_id):
    """Every role the call page lists, with the models stored for it (empty when not recorded)."""
    found = models_for(conn, sources, call_id=call_id).get(call_id, {})
    return [{"role": role, "models": found.get(role, [])} for role in MODEL_ROLES]


def models_line(roles):
    """One compact line for a call row: role and models, separated by middots."""
    parts = [f"{role}: {', '.join(models)}" for role, models in roles.items()]
    return " · ".join(parts)


def call_visuals(conn, sources, call_id, reviews):
    """The call review's visuals: speaker tracks, judge stars and the models used. Reads only."""
    turns = conn.execute(
        "select t.turn_no, t.speaker, t.text, t.started_ms, t.ended_ms, t.private, d.move "
        "from turns t join calls c on c.id = t.call_id "
        "left join director_moves d on d.call_id = t.call_id and d.turn_no = t.turn_no "
        "and t.speaker = %s where c.data_source = any(%s) and t.call_id = %s order by t.turn_no",
        [Speaker.COMPANION, sources, call_id]).fetchall()
    call = conn.execute("select duration_s, mood from calls where data_source = any(%s) and id = %s",
                        [sources, call_id]).fetchone()
    checkin = conn.execute(
        "select r.* from resident_ratings r join calls c on c.id = r.call_id "
        "where c.data_source = any(%s) and r.call_id = %s and r.source = %s",
        [sources, call_id, RatingSource.CHECKIN]).fetchone()
    feedback = feedback_of(call["mood"] if call else None, checkin,
                           judge_average(reviews[0] if reviews else None))
    feedback["pass"] = reviews[0]["pass"] if reviews else None
    # Each bubble's time: the turn's stored start offset from the call start, as m:ss.
    turn_times = {}
    for t in turns:
        ms = t["started_ms"]
        if ms is not None:
            turn_times[t["turn_no"]] = f"{ms // 60000}:{(ms // 1000) % 60:02d}"
    return {"tracks": call_tracks(turns, call["duration_s"] if call else None),
            "scores": score_rows(reviews), "sentiment": sentiment_of(reviews),
            "feedback": feedback, "mission": call_mission(conn, sources, call_id),
            "turn_times": turn_times,
            "models": call_models(conn, sources, call_id)}

