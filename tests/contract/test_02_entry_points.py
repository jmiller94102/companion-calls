"""Every entry point calls the data-mode guard first (CONTRACT.md "Data mode" rule 4).

Each is started in live mode against a fake database, which only the guard would refuse."""
import os
import shutil
import subprocess
import sys

import pytest

from db import contract
from tests.contract.docspec import ROOT
from tests.contract.seeded import seed_cli, seeded_url


def start(*cmd, cwd=ROOT, **env):
    # MAKEFLAGS=n: a script whose gate is broken must not run make, which runs these tests
    env = dict(os.environ, MAKEFLAGS="n", **env)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)


@pytest.fixture
def wrong():
    seeded_url()
    return {"DATA_MODE": "live", "DATABASE_URL": contract.db_url("companion_fake_a")}


def test_the_seed_generator(wrong, tmp_path):
    r = start(sys.executable, "db/seed/build_seed.py", "--out", str(tmp_path), **wrong)
    assert r.returncode != 0 and "DataModeError" in r.stderr
    assert list(tmp_path.iterdir()) == []


def test_doctor(wrong):
    r = start(sys.executable, "scripts/doctor.py", "--expect-sha", "0" * 40, **wrong)
    assert r.returncode != 0 and "DataModeError" in r.stderr


def test_validation(wrong):
    r = start("bash", "scripts/check.sh", "--validate", **wrong)
    assert r.returncode != 0 and "DataModeError" in r.stderr, r.stdout + r.stderr


def test_create_all_runs_the_guard_on_each_database():
    r = seed_cli("--create-all")
    assert r.returncode == 0, r.stdout + r.stderr
    for suffix in "0abc":
        assert f"DATA_MODE=fake db=companion_fake_{suffix} rows: " in r.stdout


def test_validation_refuses_fake_names_in_feature_code(tmp_path):
    for folder in ["scripts", "db", "dashboard"]:
        shutil.copytree(ROOT / folder, tmp_path / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "fixtures"))
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    for folder in ["voice", "sim", "scoring"]:
        (tmp_path / folder).mkdir()
    env = {"DATA_MODE": "live", "DATABASE_URL": contract.db_url("companion")}
    clean = start("bash", "scripts/check.sh", "--validate", cwd=tmp_path, **env)
    assert clean.returncode == 0, clean.stdout + clean.stderr
    for planted in ['RESIDENT = "Test Resident"', 'ID = "fa4e0000-0000"']:
        (tmp_path / "voice/planted.py").write_text(planted + "\n")
        r = start("bash", "scripts/check.sh", "--validate", cwd=tmp_path, **env)
        assert r.returncode != 0 and "refusing: fake ids" in r.stderr, r.stdout + r.stderr
