"""integrity.py relock: unlocked files re-lock at their new sha once; gone ones are dropped."""
import hashlib
import json
import sys

import pytest

from tests.board.test_progress import make_repo, p, sh, write_check

TEST_PATH = "tests/voice/test_a1.py"
FIRST = "## 2026-12-16 · 0-integrator · TEST-CHANGE tests/voice/test_a1.py · first reason"
SECOND = "## 2026-12-16 · 0-integrator · TEST-CHANGE tests/voice/test_a1.py · second reason"


@pytest.fixture
def repo_with_lock(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    return repo


def integrity(repo, *args, ok):
    return sh(repo, sys.executable, "scripts/integrity.py", *args, ok=ok)


def add_decision(repo, heading):
    with (repo / "docs/DECISIONS.md").open("a") as f:
        f.write(heading + "\n")
    sh(repo, "git", "add", "docs/DECISIONS.md", ok=True)
    sh(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "decision",
       ok=True)


def own_lock(repo):
    return json.loads((repo / "docs/locks/A-voice.json").read_text())


def test_relock_sets_the_new_sha_and_the_decision_once(repo_with_lock):
    repo = repo_with_lock
    add_decision(repo, FIRST)
    integrity(repo, "unlock", TEST_PATH, ok=True)
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# approved change\n")
    # The code is broken, so a relock that ran checks would fail: relock only hashes.
    (repo / "voice/calc.py").write_text("def mean(xs):\n    raise NotImplementedError\n")

    r = integrity(repo, "relock", ok=True)
    assert TEST_PATH in r.stdout and "A1" in r.stdout and "first reason" in r.stdout
    entry = own_lock(repo)["files"][TEST_PATH]
    assert entry["sha256"] == hashlib.sha256((repo / TEST_PATH).read_bytes()).hexdigest()
    assert entry["changed_by_decision"] == FIRST[3:]
    assert entry["milestone"] == "A1" and "unlocked" not in entry

    again = integrity(repo, "relock", ok=False)
    assert "Nothing to relock" in again.stderr


def test_relock_refuses_when_nothing_is_unlocked(repo_with_lock):
    r = integrity(repo_with_lock, "relock", ok=False)
    assert "Nothing to relock" in r.stderr


def test_relock_drops_an_unlocked_entry_whose_file_is_gone(repo_with_lock):
    repo = repo_with_lock
    add_decision(repo, FIRST)
    integrity(repo, "unlock", TEST_PATH, ok=True)
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# approved change\n")
    gone = "tests/contract/test_01_strict.py"
    deleted_heading = ("2026-12-13 · 0-integrator · TEST-CHANGE tests/contract/test_01_strict.py · "
                       "folded into the locked 01/02 tests, then deleted")
    own = own_lock(repo)
    own["files"][gone] = {"sha256": "0" * 64, "milestone": "01", "unlocked": deleted_heading}
    (repo / "docs/locks/A-voice.json").write_text(json.dumps(own))

    r = integrity(repo, "relock", ok=True)
    assert gone in r.stdout and "dropped" in r.stdout
    assert TEST_PATH in r.stdout and "relocked" in r.stdout
    after = own_lock(repo)["files"]
    assert gone not in after
    assert after[TEST_PATH]["changed_by_decision"] == FIRST[3:]
    assert after[TEST_PATH]["sha256"] == hashlib.sha256(
        (repo / TEST_PATH).read_bytes()).hexdigest()

    again = integrity(repo, "relock", ok=False)
    assert "Nothing to relock" in again.stderr


def test_relock_drops_all_missing_entries_and_then_has_nothing_left(repo_with_lock):
    repo = repo_with_lock
    gone = "tests/contract/test_02_strict.py"
    own = own_lock(repo)
    own["files"][gone] = {"sha256": "0" * 64, "milestone": "02",
                          "unlocked": "2026-12-13 · 0-integrator · TEST-CHANGE "
                                      "tests/contract/test_02_strict.py · deleted"}
    (repo / "docs/locks/A-voice.json").write_text(json.dumps(own))

    r = integrity(repo, "relock", ok=True)
    assert gone in r.stdout and "dropped" in r.stdout
    assert gone not in own_lock(repo)["files"]
    again = integrity(repo, "relock", ok=False)
    assert "Nothing to relock" in again.stderr


def test_the_unlock_rules_still_hold_across_a_relock(repo_with_lock):
    repo = repo_with_lock
    add_decision(repo, FIRST)
    integrity(repo, "unlock", TEST_PATH, ok=True)
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# approved change\n")
    integrity(repo, "relock", ok=True)

    refused = integrity(repo, "unlock", TEST_PATH, ok=False)
    assert "already used" in refused.stderr and "fresh TEST-CHANGE" in refused.stderr

    add_decision(repo, SECOND)
    unlocked = integrity(repo, "unlock", TEST_PATH, ok=True)
    assert "second reason" in unlocked.stdout
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# second change\n")
    integrity(repo, "relock", ok=True)
    entry = own_lock(repo)["files"][TEST_PATH]
    assert entry["changed_by_decision"] == SECOND[3:]
    assert entry["sha256"] == hashlib.sha256((repo / TEST_PATH).read_bytes()).hexdigest()
