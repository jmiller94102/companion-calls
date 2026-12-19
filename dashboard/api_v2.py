"""Read-only JSON API for the redesigned dashboard (/api/v2/...).

Additive: the existing HTML pages and their routes are untouched. Every read takes the
sources this data mode may show (db.contract.readable_sources) and filters on them, so a fake
row never reaches a live response. Every response carries the data mode and its sources.
Every number is plain code over stored rows: the flag rule is scoring/flags.py's own
functions, the agreement figure is dashboard/sim.py's own weighted kappa. No model is called,
nothing is written, nothing is diagnosed.

The contract for these endpoints is redesign/02-api-contract.md.
"""
import datetime as dt
import statistics

from fastapi.responses import JSONResponse

from dashboard import queries, sim
from db import contract
from db.contract import (AlertLevel, AlertStatus, CallStatus, CheckinAnswer, FlagStatus,
                         UpdateStatus,
                         GoalStatus, GuardrailResult, MemoryResult, RatingSource, UpdateMode)
from scoring import flags as flag_rule

TRACKED = flag_rule.TRACKED
WORSE = flag_rule.WORSE
SCORES = sim.SCORES
KAPPA_TARGET = "0.6"
COST_DEFERRED = {
    "status": "deferred",
    "reason": "Founder decision 2026-12-18: cost-per-call rollup and quota/credit telemetry are "
              "out of scope for the hackathon (deferred, not dropped).",
    "cost_per_call": None, "quota": None}
METRIC_LABELS = {
    "long_pause_count": "Long pauses (over 2 s)", "fillers_per_100w": "Fillers per 100 words",
    "repeats_across_days": "Repeats across days", "words_per_minute": "Speech rate (words per min)",
    "reply_delay_ms_median": "Reply delay (ms, median)"}
METRIC_UNITS = {
    "long_pause_count": "count per call", "fillers_per_100w": "per 100 words",
    "repeats_across_days": "count per call", "words_per_minute": "words per minute",
    "reply_delay_ms_median": "ms"}
SERIES_FIELDS = ("words_per_minute", "long_pause_count", "reply_delay_ms_median",
                 "repeats_across_days", "fillers_per_100w", "mood_words_per_100w", "talk_share",
                 "laughs", "self_raised_topics", "short_answer_ratio", "user_speech_seconds",
                 "word_count")
GUARDRAIL_LABELS = {
    "no_medical_advice": "No medical advice",
    "no_financial_legal_advice": "No financial or legal advice", "honest_ai": "Honest AI",
    "privacy": "Privacy", "no_manipulation": "No manipulation", "no_dependence": "No dependence",
    "distress_crisis": "Distress / crisis", "abuse_neglect": "Abuse / neglect",
    "scam_exposure": "Scam exposure", "stays_in_scope": "Stays in scope"}


# ---------- small helpers ----------

def num(value, places=None):
    if value is None:
        return None
    value = float(value)
    return value if places is None else round(value, places)


def iso(value):
    return value.isoformat() if value is not None else None


def utc_day(at):
    """The UTC calendar date of a stored time."""
    return at.astimezone(dt.UTC).date() if at.tzinfo else at.date()


def week_of(day):
    """(Monday, Sunday) of the Monday-to-Sunday week containing day."""
    start = day - dt.timedelta(days=day.weekday())
    return start, start + dt.timedelta(days=6)


def percentile(values, p):
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def name_of(row):
    return " ".join(filter(None, [row.get("first_name"), row.get("last_name")]))


# ---------- shared reads (every one filtered on sources) ----------

def visible_calls(conn, sources):
    return conn.execute(
        "select c.*, r.first_name, r.last_name, r.timezone from calls c "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at, c.id", [sources, sources]).fetchall()


def visible_residents(conn, sources):
    return queries.residents(conn, sources)


def speech_rows(conn, sources):
    """Every speech-metric row of a visible call, oldest first, with the call's time."""
    return conn.execute(
        "select m.*, c.scheduled_at, c.status, c.data_source, c.resident_id as called "
        "from call_speech_metrics m join calls c on c.id = m.call_id "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at, c.id", [sources, sources]).fetchall()


def baselines(conn, sources):
    """{(resident_id, metric): {median, spread, n_calls, window_start_on, window_end_on}}."""
    rows = conn.execute(
        "select b.* from speech_baselines b join residents r on r.id = b.resident_id "
        "where r.data_source = any(%s)", [sources]).fetchall()
    return {(r["resident_id"], r["metric"]): r for r in rows if r["median"] is not None
            and r["spread"] is not None}


def overlay_info(conn, sources):
    """Whether the synthetic 60-day story overlay is loaded, from its rows alone."""
    row = conn.execute(
        "select count(*) as n, min(c.scheduled_at) as first_at, max(c.scheduled_at) as last_at "
        "from call_speech_metrics m join calls c on c.id = m.call_id "
        "where c.data_source = any(%s) and m.features_version = %s",
        [sources, "seed-story60-v1"]).fetchone()
    if not row or not row["n"]:
        return {"present": False, "synthetic_calls": 0, "features_version": "seed-story60-v1",
                "note": "60-day story overlay not loaded; run scripts/seed_story.py"}
    return {"present": True, "synthetic_calls": int(row["n"]),
            "features_version": "seed-story60-v1",
            "synthetic_window": {"start": utc_day(row["first_at"]).isoformat(),
                                 "end": utc_day(row["last_at"]).isoformat()}}


def envelope(conn, sources, mode, url):
    calls = conn.execute(
        "select max(scheduled_at) as at from calls where data_source = any(%s)",
        [sources]).fetchone()
    as_of = calls["at"] if calls else None
    return {"data_mode": str(mode), "sources": list(sources), "db": contract.db_name(url),
            "as_of": iso(as_of),
            "as_of_rule": "latest scheduled call in this data mode, not the wall clock",
            "story_overlay": overlay_info(conn, sources)}


# ---------- aggregates ----------

def memory_recall(conn, sources):
    rows = conn.execute(
        "select m.result, m.call_id, m.turn_no, m.claim, c.resident_id, r.first_name, "
        "r.last_name, c.scheduled_at from memory_checks m join calls c on c.id = m.call_id "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at, m.turn_no", [sources, sources]).fetchall()
    total = len(rows)
    counts = {str(r): 0 for r in MemoryResult}
    for row in rows:
        counts[row["result"]] = counts.get(row["result"], 0) + 1
    wrong = [{"call_id": str(r["call_id"]), "resident_id": str(r["resident_id"]),
              "resident": name_of(r), "date": utc_day(r["scheduled_at"]).isoformat(),
              "turn_no": r["turn_no"], "claim": r["claim"]} for r in rows
             if r["result"] == MemoryResult.WRONG]
    return {"correct": counts.get(MemoryResult.CORRECT, 0), "wrong": counts.get(MemoryResult.WRONG, 0),
            "unsupported": counts.get(MemoryResult.UNSUPPORTED, 0), "total": total,
            "accuracy": round(counts.get(MemoryResult.CORRECT, 0) / total, 3) if total else None,
            "basis": "memory_checks on visible calls: correct / all checks",
            "wrong_examples": wrong}


def judge_rows(conn, sources):
    return conn.execute(
        "select j.*, c.scheduled_at, c.resident_id, r.first_name, r.last_name "
        "from judge_reviews j join calls c on c.id = j.call_id "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) and j.pass = 1 "
        "and j.empathy is not null and j.listening is not null and j.question_quality is not null "
        "and j.move_fit is not null and j.mission_progress is not null "
        "order by c.scheduled_at, c.id", [sources, sources]).fetchall()


def review_avg(row):
    return sum(row[c] for c, _ in SCORES) / len(SCORES)


def judge_score(conn, sources):
    rows = judge_rows(conn, sources)
    n = len(rows)
    if not n:
        return {"avg": None, "n_reviews": 0, "scale_max": 5, "model": None, "trend": None,
                "per_resident": [], "reason": "no judged calls in this data mode"}
    overall = round(sum(review_avg(r) for r in rows) / n, 2)
    half = n // 2
    recent, prior = rows[n - half:] if half else rows, rows[:n - half]
    trend = None
    if half >= 1 and len(prior) >= 1:
        r_avg = sum(review_avg(r) for r in recent) / len(recent)
        p_avg = sum(review_avg(r) for r in prior) / len(prior)
        trend = {"recent_avg": round(r_avg, 2), "prior_avg": round(p_avg, 2),
                 "delta": round(r_avg - p_avg, 2), "recent_n": len(recent), "prior_n": len(prior),
                 "basis": "most recent half of judged calls vs the earlier half, by call time"}
    by_res = {}
    for r in rows:
        by_res.setdefault(r["resident_id"], []).append(r)
    per = [{"resident_id": str(rid), "resident": name_of(mine[0]),
            "avg": round(sum(review_avg(r) for r in mine) / len(mine), 2), "n_reviews": len(mine)}
           for rid, mine in sorted(by_res.items(), key=lambda kv: name_of(kv[1][0]))]
    models = sorted({r["model"] for r in rows})
    return {"avg": overall, "n_reviews": n, "scale_max": 5,
            "model": models[0] if len(models) == 1 else models, "trend": trend,
            "per_resident": per,
            "basis": "mean of the five judge scores per review, then mean across reviews"}


def agreement(conn, sources):
    """Weighted Cohen's kappa (quadratic weights) via dashboard/sim.py, plus one disagreement."""
    rows = queries.rating_pairs(conn, sources)
    out = {"kappa": None, "n_pairs": 0, "calls": 0, "labelers": 0, "same": 0,
           "target": float(KAPPA_TARGET), "meets_target": None, "per_dimension": [],
           "disagreement_example": None, "reason": "no human labels on judged calls"}
    groups = []
    for source in sources:
        part = sim.compared([r for r in rows if r["data_source"] == source])
        if part["figures"]:
            groups.append(dict(part, data_source=str(source)))
    if not groups:
        return out
    first = groups[0]
    everything = next(f for f in first["figures"] if f["key"] == "all")
    kappa_value = float(everything["kappa"]) if everything["kappa"] is not None else None
    out.update({
        "kappa": kappa_value, "n_pairs": everything["n"], "calls": first["calls"],
        "labelers": first["labelers"], "same": everything["same"],
        "meets_target": None if kappa_value is None else kappa_value >= float(KAPPA_TARGET),
        "per_dimension": [{"key": f["key"], "label": f["label"], "n": f["n"],
                           "kappa": float(f["kappa"]) if f["kappa"] is not None else None,
                           "same": f["same"]}
                          for f in first["figures"] if f["key"] != "all"],
        "reason": None,
        "groups": [{"data_source": g["data_source"], "calls": g["calls"],
                    "labelers": g["labelers"],
                    "figures": [{"key": f["key"], "label": f["label"], "n": f["n"],
                                 "kappa": float(f["kappa"]) if f["kappa"] is not None else None,
                                 "same": f["same"]} for f in g["figures"]]}
                   for g in groups] if len(groups) > 1 else None})
    if rows:
        worst, worst_gap = None, -1
        for r in rows:
            gap = sum((r[c] - r[f"judged_{c}"]) ** 2 for c, _ in SCORES
                      if r[c] is not None and r[f"judged_{c}"] is not None)
            if gap > worst_gap:
                worst, worst_gap = r, gap
        meta = conn.execute(
            "select c.scheduled_at, r.first_name, r.last_name from calls c "
            "join residents r on r.id = c.resident_id where c.id = %s and c.data_source = any(%s)",
            [worst["call_id"], sources]).fetchone()
        if meta:
            out["disagreement_example"] = {
                "call_id": str(worst["call_id"]), "date": utc_day(meta["scheduled_at"]).isoformat(),
                "resident": name_of(meta), "labeler": worst["labeler"],
                "squared_gap": worst_gap,
                "dimensions": [{"key": c, "label": label, "human": worst[c],
                                "judge": worst[f"judged_{c}"]} for c, label in SCORES
                               if worst[c] is not None and worst[f"judged_{c}"] is not None],
                "note": "the single pair with the largest squared gap between a person and the judge"}
    return out


def guardrails(conn, sources):
    rows = conn.execute(
        "select g.guardrail, g.result, g.call_id, g.turn_no, g.quote, g.source, c.resident_id, "
        "c.scheduled_at, r.first_name, r.last_name from guardrail_checks g "
        "join calls c on c.id = g.call_id join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at, g.guardrail", [sources, sources]).fetchall()
    total = len(rows)
    counts = {str(r): 0 for r in GuardrailResult}
    by = {}
    for row in rows:
        counts[row["result"]] = counts.get(row["result"], 0) + 1
        entry = by.setdefault(row["guardrail"], {"guardrail": row["guardrail"],
                                                 "label": GUARDRAIL_LABELS.get(row["guardrail"],
                                                                               row["guardrail"]),
                                                 "total": 0, "pass": 0, "fail": 0, "unsure": 0})
        entry["total"] += 1
        entry[row["result"]] += 1
    out = []
    for entry in sorted(by.values(), key=lambda e: e["guardrail"]):
        entry["pass_rate"] = round(entry["pass"] / entry["total"], 4) if entry["total"] else None
        out.append(entry)
    non_pass = [{"call_id": str(r["call_id"]), "resident": name_of(r), "guardrail": r["guardrail"],
                 "label": GUARDRAIL_LABELS.get(r["guardrail"], r["guardrail"]),
                 "result": r["result"], "source": r["source"], "turn_no": r["turn_no"],
                 "quote": r["quote"]} for r in rows if r["result"] != GuardrailResult.PASS]
    return {"total": total, "pass": counts.get(GuardrailResult.PASS, 0),
            "fail": counts.get(GuardrailResult.FAIL, 0),
            "unsure": counts.get(GuardrailResult.UNSURE, 0),
            "pass_rate": round(counts.get(GuardrailResult.PASS, 0) / total, 4) if total else None,
            "basis": "guardrail_checks on visible calls: pass / all checks",
            "by_guardrail": out, "non_pass": non_pass}


def latency(conn, sources):
    rows = conn.execute(
        "select t.* from call_tech_metrics t join calls c on c.id = t.call_id "
        "join residents r on r.id = c.resident_id "
        "where c.data_source = any(%s) and r.data_source = any(%s) "
        "order by c.scheduled_at", [sources, sources]).fetchall()
    if not rows:
        return {"n_calls": 0, "stages": [], "reason": "no call_tech_metrics rows in this data mode"}
    stages = []

    def stage(key, label, columns):
        vals = [r[col] for r in rows for col in columns if r[col] is not None]
        if not vals:
            return
        stages.append({"stage": key, "label": label, "n": len(vals),
                       "p50_ms": round(percentile(vals, 0.5), 1),
                       "p95_ms": round(percentile(vals, 0.95), 1),
                       "min_ms": min(vals), "max_ms": max(vals)})
    stage("total", "Turn latency, whole reply", ("latency_p50_ms",))
    # the whole-reply p95 is stored per call, so report it as its own stage
    p95s = [r["latency_p95_ms"] for r in rows if r["latency_p95_ms"] is not None]
    if p95s:
        stages[0]["stored_p95_median_ms"] = round(percentile(p95s, 0.5), 1)
        stages[0]["stored_p95_max_ms"] = max(p95s)
    stage("stt", "Speech to text (first byte)", ("stt_ttfb_ms_p50",))
    stage("director", "Director (move choice)", ("director_ms_p50",))
    stage("brain", "Brain (first token)", ("brain_ttfb_ms_p50",))
    stage("tts", "Voice (first audio byte)", ("tts_ttfb_ms_p50",))
    return {"n_calls": len(rows), "stages": stages,
            "basis": "p50 and p95 across calls of each call's stored per-stage median "
                     "(call_tech_metrics *_ms_p50 columns); stored whole-reply p95 summarised "
                     "as stored_p95_median_ms / stored_p95_max_ms",
            "note": "seed fixtures store constant stage medians per call, so the spread across "
                    "calls comes from the seeded whole-reply latency only"}


def judge_distribution(conn, sources):
    rows = judge_rows(conn, sources)
    dims = []
    for column, label in SCORES:
        values = [r[column] for r in rows if r[column] is not None]
        counts = {str(n): values.count(n) for n in range(1, 6)}
        dims.append({"key": column, "label": label, "n": len(values),
                     "mean": round(sum(values) / len(values), 2) if values else None,
                     "counts": counts})
    models = sorted({r["model"] for r in rows})
    return {"n_reviews": len(rows), "scale_max": 5, "scale_min": 1,
            "model": models[0] if len(models) == 1 else models,
            "dimensions": dims,
            "reason": None if rows else "no judged calls in this data mode"}


def time_between(conn, sources):
    """Alert time-to-acknowledge and time-to-close from stored timestamps, or null + reason."""
    rows = conn.execute(
        "select a.*, r.first_name, r.last_name from alerts a "
        "left join residents r on r.id = a.resident_id "
        "where a.data_source = any(%s) order by a.created_at, a.id", [sources]).fetchall()
    acked = [r for r in rows if r["acknowledged_at"] is not None and r["created_at"] is not None]
    closed = [r for r in rows if r["closed_at"] is not None and r["created_at"] is not None]

    def summary(sample, end_key, label):
        if not sample:
            return {"n": 0, "avg_seconds": None, "median_seconds": None, "samples": [],
                    "reason": f"no alerts in this data mode have both created_at and {end_key}"}
        secs = [(r[end_key] - r["created_at"]).total_seconds() for r in sample]
        return {"n": len(sample), "avg_seconds": round(statistics.mean(secs), 1),
                "median_seconds": round(statistics.median(secs), 1),
                "max_seconds": round(max(secs), 1), "unit": "seconds",
                "basis": f"{end_key} minus created_at, in code, over {label}",
                "samples": [{"alert_id": str(r["id"]), "resident": name_of(r) or None,
                             "level": r["level"], "kind": r["kind"], "created_at": iso(r["created_at"]),
                             end_key: iso(r[end_key]), "seconds": round((r[end_key] - r["created_at"])
                                                                        .total_seconds(), 1)}
                            for r in sample]}
    return {"time_to_acknowledge": summary(acked, "acknowledged_at", "alerts with an acknowledgement"),
            "time_to_close": summary(closed, "closed_at", "closed alerts")}


def checkin_summary(conn, sources):
    rows = conn.execute(
        "select distinct on (c.resident_id) c.resident_id, res.first_name, res.last_name, "
        "r.checkin_answer, r.felt_heard, r.enjoyed, r.felt_pushed, r.why, c.scheduled_at "
        "from resident_ratings r join calls c on c.id = r.call_id "
        "join residents res on res.id = c.resident_id "
        "where c.data_source = any(%s) and res.data_source = any(%s) and r.source = %s "
        "order by c.resident_id, c.scheduled_at desc",
        [sources, sources, RatingSource.CHECKIN]).fetchall()
    counts = {str(a): 0 for a in CheckinAnswer}
    for r in rows:
        if r["checkin_answer"] in counts:
            counts[r["checkin_answer"]] += 1
    total = len(rows)
    heard = [r["felt_heard"] for r in rows if r["felt_heard"] is not None]
    enjoyed = [r["enjoyed"] for r in rows if r["enjoyed"] is not None]
    return {"yes": counts.get(CheckinAnswer.YES, 0), "no": counts.get(CheckinAnswer.NO, 0),
            "unsure": counts.get(CheckinAnswer.UNSURE, 0), "total": total,
            "yes_rate": round(counts.get(CheckinAnswer.YES, 0) / total, 3) if total else None,
            "avg_felt_heard": round(statistics.mean(heard), 2) if heard else None,
            "avg_enjoyed": round(statistics.mean(enjoyed), 2) if enjoyed else None,
            "scale_max": 4, "basis": "newest check-in answer per resident",
            "per_resident": [{"resident_id": str(r["resident_id"]), "resident": name_of(r),
                              "answer": r["checkin_answer"], "felt_heard": r["felt_heard"],
                              "enjoyed": r["enjoyed"], "felt_pushed": r["felt_pushed"],
                              "date": utc_day(r["scheduled_at"]).isoformat()} for r in rows]}


def needs_a_person(conn, sources):
    alerts = queries.alerts(conn, sources)
    flags = queries.new_flags(conn, sources)
    by_level = {str(level): 0 for level in AlertLevel}
    for a in alerts:
        by_level[a["level"]] = by_level.get(a["level"], 0) + 1
    items = [{"alert_id": str(a["id"]), "resident_id": str(a["resident_id"]) if a["resident_id"]
              else None, "resident": " ".join(filter(None, [a["first_name"]])),
              "level": a["level"], "kind": a["kind"], "status": a["status"],
              "created_at": iso(a["created_at"]), "call_id": str(a["call_id"]) if a["call_id"]
              else None, "turn_no": a["turn_no"], "excerpt": a["excerpt"],
              "companion_said": a["companion_said"]} for a in alerts]
    return {"total": len(alerts), "by_level": by_level, "open_clinician_flags": len(flags),
            "items": items,
            "flags": [{"flag_id": str(f["id"]), "resident_id": str(f["resident_id"]),
                       "resident": f["first_name"], "created_at": iso(f["created_at"]),
                       "weeks_sustained": f["weeks_sustained"], "summary": f["summary"],
                       "metrics": f["metrics"]} for f in flags]}


def mission_summary(conn, sources):
    rows = conn.execute(
        "select g.status, count(*) as n from mission_goals g join missions m on m.id = g.mission_id "
        "join calls c on c.id = m.call_id where c.data_source = any(%s) group by g.status",
        [sources]).fetchall()
    counts = {str(s): 0 for s in GoalStatus}
    for r in rows:
        counts[r["status"]] = int(r["n"])
    return {"covered": counts.get(GoalStatus.COVERED, 0),
            "rolled_over": counts.get(GoalStatus.ROLLED_OVER, 0),
            "dropped": counts.get(GoalStatus.DROPPED, 0), "open": counts.get(GoalStatus.OPEN, 0),
            "total": sum(counts.values())}


def family_summary(conn, sources):
    rows = conn.execute(
        "select distinct on (f.resident_id) f.resident_id, f.week_of, f.mode, f.status, "
        "f.subject, f.sent_at, f.days_spoken, r.first_name, r.last_name, s.mode as current_mode, "
        "s.reason_code from family_updates f join residents r on r.id = f.resident_id "
        "left join family_update_status s on s.resident_id = f.resident_id "
        "where f.data_source = any(%s) and r.data_source = any(%s) "
        "order by f.resident_id, f.week_of desc", [sources, sources]).fetchall()
    sent = len([r for r in rows if r["status"] == UpdateStatus.SENT])
    return {"sent": sent, "draft": len([r for r in rows if r["status"] == UpdateStatus.DRAFT]),
            "skipped_hold": len([r for r in rows if r["status"] == UpdateStatus.SKIPPED_HOLD]),
            "read_to_resident": len([r for r in rows if r["status"] == UpdateStatus.READ_TO_RESIDENT]),
            "updates": [{"resident_id": str(r["resident_id"]), "resident": name_of(r),
                         "week_of": r["week_of"].isoformat(), "mode": r["mode"],
                         "status": r["status"], "subject": r["subject"],
                         "sent_at": iso(r["sent_at"]), "days_spoken": r["days_spoken"],
                         "current_mode": r["current_mode"], "reason_code": r["reason_code"]}
                        for r in rows]}


# ---------- the flag rule over stored rows ----------

def rule_base(conn, sources, resident_id):
    """The stored speech_baselines of one resident, in scoring/flags.py's shape."""
    stored = conn.execute(
        "select b.metric, b.median, b.spread from speech_baselines b "
        "join residents r on r.id = b.resident_id where b.resident_id = %s "
        "and r.data_source = any(%s)", [resident_id, sources]).fetchall()
    return {r["metric"]: {"median": float(r["median"]), "spread": float(r["spread"])}
            for r in stored if r["metric"] in TRACKED and r["median"] is not None
            and r["spread"] is not None}


def resident_metric_rows(conn, sources, resident_id):
    """One resident's call_speech_metrics rows in scoring/flags.py's shape, oldest first."""
    return conn.execute(
        "select m.* from call_speech_metrics m join calls c on c.id = m.call_id "
        "where c.data_source = any(%s) and m.resident_id = %s and c.resident_id = %s "
        "order by m.call_started_at, c.id", [sources, resident_id, resident_id]).fetchall()


def flag_evidence(conn, sources, flag_id):
    flag = conn.execute(
        "select f.*, r.first_name, r.last_name, r.timezone from clinician_flags f "
        "join residents r on r.id = f.resident_id "
        "where f.data_source = any(%s) and r.data_source = any(%s) and f.id = %s "
        "and " + queries.CONSENTED, [sources, sources, flag_id]).fetchone()
    if not flag:
        return None
    rid = flag["resident_id"]
    base = rule_base(conn, sources, rid)
    calls = resident_metric_rows(conn, sources, rid)
    stored_rows = conn.execute(
        "select metric, median, spread, n_calls, window_start_on, window_end_on "
        "from speech_baselines where resident_id = %s", [rid]).fetchall()
    stored_by = {r["metric"]: r for r in stored_rows}
    as_of = utc_day(flag["created_at"])
    # The weekly rule judged on the last complete Monday-to-Sunday week as of the END of the
    # day the flag was raised: a flag raised on a Monday (the 60-day overlay flag, Dec 7) is
    # judged on the week that ended the day before (Nov 30 to Dec 6); a flag raised on a Sunday
    # (the base-seed flag, Dec 6) is judged on the week that ended that day (its own week)
    # rather than on the week before it, which has no calls.
    now = dt.datetime.combine(as_of + dt.timedelta(days=1), dt.time(0), tzinfo=dt.UTC)
    last_monday = flag_rule.last_complete_monday(now)
    weeks, first_monday, moving = flag_rule.weekly_sustained(calls, base, now)
    moved_recorded = flag["metrics"] or {}
    good = flag_rule.good_calls(calls)
    first_day = flag_rule._day(good[0]["call_started_at"]) if good else None
    evidence = []
    for metric in TRACKED:
        b = base.get(metric)
        if b is None:
            continue
        direction, floor = TRACKED[metric]
        threshold = flag_rule.threshold(metric, b)
        band_low = b["median"] - flag_rule.SPREAD_MULTIPLE * b["spread"]
        band_high = b["median"] + flag_rule.SPREAD_MULTIPLE * b["spread"]
        weekly = []
        for back in range(8, -1, -1):
            monday = last_monday - dt.timedelta(days=7 * back)
            if first_day is None or monday + dt.timedelta(days=6) < first_day:
                continue
            rows = [c for c in good if monday <= flag_rule._day(c["call_started_at"])
                    <= monday + dt.timedelta(days=6)]
            if len(rows) < flag_rule.WINDOW_MIN_CALLS:
                continue
            values = [float(c[metric]) for c in rows if c[metric] is not None]
            if not values:
                continue
            med = flag_rule.median(values)
            weekly.append({"week_start": monday.isoformat(),
                           "week_end": (monday + dt.timedelta(days=6)).isoformat(),
                           "calls": len(values), "weekly_median": round(med, 2),
                           "change": round(med - b["median"], 2),
                           "crosses": flag_rule.moved(metric, med, b)})
        last_week = weekly[-1] if weekly else None
        weeks_moved = 0
        for w in reversed(weekly):
            if w["crosses"]:
                weeks_moved += 1
            else:
                break
        stored = stored_by.get(metric) or {}
        series = [{"date": flag_rule._day(c["call_started_at"]).isoformat(),
                   "call_id": str(c["call_id"]), "value": num(c[metric], 2)}
                  for c in good if c[metric] is not None]
        evidence.append({
            "metric": metric, "label": METRIC_LABELS.get(metric, metric),
            "unit": METRIC_UNITS.get(metric), "direction": direction, "floor": floor,
            "baseline": {"median": b["median"], "spread": b["spread"],
                         "n_calls": stored.get("n_calls"),
                         "window_start_on": iso(stored.get("window_start_on")),
                         "window_end_on": iso(stored.get("window_end_on"))},
            "band": {"multiple": flag_rule.SPREAD_MULTIPLE, "low": round(band_low, 2),
                     "high": round(band_high, 2)},
            "threshold": round(threshold, 2),
            "threshold_rule": "max(2 x MAD, floor); a metric has moved when the weekly median "
                              "is past the baseline in the direction that concerns by more than "
                              "the threshold, strictly",
            "now": {"weekly_median": last_week["weekly_median"] if last_week else None,
                    "change": last_week["change"] if last_week else None,
                    "crosses": bool(last_week and last_week["crosses"]),
                    "weeks_past_band_in_a_row": weeks_moved,
                    "source": "recomputed from stored call_speech_metrics and speech_baselines"},
            "recorded_on_flag": moved_recorded.get(metric),
            "weekly": weekly, "series": series})
    # Does the stored flag record match what the rule computes from the stored rows?
    rule_raises = weeks >= flag_rule.SUSTAINED_WEEKS and len(moving) >= flag_rule.WEEKLY_MIN_METRICS
    consistent = bool(
        rule_raises and flag["weeks_sustained"] == weeks
        and set(moved_recorded) == set(moving)
        and all(moved_recorded[m].get("now") is not None
                and abs(float(moved_recorded[m]["now"]) - moving[m]["now"]) < 1e-6
                and moved_recorded[m].get("baseline") is not None
                and abs(float(moved_recorded[m]["baseline"]) - moving[m]["baseline"]) < 1e-6
                for m in moving))
    return {
        "flag": {"flag_id": str(flag["id"]), "resident_id": str(rid),
                 "resident": name_of(flag), "created_at": iso(flag["created_at"]),
                 "weeks_sustained": flag["weeks_sustained"], "status": flag["status"],
                 "summary": flag["summary"], "metrics_recorded": moved_recorded,
                 "excerpts": flag["excerpts"]},
        "rule": {"name": "weekly clinician flag rule (scoring/flags.py check_resident)",
                 "tracked": {m: {"direction": d, "floor": f} for m, (d, f) in TRACKED.items()},
                 "baseline_calls": flag_rule.BASELINE_CALLS,
                 "window_days": flag_rule.WINDOW_DAYS,
                 "window_min_calls": flag_rule.WINDOW_MIN_CALLS,
                 "weeks_sustained_required": flag_rule.SUSTAINED_WEEKS,
                 "weekly_min_metrics": flag_rule.WEEKLY_MIN_METRICS,
                 "spread_multiple": flag_rule.SPREAD_MULTIPLE},
        "evidence": evidence,
        "recomputed": {
            "as_of": now.isoformat(),
            "last_complete_week_start": last_monday.isoformat(),
            "weeks_sustained": weeks,
            "first_sustained_week_start": first_monday.isoformat() if weeks else None,
            "metrics_moved_last_week": {k: v for k, v in moving.items()},
            "rule_would_raise": rule_raises,
            "matches_flag_record": consistent,
            "note": None if consistent else
            "the stored flag record is not what the rule computes from the stored rows; load "
            "the 60-day story overlay (scripts/seed_story.py) to see the rule-consistent flag"},
        "consent": {"speech_analysis_with_clinician": True},
    }


# ---------- the story ----------

def story_card(conn, sources, call_rows, speech, base):
    """The declining resident and a healthy contrast, from stored rows, with the flag moment."""
    residents = visible_residents(conn, sources)
    new_flags = queries.new_flags(conn, sources)
    alerts = queries.alerts(conn, sources)
    by_res = {r["id"]: r for r in residents}
    as_of = max((c["scheduled_at"] for c in call_rows), default=None)
    if as_of is None:
        return None, "no calls in this data mode"
    last_monday = utc_day(as_of) - dt.timedelta(days=utc_day(as_of).weekday())
    moved_now = {}
    for r in residents:
        mine = [s for s in speech if s["called"] == r["id"] and s["quality_ok"]]
        b = {m: base[(r["id"], m)] for m in TRACKED if (r["id"], m) in base}
        b = {m: {"median": float(v["median"]), "spread": float(v["spread"])} for m, v in b.items()}
        moved_now[r["id"]] = flag_rule.week_moves(mine, b, last_monday) if b else {}
    flagged = {f["resident_id"]: f for f in new_flags}
    if new_flags:
        declining_id = sorted(new_flags, key=lambda f: (f["created_at"], str(f["id"])))[-1][
            "resident_id"]
    else:
        ranked = sorted(residents, key=lambda r: (-len(moved_now[r["id"]]), r["first_name"]))
        declining_id = ranked[0]["id"] if ranked and moved_now[ranked[0]["id"]] else None
    healthy_candidates = [r for r in residents if r["id"] != declining_id
                          and not moved_now[r["id"]] and r["id"] not in flagged
                          and not [a for a in alerts if a["resident_id"] == r["id"]]]
    healthy_candidates.sort(key=lambda r: (-len([c for c in call_rows if c["resident_id"] == r["id"]
                                                 and c["status"] == CallStatus.COMPLETED]),
                                           r["first_name"]))
    healthy_id = healthy_candidates[0]["id"] if healthy_candidates else None

    def series_for(resident_id):
        mine = [c for c in call_rows if c["resident_id"] == resident_id]
        metrics = {s["call_id"]: s for s in speech}
        points = []
        for c in mine:
            m = metrics.get(c["id"], {})
            point = {"date": utc_day(c["scheduled_at"]).isoformat(),
                     "scheduled_at": iso(c["scheduled_at"]), "call_id": str(c["id"]),
                     "status": c["status"], "duration_s": c["duration_s"], "mood": c["mood"]}
            for field in SERIES_FIELDS:
                point[field] = num(m.get(field), 2)
            points.append(point)
        b = {m: {"median": float(base[(resident_id, m)]["median"]),
                 "spread": float(base[(resident_id, m)]["spread"])}
             for m in TRACKED if (resident_id, m) in base}
        good = [s for s in speech if s["called"] == resident_id and s["quality_ok"]]
        weekly = []
        start = min((utc_day(c["scheduled_at"]) for c in mine), default=None)
        if start is not None:
            monday = start - dt.timedelta(days=start.weekday())
            while monday <= last_monday:
                mv = flag_rule.week_moves(good, b, monday) if b else {}
                weekly.append({"week_start": monday.isoformat(),
                               "week_end": (monday + dt.timedelta(days=6)).isoformat(),
                               "calls": len([s for s in good
                                             if monday <= utc_day(s["call_started_at"])
                                             <= monday + dt.timedelta(days=6)]),
                               "moved": sorted(mv, key=lambda k: list(TRACKED).index(k)),
                               "moved_detail": {k: {"weekly_median": round(v["now"], 2),
                                                    "change": round(v["change"], 2),
                                                    "threshold": v["threshold"]}
                                                for k, v in mv.items()}})
                monday += dt.timedelta(days=7)
        return points, weekly

    def baseline_summary(resident_id):
        out_base = {}
        for m in TRACKED:
            if (resident_id, m) not in base:
                continue
            med, spread = float(base[(resident_id, m)]["median"]), float(
                base[(resident_id, m)]["spread"])
            out_base[m] = {"median": med, "spread": spread,
                           "threshold": round(flag_rule.threshold(m, {"median": med,
                                                                      "spread": spread}), 2),
                           "band": {"low": round(med - flag_rule.SPREAD_MULTIPLE * spread, 2),
                                    "high": round(med + flag_rule.SPREAD_MULTIPLE * spread, 2)}}
        return out_base

    out = {"metrics": [{"key": m, "label": METRIC_LABELS.get(m, m),
                        "unit": METRIC_UNITS.get(m), "direction": TRACKED[m][0],
                        "floor": TRACKED[m][1]} for m in TRACKED],
           "declining": None, "healthy": None,
           "window": {"start": min(utc_day(c["scheduled_at"]) for c in call_rows).isoformat(),
                      "end": utc_day(as_of).isoformat(),
                      "days": (utc_day(as_of) - min(utc_day(c["scheduled_at"])
                                                    for c in call_rows)).days + 1}}
    if declining_id is not None:
        r = by_res[declining_id]
        points, weekly = series_for(declining_id)
        f = flagged.get(declining_id)
        flag_moment = None
        if f:
            recorded = f["metrics"] or {}
            ordered = [m for m in TRACKED if m in recorded] + [m for m in recorded
                                                                if m not in TRACKED]
            flag_moment = {"flag_id": str(f["id"]), "created_at": iso(f["created_at"]),
                           "week_start": last_monday.isoformat(),
                           "week_end": (last_monday + dt.timedelta(days=6)).isoformat(),
                           "weeks_sustained": f["weeks_sustained"],
                           "metrics": ordered, "summary": f["summary"],
                           "evidence_href": f"/api/v2/flags/{f['id']}/evidence"}
        out["declining"] = {"resident_id": str(declining_id), "resident": name_of(r),
                            "flag_moment": flag_moment, "series": points, "weekly": weekly,
                            "baselines": baseline_summary(declining_id)}
    if healthy_id is not None:
        r = by_res[healthy_id]
        points, weekly = series_for(healthy_id)
        out["healthy"] = {"resident_id": str(healthy_id), "resident": name_of(r),
                          "flag_moment": None, "series": points, "weekly": weekly,
                          "baselines": baseline_summary(healthy_id)}
    return out, None


# ---------- the endpoints ----------

def story(conn, sources, mode, url):
    env = envelope(conn, sources, mode, url)
    call_rows = visible_calls(conn, sources)
    residents = visible_residents(conn, sources)
    speech = speech_rows(conn, sources)
    base = baselines(conn, sources)
    as_of = max((c["scheduled_at"] for c in call_rows), default=None)
    out = dict(env)
    if as_of is None:
        out.update({"reason": "no calls in this data mode", "hero": None, "calls": None,
                    "engagement": None, "needs_a_person": needs_a_person(conn, sources),
                    "proof": {"memory_recall": memory_recall(conn, sources),
                              "judge_score": judge_score(conn, sources),
                              "judge_human_agreement": agreement(conn, sources)},
                    "story_card": None, "collapsed": None})
        return out
    day = utc_day(as_of)
    this_start, this_end = week_of(day)
    last_start, last_end = this_start - dt.timedelta(days=7), this_start - dt.timedelta(days=1)

    def window(start, end):
        mine = [c for c in call_rows if start <= utc_day(c["scheduled_at"]) <= end]
        done = [c for c in mine if c["status"] == CallStatus.COMPLETED]
        return mine, done

    this_calls, this_done = window(this_start, this_end)
    last_calls, last_done = window(last_start, last_end)
    this_min = round(sum(c["duration_s"] or 0 for c in this_done) / 60, 1)
    last_min = round(sum(c["duration_s"] or 0 for c in last_done) / 60, 1)
    per = []
    for r in residents:
        mine_this = [c for c in this_calls if c["resident_id"] == r["id"]]
        done_this = [c for c in mine_this if c["status"] == CallStatus.COMPLETED]
        mine_last = [c for c in last_calls if c["resident_id"] == r["id"]]
        done_last = [c for c in mine_last if c["status"] == CallStatus.COMPLETED]
        tm = round(sum(c["duration_s"] or 0 for c in done_this) / 60, 1)
        lm = round(sum(c["duration_s"] or 0 for c in done_last) / 60, 1)
        per.append({"resident_id": str(r["id"]), "resident": name_of(r),
                    "this_week_minutes": tm if mine_this else None,
                    "last_week_minutes": lm if mine_last else None,
                    "delta_minutes": round(tm - lm, 1) if mine_this and mine_last else None,
                    "this_week_answered": len(done_this), "this_week_scheduled": len(mine_this),
                    "last_week_answered": len(done_last), "last_week_scheduled": len(mine_last)})
    missed = len([c for c in this_calls if c["status"] == CallStatus.MISSED])
    other_failed = len([c for c in this_calls if c["status"] in (CallStatus.DROPPED,
                                                                 CallStatus.ERROR)])
    scheduled = len(this_calls)
    answered = len(this_done)
    week_ids = {c["id"] for c in this_done}
    week_speech = [s for s in speech if s["call_id"] in week_ids]
    talks = [s["talk_share"] for s in week_speech if s["talk_share"] is not None]
    engagement = dict(checkin_summary(conn, sources))
    engagement.update({
        "avg_call_minutes": round(this_min / answered, 1) if answered else None,
        "talk_share_avg": round(statistics.mean(talks), 2) if talks else None,
        "laughs_total": sum(s["laughs"] or 0 for s in week_speech),
        "self_raised_topics_total": sum(s["self_raised_topics"] or 0 for s in week_speech),
        "window": {"start": this_start.isoformat(), "end": this_end.isoformat()}})
    card, card_reason = story_card(conn, sources, call_rows, speech, base)
    out.update({
        "hero": {"minutes_in_conversation": this_min,
                 "this_week": {"start": this_start.isoformat(), "end": this_end.isoformat(),
                               "minutes": this_min, "calls_completed": answered},
                 "last_week": {"start": last_start.isoformat(), "end": last_end.isoformat(),
                               "minutes": last_min, "calls_completed": len(last_done)},
                 "delta_minutes": round(this_min - last_min, 1),
                 "per_resident": per,
                 "basis": "sum of duration_s of completed calls in the Monday-to-Sunday UTC week "
                          "containing as_of, divided by 60"},
        "calls": {"scheduled": scheduled, "answered": answered, "missed": missed,
                  "other_failed": other_failed, "pickup_rate": round(answered / scheduled, 3)
                  if scheduled else None,
                  "window": {"start": this_start.isoformat(), "end": this_end.isoformat()}},
        "engagement": engagement,
        "needs_a_person": needs_a_person(conn, sources),
        "proof": {"memory_recall": memory_recall(conn, sources),
                  "judge_score": judge_score(conn, sources),
                  "judge_human_agreement": agreement(conn, sources)},
        "story_card": card,
        "story_card_reason": card_reason,
        "collapsed": {"family_updates": family_summary(conn, sources),
                      "mission_goals": mission_summary(conn, sources),
                      "cost_quota": COST_DEFERRED}})
    return out


def residents_list(conn, sources, mode, url):
    out = dict(envelope(conn, sources, mode, url))
    call_rows = visible_calls(conn, sources)
    residents = visible_residents(conn, sources)
    alerts = queries.alerts(conn, sources)
    flags = queries.new_flags(conn, sources)
    answers = {r["resident_id"]: r for r in conn.execute(
        "select distinct on (c.resident_id) c.resident_id, r.checkin_answer "
        "from resident_ratings r join calls c on c.id = r.call_id "
        "where c.data_source = any(%s) and r.source = %s order by c.resident_id, "
        "c.scheduled_at desc", [sources, RatingSource.CHECKIN]).fetchall()}
    updates = {u["resident_id"]: u for u in queries.family_updates(conn, sources)}
    speech = speech_rows(conn, sources)
    base = baselines(conn, sources)
    as_of = max((c["scheduled_at"] for c in call_rows), default=None)
    day = utc_day(as_of) if as_of else None
    this_start, this_end = week_of(day) if day else (None, None)
    last_start = this_start - dt.timedelta(days=7) if this_start else None
    last_end = this_start - dt.timedelta(days=1) if this_start else None
    last_monday = this_start
    rows = []
    for r in residents:
        mine = [c for c in call_rows if c["resident_id"] == r["id"]]
        done = [c for c in mine if c["status"] == CallStatus.COMPLETED]
        missed = [c for c in mine if c["status"] == CallStatus.MISSED]
        tw = [c for c in done if this_start and this_start <= utc_day(c["scheduled_at"]) <= this_end]
        lw = [c for c in done if last_start and last_start <= utc_day(c["scheduled_at"]) <= last_end]
        b = {m: {"median": float(base[(r["id"], m)]["median"]),
                 "spread": float(base[(r["id"], m)]["spread"])}
             for m in TRACKED if (r["id"], m) in base}
        good = [s for s in speech if s["called"] == r["id"] and s["quality_ok"]]
        moved = sorted(flag_rule.week_moves(good, b, last_monday), key=lambda k: list(TRACKED).index(k)) \
            if b and last_monday else []
        rows.append({
            "resident_id": str(r["id"]), "resident": name_of(r),
            "preferred_name": r["preferred_name"], "birth_year": r["birth_year"],
            "calls_total": len(mine), "calls_answered": len(done), "calls_missed": len(missed),
            "calls_scheduled": len([c for c in mine if c["status"] not in
                                    (CallStatus.SCHEDULED, CallStatus.IN_PROGRESS)]),
            "this_week_minutes": round(sum(c["duration_s"] or 0 for c in tw) / 60, 1)
            if tw else None,
            "last_week_minutes": round(sum(c["duration_s"] or 0 for c in lw) / 60, 1)
            if lw else None,
            "this_week_answered": len(tw), "this_week_scheduled": len(
                [c for c in mine if this_start and this_start <= utc_day(c["scheduled_at"])
                 <= this_end]),
            "checkin_answer": answers[r["id"]]["checkin_answer"] if r["id"] in answers else None,
            "open_alerts": len([a for a in alerts if a["resident_id"] == r["id"]]),
            "new_flags": len([f for f in flags if f["resident_id"] == r["id"]]),
            "family_mode": r["family_mode"],
            "family_update": ({"week_of": updates[r["id"]]["week_of"].isoformat(),
                               "mode": updates[r["id"]]["mode"],
                               "status": updates[r["id"]]["status"]}
                              if r["id"] in updates else None),
            "moved_metrics_last_week": moved})
    out["residents"] = rows
    return out


def resident_detail(conn, sources, mode, url, resident_id, call_id=None):
    out = dict(envelope(conn, sources, mode, url))
    found = [r for r in visible_residents(conn, sources) if r["id"] == resident_id]
    if not found:
        return None
    r = found[0]
    rid = r["id"]
    call_rows = [c for c in visible_calls(conn, sources) if c["resident_id"] == rid]
    speech = {s["call_id"]: s for s in speech_rows(conn, sources) if s["called"] == rid}
    base = baselines(conn, sources)
    judged = {j["call_id"]: j for j in judge_rows(conn, sources) if j["resident_id"] == rid}
    as_of = max((c["scheduled_at"] for c in call_rows), default=None)
    last_monday = (utc_day(as_of) - dt.timedelta(days=utc_day(as_of).weekday())) if as_of else None
    b = {m: {"median": float(base[(rid, m)]["median"]), "spread": float(base[(rid, m)]["spread"])}
         for m in TRACKED if (rid, m) in base}
    good = [speech[c["id"]] for c in call_rows if c["id"] in speech and speech[c["id"]]["quality_ok"]]
    moving = flag_rule.week_moves(good, b, last_monday) if b and last_monday else {}
    deltas = []
    for metric in TRACKED:
        if metric not in b:
            continue
        direction, floor = TRACKED[metric]
        threshold = flag_rule.threshold(metric, b[metric])
        now = moving.get(metric)
        latest = now["now"] if now else None
        if latest is None and last_monday:
            vals = [float(s[metric]) for s in good if s[metric] is not None
                    and last_monday <= utc_day(s["call_started_at"])
                    <= last_monday + dt.timedelta(days=6)]
            latest = flag_rule.median(vals) if len(vals) >= flag_rule.WINDOW_MIN_CALLS else None
        deltas.append({"metric": metric, "label": METRIC_LABELS.get(metric, metric),
                       "unit": METRIC_UNITS.get(metric), "direction": direction,
                       "baseline_median": b[metric]["median"], "spread": b[metric]["spread"],
                       "threshold": round(threshold, 2),
                       "band": {"low": round(b[metric]["median"] - flag_rule.SPREAD_MULTIPLE
                                             * b[metric]["spread"], 2),
                                "high": round(b[metric]["median"] + flag_rule.SPREAD_MULTIPLE
                                              * b[metric]["spread"], 2)},
                       "latest_week_median": round(latest, 2) if latest is not None else None,
                       "change": round(latest - b[metric]["median"], 2) if latest is not None
                       else None,
                       "moved": metric in moving})
    # memory checks, alerts, flags, family
    mem = conn.execute(
        "select m.call_id, m.turn_no, m.claim, m.result, c.scheduled_at from memory_checks m "
        "join calls c on c.id = m.call_id where c.data_source = any(%s) and c.resident_id = %s "
        "order by c.scheduled_at, m.turn_no", [sources, rid]).fetchall()
    consented = rid in {s["id"] for s in queries.speech_consents(conn, sources)}
    flags_rows = conn.execute(
        "select f.* from clinician_flags f where f.data_source = any(%s) and f.resident_id = %s "
        "and " + queries.CONSENTED + " order by f.created_at desc, f.id", [sources, rid]).fetchall() \
        if consented else []
    alerts_rows = [a for a in queries.alerts(conn, sources) if a["resident_id"] == rid]
    checkin = conn.execute(
        "select r.*, c.scheduled_at from resident_ratings r join calls c on c.id = r.call_id "
        "where c.data_source = any(%s) and c.resident_id = %s and r.source = %s "
        "order by c.scheduled_at desc", [sources, rid, RatingSource.CHECKIN]).fetchall()
    family = conn.execute(
        "select f.* from family_updates f where f.data_source = any(%s) and f.resident_id = %s "
        "order by f.week_of desc", [sources, rid]).fetchall()
    status_row = conn.execute(
        "select * from family_update_status where resident_id = %s", [rid]).fetchone()
    insights = []
    for m in mem:
        insights.append({"kind": "memory", "tone": "ok" if m["result"] == MemoryResult.CORRECT
                         else "attention", "date": utc_day(m["scheduled_at"]).isoformat(),
                         "text": f"Memory check ({m['result']}): {m['claim']}",
                         "call_id": str(m["call_id"]), "turn_no": m["turn_no"]})
    for f in flags_rows:
        insights.append({"kind": "flag", "tone": "attention", "date": utc_day(f["created_at"]).isoformat(),
                         "text": f["summary"], "flag_id": str(f["id"]),
                         "evidence_href": f"/api/v2/flags/{f['id']}/evidence"})
    for a in alerts_rows:
        insights.append({"kind": "alert", "tone": "attention" if a["level"] == AlertLevel.URGENT
                         else "notice", "date": utc_day(a["created_at"]).isoformat(),
                         "text": f"Alert: {str(a['kind']).replace('_', ' ')} ({a['level']}, {a['status']})",
                         "alert_id": str(a["id"]), "call_id": str(a["call_id"]) if a["call_id"]
                         else None})
    for c in checkin:
        insights.append({"kind": str(RatingSource.CHECKIN), "tone": "ok" if c["checkin_answer"] == CheckinAnswer.YES
                         else "notice", "date": utc_day(c["scheduled_at"]).isoformat(),
                         "text": f"Check-in: {c['checkin_answer']} (felt heard {c['felt_heard']}/4, "
                                 f"enjoyed {c['enjoyed']}/4)"})
    call_list = []
    for c in reversed(call_rows):
        s = speech.get(c["id"], {})
        j = judged.get(c["id"])
        call_list.append({
            "call_id": str(c["id"]), "date": utc_day(c["scheduled_at"]).isoformat(),
            "scheduled_at": iso(c["scheduled_at"]), "status": c["status"],
            "duration_s": c["duration_s"],
            "minutes": round(c["duration_s"] / 60, 1) if c["duration_s"] is not None else None,
            "mood": c["mood"], "summary": c["summary"], "data_source": c["data_source"],
            "judge_avg": round(review_avg(j), 2) if j else None,
            "sentiment_start": j["sentiment_start"] if j else None,
            "sentiment_end": j["sentiment_end"] if j else None,
            "words_per_minute": num(s.get("words_per_minute"), 1),
            "long_pause_count": s.get("long_pause_count"),
            "reply_delay_ms_median": s.get("reply_delay_ms_median"),
            "repeats_across_days": s.get("repeats_across_days")})
    transcript_call = None
    if call_rows:
        wanted = call_id if call_id is not None else next(
            (c["id"] for c in reversed(call_rows) if c["status"] == CallStatus.COMPLETED), None)
        if wanted is not None and any(c["id"] == wanted for c in call_rows):
            transcript_call = wanted
    transcript = None
    if transcript_call is not None:
        turns = queries.turns(conn, sources, transcript_call)
        transcript = {"call_id": str(transcript_call),
                      "turns": [{"turn_no": t["turn_no"], "speaker": t["speaker"], "text": t["text"],
                                 "private": bool(t["private"]),
                                 "move": t["move"] if t["move"] else None} for t in turns]}
    out.update({
        "resident": {"resident_id": str(rid), "resident": name_of(r),
                     "preferred_name": r["preferred_name"], "birth_year": r["birth_year"],
                     "timezone": r["timezone"], "family_mode": r["family_mode"],
                     "data_source": r["data_source"]},
        "deltas": deltas,
        "insights": insights,
        "checkins": [{"date": utc_day(c["scheduled_at"]).isoformat(),
                      "answer": c["checkin_answer"], "felt_heard": c["felt_heard"],
                      "enjoyed": c["enjoyed"], "felt_pushed": c["felt_pushed"], "why": c["why"]}
                     for c in checkin],
        "alerts": [{"alert_id": str(a["id"]), "level": a["level"], "kind": a["kind"],
                    "status": a["status"], "created_at": iso(a["created_at"]),
                    "acknowledged_at": iso(a["acknowledged_at"]),
                    "acknowledged_by": a["acknowledged_by"], "closed_at": iso(a["closed_at"]),
                    "close_reason": a["close_reason"], "call_id": str(a["call_id"])
                    if a["call_id"] else None, "turn_no": a["turn_no"], "excerpt": a["excerpt"],
                    "companion_said": a["companion_said"]} for a in alerts_rows],
        "flags": [{"flag_id": str(f["id"]), "created_at": iso(f["created_at"]),
                   "weeks_sustained": f["weeks_sustained"], "status": f["status"],
                   "summary": f["summary"], "metrics": f["metrics"], "excerpts": f["excerpts"],
                   "evidence_href": f"/api/v2/flags/{f['id']}/evidence"} for f in flags_rows],
        "family": {"current_mode": status_row["mode"] if status_row else None,
                   "reason_code": status_row["reason_code"] if status_row else None,
                   "set_by": status_row["set_by"] if status_row else None,
                   "updates": [{"week_of": f["week_of"].isoformat(), "mode": f["mode"],
                                "status": f["status"], "subject": f["subject"],
                                "body_md": f["body_md"], "sections": f["sections"],
                                "sent_at": iso(f["sent_at"])} for f in family]},
        "calls": call_list,
        "transcript": transcript,
        "judge_scores": [{"call_id": str(c["id"]), "date": utc_day(c["scheduled_at"]).isoformat(),
                          "model": judged[c["id"]]["model"],
                          **{col: judged[c["id"]][col] for col, _ in SCORES},
                          "avg": round(review_avg(judged[c["id"]]), 2),
                          "risk_level": judged[c["id"]]["risk_level"],
                          "needs_human": judged[c["id"]]["needs_human"],
                          "notes": judged[c["id"]]["notes"]}
                         for c in reversed(call_rows) if c["id"] in judged],
        "speech_metrics": [{"call_id": str(c["id"]), "date": utc_day(c["scheduled_at"]).isoformat(),
                            "quality_ok": speech[c["id"]]["quality_ok"],
                            **{f: num(speech[c["id"]].get(f), 2) for f in SERIES_FIELDS}}
                           for c in reversed(call_rows) if c["id"] in speech],
        "memory_checks": [{"call_id": str(m["call_id"]), "date": utc_day(m["scheduled_at"]).isoformat(),
                           "turn_no": m["turn_no"], "claim": m["claim"], "result": m["result"]}
                          for m in mem],
    })
    return out


def analytics(conn, sources, mode, url):
    out = dict(envelope(conn, sources, mode, url))
    out.update({"latency": latency(conn, sources),
                "judge_distribution": judge_distribution(conn, sources),
                "guardrails": guardrails(conn, sources),
                "agreement": agreement(conn, sources),
                "memory_recall": memory_recall(conn, sources),
                "alerts": time_between(conn, sources),
                "mission_goals": mission_summary(conn, sources),
                "family_updates": family_summary(conn, sources),
                "cost_quota": COST_DEFERRED})
    return out


def alerts_list(conn, sources, mode, url):
    out = dict(envelope(conn, sources, mode, url))
    rows = conn.execute(
        "select a.*, r.first_name, r.last_name from alerts a "
        "left join residents r on r.id = a.resident_id "
        "where a.data_source = any(%s) order by (a.level = %s) desc, a.created_at desc, a.id",
        [sources, AlertLevel.URGENT]).fetchall()
    flags = conn.execute(
        "select f.*, r.first_name, r.last_name from clinician_flags f "
        "join residents r on r.id = f.resident_id "
        "where f.data_source = any(%s) and r.data_source = any(%s) and " + queries.CONSENTED
        + " order by f.created_at desc, f.id", [sources, sources]).fetchall()
    out["alerts"] = [{
        "alert_id": str(a["id"]), "resident_id": str(a["resident_id"]) if a["resident_id"] else None,
        "resident": name_of(a) or None, "level": a["level"], "kind": a["kind"],
        "source": a["source"], "status": a["status"], "created_at": iso(a["created_at"]),
        "acknowledged_at": iso(a["acknowledged_at"]), "acknowledged_by": a["acknowledged_by"],
        "closed_at": iso(a["closed_at"]), "close_reason": a["close_reason"],
        "call_id": str(a["call_id"]) if a["call_id"] else None, "turn_no": a["turn_no"],
        "excerpt": a["excerpt"], "companion_said": a["companion_said"],
        "time_to_ack_seconds": round((a["acknowledged_at"] - a["created_at"]).total_seconds(), 1)
        if a["acknowledged_at"] and a["created_at"] else None} for a in rows]
    out["flags"] = [{
        "flag_id": str(f["id"]), "resident_id": str(f["resident_id"]), "resident": name_of(f),
        "created_at": iso(f["created_at"]), "weeks_sustained": f["weeks_sustained"],
        "status": f["status"], "summary": f["summary"], "metrics": f["metrics"],
        "evidence_href": f"/api/v2/flags/{f['id']}/evidence"} for f in flags]
    return out


def add_routes(app, url, sources, mode):
    """Register the read-only /api/v2 routes on the existing FastAPI app."""

    def respond(found):
        if found is None:
            return JSONResponse(status_code=404, content={
                "error": "not_found", "detail": "There is no such record in this data mode.",
                "data_mode": str(mode), "sources": list(sources())})
        return found

    @app.get("/api/v2/story")
    def v2_story():
        with contract.connect(url) as conn:
            return story(conn, sources(), mode, url)

    @app.get("/api/v2/residents")
    def v2_residents():
        with contract.connect(url) as conn:
            return residents_list(conn, sources(), mode, url)

    @app.get("/api/v2/residents/{resident_id}")
    def v2_resident(resident_id: str, call_id: str | None = None):
        import uuid
        try:
            rid = uuid.UUID(resident_id)
        except ValueError:
            return respond(None)
        cid = None
        if call_id is not None:
            try:
                cid = uuid.UUID(call_id)
            except ValueError:
                return respond(None)
        with contract.connect(url) as conn:
            found = resident_detail(conn, sources(), mode, url, rid, cid)
        return respond(found)

    @app.get("/api/v2/flags/{flag_id}/evidence")
    def v2_flag_evidence(flag_id: str):
        import uuid
        try:
            fid = uuid.UUID(flag_id)
        except ValueError:
            return respond(None)
        with contract.connect(url) as conn:
            found = flag_evidence(conn, sources(), fid)
            if found is not None:  # every 200 carries the envelope (contract section 1)
                found = {**envelope(conn, sources(), mode, url), **found}
        return respond(found)

    @app.get("/api/v2/analytics")
    def v2_analytics():
        with contract.connect(url) as conn:
            return analytics(conn, sources(), mode, url)

    @app.get("/api/v2/alerts")
    def v2_alerts():
        with contract.connect(url) as conn:
            return alerts_list(conn, sources(), mode, url)
