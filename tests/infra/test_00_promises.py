"""Milestone 00 promises the audit found unguarded (docs/promises/00.md)."""
import os
import subprocess
import sys

from tests.contract.docspec import ROOT


def test_make_verify_leaves_the_hosted_services_alone():
    """The connection checks call Deepgram and Groq, so the everyday run must not pick them up."""
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-m",
                        "not slow and not live", "tests/infra/test_00_connections.py"],
                       cwd=ROOT, env=dict(os.environ, STRICT_CHECKS="0"), capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 5, r.stdout + r.stderr  # 5: nothing collected
    assert '-m "not slow and not live"' in (ROOT / "Makefile").read_text()
