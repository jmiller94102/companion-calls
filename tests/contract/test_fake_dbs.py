"""Milestone 02: one fake database per session, and resetting one never touches another.

Isolation is proved on two throwaway fake databases, so a track's `make verify` never drops
another session's database (DECISIONS 2026-12-13)."""
import json
import os

import psycopg
import pytest

from db import contract
from tests.contract import docspec as d
from tests.contract.seeded import fid, seed_cli, seeded_url


@pytest.fixture
def pair():
    stem = f"companion_fake_scratch_{os.environ['FAKE_DB'][-1]}_{os.getpid()}"
    names = [f"{stem}_1", f"{stem}_2"]
    try:
        for name in names:
            r = seed_cli("--reset", "--db", name)
            assert r.returncode == 0, r.stdout + r.stderr
        yield names
    finally:
        with psycopg.connect(contract.db_url("postgres"), autocommit=True) as c:
            for name in names:
                c.execute(f'drop database if exists "{name}" with (force)')


def test_all_four_exist_with_the_schema():
    assert seed_cli("--create-all").returncode == 0
    with d.Scratch(d.doc_schema_sql(), "four") as want:
        for db in d.FAKE_DBS:
            assert d.columns(db) == d.columns(want), db


def test_resetting_one_leaves_the_other_alone(pair):
    first, second = pair
    extra = fid("9999")
    for name in pair:
        with contract.connect(contract.db_url(name)) as c:
            contract.insert(c, "communities", {"id": extra, "name": "Test Extra"}, mode="fake")
    assert seed_cli("--reset", "--db", first).returncode == 0
    found = {}
    for name in pair:
        with contract.connect(contract.db_url(name)) as c:
            found[name] = c.execute("select count(*) n from communities where id = %s",
                                    [extra]).fetchone()["n"]
    assert found == {first: 0, second: 1}


def test_reset_refuses_a_database_that_is_not_fake():
    before = d.columns("companion")
    for name in ["companion", "postgres"]:
        r = seed_cli("--reset", "--db", name)
        assert r.returncode != 0 and "not a fake database" in r.stderr
    assert d.columns("companion") == before and "calls" in before


def test_guard_accepts_a_fake_database_only_in_fake_mode():
    url = contract.db_url("companion_fake_a")
    assert contract.assert_data_mode("fake", url).startswith("DATA_MODE=fake db=companion_fake_a ")
    for mode in ["sim", "live"]:
        with pytest.raises(contract.DataModeError):
            contract.assert_data_mode(mode, url)


def test_the_session_database_is_seeded():
    with contract.connect(seeded_url()) as c:
        assert c.execute("select count(*) n from residents").fetchone()["n"] == 4


def count(name, table):
    with contract.connect(contract.db_url(name)) as c:
        return c.execute(f"select count(*) n from {table}").fetchone()["n"]


@pytest.mark.parametrize("mode", ["live", "sim"])
def test_reset_and_create_refuse_outside_fake_mode_and_touch_nothing(pair, mode):
    first = pair[0]
    with contract.connect(contract.db_url(first)) as c:
        contract.insert(c, "communities", {"id": fid("9914"), "name": "Test Kept"}, mode="fake")
    for args in (["--reset", "--db", first], ["--create-all"]):
        r = seed_cli(*args, DATA_MODE=mode)
        assert r.returncode != 0 and "refusing" in r.stderr, r.stdout + r.stderr
    assert count(first, "communities") == 2


def test_the_guard_runs_and_every_database_gets_the_same_seed(pair):
    r = seed_cli("--reset", "--db", pair[0])
    assert f"DATA_MODE=fake db={pair[0]} rows: fake=0 sim=0 live=0\n" in r.stdout
    seeded_url()
    fixtures = d.ROOT / "db/seed/fixtures"
    want = {p.stem: len(json.loads(p.read_text())) for p in fixtures.glob("*.json")}
    assert len(want) == len(contract.TABLES) - 1 and want["calls"] == 28
    assert {t: count(pair[0], t) for t in want} == want
