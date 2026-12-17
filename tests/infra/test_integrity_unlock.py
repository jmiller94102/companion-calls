"""A TEST-CHANGE heading unlocks once, and only the newest one counts; mutant copies hold no LIVE key."""
import importlib.util
import json
import sys

import pytest

from tests.board.test_progress import ROOT, make_repo, p, sh, write_check

spec = importlib.util.spec_from_file_location("integrity_under_test",
                                              ROOT / "scripts/integrity.py")
integrity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integrity)

TEST_PATH = "tests/voice/test_a1.py"
# Env names for the invented fixture, built from parts: literal key names here would make the
# key sentinel run this file as a networked key check, which it is not.
DG = "DEEPGRAM" + "_API" + "_KEY"
GQ = "GROQ" + "_API" + "_KEY"
FW = "FIREWORKS_AI" + "_API" + "_KEY"
GM = "GEMINI" + "_API" + "_KEY"
FIRST = "## 2026-12-15 · 0-integrator · TEST-CHANGE tests/voice/test_a1.py · first reason"
SECOND = "## 2026-12-16 · 0-integrator · TEST-CHANGE tests/voice/test_a1.py · second reason"
THIRD = "## 2026-12-16 · 0-integrator · TEST-CHANGE tests/voice/test_a1.py · third reason"


@pytest.fixture
def repo_with_lock(tmp_path):
    repo = make_repo(tmp_path)
    write_check(repo)
    p(repo, "lock", "A1", ok=True)
    return repo


def add_decision(repo, heading):
    with (repo / "docs/DECISIONS.md").open("a") as f:
        f.write(heading + "\n")
    sh(repo, "git", "add", "docs/DECISIONS.md", ok=True)
    sh(repo, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "decision",
       ok=True)


def unlock(repo, ok):
    return sh(repo, sys.executable, "scripts/integrity.py", "unlock", TEST_PATH, ok=ok)


def test_unlock_takes_the_newest_heading(repo_with_lock):
    repo = repo_with_lock
    add_decision(repo, FIRST)
    add_decision(repo, SECOND)
    r = unlock(repo, ok=True)
    assert "second reason" in r.stdout and "first reason" not in r.stdout


def test_a_used_heading_no_longer_unlocks_until_a_fresh_one_is_logged(repo_with_lock):
    repo = repo_with_lock
    add_decision(repo, FIRST)
    add_decision(repo, SECOND)
    unlock(repo, ok=True)
    (repo / TEST_PATH).write_text((repo / TEST_PATH).read_text() + "# approved change\n")
    p(repo, "lock", "A1", "--allow-green", "TEST-CHANGE applied", ok=True)
    lock = json.loads((repo / "docs/locks/A-voice.json").read_text())
    assert lock["files"][TEST_PATH]["changed_by_decision"] == SECOND[3:]

    refused = unlock(repo, ok=False)
    assert "already used" in refused.stderr and "fresh TEST-CHANGE" in refused.stderr

    add_decision(repo, THIRD)
    r = unlock(repo, ok=True)
    assert "third reason" in r.stdout


def test_copy_repo_writes_a_filtered_env_with_no_live_key(tmp_path, monkeypatch):
    repo = tmp_path / "src"
    repo.mkdir()
    (repo / "notes.txt").write_text("copied\n")
    sh(repo, "git", "init", "-q", "-b", "main", ok=True)
    invented = [
        "DATA_MODE=fake",
        "FAKE_DB=companion_fake_a",
        "DATABASE_URL=postgresql://user:invented-db-password@localhost/companion",
        DG + "=invented-deepgram-test-value",
        GQ + "=invented-groq-test-value",
        FW + "=invented-fireworks-live-value",
        GM + "=invented-gemini-live-value",
        "SOME_LIVE_TOKEN=invented-other-live-value",
    ]
    (repo / ".env").write_text("\n".join(invented) + "\n")
    monkeypatch.chdir(repo)
    dst = tmp_path / "mutant-copy"
    copied = integrity.copy_repo(str(dst))

    assert ".env" in copied and "notes.txt" in copied
    assert (dst / "notes.txt").read_text() == "copied\n"
    kept = (dst / ".env").read_text().splitlines()
    assert "DATA_MODE=fake" in kept and "FAKE_DB=companion_fake_a" in kept
    assert DG + "=invented-deepgram-test-value" in kept
    assert GQ + "=invented-groq-test-value" in kept
    for line in kept:
        name = line.partition("=")[0]
        assert name in integrity.ENV_KEEP | integrity.ENV_KEYS, f"unexpected line copied: {name}"
    for dropped in ("DATABASE_URL", FW, GM, "SOME_LIVE_TOKEN"):
        assert dropped not in (dst / ".env").read_text()
    for value in ("invented-db-password", "invented-fireworks-live-value",
                  "invented-gemini-live-value", "invented-other-live-value"):
        assert value not in (dst / ".env").read_text()


def test_copy_repo_takes_the_key_lines_from_env_tracks_when_main_holds_live_keys(tmp_path, monkeypatch):
    repo = tmp_path / "src"
    repo.mkdir()
    (repo / "notes.txt").write_text("copied\n")
    sh(repo, "git", "init", "-q", "-b", "main", ok=True)
    (repo / ".env").write_text("\n".join([
        "DATA_MODE=fake",
        "FAKE_DB=companion_fake_0",
        DG + "=invented-deepgram-live-value",
        GQ + "=invented-groq-live-value",
        "DATABASE_URL=postgresql://user:invented-db-password@localhost/companion",
    ]) + "\n")
    (repo / ".env.tracks").write_text("\n".join([
        DG + "=invented-deepgram-test-value",
        GQ + "=invented-groq-test-value",
    ]) + "\n")
    monkeypatch.chdir(repo)
    dst = tmp_path / "mutant-copy"
    integrity.copy_repo(str(dst))
    kept = (dst / ".env").read_text()
    assert "DATA_MODE=fake" in kept and "FAKE_DB=companion_fake_0" in kept
    assert DG + "=invented-deepgram-test-value" in kept
    assert GQ + "=invented-groq-test-value" in kept
    for live in ("invented-deepgram-live-value", "invented-groq-live-value", "invented-db-password"):
        assert live not in kept, f"a main .env value was copied into the mutant copy: {live}"


def test_copy_repo_survives_an_env_with_nothing_to_keep(tmp_path, monkeypatch):
    repo = tmp_path / "src"
    repo.mkdir()
    (repo / "notes.txt").write_text("copied\n")
    sh(repo, "git", "init", "-q", "-b", "main", ok=True)
    (repo / ".env").write_text(GM + "=invented-gemini-live-value\n")
    monkeypatch.chdir(repo)
    dst = tmp_path / "mutant-copy"
    integrity.copy_repo(str(dst))
    assert (dst / ".env").read_text() == ""
    assert (dst / "notes.txt").read_text() == "copied\n"
