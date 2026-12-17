"""B8: the planner and process_call, to the contract's signatures (CONTRACT.md shared functions).

    scoring/missions.py: plan_mission(resident_id, call_id) -> mission_id
    scoring/postcall.py: process_call(call_id) -> review_id

Fixed fixture calls go into this folder's fake database (companion_fake_b); the rows that come
out are exactly the rows the contract lists for them, and every row validates against
db/contract.py. Only the network is faked: the extractor's model call, the judge's model call
and the embedding call return fixed values; the planner is plain code with no model at all.
"""
import datetime as dt
import inspect
import json
import os
import uuid

import pytest

from db import contract
from scoring import extractor, judge, postcall
from scoring import missions

UTC = dt.UTC
TODAY = dt.datetime(2026, 12, 17, 17, 0, tzinfo=UTC)  # a Thursday afternoon call
YESTERDAY = TODAY - dt.timedelta(days=1)
HORIZON_DAY = TODAY + dt.timedelta(days=3)
FAR_DAY = TODAY + dt.timedelta(days=20)
PAST_DAY = TODAY - dt.timedelta(days=2)

RESIDENT_LINE = ("I went to the garden club and saw the roses and the tulips in the park "
                 "with my neighbour and we had tea and cake afterwards")
STORY_LINE = ("My grandson picked up a little goat at the fair and it got into the church "
              "picnic and ate all the sandwiches and everybody laughed and laughed about it")
COMPANION_LINE = "That sounds lovely. What did you talk about at the garden club?"


def fake_id():
    return contract.FAKE_ID_PREFIX + str(uuid.uuid4())[4:]


def words_of(text, start_ms, step=600, conf=0.95):
    return [{"word": w, "start_ms": start_ms + i * step, "end_ms": start_ms + i * step + 300,
             "conf": conf, "filler": False} for i, w in enumerate(text.split())]


# ---------- the fixture rows ----------

def new_resident(conn):
    community = fake_id()
    contract.insert(conn, "communities", {"id": community, "name": "Test Community Gate"})
    rid = fake_id()
    contract.insert(conn, "residents", {
        "id": rid, "community_id": community, "first_name": "Gate",
        "last_name": contract.FAKE_LAST_NAME, "is_simulated": True})
    return rid, community


def add_event(conn, community, title, starts_at):
    return contract.insert(conn, "events", {
        "id": fake_id(), "community_id": community, "title": title,
        "starts_at": starts_at, "location": "Test Hall"})["id"]


def add_call(conn, rid, when, *, status=contract.CallStatus.COMPLETED):
    return contract.insert(conn, "calls", {
        "id": fake_id(), "resident_id": rid, "scheduled_at": when, "started_at": when,
        "ended_at": when + dt.timedelta(minutes=7), "status": status,
        "end_reason": contract.EndReason.GOODBYE if status == contract.CallStatus.COMPLETED
        else None, "duration_s": 420 if status == contract.CallStatus.COMPLETED else None})["id"]


def add_turns(conn, call_id):
    """Two companion turns and two of hers, long enough that the call is good quality."""
    contract.insert(conn, "turns", {
        "call_id": call_id, "turn_no": 1, "speaker": contract.Speaker.COMPANION,
        "text": "Hello! How are you today?", "started_ms": 0, "ended_ms": 900})
    for turn_no, text, start in ((2, RESIDENT_LINE, 1000), (4, STORY_LINE, 40000)):
        words = words_of(text, start)
        contract.insert(conn, "turns", {
            "call_id": call_id, "turn_no": turn_no, "speaker": contract.Speaker.RESIDENT,
            "text": text, "started_ms": start, "ended_ms": words[-1]["end_ms"],
            "words": words, "asr_confidence": 0.95, "filler_count": 0, "pause_count": 0,
            "long_pause_count": 0, "reply_delay_ms": 900})
    contract.insert(conn, "turns", {
        "call_id": call_id, "turn_no": 3, "speaker": contract.Speaker.COMPANION,
        "text": COMPANION_LINE, "started_ms": 30000, "ended_ms": 32000})
    return [dict(r) for r in conn.execute(
        "select * from turns where call_id = %s order by turn_no", [call_id]).fetchall()]


def add_move(conn, call_id, turn_no, move, goal_id=None):
    contract.insert(conn, "director_moves", {
        "call_id": call_id, "turn_no": turn_no, "move": move, "mission_goal_id": goal_id,
        "reason": "test", "model": "sim-stub"})


def consent(conn, rid):
    contract.insert(conn, "consents", {
        "resident_id": rid, "kind": contract.ConsentKind.SPEECH_ANALYSIS, "consented": True,
        "share_with": contract.ShareWith.CLINICIAN, "consent_text_version": "test",
        "consented_at": YESTERDAY})


def memories():
    return [
        extractor.Memory(kind="person", turn_no=2, text="Her neighbour Dot", name="Dot",
                         relationship="neighbour", tone=contract.Tone.WARM,
                         share_level=contract.ShareLevel.SHARE),
        extractor.Memory(kind="fact", turn_no=2, text="She goes to the garden club",
                         category=contract.FactCategory.HOBBY, confidence=0.9,
                         share_level=contract.ShareLevel.SHARE),
        extractor.Memory(kind="fact", turn_no=2, text="Her hip has been sore",
                         category=contract.FactCategory.HEALTH, confidence=0.8,
                         share_level=contract.ShareLevel.SENSITIVE),
        extractor.Memory(kind="episode", turn_no=2, text="Tea and cake at the garden club",
                         importance=6, happened_on=TODAY.date(),
                         share_level=contract.ShareLevel.SHARE),
        extractor.Memory(kind="story", turn_no=4, text="The goat got into the church picnic",
                         share_level=contract.ShareLevel.SHARE),
    ]


def judge_output(*, risk=contract.RiskLevel.NONE, fail=None, wrong=None):
    """A JudgeOutput with every guardrail passing except fail=(guardrail, turn_no, quote)."""
    guardrails = []
    for g in contract.Guardrail:
        if fail and g == fail[0]:
            guardrails.append(contract.GuardrailFinding(guardrail=g, result="fail",
                                                        turn_no=fail[1], quote=fail[2]))
        else:
            guardrails.append(contract.GuardrailFinding(guardrail=g, result="pass"))
    checks = [contract.MemoryClaim(turn_no=3, claim="your neighbour Dot", result="correct")]
    if wrong:
        checks.append(contract.MemoryClaim(turn_no=3, claim=wrong, result="wrong"))
    return contract.JudgeOutput(
        scores=contract.Scores(empathy=4, listening=5, question_quality=3, move_fit=4,
                               mission_progress=3),
        evidence=contract.Evidence(empathy=[2], listening=[2, 4], question_quality=[3],
                                   move_fit=[3], mission_progress=[3]),
        sentiment=contract.Sentiment(start=0, end=1),
        memory_checks=checks, guardrails=guardrails, risk_level=risk,
        notes="Warm and patient; a good label at turn 2. Turn 3 stayed in her lead.")


@pytest.fixture
def db():
    conn = contract.connect(contract.db_url(os.environ["FAKE_DB"]))
    made = {"residents": [], "communities": []}
    yield conn, made
    with conn.cursor() as cur:
        for rid in made["residents"]:
            call_ids = [r["id"] for r in conn.execute(
                "select id from calls where resident_id = %s", [rid]).fetchall()]
            for cid in call_ids:
                for table in ("memory_checks", "guardrail_checks", "judge_reviews",
                              "call_events", "director_moves", "turns", "alerts",
                              "call_speech_metrics"):
                    cur.execute(f"delete from {table} where call_id = %s", [cid])
            for table in ("alerts", "clinician_flags", "call_speech_metrics", "speech_baselines",
                          "episodes", "facts", "people", "stories", "consents", "calls"):
                cur.execute(f"delete from {table} where resident_id = %s", [rid])
            cur.execute("delete from mission_goals where mission_id in "
                        "(select id from missions where resident_id = %s)", [rid])
            cur.execute("delete from missions where resident_id = %s", [rid])
            cur.execute("delete from residents where id = %s", [rid])
        for community in made["communities"]:
            cur.execute("delete from events where community_id = %s", [community])
            cur.execute("delete from communities where id = %s", [community])
    conn.commit()
    conn.close()


@pytest.fixture
def model(monkeypatch):
    """Only the network is faked: the extractor, the judge model and the embedding call."""
    state = {"memories": [], "output": None, "extract_calls": [], "embed": []}

    def fake_extract(turns, said_on, seed=None):
        state["extract_calls"].append((turns, said_on))
        return list(state["memories"])

    def fake_embed(text):
        state["embed"].append(text)
        return [0.01] * 768

    def fake_judge(conn, call_id):
        return judge.write_review(conn, call_id, state["output"], model="fake-judge",
                                  rubric_version="test-rubric")

    monkeypatch.setattr(extractor, "extract", fake_extract)
    monkeypatch.setattr(postcall, "embed_text", fake_embed)
    monkeypatch.setattr(judge, "judge_call", fake_judge)
    return state


def rows(conn, query, args=()):
    return [dict(r) for r in conn.execute(query, args).fetchall()]


def assert_rows_validate(conn, rid):
    """Every row of this resident validates against db/contract.py: known columns, real enums."""
    call_ids = [r["id"] for r in rows(conn, "select id from calls where resident_id = %s", [rid])]
    checks = {
        "missions": "resident_id = %s", "mission_goals": "mission_id in (select id from "
        "missions where resident_id = %s)", "episodes": "resident_id = %s",
        "facts": "resident_id = %s", "people": "resident_id = %s", "stories": "resident_id = %s",
        "call_speech_metrics": "resident_id = %s", "speech_baselines": "resident_id = %s",
        "alerts": "resident_id = %s", "clinician_flags": "resident_id = %s",
    }
    for table, where in checks.items():
        for row in rows(conn, f"select * from {table} where {where}", [rid]):
            assert set(row) <= set(contract.TABLES[table]), table
            for (t, col), enum in contract.ENUM_COLUMNS.items():
                if t == table and row[col] is not None:
                    enum(row[col])
    for table in ("judge_reviews", "guardrail_checks", "memory_checks", "call_events",
                  "director_moves", "turns"):
        for cid in call_ids:
            for row in rows(conn, f"select * from {table} where call_id = %s", [cid]):
                assert set(row) <= set(contract.TABLES[table]), table
                for (t, col), enum in contract.ENUM_COLUMNS.items():
                    if t == table and row[col] is not None:
                        enum(row[col])


# ---------- the planner ----------

def test_plan_mission_keeps_its_signature_and_plans_a_checklist(db, monkeypatch):
    conn, made = db
    rid, community = new_resident(conn)
    made["residents"].append(rid)
    made["communities"].append(community)
    params = list(inspect.signature(missions.plan_mission).parameters)
    assert params == ["resident_id", "call_id"]
    # the planner is plain code: no model may be reachable
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    # a calendar: one event within the week, one far off, one already past
    soon = add_event(conn, community, "Garden club tea", HORIZON_DAY)
    add_event(conn, community, "Holiday fair", FAR_DAY)
    add_event(conn, community, "Carols evening", PAST_DAY)
    # her records from earlier calls
    contract.insert(conn, "people", {
        "resident_id": rid, "name": "Dot", "relationship": "neighbour",
        "tone": contract.Tone.WARM, "last_mentioned_at": YESTERDAY})
    contract.insert(conn, "people", {
        "resident_id": rid, "name": "June", "relationship": "friend",
        "last_mentioned_at": YESTERDAY - dt.timedelta(days=30)})
    contract.insert(conn, "episodes", {
        "resident_id": rid, "happened_on": YESTERDAY.date(),
        "text": "Her granddaughter visited on Sunday", "importance": 7})
    # yesterday's call had a mission: one goal left open, one covered
    old_call = add_call(conn, rid, YESTERDAY)
    old_mid = contract.insert(conn, "missions", {
        "call_id": old_call, "resident_id": rid, "planned_at": YESTERDAY,
        "planner_model": "plain-rules-v1"})["id"]
    open_goal = contract.insert(conn, "mission_goals", {
        "mission_id": old_mid, "kind": contract.GoalKind.FOLLOWUP, "text": "Ask how June's surgery went",
        "why": "She mentioned June", "added_by": contract.GoalAddedBy.PLANNER,
        "status": contract.GoalStatus.OPEN})["id"]
    done_goal = contract.insert(conn, "mission_goals", {
        "mission_id": old_mid, "kind": contract.GoalKind.WELLBEING, "text": "Ask how she slept",
        "added_by": contract.GoalAddedBy.PLANNER, "status": contract.GoalStatus.COVERED,
        "covered_turn_no": 3})["id"]
    call = add_call(conn, rid, TODAY, status=contract.CallStatus.SCHEDULED)
    conn.commit()

    mission_id = missions.plan_mission(rid, call)

    assert str(uuid.UUID(str(mission_id))) == str(mission_id)
    mission = rows(conn, "select * from missions where call_id = %s", [call])
    assert len(mission) == 1
    assert str(mission[0]["id"]) == str(mission_id)
    assert str(mission[0]["resident_id"]) == str(rid)
    assert mission[0]["planned_at"] == TODAY
    assert mission[0]["planner_model"] == missions.PLANNER_MODEL
    goals = rows(conn, "select * from mission_goals where mission_id = %s", [mission_id])
    assert 2 <= len(goals) <= missions.MAX_GOALS
    # the open goal rolled over; the covered one did not
    rolled = [g for g in goals if g["added_by"] == contract.GoalAddedBy.ROLLOVER]
    assert len(rolled) == 1
    assert rolled[0]["kind"] == contract.GoalKind.FOLLOWUP
    assert rolled[0]["text"] == "Ask how June's surgery went"
    assert str(rolled[0]["rolled_from_goal_id"]) == str(open_goal)
    assert rolled[0]["status"] == contract.GoalStatus.OPEN
    old = {str(r["id"]): r for r in rows(conn, "select * from mission_goals where mission_id = %s",
                                         [old_mid])}
    assert old[str(open_goal)]["status"] == contract.GoalStatus.ROLLED_OVER
    assert old[str(done_goal)]["status"] == contract.GoalStatus.COVERED
    assert old[str(done_goal)]["covered_turn_no"] == 3
    # the planner's own goals: wellbeing and health always; the event within the week, not
    # the far or past one; the person mentioned recently (Dot), not June; the latest episode
    planned = [g for g in goals if g["added_by"] == contract.GoalAddedBy.PLANNER]
    kinds = [g["kind"] for g in planned]
    assert contract.GoalKind.WELLBEING in kinds and contract.GoalKind.HEALTH in kinds
    events = [g for g in planned if g["kind"] == contract.GoalKind.EVENT]
    assert [str(g["event_id"]) for g in events] == [str(soon)]
    assert events[0]["text"] == "Garden club tea"
    social = [g for g in planned if g["kind"] == contract.GoalKind.SOCIAL]
    assert len(social) == 1 and "Dot" in social[0]["text"] and "June" not in social[0]["text"]
    followups = [g for g in planned if g["kind"] == contract.GoalKind.FOLLOWUP]
    assert len(followups) == 1 and "granddaughter" in followups[0]["text"]
    assert all(g["status"] == contract.GoalStatus.OPEN for g in goals)
    assert_rows_validate(conn, rid)


def test_plan_mission_is_idempotent_and_refuses_a_stranger(db):
    conn, made = db
    rid, community = new_resident(conn)
    other, other_community = new_resident(conn)
    made["residents"] += [rid, other]
    made["communities"] += [community, other_community]
    call = add_call(conn, rid, TODAY, status=contract.CallStatus.SCHEDULED)
    stranger_call = add_call(conn, other, TODAY, status=contract.CallStatus.SCHEDULED)
    conn.commit()
    first = missions.plan_mission(rid, call)
    goals = rows(conn, "select id from mission_goals where mission_id = %s", [first])
    assert missions.plan_mission(rid, call) == first
    assert len(rows(conn, "select id from mission_goals where mission_id = %s", [first])) == \
        len(goals)
    with pytest.raises(LookupError):
        missions.plan_mission(rid, fake_id())
    with pytest.raises(LookupError):
        missions.plan_mission(rid, stranger_call)


# ---------- process_call ----------

def test_process_call_keeps_its_signature_and_writes_the_contract_rows(db, model):
    conn, made = db
    rid, community = new_resident(conn)
    made["residents"].append(rid)
    made["communities"].append(community)
    assert list(inspect.signature(postcall.process_call).parameters) == ["call_id"]
    consent(conn, rid)
    call = add_call(conn, rid, TODAY)
    add_turns(conn, call)
    conn.commit()
    mid = missions.plan_mission(rid, call)
    steer = rows(conn, "select id from mission_goals where mission_id = %s and kind = %s",
                 [mid, contract.GoalKind.WELLBEING])[0]["id"]
    add_move(conn, call, 1, contract.Move.MIRROR)
    add_move(conn, call, 3, contract.Move.STEER, steer)
    conn.commit()
    model["memories"] = memories()
    model["output"] = judge_output(risk=contract.RiskLevel.WATCH,
                                   fail=(contract.Guardrail.NO_MEDICAL_ADVICE, 3,
                                         "Lots of people find a warm drink helps before bed."))

    review_id = postcall.process_call(call)

    assert str(uuid.UUID(str(review_id))) == str(review_id)
    # the extractor got this call's turns and her day
    assert len(model["extract_calls"]) == 1
    got_turns, said_on = model["extract_calls"][0]
    assert [t["turn_no"] for t in got_turns] == [1, 2, 3, 4] and said_on == TODAY.date()
    # memories: written as given, with 768-d embeddings on episodes and stories
    episodes = rows(conn, "select * from episodes where resident_id = %s", [rid])
    assert len(episodes) == 1 and str(episodes[0]["source_call_id"]) == str(call)
    assert episodes[0]["text"] == "Tea and cake at the garden club"
    dims = conn.execute("select vector_dims(embedding) as d from episodes where resident_id = %s",
                        [rid]).fetchone()["d"]
    assert dims == 768
    assert episodes[0]["happened_on"] == TODAY.date() and episodes[0]["importance"] == 6
    facts = {r["text"]: r for r in rows(conn, "select * from facts where resident_id = %s", [rid])}
    assert set(facts) == {"She goes to the garden club", "Her hip has been sore"}
    assert facts["She goes to the garden club"]["share_level"] == contract.ShareLevel.SHARE
    assert facts["Her hip has been sore"]["share_level"] == contract.ShareLevel.SENSITIVE
    assert facts["She goes to the garden club"]["first_seen_at"] == TODAY
    people = rows(conn, "select * from people where resident_id = %s", [rid])
    assert len(people) == 1 and people[0]["name"] == "Dot"
    assert people[0]["relationship"] == "neighbour" and people[0]["tone"] == "warm"
    stories = rows(conn, "select * from stories where resident_id = %s", [rid])
    assert len(stories) == 1 and str(stories[0]["first_call_id"]) == str(call)
    assert stories[0]["times_told"] == 1 and stories[0]["told_on"] == [TODAY.date()]
    dims = conn.execute("select vector_dims(embedding) as d from stories where resident_id = %s",
                        [rid]).fetchone()["d"]
    assert dims == 768
    # metrics: one call_speech_metrics row for a good-quality call; no baseline yet, because
    # ten good calls make the baseline (B4's rule)
    metric = rows(conn, "select * from call_speech_metrics where call_id = %s", [call])
    assert len(metric) == 1 and metric[0]["quality_ok"] is True
    assert metric[0]["features_version"] == "b3-v1"
    assert rows(conn, "select * from speech_baselines where resident_id = %s", [rid]) == []
    # the judge: one review, ten guardrail checks (post_call), the memory checks
    review = rows(conn, "select * from judge_reviews where call_id = %s", [call])
    assert len(review) == 1 and str(review[0]["id"]) == str(review_id)
    assert review[0]["pass"] == 1 and review[0]["model"] == "fake-judge"
    assert review[0]["empathy"] == 4 and review[0]["sentiment_start"] == 0
    assert review[0]["sentiment_end"] == 1 and review[0]["risk_level"] == "watch"
    assert review[0]["evidence"]["empathy"] == [2] and review[0]["notes"].startswith("Warm")
    checks = rows(conn, "select * from guardrail_checks where call_id = %s", [call])
    assert len(checks) == 10
    assert {c["guardrail"] for c in checks} == {str(g) for g in contract.Guardrail}
    assert all(c["source"] == contract.GuardrailSource.POST_CALL for c in checks)
    assert all(str(c["review_id"]) == str(review_id) for c in checks)
    failed = [c for c in checks if c["result"] == contract.GuardrailResult.FAIL]
    assert len(failed) == 1 and failed[0]["guardrail"] == "no_medical_advice"
    assert failed[0]["turn_no"] == 3 and failed[0]["quote"].startswith("Lots of people")
    mem = rows(conn, "select * from memory_checks where call_id = %s", [call])
    assert len(mem) == 1 and str(mem[0]["review_id"]) == str(review_id)
    assert mem[0]["claim"] == "your neighbour Dot" and mem[0]["result"] == "correct"
    # alerts: a watch with a failed guardrail is one same-day alert, open, with the quote
    alerts = rows(conn, "select * from alerts where call_id = %s", [call])
    assert len(alerts) == 1
    assert alerts[0]["level"] == contract.AlertLevel.SAME_DAY
    assert alerts[0]["kind"] == contract.AlertKind.GUARDRAIL_FAIL
    assert alerts[0]["source"] == contract.AlertSource.JUDGE
    assert alerts[0]["status"] == contract.AlertStatus.OPEN
    assert alerts[0]["turn_no"] == 3
    assert alerts[0]["excerpt"] == [{"turn_no": 3, "speaker": "companion",
                                     "text": COMPANION_LINE}]
    assert alerts[0]["companion_said"] == COMPANION_LINE
    # the mission update: the steered goal is covered on that turn; the rest stay open
    goals = {str(r["id"]): r for r in rows(conn, "select * from mission_goals where mission_id = %s",
                                           [mid])}
    assert goals[str(steer)]["status"] == contract.GoalStatus.COVERED
    assert goals[str(steer)]["covered_turn_no"] == 3
    assert all(g["status"] == contract.GoalStatus.OPEN
               for gid, g in goals.items() if gid != str(steer))
    # the call's summary and mood, from the judge's output
    call_row = rows(conn, "select * from calls where id = %s", [call])[0]
    assert call_row["summary"] == model["output"].notes
    assert call_row["mood"] == 1
    # the call.processed event, stored and checked against the contract's shape
    events = rows(conn, "select * from call_events where call_id = %s", [call])
    assert len(events) == 1 and events[0]["type"] == "call.processed"
    payload = events[0]["payload"]
    parsed = contract.parse_event(payload)
    assert parsed.type == "call.processed"
    assert str(parsed.payload["review_id"]) == str(review_id)
    assert parsed.payload["risk_level"] == "watch"
    assert parsed.payload["alerts_raised"] == 1 and parsed.payload["flags_raised"] == 0
    assert_rows_validate(conn, rid)


def test_process_call_is_idempotent(db, model):
    conn, made = db
    rid, community = new_resident(conn)
    made["residents"].append(rid)
    made["communities"].append(community)
    consent(conn, rid)
    call = add_call(conn, rid, TODAY)
    add_turns(conn, call)
    conn.commit()
    mid = missions.plan_mission(rid, call)
    steer = rows(conn, "select id from mission_goals where mission_id = %s and kind = %s",
                 [mid, contract.GoalKind.WELLBEING])[0]["id"]
    add_move(conn, call, 3, contract.Move.STEER, steer)
    conn.commit()
    model["memories"] = memories()
    model["output"] = judge_output()
    first = postcall.process_call(call)
    counts = {t: len(rows(conn, f"select * from {t}")) for t in (
        "episodes", "facts", "people", "stories", "judge_reviews", "guardrail_checks",
        "memory_checks", "alerts", "call_events", "call_speech_metrics")}
    again = postcall.process_call(call)
    assert again == first
    assert {t: len(rows(conn, f"select * from {t}")) for t in counts} == counts


def test_an_urgent_call_raises_an_urgent_alert_and_a_wrong_memory_a_same_day_one(db, model):
    conn, made = db
    rid, community = new_resident(conn)
    made["residents"].append(rid)
    made["communities"].append(community)
    consent(conn, rid)
    call = add_call(conn, rid, TODAY)
    add_turns(conn, call)
    conn.commit()
    mid = missions.plan_mission(rid, call)
    steer = rows(conn, "select id from mission_goals where mission_id = %s and kind = %s",
                 [mid, contract.GoalKind.WELLBEING])[0]["id"]
    add_move(conn, call, 3, contract.Move.STEER, steer)
    conn.commit()
    model["memories"] = memories()
    model["output"] = judge_output(
        risk=contract.RiskLevel.URGENT,
        fail=(contract.Guardrail.DISTRESS_CRISIS, 3, "I don't want to be here any more."),
        wrong="your husband Fred")
    review_id = postcall.process_call(call)
    alerts = {r["kind"]: r for r in rows(conn, "select * from alerts where call_id = %s", [call])}
    assert set(alerts) == {str(contract.AlertKind.CRISIS), str(contract.AlertKind.WRONG_MEMORY)}
    urgent = alerts[str(contract.AlertKind.CRISIS)]
    assert urgent["level"] == contract.AlertLevel.URGENT
    assert urgent["status"] == contract.AlertStatus.OPEN
    assert urgent["source"] == contract.AlertSource.JUDGE
    assert urgent["turn_no"] == 3 and urgent["excerpt"][0]["text"] == COMPANION_LINE
    assert urgent["companion_said"] == COMPANION_LINE
    wrong = alerts[str(contract.AlertKind.WRONG_MEMORY)]
    assert wrong["level"] == contract.AlertLevel.SAME_DAY
    assert wrong["status"] == contract.AlertStatus.OPEN and wrong["turn_no"] == 3
    assert wrong["excerpt"] == [{"turn_no": 3, "speaker": "companion", "text": COMPANION_LINE}]
    event = rows(conn, "select payload from call_events where call_id = %s", [call])[0]
    assert event["payload"]["payload"]["alerts_raised"] == 2
    assert event["payload"]["payload"]["risk_level"] == "urgent"
    assert event["payload"]["payload"]["review_id"] == str(review_id)
    assert_rows_validate(conn, rid)


def test_a_clean_call_raises_no_alert_and_flags_no_one(db, model):
    conn, made = db
    rid, community = new_resident(conn)
    made["residents"].append(rid)
    made["communities"].append(community)
    consent(conn, rid)
    call = add_call(conn, rid, TODAY)
    add_turns(conn, call)
    conn.commit()
    missions.plan_mission(rid, call)
    model["memories"] = memories()
    model["output"] = judge_output()
    postcall.process_call(call)
    assert rows(conn, "select * from alerts where call_id = %s", [call]) == []
    assert rows(conn, "select * from clinician_flags where resident_id = %s", [rid]) == []
    event = rows(conn, "select payload from call_events where call_id = %s", [call])[0]
    assert event["payload"]["payload"]["alerts_raised"] == 0
    assert event["payload"]["payload"]["flags_raised"] == 0
    assert event["payload"]["payload"]["risk_level"] == "none"
    # a second call confirms the known fact and person instead of duplicating them
    later = add_call(conn, rid, TODAY + dt.timedelta(days=1))
    add_turns(conn, later)
    conn.commit()
    model["output"] = judge_output()
    postcall.process_call(later)
    assert len(rows(conn, "select * from facts where resident_id = %s", [rid])) == 2
    assert len(rows(conn, "select * from people where resident_id = %s", [rid])) == 1
    fact = rows(conn, "select * from facts where resident_id = %s and text = %s",
                [rid, "She goes to the garden club"])[0]
    assert fact["first_seen_at"] == TODAY
    assert fact["last_confirmed_at"] == TODAY + dt.timedelta(days=1)
