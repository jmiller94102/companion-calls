"""Demo call API (/api/v2/demo/*): the "Call again" demo backend.

Checks the contract in redesign/02-api-contract.md section 7:
- the 10th seeded mission ("Feedback on the Fireworks Nexus Buildathon", Harold Cohort) is in
  the fixture, active, and leaves the 9 RNG missions unchanged; six more residents on six
  other floors carry the same Fireworks Buildathon mission (one of the seven is done);
- a simulated session (fake mode): POST 201, states connecting -> on_call -> wrap_up ->
  completed under a controlled clock, transcript grows, levels are 0..1 deterministic
  pseudo-RMS with the noise gate closing during the two simulated noise moments;
- completion is idempotent and updates the fake cohort exactly once: today completed 76->77,
  not_reached 10->9 without Harold, attention_counts not_reached 9 / doing_fine 84, Harold's
  attention row gone, directory band steady with no flags, floor 1 dots, alerts urgent 2 and
  soft 6->5 (his missed_streak row is removed), drifting unchanged, summary/value/noi numbers,
  the Buildathon mission done at 100, and a 'report' pulse item whose quote is a resident turn;
- report generation: mocked Ollama accepted only when the quote is verbatim from a resident
  turn; bad JSON, a wrong quote, a timeout or a diagnosis word falls back to plain code;
- cancel: state failed, no cohort writes;
- errors: unknown resident 404 JSON, no today row 400, unknown call 404;
- live mode: no fake writes ever; no live resident -> 404; when the real call cannot start the
  session falls back to simulated with a reason and still writes nothing; a live session maps
  the live call's status and turns into the same payload shape and never claims server-side
  noise filtering;
- POST /api/v2/demo/reset restores the seeded cohort.
Every test that changes the database reseeds it afterwards."""
import copy
import datetime as dt
import json
import subprocess
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from dashboard import demo_call, demo_session, portfolio
from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

HAROLD = "fa4e0000-0000-0000-0000-b00200000000"
HAROLD_UUID = uuid.UUID(HAROLD)
MISSIONS_FIXTURES = ROOT / "db/seed/fixtures_cohort_missions"
BUILDATHON = "Feedback on the Fireworks Nexus Buildathon"
GET_KEYS = {"call_id", "mode", "data_mode", "state", "elapsed_s", "resident", "noise_filter",
            "levels", "transcript", "mission", "report", "outcome"}
GOOD_REPORT = {
    "summary": "Harold enjoyed the Buildathon, especially the demos and trying the build "
               "hands-on. He suggested a shorter intro and liked the mentors.",
    "themes": ["demos", "hands-on build", "shorter intro", "mentors"],
    "quote": "The demos were my favourite.",
    "sentiment": "positive",
}


@pytest.fixture
def fresh():
    seeded_url()
    demo_session._SESSIONS.clear()
    yield
    assert seed_cli("--reset").returncode == 0
    demo_session._SESSIONS.clear()


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 5000.0}
    monkeypatch.setattr(demo_session, "_now", lambda: now["t"])
    return now


@pytest.fixture
def ollama(monkeypatch):
    """Mock the local model: records prompts, returns GOOD_REPORT unless overridden."""
    state = {"calls": [], "result": GOOD_REPORT}

    def fake(prompt, timeout=30):
        state["calls"].append(prompt)
        if isinstance(state["result"], Exception):
            raise state["result"]
        return copy.deepcopy(state["result"])

    monkeypatch.setattr(demo_session, "_ollama_generate", fake)
    return state


def cohort():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_cohort.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def portfolio_now():
    url = seeded_url()
    with contract.connect(url) as conn:
        return portfolio.portfolio(conn, ["fake"], "fake", url)


def start(client, resident=HAROLD):
    return client.post("/api/v2/demo/call", json={"resident_id": resident})


# ---------- 1. the seeded mission ----------

def test_buildathon_mission_is_seeded_on_harold_and_old_nine_unchanged():
    missions = json.loads((MISSIONS_FIXTURES / "cohort_missions.json").read_text())
    assert len(missions) == 16
    old, new = missions[:9], missions[9]
    assert [m["id"] for m in old] == [f"fa4e0000-0000-0000-0000-c{n:03x}00000000"
                                      for n in range(1, 10)]
    assert new["id"] == "fa4e0000-0000-0000-0000-c00a00000000"
    assert new["resident_id"] == HAROLD
    assert new["title"] == BUILDATHON and new["kind"] == "feedback"
    assert new["given_by"] == "Wellness director"
    assert new["status"] == "active"
    assert new["starts_on"] == "2026-11-30" and new["ends_on"] > "2026-12-06"
    assert [p["pct"] for p in new["progress"]] == [0, 25, 50, 75]
    assert new["note"] == "Ask Harold what he thought of the Fireworks Nexus Buildathon session."
    assert new["data_source"] == "fake"


def test_fireworks_missions_span_seven_floors_with_one_done():
    missions = json.loads((MISSIONS_FIXTURES / "cohort_missions.json").read_text())
    residents = {r["resident_id"]: r for r in
                 json.loads((MISSIONS_FIXTURES.parent / "fixtures_cohort/cohort_residents.json")
                            .read_text())}
    fireworks = [m for m in missions if m["title"] == BUILDATHON]
    assert len(fireworks) == 7
    assert [m["id"] for m in fireworks] == [f"fa4e0000-0000-0000-0000-c{n:03x}00000000"
                                            for n in range(10, 17)]
    assert len({m["resident_id"] for m in fireworks}) == 7
    floors = {residents[m["resident_id"]]["floor"] for m in fireworks}
    assert floors == {1, 2, 3, 5, 7, 9, 10}
    firsts = {residents[m["resident_id"]]["first_name"] for m in fireworks}
    assert {"Howard", "Harold"} <= firsts
    for m in fireworks:
        assert m["kind"] == "feedback" and m["given_by"] == "Wellness director"
        assert m["data_source"] == "fake" and m["resident_id"].startswith("fa4e")
        assert len(m["progress"]) == 4 and all(0 <= p["pct"] <= 100 for p in m["progress"])
        assert m["note"].endswith(".")
        if m["status"] == "done":
            assert m["ends_on"] <= "2026-12-06" and m["progress"][-1]["pct"] == 100
        else:
            assert m["status"] == "active" and m["ends_on"] > "2026-12-06"
    done = [m for m in fireworks if m["status"] == "done"]
    assert len(done) == 1
    assert residents[done[0]["resident_id"]]["first_name"] == "Howard"
    harold = next(m for m in fireworks if m["resident_id"] == HAROLD)
    assert harold["status"] == "active"


# ---------- 2. simulated session lifecycle ----------

def test_simulated_call_lifecycle_states_levels_and_transcript(fresh, client, clock, ollama):
    cohort()
    r = start(client)
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "simulated" and body["data_mode"] == "fake"
    assert body["state"] == "connecting"
    assert body["resident"] == {"id": HAROLD, "name": "Harold Cohort", "room": "G-201",
                                "floor": 1, "floor_label": "Floor 1"}
    assert body["mission"] == {"id": "fa4e0000-0000-0000-0000-c00a00000000",
                               "title": BUILDATHON}
    cid = body["call_id"]

    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert set(g) == GET_KEYS
    assert g["state"] == "connecting" and g["elapsed_s"] == 0.0
    assert g["transcript"] == [] and g["levels"] == [] and g["report"] is None
    assert g["outcome"] is None
    assert g["noise_filter"] == {"enabled": True, "level": "open", "label": "Noise gate on"}

    clock["t"] += 5.0
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["state"] == "on_call" and g["elapsed_s"] == 5.0
    assert 1 <= len(g["transcript"]) <= 4 and len(g["transcript"]) < 14
    assert [t["i"] for t in g["transcript"]] == list(range(len(g["transcript"])))
    assert all(set(t) == {"i", "speaker", "text", "at_ms"} for t in g["transcript"])
    assert all(t["speaker"] in ("companion", "resident") for t in g["transcript"])
    assert all(t["at_ms"] <= 5000 for t in g["transcript"])
    assert 1 <= len(g["levels"]) <= 48 and all(0.0 <= v <= 1.0 for v in g["levels"])
    assert g["noise_filter"]["level"] == "open"
    # levels are deterministic for the same instant
    again = client.get(f"/api/v2/demo/call/{cid}").json()
    assert again["levels"] == g["levels"] and again["transcript"] == g["transcript"]
    loud = max(g["levels"])

    # during a simulated background-noise moment the gate closes and levels drop
    clock["t"] = 5000.0 + 9.5
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["noise_filter"]["level"] == "closed"
    assert g["noise_filter"]["label"] == "Noise gate on"
    assert g["levels"][-1] < 0.1 and g["levels"][-1] < loud

    clock["t"] = 5000.0 + 22.0
    assert client.get(f"/api/v2/demo/call/{cid}").json()["noise_filter"]["level"] == "closed"
    clock["t"] = 5000.0 + 24.0
    assert client.get(f"/api/v2/demo/call/{cid}").json()["noise_filter"]["level"] == "open"

    clock["t"] = 5000.0 + 39.0
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["state"] == "wrap_up"
    assert len(g["transcript"]) == 14 and g["report"] is None and g["outcome"] is None
    assert len(g["levels"]) == 48
    assert not any("diagnos" in t["text"].lower() for t in g["transcript"])

    # the timer ends: the next poll completes the call and writes the cohort once
    clock["t"] = 5000.0 + 41.0
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert g["state"] == "completed" and g["elapsed_s"] == 40.0
    assert len(g["transcript"]) == 14
    assert g["report"]["source"] == "ollama" and g["report"]["model"] == "ollama/llama3.1:8b"
    assert g["outcome"]["completed"] is True and g["outcome"]["duration_min"] == 6.2
    assert len(ollama["calls"]) == 1
    # transcript stays available after completion; further polls do not rewrite
    clock["t"] = 5000.0 + 80.0
    later = client.get(f"/api/v2/demo/call/{cid}").json()
    assert later["transcript"] == g["transcript"] and later["report"] == g["report"]
    assert later["outcome"] == g["outcome"]
    assert rows("select count(*) as n from cohort_pulse where type = 'report'")[0]["n"] == 1


def test_complete_is_idempotent_and_updates_the_whole_dashboard(fresh, client, clock, ollama):
    cohort()
    before = portfolio_now()
    cid = start(client).json()["call_id"]
    first = client.post(f"/api/v2/demo/call/{cid}/complete")
    assert first.status_code == 200
    done = first.json()
    assert set(done) == GET_KEYS and done["state"] == "completed"
    second = client.post(f"/api/v2/demo/call/{cid}/complete")
    assert second.status_code == 200
    assert second.json()["outcome"] == done["outcome"]
    assert second.json()["report"] == done["report"]
    assert len(ollama["calls"]) == 1
    after = portfolio_now()

    # today: completed 76 -> 77, not_reached 10 -> 9, Harold no longer not reached
    assert before["today"]["completed"] == 76 and after["today"]["completed"] == 77
    assert before["today"]["not_reached_count"] == 10
    assert after["today"]["not_reached_count"] == 9
    assert after["today"]["pending"] == before["today"]["pending"] == 14
    assert after["today"]["completed"] + after["today"]["pending"] + \
        after["today"]["not_reached_count"] == 100
    names_before = [n["name"] for n in before["today"]["not_reached"]]
    names_after = [n["name"] for n in after["today"]["not_reached"]]
    assert "Harold Cohort" in names_before and "Harold Cohort" not in names_after
    assert names_after == [n for n in names_before if n != "Harold Cohort"]
    call = next(c for c in after["today"]["calls"] if c["resident_id"] == HAROLD)
    assert call["status"] == "completed" and call["duration_min"] == 6.2

    # attention pills
    assert before["attention_counts"] == {"not_reached": 10, "not_feeling_well": 2,
                                          "feeling_down": 2, "memory_slip": 1, "off_routine": 2,
                                          "doing_fine": 83}
    assert after["attention_counts"] == {"not_reached": 9, "not_feeling_well": 2,
                                         "feeling_down": 2, "memory_slip": 1, "off_routine": 2,
                                         "doing_fine": 84}
    assert sum(after["attention_counts"].values()) == 100
    assert any(a["resident_id"] == HAROLD for a in before["attention"])
    assert not any(a["resident_id"] == HAROLD for a in after["attention"])
    assert len(after["attention"]) == len(before["attention"]) - 1

    # directory: band steady, flags cleared; floor 1 dots updated
    h_before = next(d for d in before["directory"] if d["id"] == HAROLD)
    h_after = next(d for d in after["directory"] if d["id"] == HAROLD)
    assert h_before["band"] == "not_reachable" and h_before["flags"]
    assert h_after["band"] == "steady" and h_after["flags"] == []
    assert h_after["calls_answered"] == 4 and h_after["minutes_week"] == 24.0
    assert h_after["last_call_at"].startswith("2026-12-06")
    floor_before = [d for d in before["directory"] if d["floor"] == 1]
    floor_after = [d for d in after["directory"] if d["floor"] == 1]
    changed = [b["id"] for b, a in zip(floor_before, floor_after) if a != b]
    assert changed == [HAROLD]

    # bands: steady 33 -> 34, not_reachable 10 -> 9
    bands_before = {b["band"]: b["count"] for b in before["summary"]["engagement_bands"]}
    bands_after = {b["band"]: b["count"] for b in after["summary"]["engagement_bands"]}
    assert bands_before["steady"] == 33 and bands_after["steady"] == 34
    assert bands_before["not_reachable"] == 10 and bands_after["not_reachable"] == 9

    # alerts: urgent unchanged; soft 6 -> 5 because his missed_streak row was removed
    assert after["alerts"]["urgent"] == before["alerts"]["urgent"]
    assert before["alerts"]["counts"] == {"urgent": 2, "soft": 6}
    assert after["alerts"]["counts"] == {"urgent": 2, "soft": 5}
    assert "missed_streak" in {a["kind"] for a in before["alerts"]["soft"]}
    assert "missed_streak" not in {a["kind"] for a in after["alerts"]["soft"]}
    assert after["exceptions_total"] == before["exceptions_total"] - 1
    # drifting unchanged
    assert after["drifting"] == before["drifting"]

    # summary, value, noi
    assert before["summary"]["minutes_this_week"] == 4174.8
    assert after["summary"]["minutes_this_week"] == 4181.0
    assert after["summary"]["calls_answered_total"] == 523
    assert after["summary"]["wow_pct"] == 3.4
    v_before, v_after = before["value"], after["value"]
    assert v_before["checkins_completed_today"] == 76
    assert v_after["checkins_completed_today"] == 77
    assert v_after["calls_completed_week"] == 523
    assert v_after["minutes_in_conversation"] == 4181.0
    assert v_after["staff_hours_saved_week"] == 69.7
    assert v_after["missions_completed_week"] == 285       # not changed by the mission row
    assert after["noi"]["calls_completed_week"] == 523
    assert after["noi"]["minutes_in_conversation"] == 4181.0
    assert after["noi"]["staff_hours_saved_week"] == 69.7

    # missions: Harold's Fireworks Buildathon mission done at 100, still 16 missions
    assert len(after["missions"]) == 16
    m = next(x for x in after["missions"]
             if x["title"] == BUILDATHON and x["resident_id"] == HAROLD)
    assert m["status"] == "done"
    assert m["progress"][-1]["pct"] == 100 and m["trend"] == "up"
    assert m["days_left"] == 3
    assert sum(1 for x in after["missions"] if x["status"] == "done") == 3
    assert next(x for x in before["missions"]
                if x["title"] == BUILDATHON and x["resident_id"] == HAROLD)["status"] == "active"
    # the other six Fireworks missions are untouched by the demo call
    others_before = {x["id"]: x for x in before["missions"]
                     if x["title"] == BUILDATHON and x["resident_id"] != HAROLD}
    others_after = {x["id"]: x for x in after["missions"]
                    if x["title"] == BUILDATHON and x["resident_id"] != HAROLD}
    assert len(others_after) == 6 and others_after == others_before

    # pulse: the report item is appended with the model summary and a resident's words
    assert len(before["pulse"]["items"]) == 5
    assert len(after["pulse"]["items"]) == 6
    report = after["pulse"]["items"][-1]
    assert report["type"] == "report" and report["title"] == BUILDATHON
    assert report["responses"] == 1 and report["quote_is_synthetic"] is True
    assert report["summary"] == done["report"]["summary"]
    assert report["themes"] == done["report"]["themes"]
    assert report["sentiment"] == "positive"
    resident_lines = [t["text"] for t in done["transcript"] if t["speaker"] == "resident"]
    assert any(report["quote"] in line for line in resident_lines)
    assert after["pulse"]["week"] == {"start": "2026-11-30", "end": "2026-12-06"}
    db_row = rows("select * from cohort_pulse where type = 'report'")[0]
    assert str(db_row["id"]).startswith("fa4e0000-0000-0000-0000-d01")
    assert db_row["data_source"] == "fake"
    assert db_row["week_start"] == dt.date(2026, 11, 30)
    assert db_row["week_end"] == dt.date(2026, 12, 6)
    # the outcome reports what changed
    updated = done["outcome"]["updated"]
    assert updated["call"]["previous_status"] == "missed"
    assert updated["exception_removed"] is True
    assert updated["week"] == {"calls_answered": 4, "calls_missed": 3, "missed_streak": 0,
                               "minutes": 24.0}
    assert updated["mission"]["status"] == "done"
    assert updated["pulse_item_id"] == str(db_row["id"])


# ---------- 3. report generation: Ollama mocked and plain-code fallback ----------

def test_report_accepts_only_a_verbatim_resident_quote(ollama):
    transcript = demo_session._transcript(demo_session.DURATION_S)
    ok = demo_session.validate_report(GOOD_REPORT, transcript)
    assert ok["quote"] == "The demos were my favourite." and ok["sentiment"] == "positive"
    assert demo_session.validate_report(dict(GOOD_REPORT, quote="A made up sentence."),
                                        transcript) is None
    assert demo_session.validate_report(dict(GOOD_REPORT, quote="Hello Harold, it's your "
                                                               "companion calling."),
                                        transcript) is None          # companion words
    assert demo_session.validate_report(dict(GOOD_REPORT, sentiment="great"), transcript) is None
    assert demo_session.validate_report(dict(GOOD_REPORT, themes=[]), transcript) is None
    assert demo_session.validate_report(dict(GOOD_REPORT, themes=["a", "b", "c", "d", "e", "f"]),
                                        transcript) is None
    assert demo_session.validate_report(dict(GOOD_REPORT, summary="Harold has dementia."),
                                        transcript) is None
    assert demo_session.validate_report("not a dict", transcript) is None


@pytest.mark.parametrize("bad", [
    dict(GOOD_REPORT, quote="Something he never said at all."),
    dict(GOOD_REPORT, sentiment="very good"),
    dict(GOOD_REPORT, summary="short"),
    dict(GOOD_REPORT, themes=["one"]),
    dict(GOOD_REPORT, summary="Harold shows cognitive decline."),
    RuntimeError("ollama unreachable"),
    ValueError("not json"),
])
def test_bad_or_failed_ollama_falls_back_to_plain_code(fresh, client, clock, ollama, bad):
    cohort()
    ollama["result"] = bad
    cid = start(client).json()["call_id"]
    done = client.post(f"/api/v2/demo/call/{cid}/complete").json()
    report = done["report"]
    assert report["source"] == "fallback" and report["model"] is None
    resident_lines = [t["text"] for t in done["transcript"] if t["speaker"] == "resident"]
    assert report["quote"] == max(resident_lines, key=len)
    assert 3 <= len(report["themes"]) <= 4
    assert report["sentiment"] == "positive"
    assert report["summary"].startswith("Harold enjoyed the Fireworks Nexus Buildathon session")
    assert "shorter intro" in report["summary"] and "follow-up session" in report["summary"]
    low = json.dumps(report).lower()
    for word in demo_session.DIAGNOSIS_WORDS:
        assert word not in low
    item = portfolio_now()["pulse"]["items"][-1]
    assert item["type"] == "report" and item["quote"] == report["quote"]
    assert item["themes"] == report["themes"] and item["summary"] == report["summary"]
    assert len(ollama["calls"]) == 1


def test_ollama_prompt_names_the_mission_and_asks_for_json(ollama):
    transcript = demo_session._transcript(demo_session.DURATION_S, "Harold")
    prompt = demo_session._ollama_prompt("Harold", transcript)
    assert "Fireworks Nexus Buildathon" in prompt and "JSON" in prompt
    assert "Resident: The demos were my favourite." in prompt
    assert "Companion: Hello Harold" in prompt


def test_simulated_script_greets_the_called_resident_by_name(fresh, client, clock, ollama):
    """A simulated call to someone other than Harold greets that resident, not Harold."""
    cohort()
    helen = "fa4e0000-0000-0000-0000-b00b00000000"
    r = start(client, helen)
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "simulated" and body["resident"]["name"] == "Helen Cohort"
    cid = body["call_id"]
    clock["t"] += 39.0
    g = client.get(f"/api/v2/demo/call/{cid}").json()
    assert len(g["transcript"]) == 14
    texts = [t["text"] for t in g["transcript"]]
    assert texts[0].startswith("Hello Helen, it's your companion calling.")
    assert "Thank you for telling me about it, Helen." in texts[-2]
    assert not any("Harold" in t for t in texts)
    # the neutral fallback when a resident has no name
    assert demo_session._transcript(5.0)[0]["text"].startswith("Hello there,")


def test_ollama_is_never_groq_and_only_local(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "https://api.groq.com/openai/v1")
    with pytest.raises(ValueError):
        demo_session._ollama_generate("hi", timeout=1)
    monkeypatch.delenv("OLLAMA_URL")
    assert demo_session.OLLAMA_DEFAULT == "http://127.0.0.1:11434"
    assert demo_session.OLLAMA_MODEL == "llama3.1:8b"


# ---------- 4. cancel, errors, reset ----------

def test_cancel_sets_failed_and_writes_nothing(fresh, client, clock, ollama):
    cohort()
    before = portfolio_now()
    cid = start(client).json()["call_id"]
    clock["t"] += 10.0
    r = client.post(f"/api/v2/demo/call/{cid}/cancel")
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "failed" and body["cancelled"] is True
    assert body["report"] is None and body["outcome"] is None
    assert client.get(f"/api/v2/demo/call/{cid}").json()["state"] == "failed"
    # complete after cancel is refused and nothing is written
    assert client.post(f"/api/v2/demo/call/{cid}/complete").status_code == 409
    clock["t"] += 100.0
    assert client.get(f"/api/v2/demo/call/{cid}").json()["state"] == "failed"
    assert portfolio_now() == before
    assert ollama["calls"] == []


def test_errors_are_json_with_mode(fresh, client, clock):
    cohort()
    r = start(client, "fa4e0000-0000-0000-0000-b99900000000")
    assert r.status_code == 404
    body = r.json()
    assert body["error"] == "not_found" and body["data_mode"] == "fake"
    assert body["sources"] == ["fake"]
    assert start(client, "not-a-uuid").status_code == 404
    assert client.post("/api/v2/demo/call", json={}).status_code == 400
    assert client.post("/api/v2/demo/call", content=b"nope").status_code == 400
    assert client.get(f"/api/v2/demo/call/{uuid.uuid4()}").status_code == 404
    assert client.get("/api/v2/demo/call/not-a-uuid").status_code == 404
    assert client.post(f"/api/v2/demo/call/{uuid.uuid4()}/complete").status_code == 404
    assert client.post(f"/api/v2/demo/call/{uuid.uuid4()}/cancel").status_code == 404
    # a resident with no row for today: 400
    other = "fa4e0000-0000-0000-0000-b00300000000"
    with contract.connect(seeded_url()) as conn:
        conn.execute("delete from cohort_calls where resident_id = %s and call_date = "
                     "'2026-12-06'", [other])
    r = start(client, other)
    assert r.status_code == 400
    assert r.json()["error"] == "no_today_call" and r.json()["data_mode"] == "fake"


def test_reset_restores_the_seeded_cohort(fresh, client, clock, ollama):
    cohort()
    before = portfolio_now()
    cid = start(client).json()["call_id"]
    client.post(f"/api/v2/demo/call/{cid}/complete")
    assert portfolio_now()["today"]["completed"] == 77
    r = client.post("/api/v2/demo/reset")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["data_mode"] == "fake"
    assert body["summary"]["missions"] == 16 and body["summary"]["pulse"] == 5
    assert portfolio_now() == before
    # old sessions are forgotten
    assert client.get(f"/api/v2/demo/call/{cid}").status_code == 404
    assert rows("select count(*) as n from cohort_pulse where type = 'report'")[0]["n"] == 0


# ---------- 5. live mode: isolation, honest fallback, payload mapping ----------

def test_live_mode_unknown_resident_404_and_no_fake_writes(fresh):
    cohort()
    url = seeded_url()
    before = portfolio_now()
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               HAROLD_UUID)
    assert status == 404 and body["error"] == "not_found"
    assert body["data_mode"] == "live"
    assert portfolio_now() == before


def test_live_mode_without_a_startable_call_falls_back_and_never_writes(fresh, monkeypatch,
                                                                        clock, ollama):
    cohort()
    url = seeded_url()
    before = portfolio_now()
    fake_resident = {"id": HAROLD_UUID, "first_name": "Harold", "last_name": "Cohort"}
    fake_call = {"id": uuid.uuid4(), "scheduled_at": None, "status": "scheduled"}
    monkeypatch.setattr(demo_session, "_live_lookup",
                        lambda conn, rid: (fake_resident, fake_call))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid: {
        "ok": False, "url": demo_call.URL,
        "message": "port 8766 on 127.0.0.1 is in use by another program"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               HAROLD_UUID)
    assert status == 201
    assert body["mode"] == "simulated" and body["data_mode"] == "live"
    assert "port 8766" in body["reason"] and "simulated fallback" in body["reason"]
    assert body["mission"] is None
    cid = body["call_id"]
    done = demo_session.complete_call(cid)[1]
    assert done["state"] == "completed" and done["report"] is None
    assert done["outcome"]["updated"] == {}
    assert "no database writes" in done["outcome"]["note"]
    assert portfolio_now() == before                      # nothing fake was written


def test_live_mode_session_maps_live_call_state_and_turns(fresh, monkeypatch, clock, ollama):
    cohort()
    url = seeded_url()
    before = portfolio_now()
    live_call_id = uuid.uuid4()
    fake_resident = {"id": HAROLD_UUID, "first_name": "Harold", "last_name": "Cohort"}
    fake_call = {"id": live_call_id, "scheduled_at": None, "status": "scheduled"}
    monkeypatch.setattr(demo_session, "_live_lookup",
                        lambda conn, rid: (fake_resident, fake_call))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid: {"ok": True, "url": demo_call.URL,
                                                             "message": "started"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               HAROLD_UUID)
    assert status == 201 and body["mode"] == "live" and body["state"] == "connecting"
    assert body["resident"]["name"] == "Harold Cohort" and body["mission"] is None
    cid = body["call_id"]
    probe = {"call": {"id": live_call_id, "status": "in_progress"}, "turns": []}
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (probe["call"], probe["turns"]))
    clock["t"] += 5.0
    g = demo_session.get_call(url, cid)[1]
    assert g["mode"] == "live" and g["state"] == "on_call"
    assert g["transcript"] == [] and g["levels"] == []
    assert "browser" in g["noise_filter"]["label"].lower()
    probe["turns"] = [{"i": 0, "speaker": "companion", "text": "Hello Harold.", "at_ms": None},
                      {"i": 1, "speaker": "resident", "text": "Hello there.", "at_ms": None}]
    g = demo_session.get_call(url, cid)[1]
    assert len(g["transcript"]) == 2 and g["transcript"][1]["speaker"] == "resident"
    # only a simulated call may be force-completed
    assert demo_session.complete_call(cid)[0] == 409
    assert demo_session.cancel_call(cid)[0] == 409
    probe["call"] = {"id": live_call_id, "status": "completed"}
    g = demo_session.get_call(url, cid)[1]
    assert g["state"] == "completed" and g["report"] is None
    assert g["outcome"]["completed"] is True and g["outcome"]["updated"] == {}
    assert portfolio_now() == before
    assert ollama["calls"] == []


# ---------- 6. the real call through the dashboard's own origin (details in
# tests/dash/test_live_call_proxy.py) ----------

def test_live_mode_start_and_poll_name_the_same_origin_call_page(fresh, monkeypatch, clock,
                                                                 ollama):
    cohort()
    url = seeded_url()
    live_call_id = uuid.uuid4()
    fake_resident = {"id": HAROLD_UUID, "first_name": "Harold", "last_name": "Cohort"}
    fake_call = {"id": live_call_id, "scheduled_at": None, "status": "scheduled"}
    monkeypatch.setattr(demo_session, "_live_lookup",
                        lambda conn, rid: (fake_resident, fake_call))
    monkeypatch.setattr(demo_call, "live_call", lambda conn, rid, cid: True)
    monkeypatch.setattr(demo_call, "start", lambda rid, cid, *a, **k: {
        "ok": True, "url": "http://127.0.0.1:8766/", "port": 8766, "message": "started"})
    with contract.connect(url) as conn:
        status, body = demo_session.start_call(conn, ["live"], contract.DataSource.LIVE, url,
                                               HAROLD_UUID)
    assert status == 201 and body["mode"] == "live" and body["state"] == "connecting"
    cid = body["call_id"]
    assert body["live"] == {"page_url": f"/call?call_id={cid}", "ws_url": "/ws"}
    assert body["live_resident_id"] == str(HAROLD_UUID)
    assert body["live_call_id"] == str(live_call_id)
    monkeypatch.setattr(demo_session, "_live_probe", lambda s: (
        {"id": live_call_id, "status": "in_progress"}, []))
    clock["t"] += 5.0
    g = demo_session.get_call(url, cid)[1]
    assert g["live"] == body["live"] and g["live_resident_id"] == str(HAROLD_UUID)
    assert g["live_call_id"] == str(live_call_id)
    assert g["noise_filter"] == {"enabled": True, "level": "open",
                                 "label": "Browser noise gate"}


def test_fake_mode_howard_falls_back_to_simulated_when_spawn_is_disabled(
        fresh, client, clock, ollama, monkeypatch):
    cohort()
    monkeypatch.setenv(demo_call.DISABLE_ENV, "1")
    r = start(client, "fa4e0000-0000-0000-0000-b03e00000000")
    assert r.status_code == 201
    body = r.json()
    assert body["mode"] == "simulated" and body["data_mode"] == "fake"
    assert "launcher unavailable" in body["reason"]
    assert "simulated fallback" in body["reason"]
    assert body["resident"]["name"] == "Howard Cohort"
    assert body["mission"] == {"id": "fa4e0000-0000-0000-0000-c00c00000000",
                               "title": BUILDATHON}
