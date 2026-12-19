"""Prior-week history overlay (scripts/seed_history.py) for the Story page hero card.

- the generator db/seed/story_history.py is deterministic and matches db/seed/fixtures_history/;
- on the plain fake week the overlay makes last week lower than this week for every resident
  (114.5 min across 16 calls vs 179.1 min across 25), is idempotent, and leaves the base seed
  untouched (without the overlay last week is 0 / null);
- it is fake only: in sim mode it refuses before writing anything;
- after scripts/seed_story.py it composes without editing the 60-day overlay's calls: Bravo
  and Delta get prior-week calls, Alpha's and Charlie's stay as the story overlay set them,
  last week is 149.2 min across 20 calls and the hero shows a positive delta.
Every test that changes the database reseeds it afterwards (the `fresh` fixture)."""
import datetime as dt
import filecmp
import json
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from tests.contract.docspec import ROOT
from tests.contract.seeded import rows, seed_cli, seeded_url

HISTORY = ROOT / "scripts/seed_history.py"
FIXTURES = ROOT / "db/seed/fixtures_history"


@pytest.fixture
def fresh():
    seeded_url()
    yield
    assert seed_cli("--reset").returncode == 0


@pytest.fixture
def client():
    from dashboard.app import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def run_history(**env):
    import os
    return subprocess.run([sys.executable, str(HISTORY)], cwd=ROOT, capture_output=True,
                          text=True, env=dict(os.environ, **env))


def run_story():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/seed_story.py")], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def history_ids():
    return [c["id"] for c in json.loads((FIXTURES / "calls.json").read_text())]


def history_rows():
    return rows("select * from calls where id = any(%s::uuid[]) order by id", history_ids())


def test_history_generator_is_deterministic_and_matches_its_fixtures(tmp_path):
    first, second = tmp_path / "one", tmp_path / "two"
    for out in (first, second):
        r = subprocess.run([sys.executable, str(ROOT / "db/seed/story_history.py"),
                            "--out", str(out)], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0, r.stderr
    names = sorted(p.name for p in FIXTURES.glob("*.json"))
    assert names == ["calls.json"]
    _, differ, errors = filecmp.cmpfiles(first, second, names, shallow=False)
    assert differ == [] and errors == []
    _, differ, errors = filecmp.cmpfiles(FIXTURES, second, names, shallow=False)
    assert differ == [] and errors == []
    calls = json.loads((second / "calls.json").read_text())
    assert len(calls) == 16 and len({c["resident_id"] for c in calls}) == 4
    assert all(c["data_source"] == "fake" and c["id"].startswith("fa4e") for c in calls)
    assert all(c["status"] == "completed" for c in calls)
    assert all("2026-11-23" <= c["scheduled_at"][:10] <= "2026-11-29" for c in calls)
    assert sum(c["duration_s"] for c in calls) == 6870


def test_plain_fake_week_has_no_last_week_until_the_overlay(fresh, client):
    before = client.get("/api/v2/story").json()["hero"]
    assert before["last_week"]["minutes"] == 0
    assert before["last_week"]["calls_completed"] == 0
    base_before = rows("select id, status, duration_s, mood from calls order by id")
    r = run_history()
    assert r.returncode == 0, r.stdout + r.stderr
    body = client.get("/api/v2/story").json()
    hero = body["hero"]
    assert hero["this_week"]["minutes"] == 179.1
    assert hero["this_week"]["calls_completed"] == 25
    assert hero["last_week"]["minutes"] == 114.5
    assert hero["last_week"]["calls_completed"] == 16
    assert hero["delta_minutes"] == 64.6 and hero["delta_minutes"] > 0
    assert len(hero["per_resident"]) == 4
    for r_ in hero["per_resident"]:
        assert r_["last_week_minutes"] is not None, r_
        assert r_["last_week_minutes"] < r_["this_week_minutes"], r_
        assert r_["delta_minutes"] > 0, r_
    assert sum(r_["last_week_minutes"] for r_ in hero["per_resident"]) == 114.5
    # the base seed is untouched: same 28 calls, same statuses and durations
    assert rows("select id, status, duration_s, mood from calls "
                "where id <> all(%s::uuid[]) order by id", history_ids()) == base_before
    added = history_rows()
    assert len(added) == 16
    assert all(r_["data_source"] == "fake" and r_["status"] == "completed" for r_ in added)
    days = [r_["scheduled_at"].astimezone(dt.UTC).date() for r_ in added]
    assert all(dt.date(2026, 11, 23) <= d <= dt.date(2026, 11, 29) for d in days)
    assert len({r_["scheduled_at"].astimezone(dt.UTC).date() for r_ in added}) == 7
    assert all(r_["duration_s"] == (r_["ended_at"] - r_["started_at"]).total_seconds()
               for r_ in added)
    # idempotent: a second run gives the same rows and the same totals
    r2 = run_history()
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert rows("select count(*) as n from calls")[0]["n"] == 28 + 16
    assert history_rows() == added
    again = client.get("/api/v2/story").json()["hero"]
    assert again["last_week"] == hero["last_week"]
    assert again["delta_minutes"] == hero["delta_minutes"]


def test_history_overlay_is_fake_only(fresh):
    r = subprocess.run([sys.executable, str(HISTORY)], cwd=ROOT, capture_output=True, text=True,
                       env={"DATA_MODE": "sim", "PATH": "/usr/bin"})
    assert r.returncode != 0
    assert "fake data only" in r.stderr or "refusing" in r.stderr or "DataModeError" in r.stderr
    assert history_rows() == []


def test_history_overlay_after_the_story_overlay(fresh, client):
    run_story()
    story_rows_before = rows("select id, status, duration_s, mood, started_at, ended_at "
                             "from calls where scheduled_at >= '2026-11-23T00:00:00+00:00' "
                             "and scheduled_at < '2026-11-30T00:00:00+00:00' order by id")
    assert len(story_rows_before) == 14
    r = run_history()
    assert r.returncode == 0, r.stdout + r.stderr
    body = client.get("/api/v2/story").json()
    assert body["story_overlay"]["present"] is True
    hero = body["hero"]
    assert hero["this_week"]["minutes"] == 179.1
    assert hero["last_week"]["minutes"] == 149.2
    assert hero["last_week"]["calls_completed"] == 20
    assert hero["delta_minutes"] == 29.9 and hero["delta_minutes"] > 0
    per = {r_["resident"]: r_ for r_ in hero["per_resident"]}
    # Bravo and Delta are new prior-week calls, each lower than this week
    for name, last_min in (("Bravo", 20.0), ("Delta", 15.5)):
        got = next(v for k, v in per.items() if k.startswith(name))
        assert got["last_week_minutes"] == last_min, got
        assert got["last_week_minutes"] < got["this_week_minutes"], got
        assert got["delta_minutes"] > 0, got
    # Alpha and Charlie keep the story overlay's own prior-week calls, untouched
    for name in ("Alpha", "Charlie"):
        got = next(v for k, v in per.items() if k.startswith(name))
        assert got["last_week_minutes"] is not None and got["last_week_answered"] == 7, got
    story_rows_after = rows(
        "select id, status, duration_s, mood, started_at, ended_at from calls "
        "where scheduled_at >= '2026-11-23T00:00:00+00:00' "
        "and scheduled_at < '2026-11-30T00:00:00+00:00' "
        "and id <> all(%s::uuid[]) order by id", history_ids())
    assert story_rows_after == story_rows_before
    assert len(history_rows()) == 6
    # idempotent in the composed database too
    assert run_history().returncode == 0
    assert client.get("/api/v2/story").json()["hero"]["last_week"] == hero["last_week"]
    assert rows("select count(*) as n from calls where id = any(%s::uuid[])",
                history_ids())[0]["n"] == 6
