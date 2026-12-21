"""The Tier 1 change-scoped verify gate: a change set maps to the area tests it needs.

Tier 1 runs on every commit and every merge (scripts/hook-gate.sh): both audits, the root
tests, tests/infra and tests/contract, then scripts/verify_gate.py maps the changed paths to
make verify-voice | verify-sim | verify-dash | verify-contract | verify-board and to the
dashboard/web vitest files. Shared or risky files force the full suite (make verify); a code
path that maps to nothing forces it too (safe default); docs-only changes run the base gate
alone. dashboard/web is narrowed (JM 2026-12-19): a page under src/pages/ or a vitest file
under src/test/ runs only the vitest files mapped to it (WEB_PAGE_TESTS) plus the build, and
not verify-dash; any other web file (lib/, components/, App.tsx, theme, configs, test
helpers, fixtures) or any web change on a merge runs verify-dash and the whole vitest suite.
Tier 2 (full make verify) stays at milestone close, the final handoff and nightly.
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


def plan(paths, mode=None):
    return gate().plan(paths, mode)


def test_a_voice_change_runs_verify_voice():
    p = plan(["voice/providers.py", "tests/voice/test_a10_settings.py"])
    assert p["targets"] == ["verify-voice"] and not p["full"] and p["web"] == "none"


def test_a_sim_change_runs_verify_sim():
    assert plan(["sim/run.py"])["targets"] == ["verify-sim"]
    assert plan(["scoring/judge.py"])["targets"] == ["verify-sim"]
    assert plan(["tests/scoring/test_x.py"])["targets"] == ["verify-sim"]


def test_a_dashboard_python_change_runs_verify_dash_and_no_web():
    p = plan(["dashboard/portfolio.py", "tests/dash/test_v2_api.py"])
    assert p["targets"] == ["verify-dash"] and p["web"] == "none"


def test_a_local_web_page_runs_only_its_mapped_vitest_files_and_no_verify_dash():
    p = plan(["dashboard/web/src/pages/StoryPage.tsx"])
    assert p["targets"] == [] and not p["full"]
    assert p["web"] == "related" and p["web_files"] == ["src/test/story.test.tsx"]
    p = plan(["dashboard/web/src/pages/QuietPages.tsx"])
    assert p["targets"] == [] and p["web"] == "related"
    assert "src/test/alerts-desk.test.tsx" in p["web_files"]
    assert "src/test/family-desk.test.tsx" in p["web_files"]


def test_a_changed_vitest_file_runs_itself_and_no_verify_dash():
    p = plan(["dashboard/web/src/test/alerts-desk.test.tsx"])
    assert p["targets"] == [] and p["web"] == "related"
    assert p["web_files"] == ["src/test/alerts-desk.test.tsx"]


def test_a_local_web_page_with_a_dashboard_python_change_keeps_both():
    p = plan(["dashboard/portfolio.py", "dashboard/web/src/pages/StoryPage.tsx"])
    assert p["targets"] == ["verify-dash"] and p["web"] == "related"
    assert p["web_files"] == ["src/test/story.test.tsx"]


def test_shared_web_files_run_verify_dash_and_the_whole_vitest_suite():
    for path in ["dashboard/web/src/lib/types.ts", "dashboard/web/src/lib/theme.ts",
                 "dashboard/web/src/App.tsx", "dashboard/web/src/main.tsx",
                 "dashboard/web/src/theme.css", "dashboard/web/src/components/shell/DataModeBanner.tsx",
                 "dashboard/web/src/components/variants/d/CallToast.tsx",
                 "dashboard/web/src/components/motion/Motion.tsx",
                 "dashboard/web/src/test/helpers.tsx", "dashboard/web/src/test/setup.ts",
                 "dashboard/web/src/test/fixtures/story.json", "dashboard/web/package.json",
                 "dashboard/web/vite.config.ts", "dashboard/web/index.html"]:
        p = plan([path])
        assert p["web"] == "full" and p["targets"] == ["verify-dash"], path


def test_an_unmapped_web_page_is_treated_as_shared():
    p = plan(["dashboard/web/src/pages/SimDevPage.tsx"])
    assert p["web"] == "full" and p["targets"] == ["verify-dash"]


def test_a_web_change_on_a_merge_runs_the_full_web_suite_and_verify_dash():
    p = plan(["dashboard/web/src/pages/StoryPage.tsx"], mode="merge")
    assert p["web"] == "full" and p["targets"] == ["verify-dash"]
    p = plan(["dashboard/web/src/test/story.test.tsx"], mode="merge")
    assert p["web"] == "full" and p["targets"] == ["verify-dash"]
    p = plan(["voice/brief.py"], mode="merge")
    assert p["web"] == "none" and p["targets"] == ["verify-voice"]


def test_a_board_change_runs_verify_board():
    assert plan(["scripts/board_server.py"])["targets"] == ["verify-board"]
    assert plan(["tests/board/test_board.py"])["targets"] == ["verify-board"]


def test_the_board_scripts_map_to_verify_board():
    # DECISIONS 2026-12-20: every scripts/board_* script is board work, not an unmapped path.
    for path in ["scripts/board_server.py", "scripts/board.sh", "scripts/board_tonight.py",
                 "scripts/board_future.py"]:
        p = plan([path])
        assert not p["full"] and p["targets"] == ["verify-board"] and p["web"] == "none", path
    p = plan(["scripts/board_tonight.py", "board/index.html"], mode="merge")
    assert not p["full"] and p["targets"] == ["verify-board"], p


def test_a_contract_change_runs_verify_contract():
    assert plan(["db/__init__.py"])["targets"] == ["verify-contract"]
    assert plan(["CONTRACT.md"])["targets"] == ["verify-contract"]


def test_several_areas_run_together():
    p = plan(["voice/brief.py", "board/index.html", "dashboard/web/src/App.tsx"])
    assert p["targets"] == ["verify-voice", "verify-dash", "verify-board"] and p["web"] == "full"


def test_shared_and_risky_files_force_the_full_suite():
    for path in ["db/contract.py", "db/schema.sql", "db/seed/build_seed.py",
                 "tests/journeys/conftest.py", "Makefile", "pytest.ini", "requirements.lock",
                 "scripts/check_run.py", "scripts/hook-gate.sh",
                 "scripts/install-hooks.sh", "scripts/progress.py",
                 "scripts/secrets_scan.py", ".claude/skills/verify/SKILL.md",
                 "fixtures/golden/raw/sample_call.wav"]:
        p = plan([path])
        assert p["full"], path
        assert p["targets"] == ["verify"], path


def test_integrity_and_verify_gate_scripts_run_the_base_gate_not_the_full_suite():
    # JM 2026-12-20: the base gate already runs the tests that cover these scripts, and the
    # root tests, tests/infra and tests/contract import tests/conftest.py.
    for path in ["scripts/integrity.py", "scripts/verify_gate.py", "tests/conftest.py",
                 "conftest.py"]:
        p = plan([path])
        assert not p["full"] and p["targets"] == [] and p["web"] == "none", path
        assert any(path in note and "base gate" in note for note in p["notes"]), p["notes"]
    # another changed area in the same commit still runs its area tests
    p = plan(["scripts/integrity.py", "tests/voice/test_a3_latency.py"])
    assert not p["full"] and p["targets"] == ["verify-voice"]
    p = plan(["tests/conftest.py", "tests/voice/test_a3_latency.py"])
    assert not p["full"] and p["targets"] == ["verify-voice"]


def test_an_unmapped_code_path_forces_the_full_suite():
    p = plan(["scripts/doctor.py"])
    assert p["full"] and p["targets"] == ["verify"]


def test_a_merge_hook_without_merge_head_uses_the_staged_merge_result(monkeypatch):
    # pre-merge-commit runs before git writes MERGE_HEAD (git 2.39, DECISIONS 2026-12-20): the
    # merge result is staged against HEAD, so the staged paths are the paths the merge changes.
    g = gate()

    def fake_git(*args):
        if args == ("diff", "--name-only", "HEAD", "MERGE_HEAD"):
            return None
        if args == ("diff", "--cached", "--name-only"):
            return "voice/providers.py\ntests/voice/test_settings_slots.py\n"
        raise AssertionError(args)

    monkeypatch.setattr(g, "git", fake_git)
    assert g.changed_paths("merge") == ["voice/providers.py", "tests/voice/test_settings_slots.py"]


def test_a_merge_with_merge_head_diffs_head_to_merge_head(monkeypatch):
    g = gate()

    def fake_git(*args):
        if args == ("diff", "--name-only", "HEAD", "MERGE_HEAD"):
            return "board/index.html\n"
        raise AssertionError(args)

    monkeypatch.setattr(g, "git", fake_git)
    assert g.changed_paths("merge") == ["board/index.html"]


def test_docs_only_changes_run_the_base_gate_alone():
    p = plan(["docs/features/J1.md", "CLAUDE.md", "docs/progress/A-voice.md", "docs/locks/C-dash.json"])
    assert p["targets"] == [] and not p["full"] and p["web"] == "none"


def test_base_gate_tests_need_no_extra_target():
    p = plan(["tests/infra/test_00_makefile.py", "tests/contract/test_seed.py", "tests/test_data_mode.py"])
    assert p["targets"] == [] and not p["full"]


def test_dry_run_prints_the_plan():
    r = subprocess.run([sys.executable, "scripts/verify_gate.py", "--paths",
                        "dashboard/web/src/pages/StoryPage.tsx", "voice/brief.py", "--dry-run"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout
    assert "verify-voice" in out and "src/test/story.test.tsx" in out and "build" in out, out
    assert "verify-dash" not in out, out
    r = subprocess.run([sys.executable, "scripts/verify_gate.py", "--paths",
                        "dashboard/web/src/App.tsx", "--dry-run"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and "verify-dash" in r.stdout and "--web-all" in r.stdout, r.stdout + r.stderr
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
