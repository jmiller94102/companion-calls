"""The CRM-style views: the caseload overview (home) and one resident's account page, plus the
small visuals on the call review. Read only.

Every query takes the sources this mode may show (db.contract.readable_sources) and filters on
them, so a fake row never reaches a live page. Every number, warning and coordinate is worked
out here, in plain code: a warning only restates a row that already exists, and nothing is
scored, guessed or diagnosed."""
import datetime as dt
import zoneinfo

from dashboard import family, panels, queries
from db import contract
from db.contract import AlertLevel, CallStatus, Speaker, UpdateMode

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
    shown_calls = [{"id": c["id"], "at": when(c["scheduled_at"], tz), "status": c["status"],
                    "status_words": words(c["status"]), "duration_s": c["duration_s"],
                    "mood": c["mood"], "summary": c["summary"], "data_source": c["data_source"],
                    "models_line": models_line(by_call.get(c["id"], {}))}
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


def call_tracks(turns):
    """Two speaker tracks across the call, from each turn's stored start and end. None when the
    call has no turns."""
    if not turns:
        return None
    width, height, pad = 640, 76, 10
    total = max((t["ended_ms"] or 0) for t in turns) or 1
    tracks = []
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
        tracks.append({"who": str(who), "label": label, "segments": segments})
    return {"width": width, "height": height, "tracks": tracks,
            "seconds": round(total / 1000)}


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
        "select t.turn_no, t.speaker, t.started_ms, t.ended_ms, t.private, d.move "
        "from turns t join calls c on c.id = t.call_id "
        "left join director_moves d on d.call_id = t.call_id and d.turn_no = t.turn_no "
        "and t.speaker = %s where c.data_source = any(%s) and t.call_id = %s order by t.turn_no",
        [Speaker.COMPANION, sources, call_id]).fetchall()
    return {"tracks": call_tracks(turns), "scores": score_rows(reviews),
            "models": call_models(conn, sources, call_id)}

