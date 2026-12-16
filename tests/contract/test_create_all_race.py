"""seed.py --create-all is safe to run concurrently (DECISIONS 2026-12-16).

Two create-all runs that both find a fake database missing used to race between the
exists check, CREATE DATABASE and the schema load. They now serialize on a Postgres
advisory lock around all three, so both exit 0 and the database exists once, with
the schema. Uses throwaway companion_fake_race_<pid>_* databases, never the four
shared ones, and drops them in a finally."""
import os
import subprocess
import sys

import psycopg

from db import contract
from tests.contract.docspec import ROOT

SCHEMA_TABLES = {"schema_meta", "residents", "calls", "turns"}

# Runs scripts/seed.py in a subprocess against one throwaway database and widens the
# race window: the exists check sleeps after it looks, so two runs that check before
# either creates collide with DuplicateDatabase unless --create-all serializes them.
# With the advisory lock the second run cannot reach the check until the first has
# created the database and loaded the schema.
SLOW_EXISTS = """
import pathlib, sys, time
root = pathlib.Path(sys.argv[1])
name = sys.argv[2]
sys.path.insert(0, str(root / "scripts"))
import seed
seed.FAKE_DBS = (name,)
_real_exists = seed.exists
def slow_exists(c, db):
    found = _real_exists(c, db)
    time.sleep(1.0)
    return found
seed.exists = slow_exists
sys.argv = ["seed.py", "--create-all"]
seed.main()
"""


def drop(*names):
    with psycopg.connect(contract.db_url("postgres"), autocommit=True) as c:
        for name in names:
            c.execute(f'drop database if exists "{name}" with (force)')


def has_schema(name):
    with psycopg.connect(contract.db_url(name)) as c:
        rows = c.execute("select table_name from information_schema.tables "
                         "where table_schema = 'public'").fetchall()
    return {r[0] for r in rows}


def run_together(cmds, name):
    procs = [subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, env=dict(os.environ)) for cmd in cmds]
    out = []
    for p in procs:
        stdout, stderr = p.communicate(timeout=120)
        out.append((p.returncode, stdout, stderr))
    for code, stdout, stderr in out:
        assert code == 0, stdout + stderr
        assert f"DATA_MODE=fake db={name} rows: " in stdout, stdout
    assert SCHEMA_TABLES <= has_schema(name)
    return out


def test_two_create_all_runs_at_once_both_succeed():
    name = f"companion_fake_race_{os.getpid()}_1"
    drop(name)
    try:
        cmd = [sys.executable, str(ROOT / "scripts/seed.py"), "--create-all", "--db", name]
        assert len(run_together([cmd, cmd], name)) == 2
    finally:
        drop(name)


def test_create_all_serializes_when_both_find_the_database_missing():
    name = f"companion_fake_race_{os.getpid()}_2"
    drop(name)
    try:
        cmd = [sys.executable, "-c", SLOW_EXISTS, str(ROOT), name]
        assert len(run_together([cmd, cmd], name)) == 2
    finally:
        drop(name)
