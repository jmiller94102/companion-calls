"""Redesign data + backend: reseeded human labels, the 60-day story overlay, and /api/v2.

Checks the founder-approved data decisions (redesign/02-api-contract.md):
- quadratic-weighted judge-human kappa from the reseeded fake labels is at least 0.6, by the
  app's own formula (dashboard/sim.py kappa);
- the 60-day synthetic dataset is deterministic, labelled fake, and the real weekly flag rule
  (scoring/flags.py check_resident) fires on Charlie with every recorded metric crossing;
- /api/v2 returns the story numbers in fake mode and never shows a fake row in live or sim.
Every test that changes the database reseeds it afterwards."""
import datetime as dt
import filecmp
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from dashboard import api_v2, sim
from db import contract
from scoring import flags
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, rows, seed_cli, seeded_url

ALPHA, CHARLIE, DELTA = fid("a001"), fid("a003"), fid("a004")
FLAG = fid("f101")
NOW = dt.datetime(2026, 12, 7, 12, 0, tzinfo=dt.UTC)


@pytest.fixture
def fresh():
    seeded_url()
    yield
    assert seed_cli("--reset").returncode == 0


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def overlay():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_story.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


# ---------- 1. reseeded human labels ----------

def test_reseeded_labels_give_a_realistic_weighted_kappa(fresh):
    got = rows(
        "select h.call_id, h.labeler, h.empathy, h.listening, h.question_quality, h.move_fit, "
        "h.mission_progress, j.empathy as j_empathy, j.listening as j_listening, "
        "j.question_quality as j_question_quality, j.move_fit as j_move_fit, "
        "j.mission_progress as j_mission_progress "
        "from human_labels h join judge_reviews j on j.call_id = h.call_id order by h.id")
    assert len(got) == 20
    assert len({r["call_id"] for r in got}) == 10
    assert len({r["labeler"] for r in got}) == 2
    pairs = [(r[c], r[f"j_{c}"]) for r in got for c, _ in sim.SCORES]
    assert len(pairs) == 100
    value = float(sim.kappa(pairs))
    assert 0.6 <= value <= 0.85, value  # realistic, not rigged to 1.0


# ---------- 2. the 60-day synthetic dataset ----------

def test_story_generator_is_deterministic_and_matches_its_fixtures(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    for out in (first, second):
        r = subprocess.run([sys.executable, str(ROOT / "db/seed/story_60d.py"), "--out", str(out)],
                           capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stderr
    names = sorted(p.name for p in (ROOT / "db/seed/fixtures_story60").glob("*.json"))
    assert names == ["call_speech_metrics.json", "calls.json", "week_updates.json"]
    _, differ, errors = filecmp.cmpfiles(first, second, names, shallow=False)
    assert differ == [] and errors == []
    _, differ, errors = filecmp.cmpfiles(ROOT / "db/seed/fixtures_story60", second, names,
                                         shallow=False)
    assert differ == [] and errors == []
    calls = json.loads((second / "calls.json").read_text())
    assert len(calls) == 106 and len({c["resident_id"] for c in calls}) == 2
    assert all(c["data_source"] == "fake" and c["id"].startswith("fa4e") for c in calls)


def test_overlay_is_fake_only(fresh):
    # In sim mode the overlay refuses before writing anything.
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_story.py")], cwd=ROOT,
                       capture_output=True, text=True, env={"DATA_MODE": "sim", "PATH": "/usr/bin"})
    assert r.returncode != 0
    assert "fake data only" in r.stderr or "refusing" in r.stderr or "DataModeError" in r.stderr
    assert rows("select count(*) as n from call_speech_metrics "
                "where features_version = 'seed-story60-v1'")[0]["n"] == 0


def test_overlay_makes_the_weekly_flag_rule_fire_on_charlie_only(fresh):
    try:
        overlay()
        with contract.connect(seeded_url()) as c:
            calls = c.execute(
                "select count(*) as n from calls where id in (select call_id from "
                "call_speech_metrics where features_version = 'seed-story60-v1')").fetchone()["n"]
            assert calls == 106
            # every overlay row is fake and every id starts fa4e
            bad = c.execute(
                "select count(*) as n from calls where id in (select call_id from "
                "call_speech_metrics where features_version = 'seed-story60-v1') "
                "and (data_source <> 'fake' or id::text not like 'fa4e%')").fetchone()["n"]
            assert bad == 0
            per = {str(r["resident_id"]): r["n"] for r in c.execute(
                "select resident_id, count(*) as n from call_speech_metrics "
                "where resident_id in (%s, %s) group by 1", [ALPHA, CHARLIE]).fetchall()}
            assert per == {str(ALPHA): 60, str(CHARLIE): 60}
            flag_rows = c.execute("select * from clinician_flags order by id").fetchall()
            assert [str(f["id"]) for f in flag_rows] == [FLAG]
            flag = flag_rows[0]
            assert str(flag["resident_id"]) == CHARLIE
            assert flag["weeks_sustained"] == 2
            # BOTH of the originally inconsistent metrics now genuinely cross, plus two more
            recorded = flag["metrics"]
            assert {"long_pause_count", "repeats_across_days"} <= set(recorded)
            base = api_v2.rule_base(c, ["fake"], CHARLIE)
            metric_rows = flags._metrics_rows(c, CHARLIE)
            for metric, got in recorded.items():
                assert got["now"] != got["baseline"]
                assert abs(got["now"] - got["baseline"]) > got["threshold"], (metric, got)
                assert got["threshold"] == round(flags.threshold(metric, base[metric]), 3), metric
                assert flags.moved(metric, got["now"], base[metric]), metric
            # the real rule code, over the stored rows: Charlie fires, Alpha does not
            weeks, first_monday, moving = flags.weekly_sustained(metric_rows, base, NOW)
            assert weeks == 2 and first_monday == dt.date(2026, 11, 23)
            assert set(moving) == set(recorded)
            for metric in ("long_pause_count", "repeats_across_days"):
                assert flags.moved(metric, moving[metric]["now"], base[metric])
                assert moving[metric]["change"] > moving[metric]["threshold"]
            # the flag is already recorded, so the rule raises nothing new; Alpha raises none
            assert flags.check_resident(c, CHARLIE, NOW, write=False) == []
            assert flags.check_resident(c, ALPHA, NOW, write=False) == []
            # and the daily trailing rule never fired: the weekly rule is what caught it
            days = [dt.date(2026, 10, 8) + dt.timedelta(days=n) for n in range(60)]
            assert [d for d in days if flags.decision(metric_rows, d)] == []
    finally:
        assert seed_cli("--reset").returncode == 0


# ---------- 3. the /api/v2 endpoints ----------

def test_story_api_without_overlay_is_honest_about_the_seed_week(fresh, client):
    body = client.get("/api/v2/story").json()
    assert body["data_mode"] == "fake" and body["sources"] == ["fake"]
    assert body["story_overlay"]["present"] is False
    assert body["as_of"].startswith("2026-12-06")
    hero = body["hero"]
    assert hero["minutes_in_conversation"] == 179.1
    assert hero["this_week"]["calls_completed"] == 25
    assert hero["last_week"]["calls_completed"] == 0
    assert body["calls"]["scheduled"] == 28 and body["calls"]["answered"] == 25
    assert body["calls"]["missed"] == 3 and body["calls"]["pickup_rate"] == 0.893
    assert (body["engagement"]["yes"], body["engagement"]["unsure"],
            body["engagement"]["total"]) == (3, 1, 4)
    assert body["needs_a_person"]["total"] == 2
    assert body["needs_a_person"]["by_level"]["urgent"] == 1
    assert body["needs_a_person"]["open_clinician_flags"] == 1
    proof = body["proof"]
    assert proof["memory_recall"]["accuracy"] == 0.75
    assert proof["judge_score"]["avg"] == 4.26 and proof["judge_score"]["n_reviews"] == 25
    assert proof["judge_human_agreement"]["kappa"] >= 0.6
    assert proof["judge_human_agreement"]["meets_target"] is True
    card = body["story_card"]
    assert card["declining"]["resident"] == "Charlie Test Resident"
    assert card["healthy"]["resident"] == "Alpha Test Resident"
    assert len(card["declining"]["series"]) == 7
    assert card["declining"]["flag_moment"]["flag_id"] == fid("f001")
    # the un-overlaid seed flag does not pass the rule; the API says so, not the opposite
    ev = client.get(f"/api/v2/flags/{fid('f001')}/evidence").json()
    assert ev["recomputed"]["rule_would_raise"] is False
    assert ev["recomputed"]["matches_flag_record"] is False
    by = {e["metric"]: e for e in ev["evidence"]}
    assert by["long_pause_count"]["now"]["crosses"] is False
    assert by["repeats_across_days"]["now"]["crosses"] is False
    # The seed flag was raised on a Sunday, so the rule is judged on the week that ended that
    # day (the seed week with its 7 calls), not on the empty week before it.
    assert ev["recomputed"]["last_complete_week_start"] == "2026-11-30"
    assert ev["recomputed"]["weeks_sustained"] == 0
    lp = by["long_pause_count"]
    assert [w["week_start"] for w in lp["weekly"]] == ["2026-11-30"]
    assert lp["weekly"][0]["calls"] == 7 and lp["weekly"][0]["weekly_median"] == 7.0
    # median 7.0 against baseline 3.0 is a change of 4.0, inside the threshold of 5.0
    assert lp["now"]["change"] == 4.0 and lp["threshold"] == 5.0
    assert lp["now"]["crosses"] is False
    assert body["collapsed"]["mission_goals"] == {"covered": 65, "rolled_over": 19, "dropped": 15,
                                                  "open": 0, "total": 99}
    assert body["collapsed"]["family_updates"]["sent"] == 2
    assert body["collapsed"]["family_updates"]["draft"] == 1
    assert body["collapsed"]["family_updates"]["skipped_hold"] == 1
    assert body["collapsed"]["cost_quota"]["status"] == "deferred"
    assert body["collapsed"]["cost_quota"]["cost_per_call"] is None


def test_all_v2_endpoints_with_the_story_overlay(fresh, client):
    try:
        overlay()
        story = client.get("/api/v2/story").json()
        assert story["story_overlay"]["present"] is True
        assert story["story_overlay"]["synthetic_calls"] == 106
        assert story["hero"]["this_week"]["minutes"] == 179.1
        assert story["hero"]["last_week"]["minutes"] == 113.7
        card = story["story_card"]
        declining, healthy = card["declining"], card["healthy"]
        assert declining["resident"] == "Charlie Test Resident"
        assert healthy["resident"] == "Alpha Test Resident"
        assert len(declining["series"]) == 60 and len(healthy["series"]) == 60
        first, last = declining["series"][0], declining["series"][-1]
        assert last["words_per_minute"] < first["words_per_minute"]
        assert last["long_pause_count"] > first["long_pause_count"]
        assert last["reply_delay_ms_median"] > first["reply_delay_ms_median"]
        assert last["mood_words_per_100w"] < first["mood_words_per_100w"]
        assert last["mood"] < first["mood"]
        weeks = declining["weekly"]
        assert weeks[-1]["moved"] == ["long_pause_count", "repeats_across_days",
                                      "words_per_minute", "reply_delay_ms_median"]
        assert weeks[-2]["moved"] == ["long_pause_count", "repeats_across_days"]
        assert all(w["moved"] == [] for w in weeks[:-2])
        assert all(w["moved"] == [] for w in healthy["weekly"])
        moment = declining["flag_moment"]
        assert moment["flag_id"] == FLAG and moment["weeks_sustained"] == 2
        assert moment["evidence_href"] == f"/api/v2/flags/{FLAG}/evidence"
        assert "long_pause_count" in moment["metrics"] and "repeats_across_days" in moment["metrics"]

        ev = client.get(f"/api/v2/flags/{FLAG}/evidence").json()
        assert ev["recomputed"]["matches_flag_record"] is True
        assert ev["recomputed"]["rule_would_raise"] is True
        assert ev["recomputed"]["weeks_sustained"] == 2
        by = {e["metric"]: e for e in ev["evidence"]}
        for metric in moment["metrics"]:
            e = by[metric]
            assert e["now"]["crosses"] is True, metric
            assert abs(e["now"]["change"]) > e["threshold"], metric
            assert e["recorded_on_flag"] is not None
            assert e["now"]["weeks_past_band_in_a_row"] in (1, 2)
            assert e["weekly"][-1]["crosses"] is True
            assert len(e["series"]) == 60
        assert by["long_pause_count"]["now"]["weeks_past_band_in_a_row"] == 2
        assert by["repeats_across_days"]["now"]["weeks_past_band_in_a_row"] == 2
        assert by["fillers_per_100w"]["now"]["crosses"] is False
        assert ev["flag"]["excerpts"] and ev["consent"]["speech_analysis_with_clinician"] is True

        res = client.get("/api/v2/residents").json()
        assert [r["resident"] for r in res["residents"]] == [
            "Alpha Test Resident", "Bravo Test Resident", "Charlie Test Resident",
            "Delta Test Resident"]
        charlie = next(r for r in res["residents"] if r["resident_id"] == CHARLIE)
        assert charlie["new_flags"] == 1 and charlie["open_alerts"] == 1
        assert charlie["this_week_minutes"] == 46.2 and charlie["last_week_minutes"] == 53.6
        assert charlie["moved_metrics_last_week"] == [
            "long_pause_count", "repeats_across_days", "words_per_minute",
            "reply_delay_ms_median"]

        detail = client.get(f"/api/v2/residents/{CHARLIE}").json()
        assert detail["resident"]["resident"] == "Charlie Test Resident"
        deltas = {d["metric"]: d for d in detail["deltas"]}
        assert deltas["long_pause_count"]["moved"] is True
        assert deltas["long_pause_count"]["baseline_median"] == 3.0
        assert deltas["long_pause_count"]["latest_week_median"] == 7.0
        assert deltas["fillers_per_100w"]["moved"] is False
        assert detail["transcript"]["call_id"] == fid("c307")
        assert len(detail["transcript"]["turns"]) >= 10
        assert len(detail["judge_scores"]) == 7 and len(detail["speech_metrics"]) == 60
        assert detail["flags"][0]["flag_id"] == FLAG
        assert detail["family"]["current_mode"] == "quiet"
        assert len(detail["calls"]) == 60
        assert {i["kind"] for i in detail["insights"]} >= {"memory", "flag", "alert", "checkin"}

        analytics = client.get("/api/v2/analytics").json()
        assert analytics["guardrails"]["total"] == 250
        assert analytics["guardrails"]["pass"] == 249
        assert analytics["guardrails"]["unsure"] == 1
        assert analytics["guardrails"]["pass_rate"] == 0.996
        assert analytics["guardrails"]["non_pass"][0]["guardrail"] == "no_medical_advice"
        stages = {s["stage"]: s for s in analytics["latency"]["stages"]}
        assert stages["total"]["p50_ms"] == 1296.0
        assert stages["stt"]["p50_ms"] == 220.0 and stages["tts"]["p50_ms"] == 250.0
        dims = {d["key"]: d for d in analytics["judge_distribution"]["dimensions"]}
        assert sum(dims["empathy"]["counts"].values()) == 25
        assert analytics["agreement"]["kappa"] >= 0.6
        assert len(analytics["agreement"]["per_dimension"]) == 5
        assert analytics["agreement"]["disagreement_example"]["dimensions"]
        ack = analytics["alerts"]["time_to_acknowledge"]
        assert ack["n"] == 1 and ack["avg_seconds"] == 1680.0
        assert analytics["cost_quota"]["cost_per_call"] is None
        assert analytics["cost_quota"]["quota"] is None
        assert analytics["cost_quota"]["status"] == "deferred"

        alerts = client.get("/api/v2/alerts").json()
        assert len(alerts["alerts"]) == 4
        assert [f["flag_id"] for f in alerts["flags"]] == [FLAG]
        urgent = alerts["alerts"][0]
        assert urgent["level"] == "urgent" and urgent["time_to_ack_seconds"] == 1680.0
    finally:
        assert seed_cli("--reset").returncode == 0


def test_unknown_ids_are_json_404s_naming_the_mode(fresh, client):
    for path in [f"/api/v2/residents/{fid('a999')}", "/api/v2/residents/not-a-uuid",
                 f"/api/v2/flags/{fid('f999')}/evidence"]:
        r = client.get(path)
        assert r.status_code == 404, path
        body = r.json()
        assert body["error"] == "not_found" and body["data_mode"] == "fake"


def test_live_and_sim_never_see_fake_rows(fresh):
    with contract.connect(seeded_url()) as c:
        for source in ("live", "sim"):
            text = json.dumps(api_v2.story(c, [source], source, seeded_url()))
            assert "fa4e" not in text and "Test Resident" not in text
            body = json.loads(text)
            assert body["data_mode"] == source and body["hero"] is None
            assert body["reason"] == "no calls in this data mode"
            assert body["proof"]["judge_human_agreement"]["kappa"] is None
            assert body["proof"]["judge_human_agreement"]["reason"]
            analytics = api_v2.analytics(c, [source], source, seeded_url())
            assert analytics["latency"]["n_calls"] == 0
            assert analytics["guardrails"]["total"] == 0
            assert analytics["agreement"]["kappa"] is None
            assert analytics["alerts"]["time_to_acknowledge"]["avg_seconds"] is None
            assert analytics["alerts"]["time_to_acknowledge"]["reason"]
            assert api_v2.residents_list(c, [source], source, seeded_url())["residents"] == []
            assert api_v2.resident_detail(c, [source], source, seeded_url(), CHARLIE) is None
            assert api_v2.flag_evidence(c, [source], fid("f001")) is None
            assert api_v2.alerts_list(c, [source], source, seeded_url())["alerts"] == []
