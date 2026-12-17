"""Milestone 05: the validation gate (plan 11.5).

scripts/check.sh --validate and scripts/demo.sh run only in DATA_MODE=live: they refuse
fake, sim and any other mode, and pass in live. MAKEFLAGS=n keeps a broken gate from
running make verify, which would run this test again (docs/LESSONS.md 2026-12-13).
The live cases need the live companion database and the dashboard, so they are marked
live: make verify leaves them out; pytest tests/test_validate_gate.py runs them."""
import os
import pathlib
import subprocess
import sys

import pytest

from db import contract

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(script, *args, mode, **env):
    # the interpreter running this test brings its own python3 (psycopg, contract)
    path = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
    e = dict(os.environ, DATA_MODE=mode, MAKEFLAGS="n", PATH=path, **env)
    return subprocess.run(["bash", str(ROOT / script), *args], cwd=ROOT, env=e,
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("mode", ["fake", "sim", "demo"])
def test_check_sh_validate_refuses_outside_live(mode):
    r = run("scripts/check.sh", "--validate", mode=mode)
    assert r.returncode != 0, r.stdout + r.stderr
    assert f"refusing: --validate needs DATA_MODE=live (now {mode})" in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("mode", ["fake", "sim", "demo"])
def test_demo_sh_refuses_outside_live(mode):
    r = run("scripts/demo.sh", mode=mode)
    assert r.returncode != 0, r.stdout + r.stderr
    assert f"refusing: demo.sh needs DATA_MODE=live (now {mode})" in r.stderr, r.stdout + r.stderr


def test_demo_sh_calls_the_data_mode_guard_first():
    r = run("scripts/demo.sh", mode="live", DATABASE_URL=contract.db_url("companion_fake_a"))
    assert r.returncode != 0, r.stdout + r.stderr
    assert "DataModeError" in r.stderr, r.stdout + r.stderr
    assert "DATA_MODE=live needs the companion database" in r.stderr, r.stdout + r.stderr
    # the guard stops the script before it starts the dashboard
    assert "the dashboard did not start" not in r.stderr, r.stdout + r.stderr
    assert "dashboard:" not in r.stdout, r.stdout + r.stderr


@pytest.mark.live
def test_check_sh_validate_passes_in_live():
    r = run("scripts/check.sh", "--validate", mode="live")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DATA_MODE=live db=companion rows: fake=0 " in r.stdout, r.stdout + r.stderr
    assert "pytest tests" in r.stdout, r.stdout + r.stderr  # make verify is reached (dry run)


@pytest.mark.live
def test_demo_sh_passes_in_live():
    r = run("scripts/demo.sh", mode="live")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DATA_MODE=live db=companion rows: fake=0 " in r.stdout, r.stdout + r.stderr
    assert "demo ready: http://127.0.0.1:" in r.stdout, r.stdout + r.stderr
