"""Milestone 03 promises the audit found unguarded (docs/promises/03.md)."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time

import pytest

from tests.board.test_progress import GOOD, ROOT, TEST, make_repo, p, sh, state, write_check

BAD = "def mean(xs):\n    return 0\n"


def hook(repo, session, path):
    call = {"tool_name": "Edit", "cwd": str(repo), "tool_input": {"file_path": str(repo / path)}}
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=repo,
                       env=dict(os.environ, SESSION=session, CLAUDE_PROJECT_DIR=str(repo)),
                       input=json.dumps(call), capture_output=True, text=True, check=True)
    return "deny" if '"deny"' in r.stdout else "allow"


def locked_repo(tmp_path, **check):
    repo = make_repo(tmp_path)
    write_check(repo, **check)
    p(repo, "lock", "A1", ok=True)
    return repo


def filled(repo):
    path = repo / "docs/progress/A-voice.lessons.md"
    if path.exists():
        path.write_text(path.read_text().replace("TODO", "filled in"))


@pytest.mark.parametrize("session,inside,outside", [
    ("A-voice", "voice/brain.py", "db/contract.py"), ("B-sim", "scoring/judge.py", "voice/run.py"),
    ("C-dash", "dashboard/app.py", "CONTRACT.md")])
def test_a_track_edits_only_its_own_folders(tmp_path, session, inside, outside):
    repo = make_repo(tmp_path)
    assert hook(repo, session, inside) == "allow" and hook(repo, session, outside) == "deny"


@pytest.mark.parametrize("rule", [
    "Bash(git push *)", "Bash(git checkout *)", "Bash(git switch *)", "Bash(git rebase *)",
    "Bash(git reset --hard *)", "Read(./.env)", "Read(./.env.*)", "Edit(/docs/locks/**)"])
def test_the_settings_deny(rule):
    settings = json.loads((ROOT / ".claude/settings.json").read_text())
    assert rule in settings["permissions"]["deny"]


@pytest.mark.parametrize("name", ["write-check", "fix-failing-check", "capture-lesson",
                                  "promise-audit"])
def test_the_skill_exists_with_its_header(name):
    front = (ROOT / f".claude/skills/{name}/SKILL.md").read_text().split("---\n")
    fields = dict(line.split(":", 1) for line in front[1].splitlines() if ":" in line)
    assert fields["name"].strip() == name and len(fields["description"].strip()) > 20


def test_no_check_before_its_lock(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    assert "progress.py lock A1" in p(repo, "check", "A1", ok=False).stderr


def test_three_failed_checks_block(tmp_path):
    repo = locked_repo(tmp_path)
    (repo / "voice/calc.py").write_text(BAD)
    columns = []
    for _ in range(3):
        filled(repo)
        p(repo, "check", "A1", ok=False)
        columns.append(state(repo)["column"])
    assert columns == ["in_progress", "in_progress", "blocked"]


def test_two_failed_reviews_block(tmp_path):
    repo = locked_repo(tmp_path)
    (repo / "voice/calc.py").write_text(GOOD)
    columns = []
    for _ in range(2):
        filled(repo)
        p(repo, "check", "A1", ok=True)
        p(repo, "review", "A1", "fail", "a gap", ok=False)
        columns.append(state(repo)["column"])
    assert columns == ["in_progress", "blocked"]


def test_fewer_tests_than_were_locked_is_a_fail(tmp_path):
    parametrized = ("import pytest\nfrom voice.calc import CASES, mean\n\n"
                    "@pytest.mark.parametrize('xs', CASES)\n"
                    "def test_mean(xs):\n    assert mean(xs) == sum(xs) / len(xs)\n")
    repo = make_repo(tmp_path)
    (repo / "voice/calc.py").write_text("CASES = [[1], [2]]\n\ndef mean(xs):\n    return 0\n")
    write_check(repo, test=parametrized)
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text("CASES = [[1]]\n\n" + GOOD)
    p(repo, "check", "A1", ok=False)
    assert "1 passed but 2 were locked" in state(repo)["last_check"]["why"]


def test_a_weakened_check_command_blocks(tmp_path):
    repo = locked_repo(tmp_path)
    (repo / "voice/calc.py").write_text(BAD)
    (repo / "docs/MILESTONES.md").write_text(
        "### A1 · Mean\nCheck: `pytest tests/voice/test_a1.py || true`\n")
    p(repo, "init", ok=True)
    p(repo, "check", "A1", ok=False)
    assert state(repo)["column"] == "blocked"


def test_unlock_needs_a_logged_test_change(tmp_path):
    repo = locked_repo(tmp_path)
    r = sh(repo, sys.executable, "scripts/integrity.py", "unlock", "tests/voice/test_a1.py",
           ok=False)
    assert "No approved change" in r.stderr


def test_audit_main_catches_a_rewritten_lock(tmp_path):
    repo = locked_repo(tmp_path)

    def commit():
        sh(repo, "git", "add", "-A", ok=True)
        sh(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x", ok=True)

    audit = [sys.executable, "scripts/integrity.py", "audit", "--against", "main"]
    commit()
    sh(repo, *audit, ok=True)
    sh(repo, "git", "checkout", "-q", "-b", "track-a-voice", ok=True)
    test = repo / "tests/voice/test_a1.py"
    test.write_text(TEST.replace("== 4", "== 3"))
    lock = next((repo / "docs/locks").glob("*.json"))
    data = json.loads(lock.read_text())
    data["files"]["tests/voice/test_a1.py"]["sha256"] = __import__("hashlib").sha256(
        test.read_bytes()).hexdigest()
    lock.write_text(json.dumps(data))
    r = sh(repo, *audit, ok=False)
    assert "differs from main" in r.stdout


def test_a_skipped_test_fails_a_strict_run(tmp_path):
    shutil.copy(ROOT / "tests/conftest.py", tmp_path / "conftest.py")
    (tmp_path / "test_probe.py").write_text(
        "import pytest\n\ndef test_ran():\n    assert len('a') == 1\n\n"
        "def test_excused():\n    getattr(pytest, 'sk' + 'ip')('later')\n")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", str(tmp_path)], cwd=tmp_path,
                       env=dict(os.environ, STRICT_CHECKS="1"), capture_output=True, text=True)
    assert r.returncode != 0 and "may not skip" in r.stdout


def flat(path):
    return " ".join((ROOT / path).read_text().split())


@pytest.mark.parametrize("path,words", [
    ("CLAUDE.md", "Commit small and often, never once per phase."),
    ("CLAUDE.md", "The audit and the scan run on every commit, always."),
    ("CLAUDE.md", "- Never push."),
    ("CLAUDE.md", "Read at start and after every merge of main."),
    ("docs/HARNESS.md", "Commit only when `scripts/secrets_scan.py` finds nothing and Tier 1 passes."),
    ("docs/ORCHESTRATOR.md", "read docs/DECISIONS.md")])
def test_the_written_rule(path, words):
    assert words in flat(path)


def test_the_board_server_listens_on_this_mac_only():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    server = subprocess.Popen([sys.executable, "scripts/board_server.py"], cwd=ROOT,
                              env=dict(os.environ, BOARD_PORT=port),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            r = subprocess.run(["lsof", "-nP", "-a", "-p", str(server.pid), "-iTCP",
                                "-sTCP:LISTEN", "-Fn"], capture_output=True, text=True, timeout=30)
            listening = [line[1:] for line in r.stdout.splitlines() if line.startswith("n")]
            if listening or server.poll() is not None:
                break
            time.sleep(0.1)
    finally:
        server.terminate()
        server.wait(timeout=10)
    assert listening == [f"127.0.0.1:{port}"], listening
