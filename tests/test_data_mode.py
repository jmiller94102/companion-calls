"""Fake data can never pass for real (CONTRACT.md "Data mode"). Never skip or weaken this.

Writes to companion happen only inside transactions that are rolled back."""
import inspect
import os
import re
import subprocess

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import fid, seeded_url

FAKE_A = contract.db_url("companion_fake_a")
REAL = contract.db_url("companion")


@pytest.fixture
def companion():
    with contract.connect(REAL) as c:
        yield c
        c.rollback()


@pytest.mark.parametrize("mode", ["live", "sim"])
def test_live_and_sim_startup_refuse_a_fake_database(mode):
    with pytest.raises(contract.DataModeError):
        contract.assert_data_mode(mode, FAKE_A)


def test_fake_startup_refuses_companion():
    with pytest.raises(contract.DataModeError):
        contract.assert_data_mode("fake", REAL)


def test_live_startup_passes_on_clean_companion_and_logs_one_line(capsys):
    line = contract.assert_data_mode("live", REAL)
    assert re.fullmatch(r"DATA_MODE=live db=companion rows: fake=0 sim=\d+ live=\d+", line)
    assert capsys.readouterr().out == line + "\n"


@pytest.mark.parametrize("mode", ["live", "sim"])
def test_startup_refuses_a_companion_holding_a_fake_row(mode, companion):
    companion.execute("insert into communities (id, name, data_source) values (%s, 'x', 'fake')",
                      [fid("9001")])
    with pytest.raises(contract.DataModeError, match="1 fake rows"):
        contract.assert_data_mode(mode, conn=companion)


def test_environment_settings_are_checked(monkeypatch):
    monkeypatch.setenv("DATA_MODE", "fake")
    monkeypatch.setenv("FAKE_DB", "companion_fake_0")
    monkeypatch.setenv("DATABASE_URL", FAKE_A)
    with pytest.raises(contract.DataModeError):
        contract.assert_data_mode()
    monkeypatch.delenv("DATABASE_URL")
    assert " db=companion_fake_0 " in contract.assert_data_mode()
    monkeypatch.setenv("DATA_MODE", "demo")
    with pytest.raises(contract.DataModeError):
        contract.assert_data_mode()


@pytest.mark.parametrize("mode,table,row", [
    ("fake", "communities", {"name": "Plain Name"}),
    ("live", "communities", {"name": "x", "data_source": "fake"}),
    ("live", "communities", {"id": "fa4e0000-0000-0000-0000-000000009002", "name": "x"}),
    ("live", "residents", {"first_name": "Alpha", "last_name": "Test Resident"}),
    ("live", "consents", {"resident_id": "fa4e0000-0000-0000-0000-00000000a001", "kind": "calls",
                          "consented": True}),
    ("sim", "communities", {"name": "x", "data_source": "live"}),
])
def test_a_fake_or_mismatched_row_cannot_be_written_to_companion(mode, table, row, companion):
    before = contract.row_counts(companion)
    with pytest.raises(contract.DataModeError):
        contract.insert(companion, table, row, mode=mode)
    assert contract.row_counts(companion) == before


def test_insert_stamps_the_mode_and_checks_enums(companion):
    row = contract.insert(companion, "communities", {"name": "Stamped"}, mode="sim")
    assert row["data_source"] == "sim"
    with pytest.raises(ValueError):
        contract.insert(companion, "communities", {"name": "x", "data_source": "demo"}, mode="sim")


def dashboard_queries():
    from dashboard import queries
    found = {n: f for n, f in inspect.getmembers(queries, inspect.isfunction)
             if f.__module__ == queries.__name__ and not n.startswith("_")}
    assert {"residents", "calls", "alerts", "call"} <= set(found)
    return found


def test_no_dashboard_query_returns_a_fake_row_in_live_mode():
    with contract.connect(seeded_url()) as c:
        # The seed has no call in progress. Plant one, and an event of it, for this test only.
        resident = c.execute("select id from residents where data_source = 'fake' "
                             "order by id limit 1").fetchone()["id"]
        c.execute("insert into calls (id, resident_id, data_source, scheduled_at, started_at, status) "
                  "values (%s, %s, 'fake', now(), now(), 'in_progress')", [fid("c6e1"), resident])
        c.execute("insert into call_events (call_id, type, payload) values (%s, 'call.started', "
                  "'{\"seq\": 1}'::jsonb)", [fid("c6e1")])
        try:
            for name, query in dashboard_queries().items():
                params = list(inspect.signature(query).parameters)
                assert params[:2] == ["conn", "sources"], name
                extra = [fid("c304") for _ in params[2:]]
                shown = query(c, contract.readable_sources("fake"), *extra)
                assert shown, f"{name} shows nothing in fake mode, so this proves nothing"
                assert not query(c, contract.readable_sources("live"), *extra), name
                assert not query(c, contract.readable_sources("sim"), *extra), name
        finally:
            c.rollback()


def test_what_each_mode_reads():
    assert contract.readable_sources("fake") == ["fake"]
    assert contract.readable_sources("sim") == ["sim"]
    assert contract.readable_sources("live") == ["live", "sim"]


@pytest.mark.parametrize("query,args", [
    ("insert into residents (first_name, last_name, data_source) "
     "values ('Alpha', 'Test Resident', 'live')", []),
    ("insert into communities (id, name, data_source) values (%s, 'x', 'live')", [fid("9003")]),
])
def test_startup_refuses_a_fake_row_stamped_live(query, args, companion):
    companion.execute(query, args)
    with pytest.raises(contract.DataModeError, match="1 fake rows"):
        contract.assert_data_mode("live", conn=companion)


@pytest.mark.parametrize("mode", ["fake", "sim"])
def test_validation_refuses_outside_live_mode(mode):
    r = subprocess.run(["bash", str(ROOT / "scripts/check.sh"), "--validate"], cwd=ROOT,
                       capture_output=True, text=True, timeout=30,
                       env=dict(os.environ, DATA_MODE=mode, MAKEFLAGS="n"))  # a broken gate must not run make
    assert r.returncode != 0 and "needs DATA_MODE=live" in r.stderr, r.stdout + r.stderr
