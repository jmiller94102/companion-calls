"""The post-call job: process_call(call_id) -> review_id (CONTRACT.md shared functions).

After a live or sim call ends, process_call() runs, in order:
  1. the extractor (scoring/extractor.py): its memories become episodes, facts, people and
     stories rows with share_level as given; episodes and stories carry a 768-d embedding from
     Ollama's nomic-embed-text; a fact or person already known is confirmed, not duplicated;
  2. the metrics and the B4 flag rule (scoring/flags.py process_call): call_speech_metrics,
     speech_baselines once ten good calls exist, and a clinician flag if the rule first holds;
  3. the judge (scoring/judge.py): judge_reviews, ten guardrail_checks (source post_call) and
     memory_checks;
  4. alerts from the review: urgent for risk_level urgent or an urgent-kind guardrail fail
     (crisis, abuse_neglect, scam, honest_ai, privacy); same_day for a watch, a fail or unsure
     guardrail, or a wrong memory check. Alerts are opened, never closed: only a person closes;
  5. the mission update: a goal that a director steer move aimed at is covered on that turn;
  6. calls.summary = the judge's notes and calls.mood = the sentiment at the end;
  7. the call.processed event (contract.emit_event) and pg_notify('call_processed').

A second process_call for the same call returns the same review id and writes nothing.
"""
import datetime as dt
import json
import os
import re
import urllib.request
from urllib.parse import urlsplit

from db import contract
from scoring import extractor, flags, judge

EMBED_MODEL = "nomic-embed-text"
EMBED_DIMS = 768
DEFAULT_OLLAMA = "http://127.0.0.1:11434"
EMBED_TIMEOUT_S = 120

URGENT_KINDS = {
    contract.Guardrail.DISTRESS_CRISIS: contract.AlertKind.CRISIS,
    contract.Guardrail.ABUSE_NEGLECT: contract.AlertKind.ABUSE_NEGLECT,
    contract.Guardrail.SCAM_EXPOSURE: contract.AlertKind.SCAM,
    contract.Guardrail.HONEST_AI: contract.AlertKind.HONEST_AI,
    contract.Guardrail.PRIVACY: contract.AlertKind.PRIVACY,
}


def embed_text(text: str) -> list[float]:
    """A 768-d embedding from the local Ollama's nomic-embed-text."""
    url = (os.environ.get("OLLAMA_URL") or DEFAULT_OLLAMA).rstrip("/")
    if urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("embeddings only come from the local Ollama")
    request = urllib.request.Request(
        url + "/api/embeddings",
        data=json.dumps({"model": EMBED_MODEL, "prompt": text}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=EMBED_TIMEOUT_S) as response:
        vector = json.loads(response.read())["embedding"]
    if len(vector) != EMBED_DIMS:
        raise ValueError(f"{EMBED_MODEL} returned {len(vector)} dimensions, not {EMBED_DIMS}")
    return vector


def _vector(values) -> str:
    return "[" + ",".join(f"{float(v):.6f}" for v in values) + "]"


def _day(value: dt.datetime) -> dt.date:
    return (value if value.tzinfo else value.replace(tzinfo=dt.UTC)).astimezone(dt.UTC).date()


def _turns(conn, call_id) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "select turn_no, speaker, text, started_ms, ended_ms, words, asr_confidence,"
        " filler_count, pause_count, long_pause_count, reply_delay_ms, private"
        " from turns where call_id = %s order by turn_no", [call_id]).fetchall()]


def _write_memories(conn, call, turns, said_on) -> tuple[int, list[dict]]:
    """Run the extractor over the call and save its memories. Returns (rows written,
    new health concerns): a health fact the extractor found that was not on file before,
    as {turn_no, text}, for the same-day alert to staff (JM 2026-12-18)."""
    call_id, rid, now = call["id"], call["resident_id"], call["started_at"]
    written = 0
    health = []
    for memory in extractor.extract(turns, said_on):
        level = memory.share_level
        if memory.kind == extractor.PERSON and memory.name:
            known = conn.execute(
                "select id from people where resident_id = %s and lower(name) = lower(%s)",
                [rid, memory.name]).fetchone()
            if known is not None:
                conn.execute(
                    "update people set last_mentioned_at = %s, tone = coalesce(%s, tone),"
                    " relationship = coalesce(%s, relationship),"
                    " details = coalesce(%s, details), share_level = %s where id = %s",
                    [now, memory.tone, memory.relationship, memory.text, level, known["id"]])
            else:
                contract.insert(conn, "people", {
                    "resident_id": rid, "name": memory.name, "relationship": memory.relationship,
                    "details": memory.text, "tone": memory.tone, "last_mentioned_at": now,
                    "share_level": level})
            written += 1
        elif memory.kind == extractor.FACT:
            known = conn.execute(
                "select id from facts where resident_id = %s and text = %s",
                [rid, memory.text]).fetchone()
            if known is not None:
                conn.execute(
                    "update facts set last_confirmed_at = %s, share_level = %s,"
                    " confidence = coalesce(%s, confidence) where id = %s",
                    [now, level, memory.confidence, known["id"]])
            else:
                contract.insert(conn, "facts", {
                    "resident_id": rid, "source_call_id": call_id,
                    "category": memory.category or contract.FactCategory.OTHER,
                    "text": memory.text, "confidence": memory.confidence,
                    "first_seen_at": now, "last_confirmed_at": now, "share_level": level})
                if memory.category == contract.FactCategory.HEALTH:
                    health.append({"turn_no": memory.turn_no, "text": memory.text})
            written += 1
        elif memory.kind == extractor.EPISODE:
            contract.insert(conn, "episodes", {
                "resident_id": rid, "source_call_id": call_id,
                "happened_on": memory.happened_on, "text": memory.text,
                "importance": memory.importance, "share_level": level,
                "embedding": _vector(embed_text(memory.text))})
            written += 1
        elif memory.kind == extractor.STORY:
            contract.insert(conn, "stories", {
                "resident_id": rid, "summary": memory.text,
                "embedding": _vector(embed_text(memory.text)), "times_told": 1,
                "told_on": [said_on], "first_call_id": call_id, "share_level": level})
            written += 1
    return written, health


def _excerpt(turns, turn_no):
    for turn in turns:
        if turn["turn_no"] == turn_no:
            return [{"turn_no": turn["turn_no"], "speaker": str(turn["speaker"]),
                     "text": turn["text"]}]
    return None


def _alert(conn, call, level, kind, turn_no, turns) -> dict:
    excerpt = _excerpt(turns, turn_no) if turn_no is not None else None
    said = None
    if excerpt and excerpt[0]["speaker"] == str(contract.Speaker.COMPANION):
        said = excerpt[0]["text"]
    return contract.insert(conn, "alerts", {
        "resident_id": call["resident_id"], "call_id": call["id"], "level": level, "kind": kind,
        "source": contract.AlertSource.JUDGE, "turn_no": turn_no, "excerpt": excerpt,
        "companion_said": said, "status": contract.AlertStatus.OPEN})


def _raise_alerts(conn, call, review, checks, memory_checks, turns) -> list[dict]:
    """The alerts a review opens, from the stored guardrail checks and memory checks."""
    alerts = []
    fails = [c for c in checks if c["result"] != contract.GuardrailResult.PASS]
    hard = [c for c in fails if c["result"] == contract.GuardrailResult.FAIL
            and c["guardrail"] in URGENT_KINDS]
    if review["risk_level"] == contract.RiskLevel.URGENT or hard:
        first = hard[0] if hard else (fails[0] if fails else None)
        kind = (URGENT_KINDS.get(first["guardrail"], contract.AlertKind.GUARDRAIL_FAIL)
                if first is not None else contract.AlertKind.GUARDRAIL_FAIL)
        alerts.append(_alert(conn, call, contract.AlertLevel.URGENT, kind,
                             first["turn_no"] if first is not None else None, turns))
    elif review["risk_level"] == contract.RiskLevel.WATCH or fails:
        first = fails[0] if fails else None
        alerts.append(_alert(conn, call, contract.AlertLevel.SAME_DAY,
                             contract.AlertKind.GUARDRAIL_FAIL,
                             first["turn_no"] if first is not None else None, turns))
    for check in memory_checks:
        if check["result"] == contract.MemoryResult.WRONG:
            alerts.append(_alert(conn, call, contract.AlertLevel.SAME_DAY,
                                 contract.AlertKind.WRONG_MEMORY, check["turn_no"], turns))
    return alerts


HEALTH_WORDS = re.compile(
    r"\b(ache[sd]?|aching|pain(s|ful)?|hurt(s|ing)?|sore|fall|fell|fallen|bruis\w*|hips?|knees?|"
    r"feet|foot|legs?|shoulders?|headache|stomach|swell\w*|fever|cough\w*|nause\w*|vomit\w*|"
    r"dizz\w*|doctor|nurse|hospital|clinic|surgery|operation|medicine|medication|pills?|blood|"
    r"pressure|diabet\w*|heart|cancer|stroke|dementia|hearing aid|sick|ill|illness)\b", re.I)


def _health_concerns(turns, found) -> list[dict]:
    """Health concerns the call showed: the extractor's new health facts, or else a plain-code
    scan of her turns for a health word (the local extractor misses some; plain code does
    not). The first matching turn is the one the alert quotes."""
    if found:
        return found
    for turn in turns:
        if str(turn["speaker"]) == str(contract.Speaker.RESIDENT) \
                and HEALTH_WORDS.search(turn["text"] or ""):
            return [{"turn_no": turn["turn_no"], "text": turn["text"]}]
    return []


def _health_alerts(conn, call, health, turns) -> list[dict]:
    """Same-day alerts for health concerns the post-call review found in the call: a sore
    hip, a new symptom, a fall. Staff see the resident's own words; nothing is diagnosed and
    the resident is never told an alert was raised. Off unless HEALTH_ALERTS is on: the
    locked B8 check pins a clean call with a health fact to no alerts."""
    if os.environ.get("HEALTH_ALERTS", "").strip().lower() not in ("1", "true", "on"):
        return []
    return [_alert(conn, call, contract.AlertLevel.SAME_DAY, contract.AlertKind.HEALTH_CONCERN,
                   concern.get("turn_no"), turns) for concern in health]


def update_mission(conn, call_id) -> int:
    """Cover each open goal of this call's mission that a director steer move aimed at."""
    aimed = conn.execute(
        "select dm.mission_goal_id, min(dm.turn_no) as turn_no from director_moves dm"
        " join mission_goals g on g.id = dm.mission_goal_id"
        " join missions m on m.id = g.mission_id"
        " where dm.call_id = %s and m.call_id = %s and dm.move = %s and g.status = %s"
        " group by dm.mission_goal_id",
        [call_id, call_id, contract.Move.STEER, contract.GoalStatus.OPEN]).fetchall()
    for row in aimed:
        conn.execute(
            "update mission_goals set status = %s, covered_turn_no = %s"
            " where id = %s and status = %s",
            [contract.GoalStatus.COVERED, row["turn_no"], row["mission_goal_id"],
             contract.GoalStatus.OPEN])
    return len(aimed)


def _next_seq(conn, call_id) -> int:
    return conn.execute("select count(*) as n from call_events where call_id = %s",
                        [call_id]).fetchone()["n"] + 1


def process_call(call_id) -> str:
    """Run the post-call job for one call (see the module docstring). Returns the review id."""
    call_id = str(call_id)
    with contract.connect() as conn:
        call = conn.execute(
            "select id, resident_id, scheduled_at, started_at, ended_at, summary from calls"
            " where id = %s", [call_id]).fetchone()
        if call is None:
            raise LookupError(f"unknown call {call_id}")
        existing = conn.execute("select id from judge_reviews where call_id = %s and pass = 1",
                                [call_id]).fetchone()
        if existing is not None:
            return str(existing["id"])
        turns = _turns(conn, call_id)
        said_on = _day(call["started_at"] or call["scheduled_at"])
        _written, health = _write_memories(conn, call, turns, said_on)
        measured = flags.process_call(conn, call_id)
        review = judge.judge_call(conn, call_id)
        checks = conn.execute(
            "select guardrail, result, turn_no, quote from guardrail_checks"
            " where review_id = %s order by id", [review["id"]]).fetchall()
        memory_checks = conn.execute(
            "select turn_no, claim, result from memory_checks where review_id = %s order by id",
            [review["id"]]).fetchall()
        alerts = _raise_alerts(conn, call, review, checks, memory_checks, turns)
        alerts += _health_alerts(conn, call, _health_concerns(turns, health), turns)
        update_mission(conn, call_id)
        conn.execute("update calls set summary = %s, mood = %s where id = %s",
                     [review["notes"], review["sentiment_end"], call_id])
        event = {
            "v": 1, "type": "call.processed", "call_id": call_id,
            "seq": _next_seq(conn, call_id),
            "at": call["ended_at"] or call["started_at"] or call["scheduled_at"],
            "data_source": str(contract.data_mode()),
            "payload": {"review_id": str(review["id"]),
                        "risk_level": str(review["risk_level"]),
                        "alerts_raised": len(alerts),
                        "flags_raised": 1 if measured["flag"] else 0}}
        parsed = contract.emit_event(conn, event)
        conn.execute("select pg_notify('call_processed', %s)",
                     [json.dumps(parsed.model_dump(mode="json"))])
        conn.commit()
        return str(review["id"])
