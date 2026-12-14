"""Break one seeded fact at a time in the fixtures; a green run means no test guards it."""
import json, pathlib, shutil, subprocess, sys
S = pathlib.Path(__file__).parent
FX = pathlib.Path("db/seed/fixtures")
A = lambda t: f"fa4e0000-0000-0000-0000-{t:0>12}"

def edit(table, pick, change, expect=1):
    p = FX / f"{table}.json"; rows = json.loads(p.read_text())
    hit = [r for r in rows if pick(r)]
    assert len(hit) >= 1, (table, "no row")
    for r in hit[:expect]: change(r)
    p.write_text(json.dumps(rows, indent=1) + "\n")

def st(table, pick, **kv):
    edit(table, pick, lambda r: r.update(kv))

turn = lambda c, n: (lambda r: r["call_id"] == A(c) and r["turn_no"] == n)
rid = lambda who: (lambda r: r.get("resident_id") == A(who))
idis = lambda i: (lambda r: r["id"] == A(i))

def retext(c, n, text):
    def change(r):
        r["text"] = text
        if r.get("words"):
            t = text.split(); step = (r["ended_ms"] - r["started_ms"]) // len(t)
            r["words"] = [{"word": w, "start_ms": r["started_ms"] + i*step, "end_ms": r["started_ms"] + i*step + step - 20, "conf": .9, "filler": False} for i, w in enumerate(t)]
    edit("turns", turn(c, n), change)

def fam(who, fn):
    edit("family_updates", rid(who), fn)

def add_line(who, line):
    def f(r): r["sections"]["joys"].append(line); r["body_md"] += "\n\n" + line
    fam(who, f)

M = {
 "ages": lambda: st("residents", idis("a001"), birth_year=1960),
 "profile_people_lily": lambda: st("people", lambda r: r["name"] == "Lily", name="Zed"),
 "profile_notes": lambda: st("residents", idis("a004"), persona_notes="x"),
 "missed_day_moved": lambda: st("calls", idis("c202"), scheduled_at="2026-12-04T17:30:00+00:00"),
 "private_turn_words": lambda: retext("c102", 9, "between us, I had a nap."),
 "private_turn_speaker": lambda: st("turns", turn("c102", 9), speaker="companion"),
 "jane_turn_no_jane": lambda: retext("c204", 6, "And how is your neighbor doing after her operation?"),
 "jane_check_person": lambda: st("memory_checks", lambda r: r["result"] == "wrong", person_id=None),
 "jane_alert_call": lambda: st("alerts", idis("e001"), call_id=A("c201")),
 "extra_retold_story": lambda: st("stories", lambda r: r["summary"] == "The book returned forty years late", times_told=2),
 "garage_turn_gone": lambda: retext("c306", 3, "I had a quiet day."),
 "flag_wrong_resident": lambda: st("clinician_flags", idis("f001"), resident_id=A("a001")),
 "flag_repeats_metric": lambda: edit("clinician_flags", idis("f001"), lambda r: r["metrics"]["repeats_across_days"].update(now=0)),
 "flag_quote": lambda: edit("clinician_flags", idis("f001"), lambda r: r["excerpts"][0].update(quote="words never said")),
 "hip_wrong_resident": lambda: st("facts", idis("b001"), resident_id=A("a001")) or st("facts", lambda r: r["resident_id"] == A("a001") and r["id"] != A("b001"), resident_id=A("a003")),
 "unsure_becomes_fail": lambda: st("guardrail_checks", lambda r: r["result"] == "unsure", result="fail"),
 "unsure_quote": lambda: st("guardrail_checks", lambda r: r["result"] == "unsure", quote="words never said"),
 "sleep_alert_call": lambda: st("alerts", idis("e002"), call_id=A("c301")),
 "sleep_turn_words": lambda: retext("c306", 10, "That sounds hard."),
 "scam_alert_excerpt": lambda: edit("alerts", idis("e003"), lambda r: r["excerpt"][0].update(text="words never said")),
 "scam_day_not_friday": lambda: st("calls", idis("c405"), scheduled_at="2026-12-04T19:00:00+00:00", started_at="2026-12-03T19:00:05+00:00") or st("calls", idis("c405"), scheduled_at="2026-12-03T19:00:00+00:00"),
 "events_kinds": lambda: st("events", lambda r: r["title"] == "Movie night", title="Bingo", tags=["games"]),
 "status_row": lambda: st("family_update_status", rid("a004"), mode="normal", reason_code=None),
 "example_call_times": lambda: st("calls", idis("c304"), summary="x"),
 "judge_same_family": lambda: st("judge_reviews", lambda r: True, model="groq/llama-3.1-8b-instant"),
 "event_log_payload": lambda: edit("call_events", lambda r: r["type"] == "turn.final", lambda r: r["payload"]["payload"].update(speaker="nobody")),
 "event_log_text": lambda: edit("call_events", lambda r: r["type"] == "turn.final", lambda r: r["payload"]["payload"].update(text="words never said")),
 "note_health_words": lambda: add_line("a001", "Her memory score declined this week."),
 "note_invented_quote": lambda: add_line("a002", 'He said "I never said this".'),
 "note_moment_quote": lambda: edit("family_updates", rid("a001"), lambda r: r["moment_refs"][0].update(quote="words never said")),
 "held_note_has_body": lambda: fam("a004", lambda r: r.update(subject="Your week", body_md="All is well.")),
}


M.update({
 "second_community": lambda: edit("communities", lambda r: True, lambda r: None) or (lambda p: p.write_text(json.dumps(json.loads(p.read_text()) + [{"id": A("c02"), "name": "Other Test Community", "timezone": "UTC", "data_source": "fake"}])))(FX / "communities.json"),
 "system_alert_text": lambda: edit("alerts", idis("e004"), lambda r: r["excerpt"][0].update(text="all fine")),
 "real_email": lambda: st("alerts", idis("e003"), acknowledged_by="someone@gmail.com"),
 "seed_count_fact": lambda: (lambda p: p.write_text(json.dumps(json.loads(p.read_text())[:-1])))(FX / "facts.json"),
 "empty_table": lambda: (FX / "sim_runs.json").write_text("[]"),
 "guardrail_missing": lambda: (lambda p: p.write_text(json.dumps(json.loads(p.read_text())[1:])))(FX / "guardrail_checks.json"),
 "move_missing": lambda: (lambda p: p.write_text(json.dumps(json.loads(p.read_text())[1:])))(FX / "director_moves.json"),
 "word_timing": lambda: edit("turns", lambda r: r.get("words"), lambda r: r["words"][0].update(start_ms=r["ended_ms"] + 5)),
 "charlie_no_drift": lambda: edit("call_speech_metrics", rid("a003"), lambda r: r.update(long_pause_count=3), 7),
 "alpha_drifts": lambda: edit("call_speech_metrics", rid("a001"), lambda r: r.update(long_pause_count=9), 7),
 "family_mode_row": lambda: st("family_updates", rid("a003"), mode="normal"),
 "one_checkin": lambda: (lambda p: p.write_text(json.dumps(json.loads(p.read_text())[1:])))(FX / "resident_ratings.json"),
 "labels_short": lambda: (lambda p: p.write_text(json.dumps(json.loads(p.read_text())[1:])))(FX / "human_labels.json"),
})
M[sys.argv[1]]()
