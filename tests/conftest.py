"""Strict, repeatable test runs for every check. Locked by 0-integrator on Day 1.

- Seeds random (and numpy if installed) from SEED (default 1234) before every test.
- With STRICT_CHECKS=1 (progress.py and make verify set it), a run that skips, xfails
  or xpasses any test fails, and so does a run where no test ran. The one exception, approved
  by TEST-CHANGE (DECISIONS 2026-12-20): a skip whose reason starts GOLDEN FIXTURE ABSENT,
  because a purged golden fixture is not in this checkout. It is still reported as skipped.
"""
import os, random
import pytest

SEED = int(os.environ.get("SEED", "1234"))
FIXTURE_SKIP_PREFIX = "GOLDEN FIXTURE ABSENT"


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


def _fixture_absent(report):
    """A skip for a golden fixture missing from this checkout (the approved TEST-CHANGE skip).
    pytest stores the reason as 'Skipped: <reason>' in the report's longrepr tuple."""
    longrepr = getattr(report, "longrepr", None)
    reason = longrepr[2] if isinstance(longrepr, tuple) and len(longrepr) == 3 else ""
    if not isinstance(reason, str):
        return False
    return reason.startswith((FIXTURE_SKIP_PREFIX, "Skipped: " + FIXTURE_SKIP_PREFIX))


def pytest_runtest_logreport(report):
    if report.skipped or hasattr(report, "wasxfail"):
        if report.skipped and not hasattr(report, "wasxfail") and _fixture_absent(report):
            return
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
