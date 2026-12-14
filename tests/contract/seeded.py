"""Shared by the milestone 02 tests: the session's fake database, freshly seeded once."""
import functools
import json
import os
import subprocess
import sys

from db import contract
from tests.contract.docspec import ROOT

PLANTED = json.loads((ROOT / "fixtures/dash/planted_cases.json").read_text())


def fid(tail):
    return f"fa4e0000-0000-0000-0000-{tail:0>12}"


def seed_cli(*args, **env):
    return subprocess.run([sys.executable, str(ROOT / "scripts/seed.py"), *args], cwd=ROOT,
                          capture_output=True, text=True, env=dict(os.environ, **env))


@functools.lru_cache(maxsize=None)
def seeded_url():
    r = seed_cli("--reset")
    assert r.returncode == 0, r.stdout + r.stderr
    return contract.db_url(os.environ["FAKE_DB"])


def rows(query, *args):
    with contract.connect(seeded_url()) as c:
        return c.execute(query, args or None).fetchall()


def ids(query, *args):
    return sorted(str(next(iter(r.values()))) for r in rows(query, *args))
