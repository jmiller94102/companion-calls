"""Checks for scripts/progress.py and scripts/integrity.py. Run: pytest tests/board -q
Builds a throwaway git repo, then walks one milestone through lock, check, mutant and
review, and tries the known cheats. Each cheat must be caught."""
import json, os, pathlib, shutil, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GOOD = "def mean(xs):\n    return sum(xs) / len(xs)\n"
TEST = ("from voice.calc import mean\n\n"
        "def test_mean_exact():\n    assert mean([1, 2, 6]) == 3\n\n"
        "def test_mean_one():\n    assert mean([4]) == 4\n")
MUTANT = "perl -pi -e 's/len\\(xs\\)/(len(xs) + 1)/' voice/calc.py\n"


def sh(repo, *cmd, ok=None):
    env = dict(os.environ, SESSION="A-voice", DATA_MODE="fake")
    r = subprocess.run(cmd, cwd=repo, env=env, capture_output=True, text=True)
    if ok is not None:
        assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r


def p(repo, *args, ok=None):
    return sh(repo, sys.executable, "scripts/progress.py", *args, ok=ok)


def state(repo, i=0):
    return json.loads((repo / "docs/progress/A-voice.json").read_text())["milestones"][i]


def make_repo(tmp):
    repo = tmp / "r"
    (repo / "scripts").mkdir(parents=True)
    for f in ("progress.py", "integrity.py"):
        shutil.copy(ROOT / "scripts" / f, repo / "scripts" / f)
    shutil.copy(ROOT / "pytest.ini", repo / "pytest.ini")
    (repo / "tests/voice/mutants").mkdir(parents=True)
    shutil.copy(ROOT / "tests/conftest.py", repo / "tests/conftest.py")
    (repo / "docs").mkdir()
    (repo / "docs/MILESTONES.md").write_text(
        "### A1 · Mean\nCheck: `pytest tests/voice/test_a1.py`\n")
    (repo / "docs/DECISIONS.md").write_text("# Decisions\n")
    (repo / "voice").mkdir()
    (repo / "voice/calc.py").write_text("def mean(xs):\n    raise NotImplementedError\n")
    (repo / ".gitignore").write_text("docs/progress/*.json\nlogs/\n__pycache__/\n")
    sh(repo, "git", "init", "-q", "-b", "main", ok=True)
    sh(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init",
       "--allow-empty", ok=True)
    p(repo, "init", ok=True)
    p(repo, "start", "A1", ok=True)
    return repo


def write_check(repo, test=TEST, mutant=MUTANT):
    (repo / "tests/voice/test_a1.py").write_text(test)
    (repo / "tests/voice/mutants/A1.sh").write_text(mutant)


def test_full_flow(tmp_path):
    repo = make_repo(tmp_path)
    p(repo, "check", "A1", ok=False)                  # no check before lock
    write_check(repo)
    p(repo, "lock", "A1", ok=True)                    # red before code
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)
    m = state(repo)
    assert m["column"] == "reviewing" and m["mutant"]["result"] == "red"
    assert m["last_check"]["passed"] == 2
    p(repo, "review", "A1", "pass", "clean", ok=True)
    assert state(repo)["column"] == "done"


def test_lock_refuses_weak_tests(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo, test="def test_x():\n    assert True\n")
    assert "constant" in p(repo, "lock", "A1", ok=False).stderr
    write_check(repo, test="import pytest\n@pytest.mark.skip\ndef test_x():\n    assert 1 == 2\n")
    assert "skip" in p(repo, "lock", "A1", ok=False).stderr
    write_check(repo, test="def test_x():\n    x = 1\n")
    assert "asserts nothing" in p(repo, "lock", "A1", ok=False).stderr
    (repo / "voice/calc.py").write_text(GOOD)
    write_check(repo)
    assert "already passes" in p(repo, "lock", "A1", ok=False).stderr


def test_tampered_test_blocks(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text("def mean(xs):\n    return 3\n")
    t = repo / "tests/voice/test_a1.py"
    t.write_text(t.read_text().replace("== 4", "== 3"))   # weaken the test to fit the code
    p(repo, "check", "A1", ok=False)
    m = state(repo)
    assert m["column"] == "blocked" and "locked test changed" in m["blocker"]


def test_surviving_mutant_blocks(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo, test="from voice.calc import mean\n\ndef test_number():\n"
                           "    assert isinstance(mean([1, 2]), float)\n")
    p(repo, "lock", "A1", ok=True)
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=False)
    assert "mutant survived" in state(repo)["blocker"]


def test_failed_check_needs_a_lesson(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    p(repo, "check", "A1", ok=False)                  # code not written yet
    lessons = repo / "docs/progress/A-voice.lessons.md"
    assert "Root cause: TODO" in lessons.read_text()
    assert "lesson" in p(repo, "check", "A1", ok=False).stderr
    lessons.write_text(lessons.read_text().replace("TODO", "filled in"))
    (repo / "voice/calc.py").write_text(GOOD)
    p(repo, "check", "A1", ok=True)


def test_hook_denies_locked_edit(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    call = {"tool_name": "Edit", "cwd": str(repo),
            "tool_input": {"file_path": str(repo / "tests/voice/test_a1.py")}}
    env = dict(os.environ, SESSION="A-voice", CLAUDE_PROJECT_DIR=str(repo))
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=repo, env=env,
                       input=json.dumps(call), capture_output=True, text=True)
    assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    call["tool_input"]["file_path"] = str(repo / "voice/calc.py")
    r = subprocess.run([sys.executable, "scripts/integrity.py", "hook"], cwd=repo, env=env,
                       input=json.dumps(call), capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == ""
