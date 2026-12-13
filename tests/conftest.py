"""Strict, repeatable test runs for every check. Locked by 0-integrator on Day 1.

- Seeds random (and numpy if installed) from SEED (default 1234) before every test.
- With STRICT_CHECKS=1 (progress.py and make verify set it), a run that skips, xfails
  or xpasses any test fails, and so does a run where no test ran.
"""
import os, random
import pytest

SEED = int(os.environ.get("SEED", "1234"))


@pytest.fixture(autouse=True)
def _seed_everything():
    random.seed(SEED)
    try:
        import numpy
        numpy.random.seed(SEED)
    except ImportError:
        pass
    yield


_bad = []


def pytest_runtest_logreport(report):
    if report.skipped or hasattr(report, "wasxfail"):
        _bad.append(f"{report.nodeid}: {'xfail/xpass' if hasattr(report, 'wasxfail') else 'skipped'}")


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("STRICT_CHECKS") != "1":
        return
    if _bad:
        print("\nSTRICT_CHECKS: a check may not skip or excuse tests:\n  " + "\n  ".join(_bad))
        session.exitstatus = 1
    elif session.testscollected == 0:
        print("\nSTRICT_CHECKS: no tests ran")
        session.exitstatus = 1
