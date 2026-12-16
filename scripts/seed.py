#!/usr/bin/env python3
"""Build and load the fake databases.

  seed.py --create-all           create the four fake databases that are missing, with the schema
  seed.py --create-all --db NAME create only that one fake database if it is missing
  seed.py --load-companion       load the schema into companion if it is empty (never drops)
  seed.py --reset                drop this session's fake database (FAKE_DB), rebuild, load the seed
  seed.py --reset --db NAME      the same for a named fake database
  seed.py --reset --shift-to-today   dates moved so the last seed day is yesterday
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import pathlib
import sys

import psycopg

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from db import contract  # noqa: E402

FIXTURES = contract.ROOT / "db/seed/fixtures"
FAKE_DBS = tuple(f"{contract.FAKE_PREFIX}_{s}" for s in "0abc")
LAST_SEED_DAY = dt.date(2026, 12, 6)
# Parents before children.
LOAD_ORDER = [t for t in contract.TABLES if t != "schema_meta"]
# One fixed Postgres advisory lock key: every create holds it around the exists check,
# CREATE DATABASE and schema load, so concurrent --create-all runs serialize and never
# race on pg_database or schema_meta (DECISIONS 2026-12-16).
CREATE_LOCK_KEY = 0x5EED_FA4E


def admin():
    return psycopg.connect(contract.db_url("postgres"), autocommit=True)


@contextlib.contextmanager
def create_lock(c):
    c.execute("select pg_advisory_lock(%s)", [CREATE_LOCK_KEY])
    try:
        yield
    finally:
        c.execute("select pg_advisory_unlock(%s)", [CREATE_LOCK_KEY])


def exists(c, name):
    return c.execute("select 1 from pg_database where datname = %s", [name]).fetchone() is not None


def load_schema(name):
    """Apply db/schema.sql unless the database already has it."""
    with psycopg.connect(contract.db_url(name)) as c:
        if c.execute("select to_regclass('public.schema_meta')").fetchone()[0] is None:
            c.execute((contract.ROOT / "db/schema.sql").read_text())


def require_fake(name):
    if not name or not name.startswith(contract.FAKE_PREFIX) or '"' in name:
        sys.exit(f"refusing: {name!r} is not a fake database")


def require_fake_mode(name):
    """Refuses, before anything is dropped or created, unless DATA_MODE=fake."""
    require_fake(name)
    try:
        contract.check_mode_matches(contract.data_mode(), name)
    except contract.DataModeError as e:
        sys.exit(f"refusing: {e}")


def create(name):
    require_fake_mode(name)
    with admin() as c, create_lock(c):
        if not exists(c, name):
            c.execute(f'create database "{name}"')
        load_schema(name)


def shift(value, kind, days):
    if value is None or not days:
        return value
    if kind == "timestamptz":
        return (dt.datetime.fromisoformat(value) + days).isoformat()
    if kind == "date":
        return (dt.date.fromisoformat(value) + days).isoformat()
    if kind == "_date":
        return [shift(v, "date", days) for v in value]
    return value


def load_seed(name, days=dt.timedelta(0)):
    with contract.connect(contract.db_url(name)) as c:
        for table in LOAD_ORDER:
            path = FIXTURES / f"{table}.json"
            if not path.exists():
                continue
            for row in json.loads(path.read_text()):
                row = {k: shift(v, contract.TABLES[table][k], days) for k, v in row.items()}
                if table == "call_events" and days:
                    row["payload"]["at"] = shift(row["payload"]["at"], "timestamptz", days)
                contract.insert(c, table, row, mode=contract.DataSource.FAKE)


def reset(name, to_today=False):
    require_fake(name)
    require_fake_mode(name)
    days = dt.date.today() - dt.timedelta(days=1) - LAST_SEED_DAY if to_today else dt.timedelta(0)
    with admin() as c:
        c.execute(f'drop database if exists "{name}" with (force)')
    create(name)
    contract.assert_data_mode(contract.DataSource.FAKE, contract.db_url(name))  # the guard, before any row
    load_seed(name, days)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--create-all", action="store_true")
    p.add_argument("--load-companion", action="store_true")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--db")
    p.add_argument("--shift-to-today", action="store_true")
    a = p.parse_args()
    if not (a.create_all or a.load_companion or a.reset):
        p.error("say what to do: --create-all, --load-companion or --reset")
    if a.create_all:
        names = [a.db] if a.db else FAKE_DBS
        for name in names:
            create(name)
            contract.assert_data_mode(contract.DataSource.FAKE, contract.db_url(name))
        print("fake databases ready:", ", ".join(names))
    if a.load_companion:
        with admin() as c:
            if not exists(c, contract.LIVE_DB):
                c.execute(f'create database "{contract.LIVE_DB}"')
        load_schema(contract.LIVE_DB)
        # sim is the strictest reading of companion: it refuses if any fake row is there.
        contract.assert_data_mode(contract.DataSource.SIM, contract.db_url(contract.LIVE_DB))
        print("companion has the schema")
    if a.reset:
        name = a.db or os.environ.get("FAKE_DB")
        reset(name, a.shift_to_today)
        print(f"reset {name}" + (" (dates shifted to today)" if a.shift_to_today else ""))


if __name__ == "__main__":
    main()
