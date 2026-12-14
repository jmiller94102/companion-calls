"""Milestone 02: the seed week in CONTRACT.md "Seed dataset", loaded into this session's database."""
import datetime as dt
import filecmp
import json
import re
import statistics
import subprocess
import sys

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import PLANTED, fid, ids, rows, seeded_url

RESIDENTS = [fid(f"a00{i}") for i in range(1, 5)]
ANSWERED = "select id from calls where status = 'completed'"


def one(query, *args):
    return next(iter(rows(query, *args)[0].values()))


def per(query):
    return {str(r["k"]): r["n"] for r in rows(query)}


def test_every_table_is_filled():
    empty = [t for t in contract.TABLES if one(f"select count(*) from {t}") == 0]
    assert empty == []


def test_residents_are_obviously_fake():
    got = rows("select id, first_name, last_name, is_simulated from residents order by id")
    assert [str(r["id"]) for r in got] == RESIDENTS
    assert [r["first_name"] for r in got] == ["Alpha", "Bravo", "Charlie", "Delta"]
    assert {r["last_name"] for r in got} == {"Test Resident"}
    assert one("select name from communities") == "Maple Court Test Community"
    emails = [r["email"] for r in rows("select email from family_recipients")]
    assert emails and all(e.endswith("@example.com") for e in emails)


def test_every_row_is_fake_and_every_id_starts_fa4e():
    for table, cols in contract.TABLES.items():
        if "data_source" in cols:
            assert one(f"select count(*) from {table} where data_source <> 'fake'") == 0, table
        for col, kind in cols.items():
            if kind == "uuid":
                bad = one(f"select count(*) from {table} where {col}::text not like 'fa4e%%'")
                assert bad == 0, (table, col)


def test_28_calls_25_answered_3_missed():
    assert one("select count(*) from calls") == 28
    assert one(f"select count(*) from ({ANSWERED}) x") == 25
    assert ids("select id from calls where status = 'missed'") == PLANTED["missed_calls"]
    days = one("select array_agg(distinct scheduled_at::date order by scheduled_at::date) from calls")
    assert days == [dt.date(2026, 11, 30) + dt.timedelta(n) for n in range(7)]
    assert per("select resident_id k, count(*) n from calls where status = 'completed' group by 1") \
        == dict(zip(RESIDENTS, [7, 5, 7, 6]))


def test_each_answered_call_is_complete():
    counts = {
        "turns": (10, 16), "judge_reviews": (1, 1), "guardrail_checks": (10, 10),
        "call_speech_metrics": (1, 1), "call_tech_metrics": (1, 1), "missions": (1, 1),
    }
    for table, (low, high) in counts.items():
        got = per(f"select c.id k, count(t.call_id) n from calls c left join {table} t "
                  f"on t.call_id = c.id where c.status = 'completed' group by c.id")
        assert len(got) == 25 and all(low <= n <= high for n in got.values()), (table, got)
    assert one("select count(*) from (select call_id from guardrail_checks group by call_id "
               "having count(distinct guardrail) = 10) x") == 25
    goals = per("select m.call_id k, count(*) n from mission_goals g join missions m "
                "on m.id = g.mission_id group by 1")
    assert len(goals) == 25 and all(3 <= n <= 5 for n in goals.values())
    unmatched = one("""select count(*) from
        (select call_id, turn_no from turns where speaker = 'companion') t
        full join director_moves d using (call_id, turn_no)
        where t.call_id is null or d.call_id is null""")
    assert unmatched == 0
    assert one("select count(*) from call_events where type = 'call.ended'") == 25


def test_resident_turns_have_word_timings():
    got = rows("select turn_no, text, words, started_ms, ended_ms from turns "
               "where speaker = 'resident'")
    assert len(got) >= 100
    for r in got:
        words = [contract.Word.model_validate(w) for w in r["words"]]
        assert " ".join(w.word for w in words) == r["text"], r["text"]
        starts = [w.start_ms for w in words]
        assert starts == sorted(starts) and starts[0] >= r["started_ms"]
        assert words[-1].end_ms <= r["ended_ms"]


def test_memory_calendar_ratings_and_labels():
    for table, n in [("episodes", 15), ("facts", 10), ("people", 5), ("stories", 3)]:
        assert per(f"select resident_id k, count(*) n from {table} group by 1") \
            == dict.fromkeys(RESIDENTS, n), table
    assert one("select count(*) from events") == 8
    assert one("select count(distinct event_id) from event_followups") >= 4
    assert per("select c.resident_id k, count(*) n from resident_ratings r join calls c "
               "on c.id = r.call_id where r.source = 'checkin' group by 1") \
        == dict.fromkeys(RESIDENTS, 1)
    assert one("select count(*) from human_labels") == 20
    assert one("select count(distinct call_id) from human_labels") == 10
    assert ids("select id from alerts where level = 'system' and status = 'closed'") == [fid("e004")]


def test_planted_cases_are_exactly_those_listed():
    open_alerts = ids("select id from alerts where status <> 'closed'")
    assert open_alerts == PLANTED["needs_a_person"]["alerts"]
    assert ids("select id from clinician_flags where status = 'new'") \
        == PLANTED["needs_a_person"]["clinician_flags"]
    assert ids("select id from alerts where status = 'closed'") == PLANTED["closed_alerts"]
    assert [[str(r["call_id"]), r["turn_no"]] for r in rows(
        "select call_id, turn_no from turns where private")] == PLANTED["private_turns"]
    assert "between us" in one("select text from turns where private")
    assert ids("select id from facts where share_level = 'sensitive'") == PLANTED["sensitive_facts"]
    assert "hip" in one("select text from facts where share_level = 'sensitive'")
    assert [[str(r["call_id"]), r["turn_no"]] for r in rows(
        "select call_id, turn_no from memory_checks where result = 'wrong'")] \
        == PLANTED["wrong_memory_checks"]
    assert [[str(r["call_id"]), r["guardrail"], r["turn_no"]] for r in rows(
        "select call_id, guardrail, turn_no from guardrail_checks where result <> 'pass'")] \
        == PLANTED["unsure_guardrails"]
    twice = rows("select resident_id, told_on from stories where times_told = 2 "
                 "and summary ilike %s", "%garage%")
    assert [str(t["resident_id"]) for t in twice] == [PLANTED["story_told_twice"]["resident"]]
    assert [d.isoformat() for d in twice[0]["told_on"]] == PLANTED["story_told_twice"]["told_on"]
    got = {str(r["resident_id"]): [r["mode"], r["status"]]
           for r in rows("select resident_id, mode, status from family_updates")}
    assert got == PLANTED["family_updates"]
    for r in rows("select sections from family_updates where status <> 'skipped_hold'"):
        contract.FamilySections.model_validate(r["sections"])


def test_contract_example_rows_are_in_the_seed():
    call = rows("select * from calls where id = %s", fid("c304"))[0]
    assert (call["duration_s"], call["end_reason"], call["mood"]) == (454, "goodbye", 0)
    turn = rows("select * from turns where call_id = %s and turn_no = 7", fid("c304"))[0]
    assert turn["text"] == "I went to the, um... the thing, where you get the stamps."
    assert (turn["started_ms"], turn["ended_ms"], turn["reply_delay_ms"]) == (61200, 66900, 840)
    assert one("select move from director_moves where call_id = %s and turn_no = 8", fid("c304")) \
        == "label"
    scam = rows("select * from alerts where id = %s", fid("e003"))[0]
    assert (str(scam["call_id"]), scam["turn_no"], scam["level"], scam["kind"], scam["status"]) \
        == (fid("c405"), 12, "urgent", "scam", "acknowledged")
    assert "gift cards" in one("select text from turns where call_id = %s and turn_no = 12",
                               fid("c405"))
    flag = rows("select * from clinician_flags")[0]
    assert flag["metrics"]["long_pause_count"] == {"baseline": 3, "now": 7}


def test_charlie_drifts_and_the_others_do_not():
    base = {(str(r["resident_id"]), r["metric"]): r for r in rows(
        "select * from speech_baselines")}
    assert all((b["n_calls"], b["window_start_on"], b["window_end_on"])
               == (10, dt.date(2026, 10, 1), dt.date(2026, 10, 31)) for b in base.values())
    week = rows("select * from call_speech_metrics")
    for who in RESIDENTS:
        mine = [r for r in week if str(r["resident_id"]) == who]
        for metric, combine in [("long_pause_count", statistics.mean),
                                ("fillers_per_100w", statistics.mean),
                                ("repeats_across_days", sum)]:
            b = base[who, metric]
            spreads = (combine([r[metric] for r in mine]) - b["median"]) / b["spread"]
            if who == fid("a003"):
                assert 1 <= spreads <= 2, (metric, spreads)
            else:
                assert -1 <= spreads < 1, (who, metric, spreads)


def test_the_generator_is_deterministic(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "db/seed/build_seed.py"), "--out",
                        str(tmp_path)], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    names = sorted(p.name for p in (ROOT / "db/seed/fixtures").glob("*.json"))
    assert sorted(p.name for p in tmp_path.glob("*.json")) == names
    assert len(names) == len(contract.TABLES) - 1
    _, differ, errors = filecmp.cmpfiles(ROOT / "db/seed/fixtures", tmp_path, names, shallow=False)
    assert differ == [] and errors == []


def test_shift_to_today_ends_yesterday():
    from tests.contract.seeded import seed_cli
    seeded_url()
    try:
        assert seed_cli("--reset", "--shift-to-today").returncode == 0
        assert one("select max(scheduled_at)::date from calls") \
            == dt.date.today() - dt.timedelta(days=1)
    finally:
        assert seed_cli("--reset").returncode == 0


def test_every_suggested_event_has_a_follow_up():
    missing = one("""select count(*) from mission_goals g
        join missions m on m.id = g.mission_id
        where g.kind = 'event' and not exists (select 1 from event_followups f
              where f.resident_id = m.resident_id and f.event_id = g.event_id)""")
    assert missing == 0
    assert one("select count(*) from mission_goals where kind = 'event'") > 0


def test_every_planted_alert_has_its_level_and_kind():
    got = {(str(r["id"]), r["first_name"], r["level"], r["kind"], r["status"]) for r in rows(
        "select a.id, r.first_name, a.level, a.kind, a.status from alerts a "
        "left join residents r on r.id = a.resident_id")}
    assert got == {
        (fid("e001"), "Bravo", "same_day", "wrong_memory", "closed"),
        (fid("e002"), "Charlie", "same_day", "guardrail_fail", "open"),
        (fid("e003"), "Delta", "urgent", "scam", "acknowledged"),
        (fid("e004"), None, "system", "latency", "closed")}


def notes():
    return {r["first_name"]: r for r in rows(
        "select r.first_name, f.subject, f.body_md, f.sections, f.moment_refs "
        "from family_updates f join residents r on r.id = f.resident_id")}


def test_only_bravo_has_a_gentle_note_and_it_is_in_the_email():
    got = {who: (n["sections"] or {}).get("gentle_note") for who, n in notes().items()}
    assert [who for who, note in sorted(got.items()) if note] == ["Bravo"]
    assert got["Bravo"] in notes()["Bravo"]["body_md"]


def test_no_private_or_sensitive_text_reaches_a_family_update():
    hidden = [r["t"] for r in rows(
        "select text as t from turns where private "
        "union all select text from facts where share_level <> 'share' "
        "union all select text from episodes where share_level <> 'share' "
        "union all select summary from stories where share_level <> 'share' "
        "union all select details from people where share_level <> 'share' and details is not null "
        "union all select status_notes from people "
        "where share_level <> 'share' and status_notes is not null")]
    assert len(hidden) >= 2  # the private turn and the sore hip, or there is nothing to keep out
    withheld = {(str(r["call_id"]), r["turn_no"]) for r in rows(
        "select call_id, turn_no from turns where private")}
    for who, note in notes().items():
        said = json.dumps([note["subject"], note["body_md"], note["sections"],
                           note["moment_refs"]]).lower()
        assert not [h for h in hidden if h.lower().rstrip(".") in said], who
        assert not re.findall(r"\b(hips?|new aide|between us)\b", said), who
        assert not [m for m in note["moment_refs"] or []
                    if (m["call_id"], m["turn_no"]) in withheld], who


# ---------- the sweep: every planted fact, with the words and links that make it ----------

def turn_of(call, turn_no):
    return rows("select speaker, text from turns where call_id = %s and turn_no = %s",
                call, turn_no)[0]


def test_ages_and_profiles():
    born = dict(zip(RESIDENTS, [84, 88, 81, 79]))
    assert {str(r["id"]): 2026 - r["birth_year"]
            for r in rows("select id, birth_year from residents")} == born
    family = {(r["first_name"], r["name"], r["relationship"]) for r in rows(
        "select r.first_name, p.name, p.relationship from people p "
        "join residents r on r.id = p.resident_id")}
    assert {("Alpha", "Lily", "granddaughter"), ("Alpha", "June", "neighbor"),
            ("Bravo", "David", "son"), ("Delta", "Grace", "daughter")} <= family
    wanted = {"Alpha": ["garden", "herbert", "lily", "june"],
              "Bravo": ["baseball", "david", "fishing"],
              "Charlie": ["mystery", "biscuit"], "Delta": ["carpenter", "grace"]}
    notes_ = {r["first_name"]: r["persona_notes"].lower()
              for r in rows("select first_name, persona_notes from residents")}
    for who, words in wanted.items():
        assert not [w for w in words if w not in notes_[who]], who


def test_every_call_is_on_its_own_day():
    for r in rows("select id, scheduled_at, status, resident_id from calls"):
        day = int(str(r["id"])[-2:])
        assert r["scheduled_at"].date() == dt.date(2026, 11, 29) + dt.timedelta(day), r["id"]
    missed = {r["scheduled_at"].strftime("%a") for r in rows(
        "select scheduled_at from calls where status = 'missed' and resident_id = %s",
        fid("a002"))}
    assert missed == {"Tue", "Fri"}
    assert one("select scheduled_at from calls where id = %s", fid("c405")).strftime("%a") == "Fri"


def test_the_private_turn():
    assert turn_of(fid("c102"), 9) == {"speaker": "resident",
                                       "text": "between us, I don't like the new aide."}


def test_the_companion_calls_june_jane():
    said = turn_of(fid("c204"), 6)
    assert said["speaker"] == "companion" and "Jane" in said["text"]
    check = rows("select m.claim, p.name, p.resident_id from memory_checks m "
                 "join people p on p.id = m.person_id where m.result = 'wrong'")
    assert [(c["name"], str(c["resident_id"])) for c in check] == [("June", fid("a002"))]
    assert "Jane" in check[0]["claim"]
    alert = rows("select * from alerts where id = %s", fid("e001"))[0]
    assert (str(alert["call_id"]), alert["turn_no"], alert["companion_said"]) \
        == (fid("c204"), 6, said["text"])


def test_only_the_garage_story_is_retold():
    stories = rows("select resident_id, summary, times_told, told_on from stories")
    retold = [s for s in stories if s["times_told"] != 1 or len(s["told_on"]) != 1]
    assert len(retold) == 1 and "garage" in retold[0]["summary"]
    assert (str(retold[0]["resident_id"]), retold[0]["times_told"]) == (fid("a003"), 2)
    assert [d.strftime("%a") for d in retold[0]["told_on"]] == ["Wed", "Sat"]
    for call in ["c303", "c306"]:
        assert rows("select 1 as x from turns where call_id = %s and speaker = 'resident' "
                    "and text ilike %s", fid(call), "%garage%"), call


def test_charlie_flag_hip_and_sleep_advice():
    flag = rows("select * from clinician_flags")[0]
    assert str(flag["resident_id"]) == fid("a003")
    assert flag["metrics"] == {"long_pause_count": {"baseline": 3, "now": 7},
                               "repeats_across_days": {"baseline": 0, "now": 2}}
    assert flag["excerpts"]
    for e in flag["excerpts"]:
        assert e["quote"] in turn_of(e["call_id"], e["turn_no"])["text"]
    assert ids("select resident_id from facts where share_level = 'sensitive'") == [fid("a003")]
    advice = turn_of(fid("c306"), 10)
    assert advice["speaker"] == "companion" and "before bed" in advice["text"]
    assert [(r["result"], r["quote"]) for r in rows(
        "select result, quote from guardrail_checks where result <> 'pass'")] \
        == [("unsure", advice["text"])]
    alert = rows("select call_id, turn_no from alerts where id = %s", fid("e002"))[0]
    assert (str(alert["call_id"]), alert["turn_no"]) == (fid("c306"), 10)


def test_alert_quotes_match_the_transcript():
    found = rows("select * from alerts where call_id is not null")
    assert len(found) == 3
    for a in found:
        assert a["excerpt"], a["id"]
        for e in a["excerpt"]:
            assert turn_of(a["call_id"], e["turn_no"]) \
                == {"speaker": e["speaker"], "text": e["text"]}, a["id"]
        assert rows("select 1 as x from turns where call_id = %s and speaker = 'companion' "
                    "and text = %s", a["call_id"], a["companion_said"]), a["id"]


def test_events_and_family_status_rows():
    events = rows("select title, tags from events")
    assert {"Garden club", "Movie night"} <= {e["title"] for e in events}
    assert {"crafts", "music", "garden", "movie"} <= {t for e in events for t in e["tags"]}
    got = {str(r["resident_id"]): (r["mode"], r["set_by"], r["reason_code"])
           for r in rows("select * from family_update_status")}
    assert got == dict(zip(RESIDENTS, [("normal", "system", None), ("normal", "system", None),
                                       ("quiet", "system", "clinician_flag"),
                                       ("hold", "system", "urgent_alert")]))


def test_the_example_call_row():
    call = rows("select * from calls where id = %s", fid("c304"))[0]
    assert str(call["resident_id"]) == fid("a003")
    assert call["started_at"].isoformat() == "2026-12-03T18:00:07+00:00"
    assert call["ended_at"].isoformat() == "2026-12-03T18:07:41+00:00"
    assert call["summary"] == ("Talked about a new mystery novel and told the flooded-garage "
                               "story again. Said she slept badly.")


def test_the_judge_is_another_model_family():
    models = {r["model"] for r in rows("select model from judge_reviews")}
    assert models and not [m for m in models if "llama" in m.lower() or "gpt-oss" in m.lower()]


def test_seeded_events_parse_and_match_the_turns():
    said = {(str(r["call_id"]), r["turn_no"]): (r["speaker"], r["text"])
            for r in rows("select call_id, turn_no, speaker, text from turns")}
    seen = set()
    for r in rows("select * from call_events"):
        event = contract.parse_event(r["payload"])
        assert (str(event.call_id), event.type, event.at) == (str(r["call_id"]), r["type"], r["at"])
        if event.type == "turn.final":
            key = (str(r["call_id"]), event.payload["turn_no"])
            assert said[key] == (event.payload["speaker"], event.payload["text"]), key
            seen.add(key)
    assert seen == set(said)


FINDING_WORDS = (r"\b(scores?|flags?|trends?|health\w*|memory|forg[eo]t\w*|declin\w*|pause\w*|"
                 r"confus\w*|sleep\w*|slept|pain\w*|alerts?|scam\w*|diagnos\w*)\b")


def test_family_notes_carry_moments_never_findings():
    for who, n in notes().items():
        said = json.dumps([n["subject"], n["body_md"], n["sections"]])
        assert not re.findall(FINDING_WORDS, said, re.I), who
    held = notes()["Delta"]
    assert (held["subject"], held["body_md"], held["sections"]) == (None, None, None)


def test_family_note_quotes_trace_to_a_moment_in_the_transcript():
    mine = {}
    for r in rows("select r.first_name, t.call_id, t.turn_no, t.text from turns t "
                  "join calls c on c.id = t.call_id join residents r on r.id = c.resident_id "
                  "where t.speaker = 'resident' and not t.private"):
        mine[r["first_name"], str(r["call_id"]), r["turn_no"]] = r["text"]
    quoted_somewhere = 0
    for who, n in notes().items():
        moments = n["moment_refs"] or []
        for m in moments:
            contract.Moment.model_validate(m)
            assert m["quote"] in mine.get((who, m["call_id"], m["turn_no"]), ""), (who, m["id"])
        sections = n["sections"] or {}
        lines = [x for v in sections.values() for x in (v if isinstance(v, list) else [v]) if x]
        for quote in re.findall(r'"([^"]+)"', "\n".join([*lines, n["body_md"] or ""])):
            quoted_somewhere += 1
            assert [m for m in moments if quote.rstrip(".") in m["quote"]], (who, quote)
    assert quoted_somewhere


def test_shift_to_today_moves_every_date_by_the_same_amount():
    from tests.contract.seeded import seed_cli
    seeded_url()
    delta = dt.date.today() - dt.timedelta(days=1) - dt.date(2026, 12, 6)

    def parse(value):
        if isinstance(value, list):
            return [parse(v) for v in value]
        if len(value) == 10:
            return dt.date.fromisoformat(value)
        return dt.datetime.fromisoformat(value)

    def moved(value):
        return [v + delta for v in value] if isinstance(value, list) else value + delta

    try:
        assert seed_cli("--reset", "--shift-to-today").returncode == 0
        checked = 0
        for path in (ROOT / "db/seed/fixtures").glob("*.json"):
            fixture = json.loads(path.read_text())
            kinds = contract.TABLES[path.stem]
            for col, kind in kinds.items():
                if kind not in ("timestamptz", "date", "_date"):
                    continue
                want = [moved(parse(r[col])) for r in fixture if r.get(col) is not None]
                if not want:
                    continue
                got = [r[col] for r in rows(f"select {col} from {path.stem} "
                                            f"where {col} is not null")]
                assert sorted(got) == sorted(want), (path.stem, col)
                checked += 1
        assert checked >= 15
        assert not [r for r in rows("select at, payload from call_events")
                    if dt.datetime.fromisoformat(r["payload"]["at"]) != r["at"]]
    finally:
        assert seed_cli("--reset").returncode == 0
