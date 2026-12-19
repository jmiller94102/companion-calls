"""Demo call API (/api/v2/demo/*): the dashboard "Call again" demo.

Starts a call for a resident, streams its state, synthetic levels and transcript for a toast,
and on completion updates the fake cohort so the whole dashboard reflects a completed call:
the Buildathon feedback mission is marked done and an Ollama-generated (local, llama3.1:8b)
feedback report is written into Community pulse. All in memory, no main-schema tables.

Data mode:
- DATA_MODE=fake: a simulated session (scripted ~14-turn conversation, ~40 s of wall time:
  connecting 2 s -> on_call -> wrap_up 2 s -> completed). Completion writes to the fake cohort
  overlay tables only (data_source is the fake source, ids start fa4e), in one transaction, once per
  call. The simulated transcript and report are fake data, labelled as such.
- DATA_MODE=live: if dashboard/demo_call.py can start the real browser call for a live call
  row of this resident, it does (demo_call.start); otherwise the session falls back to the
  simulated script with a "reason" string. Nothing is ever written to the database in live
  mode. The worktree's voice/testing/live_call.py does not store turns or call_events, so a
  live session usually shows state "on_call" with an empty transcript until the subprocess
  exits; the report then has no turns to read.
- DATA_MODE=sim: not available (404 JSON).

Every response names the call mode ("mode": "simulated"|"live") and the data mode
("data_mode"). Contract: redesign/02-api-contract.md section 7.
"""
import datetime as dt
import hashlib
import importlib.util
import json
import os
import random
import threading
import time
import urllib.request
import uuid
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse

from dashboard import demo_call, live_call_proxy, portfolio
from db import contract

# Enum-backed words come from db/contract.py, never retyped (checked by test_c2_review.py).
_SPEAKER_COMPANION = str(contract.Speaker.COMPANION)
_SPEAKER_RESIDENT = str(contract.Speaker.RESIDENT)
_COMPLETED = str(contract.CallStatus.COMPLETED)
_MISSED = str(contract.CallStatus.MISSED)
_GATE_OPEN = str(contract.AlertStatus.OPEN)
_GATE_CLOSED = str(contract.AlertStatus.CLOSED)
_FAILED = str(contract.SimRunStatus.FAILED)
_DONE = str(contract.SimRunStatus.DONE)
_LIVE_MODE = str(contract.DataSource.LIVE)

# ---------- simulated call script (fake data) ----------

CONNECTING_S = 2.0
WRAP_UP_S = 38.0
DURATION_S = 40.0
SIM_DURATION_MIN = 6.2
LEVELS_PER_S = 4
LEVELS_WINDOW = 48
SIM_DURATION_MIN_LABEL = "6.2 simulated minutes; no audio was recorded"

# ~14 turns, companion and resident alternating, about his day and then the Buildathon mission.
# (speaker, start second, text). Harold attended a hackathon buildathon session; plain, warm,
# older-resident voice. No product claims beyond the session itself, no diagnosis language.
SCRIPT = [
    (_SPEAKER_COMPANION, 2.2, "Hello {first}, it's your companion calling. How is your day going so far?"),
    (_SPEAKER_RESIDENT, 4.6, "Oh, hello there. It's going all right, thank you. I had my breakfast and "
                      "sat by the window for a while."),
    (_SPEAKER_COMPANION, 7.2, "That sounds like a peaceful morning. What did you see out the window?"),
    (_SPEAKER_RESIDENT, 9.8, "The robins were back in the garden. They've been gone a few weeks, so it "
                      "was nice to see them again."),
    (_SPEAKER_COMPANION, 12.6, "I'm glad the robins are back. I also wanted to ask you about the "
                        "Fireworks Nexus Buildathon session you went to. What did you think of it?"),
    (_SPEAKER_RESIDENT, 15.8, "Oh, I enjoyed it. I wasn't sure what to expect, but the folks there were "
                       "very patient with me."),
    (_SPEAKER_COMPANION, 18.4, "That's good to hear. What part stood out for you?"),
    (_SPEAKER_RESIDENT, 20.8, "The demos were my favourite. Watching the young people show what they'd "
                       "built, and then getting to try it myself with my own hands. That was fun."),
    (_SPEAKER_COMPANION, 23.8, "It sounds like the hands-on part really made it click for you. Was "
                        "there anything you would change?"),
    (_SPEAKER_RESIDENT, 26.4, "Only the intro went on a bit long. My attention wanders after a while, "
                       "so a shorter start would have helped. But the mentors were wonderful. "
                       "One young man sat right beside me until I got it."),
    (_SPEAKER_COMPANION, 29.6, "That's helpful to know. A shorter intro, and more of the mentors "
                        "sitting alongside. Would you go again?"),
    (_SPEAKER_RESIDENT, 32.0, "I would, yes. I'd like a follow-up session, so I can bring my neighbour "
                       "next time. She'd get a kick out of it."),
    (_SPEAKER_COMPANION, 34.4, "I'll pass along what you said. Thank you for telling me about it, "
                        "{first}. Have a lovely rest of your day."),
    (_SPEAKER_RESIDENT, 36.4, "Thank you, dear. It was nice chatting with you. Bye for now."),
]
# Simulated background-noise moments: the noise gate closes for these seconds of wall time.
NOISE_WINDOWS = [(9.0, 10.5), (21.0, 22.5)]
NOISE_LABEL = "Noise gate on"
LIVE_NOISE_LABEL = "Browser noise gate"

# ---------- report generation (local Ollama; plain-code fallback) ----------

OLLAMA_DEFAULT = "http://127.0.0.1:11434"
OLLAMA_MODEL = "llama3.1:8b"
OLLAMA_TIMEOUT_S = 30
OLLAMA_SEED = 1234
REPORT_TITLE = "Feedback on the Fireworks Nexus Buildathon"
REPORT_MODEL_LABEL = f"ollama/{OLLAMA_MODEL}"
REPORT_WEEK = (dt.date(2026, 11, 30), dt.date(2026, 12, 6))
# Built from contract.FAKE_ID_PREFIX: no fake id literal in feature code
# (scripts/check.sh --validate refuses "fa4e0001" in dashboard/).
PULSE_REPORT_ID_PREFIX = f"{contract.FAKE_ID_PREFIX}0000-0000-0000-0000-d01"
PULSE_REPORT_ID_LIKE = PULSE_REPORT_ID_PREFIX + "%"
# Plain-word checks on a model summary: a report never uses diagnosis language.
DIAGNOSIS_WORDS = ("diagnos", "dementia", "alzheimer", "depress", "decline", "cognitive "
                   "impairment", "disorder", "symptom", "disease")

# Fallback themes: keyword in a resident turn -> short tag (fixed order, at most 4).
FALLBACK_THEMES = [
    (("demo",), "demos"),
    (("hands", "try it", "built"), "hands-on build"),
    (("intro", "went on", "shorter", "start"), "shorter intro"),
    (("mentor", "sat right beside", "patient"), "mentors"),
    (("follow-up", "again", "next time"), "follow-up session"),
]
POSITIVE_HINTS = ("enjoyed", "favourite", "fun", "wonderful", "glad", "nice", "loved", "good")
MIXED_HINTS = ("went on a bit long", "shorter", "would change", "wander", "too long")

# ---------- in-memory session store ----------

_LOCK = threading.RLock()
_SESSIONS: dict[str, dict] = {}
MAX_SESSIONS = 64


def _now():
    """Wall clock for session timing (monotonic seconds). Tests replace this."""
    return time.monotonic()


def _norm(text):
    return " ".join(str(text).split()).strip()


def _clip(text, limit=6000):
    text = str(text)
    return text if len(text) <= limit else text[:limit]


# ---------- synthetic levels ----------

def _speaker_at(elapsed):
    """The speaker talking at this second of the script, or None between turns."""
    active = None
    for n, (speaker, start, _text) in enumerate(SCRIPT):
        if elapsed >= start:
            end = SCRIPT[n + 1][1] if n + 1 < len(SCRIPT) else WRAP_UP_S
            active = speaker if elapsed < end else None
    return active


def _noise_at(elapsed):
    return any(lo <= elapsed < hi for lo, hi in NOISE_WINDOWS)


def _level(session, k):
    """Deterministic pseudo-RMS level (0..1) for quarter-second index k."""
    r = session["rng"][k % len(session["rng"])]
    t = k / LEVELS_PER_S
    if _noise_at(t):
        return round(0.01 + 0.03 * r, 3)            # gate closed: background noise suppressed
    speaker = _speaker_at(t)
    if speaker == contract.Speaker.RESIDENT:
        return round(min(1.0, 0.35 + 0.55 * r), 3)
    if speaker == contract.Speaker.COMPANION:
        return round(min(1.0, 0.25 + 0.45 * r), 3)
    return round(0.04 + 0.08 * r, 3)                # quiet between turns


def _levels(session, elapsed):
    last = int(elapsed * LEVELS_PER_S)
    first = max(0, last - LEVELS_WINDOW + 1)
    return [_level(session, k) for k in range(first, last + 1)]


def _first_name(session):
    """The called resident's first name for the script, or a neutral word when absent."""
    name = str((session.get(contract.Speaker.RESIDENT) or {}).get("name") or "").strip()
    return name.split()[0] if name else "there"


def _script(first):
    """The simulated script with the called resident's first name in the greeting and goodbye."""
    return [(speaker, start, text.format(first=first)) for speaker, start, text in SCRIPT]


def _transcript(elapsed, first="there"):
    return [{"i": n, "speaker": speaker, "text": text, "at_ms": int(round(start * 1000))}
            for n, (speaker, start, text) in enumerate(_script(first)) if elapsed >= start]


def _noise_filter(elapsed):
    return {"enabled": True, "level": _GATE_CLOSED if _noise_at(elapsed) else _GATE_OPEN,
            "label": NOISE_LABEL}


# ---------- report generation ----------

def _ollama_prompt(resident_first, transcript):
    lines = [f"{'Resident' if t['speaker'] == contract.Speaker.RESIDENT else 'Companion'}: "
             f"{t['text']}" for t in transcript]
    return (
        "You summarise a short friendly phone call between a voice companion and an older "
        f"resident, {resident_first}. The resident is giving feedback on a community session "
        f"called the Fireworks Nexus Buildathon. Read the transcript and reply with JSON only, "
        "no other text, in this exact shape:\n"
        '{"summary": "...", "themes": ["...", "...", "..."], "quote": "...", '
        '"sentiment": "positive"}\n'
        "Rules: summary is 2-3 plain sentences about what was learned about the Buildathon "
        "session (what he enjoyed, what he suggested changing, what he wants next); themes are "
        "3 or 4 short tags of one to three words; quote is ONE sentence copied word for word "
        "from the resident's own turns; sentiment is exactly one of positive, mixed or "
        "negative. Use plain everyday words. Do not mention health, memory, mood or medical "
        "matters. Do not add any facts that are not in the transcript.\n\n"
        "Transcript:\n" + "\n".join(lines) + "\n\nJSON:")


def _ollama_url():
    return (os.environ.get("OLLAMA_URL") or OLLAMA_DEFAULT).rstrip("/")


def _ollama_generate(prompt, timeout=OLLAMA_TIMEOUT_S):
    """Ask the local Ollama for a JSON answer. Local host only; returns the parsed dict.
    Tests replace this function to mock the model."""
    url = _ollama_url()
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("report generation uses the local Ollama only")
    body = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json",
            "options": {"temperature": 0, "seed": OLLAMA_SEED}}
    request = urllib.request.Request(url + "/api/generate", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read())
    return json.loads(payload["response"])


def _valid_themes(themes):
    if not isinstance(themes, list):
        return None
    clean = []
    for t in themes:
        if not isinstance(t, str):
            return None
        t = _norm(t).strip(" .,#")
        if not t or len(t) > 40 or len(t.split()) > 5:
            return None
        if any(w in t.lower() for w in DIAGNOSIS_WORDS):
            return None
        if t.lower() not in [c.lower() for c in clean]:
            clean.append(t)
    return clean if 3 <= len(clean) <= 4 else None


def _valid_quote(quote, resident_turns):
    if not isinstance(quote, str):
        return None
    q = _norm(quote).strip('"“”\'').strip()
    if len(q) < 12:
        return None
    for turn in resident_turns:
        if q.lower() in _norm(turn).lower():
            # return the resident's exact words (preserving the transcript's capitalisation)
            start = _norm(turn).lower().index(q.lower())
            return _norm(turn)[start:start + len(q)]
    return None


def validate_report(candidate, transcript):
    """A report is accepted only when every field is plain and the quote is verbatim from a
    resident turn; anything else returns None (the caller falls back to plain code)."""
    if not isinstance(candidate, dict):
        return None
    resident_turns = [t["text"] for t in transcript if t["speaker"] == contract.Speaker.RESIDENT]
    summary = candidate.get("summary")
    if not isinstance(summary, str) or len(_norm(summary)) < 30:
        return None
    summary = _norm(summary)
    if summary[-1] not in ".!?":
        summary += "."
    low = summary.lower()
    if any(w in low for w in DIAGNOSIS_WORDS):
        return None
    themes = _valid_themes(candidate.get("themes"))
    if not themes:
        return None
    quote = _valid_quote(candidate.get("quote"), resident_turns)
    if not quote:
        return None
    sentiment = str(candidate.get("sentiment", "")).strip().lower()
    if sentiment not in portfolio.PULSE_SENTIMENTS:
        return None
    return {"summary": summary, "themes": themes, "quote": quote, "sentiment": sentiment}


def fallback_report(transcript, resident_first):
    """Plain-code report: the longest resident turn as the quote, keyword themes, a template
    summary. No model, no diagnosis words."""
    resident_turns = [t["text"] for t in transcript if t["speaker"] == contract.Speaker.RESIDENT]
    if not resident_turns:
        return None
    quote = _norm(max(resident_turns, key=len))
    said = " ".join(resident_turns).lower()
    matched = [tag for keys, tag in FALLBACK_THEMES if any(k in said for k in keys)]
    themes = matched[:4]
    while len(themes) < 3:
        themes.append("overall experience")
    positives = sum(1 for h in POSITIVE_HINTS if h in said)
    mixed = sum(1 for h in MIXED_HINTS if h in said)
    sentiment = "positive" if positives >= mixed else "mixed"
    parts = []
    if "demos" in matched:
        parts.append("especially the demos")
    if "hands-on build" in matched:
        parts.append("trying the build hands-on")
    enjoyed = (" and ".join(parts)) if parts else "the session"
    summary = (f"{resident_first} enjoyed the Fireworks Nexus Buildathon session, {enjoyed}.")
    suggestions = []
    if "shorter intro" in matched:
        suggestions.append("a shorter intro")
    if "mentors" in matched:
        suggestions.append("the mentors sitting alongside to help")
    if suggestions:
        summary += f" He suggested {' and '.join(suggestions)}."
    if "follow-up session" in matched:
        summary += " He would like a follow-up session."
    return {"summary": summary, "themes": themes, "quote": quote, "sentiment": sentiment}


def generate_report(transcript, resident_first):
    """Ollama report when the local model answers with valid JSON; plain-code fallback
    otherwise. Returns (report, source) or (None, None) when there are no resident turns."""
    if not any(t["speaker"] == contract.Speaker.RESIDENT for t in transcript):
        return None, None
    try:
        candidate = _ollama_generate(_ollama_prompt(resident_first, transcript))
        report = validate_report(candidate, transcript)
        if report is not None:
            report.update({"source": "ollama", "model": REPORT_MODEL_LABEL})
            return report, "ollama"
    except Exception:  # unreachable, timeout, bad JSON: fall back, never fail the call
        pass
    report = fallback_report(transcript, resident_first)
    if report is None:
        return None, None
    report.update({"source": "fallback", "model": None})
    return report, "fallback"


# ---------- completion writer (fake mode only) ----------

def _mission_row(conn, resident_id):
    """The mission row a call with this resident answers: the earliest-due active mission
    (then id); when none is active, the Buildathon row (keeps completion idempotent), else the
    earliest-due row."""
    rows = conn.execute(
        "select id, title, kind, given_by, status, progress, ends_on from cohort_missions "
        "where resident_id = %s and data_source = %s order by ends_on, id",
        [resident_id, contract.DataSource.FAKE]).fetchall()
    if not rows:
        return None
    active = [r for r in rows if str(r["status"]).lower() != contract.SimRunStatus.DONE]
    if active:
        return active[0]
    fireworks = [r for r in rows if r["title"] == REPORT_TITLE]
    return fireworks[0] if fireworks else rows[0]


def _mission_key(conn, mission):
    """The mission group key (smallest row id of the mission: title + kind + given_by)."""
    row = conn.execute(
        "select id from cohort_missions where title = %s and kind = %s and given_by = %s "
        "and data_source = %s order by id limit 1",
        [mission["title"], mission["kind"], mission["given_by"],
         contract.DataSource.FAKE]).fetchone()
    return str(row["id"]) if row is not None else str(mission["id"])


def _today_row(conn, resident_id):
    day = conn.execute("select max(call_date) as d from cohort_calls where data_source = %s",
                       [contract.DataSource.FAKE]).fetchone()["d"]
    if day is None:
        return None, None
    row = conn.execute(
        "select * from cohort_calls where resident_id = %s and call_date = %s and "
        "data_source = %s", [resident_id, day, contract.DataSource.FAKE]).fetchone()
    return day, row


def apply_completion(conn, resident_id, duration_min, report):
    """Apply a completed demo call to the fake cohort, once, in the caller's transaction.

    (a) cohort_calls today's row -> completed with the simulated duration (attempts 1);
    (b) the resident's missed_streak exception row is removed;
    (c) cohort_weeks week 3: answered +1 and missed -1 only when the call had been missed,
        answered +1 when pending, nothing when already completed; missed_streak 0, minutes +=
        duration, last_call_at = the call's time on the seeded day;
    (d) the Buildathon mission is marked done (last weekly pct 100), created if absent;
    (e) a 'report' item is written into cohort_pulse (replacing any earlier demo report).
    Returns the "updated" summary dict."""
    data_source = contract.DataSource.FAKE
    day, today = _today_row(conn, resident_id)
    if today is None:
        return None
    previous = today["status"]
    conn.execute(
        "update cohort_calls set status = %s, duration_min = %s, attempts = 1 "
        "where resident_id = %s and call_date = %s and data_source = %s",
        [_COMPLETED, duration_min, resident_id, day, data_source])
    removed = conn.execute(
        "delete from cohort_exceptions where resident_id = %s and kind = 'missed_streak' "
        "and data_source = %s", [resident_id, data_source]).rowcount
    week = conn.execute(
        "update cohort_weeks set "
        "calls_answered = calls_answered + %s, calls_missed = calls_missed - %s, "
        "missed_streak = 0, minutes = round((minutes + %s)::numeric, 1), last_call_at = %s "
        "where resident_id = %s and week_index = %s and data_source = %s "
        "returning calls_answered, calls_missed, missed_streak, minutes",
        [1 if previous in (_MISSED, "pending") else 0,
         1 if previous == _MISSED else 0,
         duration_min if previous != _COMPLETED else 0.0,
         today["scheduled_at"], resident_id, portfolio.THIS_WEEK_INDEX, data_source]).fetchone()
    mission_out = None
    pulse_id = None
    if report is not None:
        mission = _mission_row(conn, resident_id)
        if mission is None:
            progress = [{"week_start": (dt.date(2026, 11, 9) + dt.timedelta(days=7 * wi)
                                        ).isoformat(), "pct": 0} for wi in range(4)]
            mission_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"demo-buildathon:{resident_id}"))
            conn.execute(
                "insert into cohort_missions (id, resident_id, title, kind, given_by, starts_on, "
                "ends_on, status, progress, note, data_source) values "
                "(%s, %s, %s, 'feedback', 'Wellness director', %s, %s, 'active', %s, %s, %s)",
                [mission_id, resident_id, REPORT_TITLE, "2026-11-30", "2026-12-09",
                 json.dumps(progress), "Ask what they thought of the Fireworks Nexus "
                 "Buildathon session.", data_source])
            mission = _mission_row(conn, resident_id)
        progress = [dict(p) for p in (mission["progress"] or [])]
        if progress:
            progress[-1]["pct"] = 100
        conn.execute("update cohort_missions set status = %s, progress = %s where id = %s",
                     [_DONE, json.dumps(progress), mission["id"]])
        mission_out = {"id": str(mission["id"]), "title": mission["title"], "status": _DONE}
        group_key = _mission_key(conn, mission)
        digest = hashlib.sha256(f"{resident_id}:{day}".encode()).hexdigest()
        pulse_id = PULSE_REPORT_ID_PREFIX + digest[:9]
        conn.execute("delete from cohort_pulse where type = 'report' and data_source = %s "
                     "and id::text like %s", [data_source, PULSE_REPORT_ID_LIKE])
        conn.execute(
            "insert into cohort_pulse (id, type, title, summary, responses, sentiment, themes, "
            "quote, week_start, week_end, mission_id, resident_id, call_date, data_source) "
            "values (%s, 'report', %s, %s, 1, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [pulse_id, mission["title"], report["summary"], report["sentiment"],
             json.dumps(report["themes"]), report["quote"], REPORT_WEEK[0], REPORT_WEEK[1],
             group_key, resident_id, day, data_source])
    return {
        "call": {"date": day.isoformat(), "status": _COMPLETED,
                 "duration_min": duration_min, "previous_status": previous},
        "exception_removed": bool(removed),
        "week": {"calls_answered": week["calls_answered"], "calls_missed": week["calls_missed"],
                 "missed_streak": week["missed_streak"], "minutes": round(float(week["minutes"]), 1)},
        "mission": mission_out,
        "pulse_item_id": pulse_id,
    }


# ---------- session payloads ----------

def _base_payload(session):
    return {"call_id": session["call_id"], "mode": session["call_mode"],
            "data_mode": str(session["data_mode"]), "resident": session["resident"],
            "mission": session["mission"]}


def _sim_state(session, elapsed):
    if session["cancelled"]:
        return _FAILED
    if session["completed"]:
        return _COMPLETED
    if elapsed < CONNECTING_S:
        return "connecting"
    if elapsed < WRAP_UP_S:
        return "on_call"
    if elapsed < DURATION_S:
        return "wrap_up"
    return _COMPLETED


def _sim_payload(session, elapsed):
    state = _sim_state(session, elapsed)
    if session["cancelled"]:
        shown = session.get("ended_elapsed", elapsed)
    elif session["completed"]:
        shown = DURATION_S
    else:
        shown = elapsed
    out = _base_payload(session)
    out.update({
        "state": state,
        "elapsed_s": round(shown, 1),
        "noise_filter": _noise_filter(shown),
        "levels": [] if state == "connecting" else _levels(session, shown),
        "transcript": _transcript(shown, _first_name(session)),
        "report": session["report"],
        "outcome": session["outcome"],
    })
    if session.get("reason"):
        out["reason"] = session["reason"]
    if session["cancelled"]:
        out["cancelled"] = True
    return out


def _complete_sim(session):
    """Finish a simulated session once: report, then the fake-cohort write (fake mode only)."""
    if session["completed"] or session["cancelled"]:
        return
    first = _first_name(session)
    transcript = _transcript(DURATION_S, first)
    report = None
    if session["mission"] is not None:
        report, _source = generate_report(transcript, first)
    updated = {}
    if session["write_cohort"]:
        with contract.connect(session["url"]) as conn:
            updated = apply_completion(conn, session["resident_id"], SIM_DURATION_MIN,
                                       report) or {}
    session["report"] = report
    session["outcome"] = {"completed": True, "duration_min": SIM_DURATION_MIN,
                          "updated": updated}
    if not session["write_cohort"]:
        session["outcome"]["note"] = "no database writes in this data mode"
    session["completed"] = True


# ---------- live-call path (real call through the dashboard's own origin) ----------

def _page_url(call_id):
    """The same-origin page for a live call, served by the dashboard's proxy."""
    return f"/call?call_id={call_id}"


def _live_urls(session):
    return {"page_url": _page_url(session["call_id"]), "ws_url": "/ws"}


def _live_lookup(conn, resident_id):
    """The live resident row and today's scheduled or in-progress live call (in-progress
    first, else the latest scheduled today), or (resident, None) / (None, None)."""
    resident = conn.execute(
        "select id, first_name, last_name from residents where id = %s and data_source = %s",
        [resident_id, contract.DataSource.LIVE]).fetchone()
    if resident is None:
        return None, None
    call = live_call_proxy.today_scheduled_call(conn, resident_id)
    return resident, call


def _live_probe(session):
    """Read the live call's state and turns from the live database (what exists there now)."""
    url = session.get("live_url") or session["url"]
    with contract.connect(url) as conn:
        call = live_call_proxy.call_row(conn, session["live_call_id"])
        turns = (live_call_proxy.call_turns(conn, session["live_call_id"])
                 if call is not None else [])
    return call, turns


def _new_live_session(mode, url, sources, resident, mission, live_resident_id, call,
                      write_cohort, live_url=None, fake_resident_id=None):
    call_id = str(uuid.uuid4())
    session = {
        "call_id": call_id, "call_mode": _LIVE_MODE, "data_mode": str(mode), "url": url,
        "sources": list(sources), "resident_id": str(resident["id"]), "resident": resident,
        "mission": mission, "live_call_id": call["id"],
        "live_resident_id": str(live_resident_id),
        "live_url": live_url or live_call_proxy.live_db_url(url, mode),
        "fake_resident_id": fake_resident_id, "started_at": _now(), "created": _now(),
        "state": "connecting", "completed": False, "cancelled": False, "report": None,
        "outcome": None, "reason": None, "write_cohort": bool(write_cohort)}
    _remember(session)
    return session


def _live_body(session):
    body = _base_payload(session)
    body.update({"state": session["state"],
                 "live_call_id": str(session["live_call_id"]),
                 "live_resident_id": str(session["live_resident_id"]),
                 "live": _live_urls(session), "live_page": _page_url(session["call_id"])})
    return body


def _complete_live(session, call, turns, elapsed):
    """Finish a live session once when the live call row has ended.

    Fake mode for a mapped cohort resident (write_cohort): the existing cohort completion
    writer runs on the FAKE resident with the real call's duration, the report built from the
    live transcript (local Ollama when resident turns exist and the mission exists, else
    plain-code fallback / no report). Live mode never writes anything here: live_call saves
    the live call itself."""
    if session["completed"] or session["cancelled"]:
        return
    duration_s = call.get("duration_s") if hasattr(call, "get") else None
    duration_min = round(float(duration_s) / 60, 1) if duration_s is not None else None
    report = None
    updated = {}
    if session["write_cohort"]:
        first = session["resident"]["name"].split()[0]
        if session["mission"] is not None and any(
                t["speaker"] == _SPEAKER_RESIDENT for t in turns):
            report, _source = generate_report(turns, first)
        if duration_min is None:
            duration_min = round(elapsed / 60, 1)
        with contract.connect(session["url"]) as conn:
            updated = apply_completion(conn, session["resident_id"], duration_min, report) or {}
        note = ("real live call completed; the dashboard applied the fake cohort completion "
                "for the mapped resident")
    else:
        note = "live call: no dashboard database writes (live_call saves the live call itself)"
    session["report"] = report
    session["outcome"] = {"completed": True, "duration_min": duration_min,
                          "updated": updated, "note": note}
    session["completed"] = True


def _live_payload(session, elapsed):
    out = _base_payload(session)
    call, turns = _live_probe(session)
    status_word = demo_call.status()
    tracked = bool(status_word.get("tracked"))
    exited = bool(status_word.get("exited"))
    state = _FAILED if session["cancelled"] else session["state"]
    if not session["completed"] and not session["cancelled"]:
        status = str(call["status"]) if call is not None else None
        if call is None:
            state = _FAILED
        elif status == str(contract.CallStatus.IN_PROGRESS):
            if tracked and exited:
                state = "wrap_up"          # child gone, live_call is closing the row
            elif tracked:
                state = "on_call" if status_word["running"] else "connecting"
            else:                          # a test or a session without a tracked child
                state = "on_call" if turns or elapsed >= CONNECTING_S else "connecting"
        elif status == str(contract.CallStatus.COMPLETED):
            _complete_live(session, call, turns, elapsed)
            state = _COMPLETED
        elif status == str(contract.CallStatus.SCHEDULED):
            if tracked and exited:
                state = _FAILED
                session["live_error"] = (status_word["error"]
                                         or "live_call exited before the call started")
            else:
                state = "connecting"
        else:
            state = _FAILED
        if (state == _FAILED and not tracked and not status_word["running"]
                and status_word["error"]):
            session["live_error"] = status_word["error"]
        session["state"] = state
    out.update({
        "state": state,
        "elapsed_s": round(elapsed, 1),
        "noise_filter": {"enabled": True, "level": _GATE_OPEN, "label": LIVE_NOISE_LABEL},
        "levels": [],
        "transcript": turns,
        "report": session["report"],
        "outcome": session["outcome"],
        "live_call_id": str(session["live_call_id"]),
        "live_resident_id": str(session["live_resident_id"]),
        "live_page": _page_url(session["call_id"]),
        "live": _live_urls(session),
    })
    if session.get("live_error"):
        out["live_error"] = session["live_error"]
    if session.get("reason"):
        out["reason"] = session["reason"]
    if session["cancelled"]:
        out["cancelled"] = True
    return out


def _busy_live_child(conn):
    """True when a live_call child is running and its call is still open (scheduled or in
    progress). A running child whose call row has already ended is a finished call whose page
    is still up (for example while the post-call job finishes): it is stopped here so the next
    call can start, and False is returned. When the row cannot be read, the child counts as
    busy (409), never as free."""
    word = demo_call.status()
    if not word["running"]:
        return False
    call_id = word.get("call_id")
    row = None
    if call_id:
        try:
            row = live_call_proxy.call_row(conn, call_id)
        except Exception:
            row = None
    if row is None or str(row["status"]) in (str(contract.CallStatus.SCHEDULED),
                                             str(contract.CallStatus.IN_PROGRESS)):
        return True
    demo_call.stop()
    return False


def _start_mapped_live(mode, url, sources, resident, mission, live_resident_id,
                       fake_resident_id):
    """Fake mode for a cohort resident with a live twin: start the real call for the live
    resident and today's scheduled live call. Returns (201, body), (409, error) when a live
    call is already running, or (0, {"reason": ...}) to fall back to simulated."""
    base_err = {"data_mode": str(mode), "sources": list(sources)}
    ok, why = demo_call.launcher_available()
    if not ok:
        return 0, {"reason": f"live call launcher unavailable ({why}); simulated fallback"}
    live_url = live_call_proxy.live_db_url(url, mode)
    try:
        with contract.connect(live_url) as lconn:
            if _busy_live_child(lconn):
                return 409, dict(base_err, error="call_in_progress",
                                 detail="A live call is already running on this server.")
            live_res = live_call_proxy.live_resident(lconn, live_resident_id)
            call = (live_call_proxy.today_scheduled_call(lconn, live_resident_id)
                    if live_res is not None else None)
    except Exception:
        if demo_call.status()["running"]:
            return 409, dict(base_err, error="call_in_progress",
                             detail="A live call is already running on this server.")
        return 0, {"reason": "the live database could not be read; simulated fallback"}
    if live_res is None:
        return 0, {"reason": "no live resident row for the mapped resident; simulated fallback"}
    if call is None:
        return 0, {"reason": "no scheduled live call today for this resident; "
                             "simulated fallback"}
    result = demo_call.start(live_res["id"], call["id"])
    if not result.get("ok"):
        return 0, {"reason": f"live call could not start "
                             f"({result.get('message') or 'no message'}); simulated fallback"}
    session = _new_live_session(mode, url, sources, resident, mission, live_res["id"], call,
                                write_cohort=True, live_url=live_url,
                                fake_resident_id=fake_resident_id)
    return 201, _live_body(session)


def _close_live_call(session):
    """After the dashboard terminated the child it started: close the live call row only if
    it is still scheduled or in_progress (the child had not closed it). An ended row is never
    touched."""
    live_url = session.get("live_url") or session["url"]
    try:
        with contract.connect(live_url) as conn:
            conn.execute(
                "update calls set status = %s, end_reason = %s, "
                "ended_at = coalesce(ended_at, now()) where id = %s and data_source = %s "
                "and status = any(%s)",
                [contract.CallStatus.DROPPED, contract.EndReason.LINE_DROP,
                 session["live_call_id"], contract.DataSource.LIVE,
                 [contract.CallStatus.SCHEDULED, contract.CallStatus.IN_PROGRESS]])
    except Exception:
        pass


# ---------- public functions (also called by tests) ----------

def _remember(session):
    with _LOCK:
        if len(_SESSIONS) >= MAX_SESSIONS:
            oldest = min(_SESSIONS, key=lambda k: _SESSIONS[k]["created"])
            _SESSIONS.pop(oldest, None)
        _SESSIONS[session["call_id"]] = session


def _new_sim_session(mode, url, sources, resident, mission, reason=None, write_cohort=None):
    call_id = str(uuid.uuid4())
    seed = int.from_bytes(hashlib.sha256(call_id.encode()).digest()[:8], "big")
    rng = random.Random(seed)
    session = {
        "call_id": call_id, "call_mode": "simulated", "data_mode": mode, "url": url,
        "sources": list(sources), "resident_id": resident["id"], "resident": resident,
        "mission": mission, "started_at": _now(), "created": _now(),
        "rng": [rng.random() for _ in range(int(DURATION_S * LEVELS_PER_S) + 8)]}
    session.update({"completed": False, "cancelled": False, "report": None, "outcome": None,
                    "reason": reason,
                    "write_cohort": (mode == contract.DataSource.FAKE
                                     if write_cohort is None else write_cohort)})
    _remember(session)
    return session


def start_call(conn, sources, mode, url, resident_id):
    """Start a demo call. Returns (status_code, body). 201 on success."""
    mode = contract.DataSource(mode)
    base_err = {"data_mode": str(mode), "sources": list(sources)}
    if mode == contract.DataSource.SIM:
        return 404, dict(base_err, error="not_available",
                         detail="Demo calls are available in fake and live data modes only.")
    if mode == contract.DataSource.FAKE:
        r = conn.execute(
            "select resident_id, first_name, last_name, room, floor, floor_label "
            "from cohort_residents where resident_id = %s and data_source = %s",
            [resident_id, contract.DataSource.FAKE]).fetchone()
        if r is None:
            return 404, dict(base_err, error="not_found",
                             detail="There is no such record in this data mode.")
        _day, today = _today_row(conn, resident_id)
        if today is None:
            return 400, dict(base_err, error="no_today_call",
                             detail="This resident has no call scheduled today.")
        mission_row = _mission_row(conn, resident_id)
        mission = ({"id": str(mission_row["id"]), "title": mission_row["title"]}
                   if mission_row is not None else None)
        resident = {"id": str(r["resident_id"]),
                    "name": " ".join(filter(None, [r["first_name"], r["last_name"]])),
                    "room": r["room"], "floor": r["floor"], "floor_label": r["floor_label"]}
        live_rid = demo_call.live_resident_for(r["resident_id"])
        if live_rid is not None:
            status, live_body = _start_mapped_live(mode, url, sources, resident, mission,
                                                   live_rid, str(r["resident_id"]))
            if status in (201, 409):
                return status, live_body
            reason = live_body["reason"]
            session = _new_sim_session(mode, url, sources, resident, mission, reason=reason)
            body = _base_payload(session)
            body.update({"state": "connecting", "reason": reason})
            return 201, body
        session = _new_sim_session(mode, url, sources, resident, mission)
        body = _base_payload(session)
        body.update({"state": "connecting"})
        return 201, body
    # live mode
    resident_row, call = _live_lookup(conn, resident_id)
    if resident_row is None:
        return 404, dict(base_err, error="not_found",
                         detail="There is no such record in this data mode.")
    resident = {"id": str(resident_row["id"]),
                "name": " ".join(filter(None, [resident_row["first_name"],
                                               resident_row["last_name"]])),
                "room": None, "floor": None, "floor_label": None}
    if _busy_live_child(conn):
        return 409, dict(base_err, error="call_in_progress",
                         detail="A live call is already running on this server.")
    reason = None
    started = None
    if call is None:
        reason = "no scheduled live call today for this resident; simulated fallback"
    elif not demo_call.live_call(conn, resident_id, call["id"]):
        reason = "the call row is not live; simulated fallback"
    else:
        result = demo_call.start(resident_id, call["id"])
        if result.get("ok"):
            started = call
        else:
            reason = f"live call could not start ({result.get('message') or 'no message'}); " \
                     "simulated fallback"
    if started is None:
        session = _new_sim_session(mode, url, sources, resident, None, reason=reason,
                                   write_cohort=False)
        body = _base_payload(session)
        body.update({"state": "connecting", "reason": reason})
        return 201, body
    session = _new_live_session(mode, url, sources, resident, None, resident_row["id"],
                                started, write_cohort=False)
    return 201, _live_body(session)


def _get_session(call_id):
    with _LOCK:
        return _SESSIONS.get(call_id)


def get_call(url, call_id):
    """The GET payload for a session, advancing a simulated session's clock and completing
    it once its timer has ended. Returns (status_code, body)."""
    session = _get_session(call_id)
    if session is None:
        return 404, {"error": "not_found", "detail": "There is no such call in this session."}
    elapsed = _now() - session["started_at"]
    if session["call_mode"] == _LIVE_MODE:
        return 200, _live_payload(session, elapsed)
    with _LOCK:
        if (not session["completed"] and not session["cancelled"]
                and elapsed >= DURATION_S):
            _complete_sim(session)
        return 200, _sim_payload(session, elapsed)


def complete_call(call_id):
    """Force-complete a simulated session (idempotent). Returns (status_code, body)."""
    session = _get_session(call_id)
    if session is None:
        return 404, {"error": "not_found", "detail": "There is no such call in this session."}
    if session["call_mode"] == _LIVE_MODE:
        return 409, {"error": "not_simulated",
                     "detail": "Only a simulated call can be completed by this endpoint.",
                     "data_mode": session["data_mode"]}
    if session["cancelled"]:
        return 409, {"error": "cancelled", "detail": "This call was cancelled.",
                     "data_mode": session["data_mode"]}
    with _LOCK:
        elapsed = _now() - session["started_at"]
        if not session["completed"]:
            _complete_sim(session)
        return 200, _sim_payload(session, max(elapsed, DURATION_S))


def cancel_call(call_id):
    """Cancel a simulated session: state failed, no cohort writes. Returns (status, body)."""
    session = _get_session(call_id)
    if session is None:
        return 404, {"error": "not_found", "detail": "There is no such call in this session."}
    if session["call_mode"] == _LIVE_MODE:
        # Only a live call whose child this server started and is still running can be
        # cancelled here; anything else (a session without a tracked child) is refused.
        if demo_call.running_call_id() != str(session["live_call_id"]):
            return 409, {"error": "not_simulated",
                         "detail": "A live call is stopped in its browser page, not here.",
                         "data_mode": session["data_mode"]}
        with _LOCK:
            if not session["completed"] and not session["cancelled"]:
                demo_call.stop()
                _close_live_call(session)
                session["cancelled"] = True
            elapsed = _now() - session["started_at"]
            return 200, _live_payload(session, elapsed)
    with _LOCK:
        elapsed = _now() - session["started_at"]
        if not session["completed"]:
            session["cancelled"] = True
            session["ended_elapsed"] = min(elapsed, DURATION_S)
        return 200, _sim_payload(session, session.get("ended_elapsed", elapsed))


def _seed_cohort_module():
    path = contract.ROOT / "scripts/seed_cohort.py"
    spec = importlib.util.spec_from_file_location("seed_cohort", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def reset_cohort(url):
    """Restore the seeded fake cohort (re-runs scripts/seed_cohort.py apply) and forget every
    in-memory session. Fake mode only. Returns (status, body)."""
    with contract.connect(url) as conn:
        summary = _seed_cohort_module().apply(conn)
    with _LOCK:
        _SESSIONS.clear()
    return 200, {"ok": True, "reset": True, "data_mode": str(contract.DataSource.FAKE),
                 "sources": [str(contract.DataSource.FAKE)], "summary": summary}


# ---------- routes ----------

def add_routes(app, url, sources, mode):
    """Register the additive /api/v2/demo/* JSON routes on the existing FastAPI app."""

    def error(status, code, detail):
        return JSONResponse(status_code=status, content={
            "error": code, "detail": detail, "data_mode": str(mode),
            "sources": list(sources())})

    @app.post("/api/v2/demo/call")
    async def demo_start(request: Request):
        try:
            body = await request.json()
        except Exception:
            return error(400, "bad_request", "Send JSON with a resident_id.")
        raw = body.get("resident_id") if isinstance(body, dict) else None
        if not isinstance(raw, str):
            return error(400, "bad_request", "Send JSON with a resident_id.")
        try:
            rid = uuid.UUID(raw)
        except ValueError:
            return error(404, "not_found", "There is no such record in this data mode.")
        with contract.connect(url) as conn:
            status, payload = start_call(conn, sources(), mode, url, rid)
        return JSONResponse(status_code=status, content=payload)

    @app.get("/api/v2/demo/call/{call_id}")
    def demo_get(call_id: str):
        try:
            cid = str(uuid.UUID(call_id))
        except ValueError:
            return error(404, "not_found", "There is no such call in this session.")
        status, payload = get_call(url, cid)
        if status != 200:
            return JSONResponse(status_code=status, content=dict(
                payload, data_mode=str(mode), sources=list(sources())))
        return payload

    @app.post("/api/v2/demo/call/{call_id}/complete")
    def demo_complete(call_id: str):
        try:
            cid = str(uuid.UUID(call_id))
        except ValueError:
            return error(404, "not_found", "There is no such call in this session.")
        status, payload = complete_call(cid)
        if status != 200:
            return JSONResponse(status_code=status, content=dict(
                payload, data_mode=str(mode), sources=list(sources())))
        return payload

    @app.post("/api/v2/demo/call/{call_id}/cancel")
    def demo_cancel(call_id: str):
        try:
            cid = str(uuid.UUID(call_id))
        except ValueError:
            return error(404, "not_found", "There is no such call in this session.")
        status, payload = cancel_call(cid)
        if status != 200:
            return JSONResponse(status_code=status, content=dict(
                payload, data_mode=str(mode), sources=list(sources())))
        return payload

    @app.post("/api/v2/demo/reset")
    def demo_reset():
        if mode != contract.DataSource.FAKE:
            return error(403, "not_allowed",
                         "Resetting the demo cohort is fake data only.")
        status, payload = reset_cohort(url)
        return JSONResponse(status_code=status, content=payload)
