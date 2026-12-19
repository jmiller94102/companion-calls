"""The Tier 1 change-scoped verify gate: a change set maps to the area tests it needs.

Tier 1 runs on every commit and every merge (scripts/hook-gate.sh): both audits, the root
tests, tests/infra and tests/contract, then scripts/verify_gate.py maps the changed paths to
make verify-voice | verify-sim | verify-dash | verify-contract | verify-board (plus the
dashboard/web vitest suite when dashboard/web changed). Shared or risky files force the full
suite (make verify); a code path that maps to nothing forces it too (safe default); docs-only
changes run the base gate alone. Tier 2 (full make verify) stays at milestone close, the
final handoff and nightly.
"""
import importlib.util
import subprocess
import sys

from tests.contract.docspec import ROOT


def gate():
    spec = importlib.util.spec_from_file_location("verify_gate", ROOT / "scripts/verify_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def plan(paths):
    return gate().plan(paths)


def test_a_voice_change_runs_verify_voice():
    p = plan(["voice/providers.py", "tests/voice/test_a10_settings.py"])
    assert p["targets"] == ["verify-voice"] and not p["full"] and not p["web"]


def test_a_sim_change_runs_verify_sim():
    assert plan(["sim/run.py"])["targets"] == ["verify-sim"]
    assert plan(["scoring/judge.py"])["targets"] == ["verify-sim"]
    assert plan(["tests/scoring/test_x.py"])["targets"] == ["verify-sim"]


def test_a_dashboard_change_runs_verify_dash_and_web_only_when_web_changed():
    p = plan(["dashboard/portfolio.py", "tests/dash/test_v2_api.py"])
    assert p["targets"] == ["verify-dash"] and not p["web"]
    p = plan(["dashboard/web/src/App.tsx"])
    assert p["targets"] == ["verify-dash"] and p["web"]


def test_a_board_change_runs_verify_board():
    assert plan(["scripts/board_server.py"])["targets"] == ["verify-board"]
    assert plan(["tests/board/test_board.py"])["targets"] == ["verify-board"]


def test_a_contract_change_runs_verify_contract():
    assert plan(["db/__init__.py"])["targets"] == ["verify-contract"]
    assert plan(["CONTRACT.md"])["targets"] == ["verify-contract"]


def test_several_areas_run_together():
    p = plan(["voice/brief.py", "board/index.html", "dashboard/web/src/App.tsx"])
    assert p["targets"] == ["verify-voice", "verify-dash", "verify-board"] and p["web"]


def test_shared_and_risky_files_force_the_full_suite():
    for path in ["db/contract.py", "db/schema.sql", "db/seed/build_seed.py",
                 "tests/conftest.py", "Makefile", "pytest.ini", "requirements.lock",
                 "scripts/integrity.py", "scripts/check_run.py", "scripts/hook-gate.sh",
                 "scripts/verify_gate.py", "scripts/install-hooks.sh", "scripts/progress.py",
                 "scripts/secrets_scan.py", ".claude/skills/verify/SKILL.md",
                 "fixtures/golden/raw/sample_call.wav"]:
        p = plan([path])
        assert p["full"], path
        assert p["targets"] == ["verify"], path


def test_an_unmapped_code_path_forces_the_full_suite():
    p = plan(["scripts/doctor.py"])
    assert p["full"] and p["targets"] == ["verify"]


def test_docs_only_changes_run_the_base_gate_alone():
    p = plan(["docs/features/J1.md", "CLAUDE.md", "docs/progress/A-voice.md", "docs/locks/C-dash.json"])
    assert p["targets"] == [] and not p["full"] and not p["web"]


def test_base_gate_tests_need_no_extra_target():
    p = plan(["tests/infra/test_00_makefile.py", "tests/contract/test_seed.py", "tests/test_data_mode.py"])
    assert p["targets"] == [] and not p["full"]


def test_dry_run_prints_the_plan():
    r = subprocess.run([sys.executable, "scripts/verify_gate.py", "--paths",
                        "dashboard/web/src/App.tsx", "voice/brief.py", "--dry-run"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout
    assert "verify-voice" in out and "verify-dash" in out and "vitest" in out, out
    r = subprocess.run([sys.executable, "scripts/verify_gate.py", "--paths", "Makefile", "--dry-run"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and "make verify" in r.stdout and "full" in r.stdout, r.stdout + r.stderr


def test_the_hook_gate_runs_the_area_step_and_the_make_target_exists():
    gate_sh = (ROOT / "scripts/hook-gate.sh").read_text()
    assert "verify_gate.py" in gate_sh
    hooks = (ROOT / "scripts/install-hooks.sh").read_text()
    assert "hook-gate.sh --staged" in hooks and "hook-gate.sh --merge" in hooks
    makefile = (ROOT / "Makefile").read_text()
    assert "verify-gate:" in makefile and "hook-gate.sh" in makefile
