"""integrity.py lock-files: locks only the named guarded files, never sweeps the rest (DECISIONS 2026-12-21)."""
import hashlib
import json
import sys

from tests.board.test_progress import make_repo, sh, write_check

TEST_PATH = "tests/voice/test_a1.py"
OTHER = "tests/voice/test_other.py"


def integrity(repo, *args, ok):
    return sh(repo, sys.executable, "scripts/integrity.py", *args, ok=ok)


def own_lock(repo):
    return json.loads((repo / "docs/locks/A-voice.json").read_text())


def test_lock_files_locks_only_the_named_guarded_files(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)  # tests/voice/test_a1.py and tests/voice/mutants/A1.sh
    (repo / "tests/voice/test_other.py").write_text("def test_x():\n    assert True\n")
    r = integrity(repo, "lock-files", TEST_PATH, ok=True)
    assert TEST_PATH in r.stdout
    files = own_lock(repo)["files"]
    assert list(files) == [TEST_PATH], "only the named file is locked; nothing else is swept in"
    assert files[TEST_PATH] == {
        "sha256": hashlib.sha256((repo / TEST_PATH).read_bytes()).hexdigest(), "milestone": "main"}
    assert OTHER not in files and "tests/voice/mutants/A1.sh" not in files
    assert own_lock(repo)["milestones"] == {}, "no milestone record is written"
    assert integrity(repo, "verify", ok=True).returncode == 0
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# edited\n")
    changed = integrity(repo, "verify", ok=False)
    assert TEST_PATH in changed.stderr


def test_lock_files_refuses_unguarded_missing_and_already_locked_paths(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    bad = integrity(repo, "lock-files", "voice/calc.py", ok=False)
    assert "not a guarded file" in bad.stderr
    nothing = integrity(repo, "lock-files", ok=False)
    assert "at least one guarded path" in nothing.stderr
    integrity(repo, "lock-files", TEST_PATH, ok=True)
    again = integrity(repo, "lock-files", TEST_PATH, ok=False)
    assert "already locked" in again.stderr
