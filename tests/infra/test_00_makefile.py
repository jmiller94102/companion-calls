"""Every make target runs the tools in .venv, not whatever the shell's PATH finds first.

macOS make 3.81 runs a plain recipe line itself, with its own PATH, and ignored the exported one."""
import os
import shutil
import subprocess

import pytest

from tests.contract.docspec import ROOT


def stub(folder, name, says):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\necho {says}\n")
    (folder / name).chmod(0o755)


@pytest.mark.parametrize("target", ["verify", "verify-contract", "verify-voice", "verify-sim",
                                    "verify-dash", "verify-board", "verify-slow", "verify-live",
                                    "verify-phase0"])
def test_the_target_uses_the_venv(tmp_path, target):
    """In an empty folder with stand-in tools, so no real test runs."""
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    stub(tmp_path / ".venv/bin", "pytest", "from-the-venv")
    stub(tmp_path / "elsewhere", "pytest", "from-the-shell-path")
    env = {k: v for k, v in os.environ.items() if not k.startswith("MAKE")}
    env["PATH"] = f"{tmp_path / 'elsewhere'}:/usr/bin:/bin"
    r = subprocess.run(["make", "-o", "audit", "-o", "audit-main", target], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "from-the-venv" in r.stdout and "from-the-shell-path" not in r.stdout, r.stdout
