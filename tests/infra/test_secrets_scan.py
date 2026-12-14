"""No key is ever committed: the scan over this folder and the git hooks, in a scratch repo."""
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
# Built from parts, so this file holds nothing key-shaped itself.
FAKE_VALUE = "planted-" + "value-1234567890"
SHAPED = {"groq": "gsk" + "_" + "A1b2C3d4" * 6, "deepgram": "0a1b2c3d" * 5,
          "google": "AIza" + "B" * 35, "value": FAKE_VALUE}


def run(*cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "scripts").mkdir()
    for name in ["secrets_scan.py", "install-hooks.sh"]:
        shutil.copy(ROOT / "scripts" / name, tmp_path / "scripts" / name)
    (tmp_path / ".gitignore").write_text(".env\n.env.*\nlogs/\n")
    (tmp_path / ".env").write_text(f"DEEPGRAM_API_KEY={FAKE_VALUE}\n")
    for args in [("git", "init", "-q", "-b", "main"), ("git", "config", "user.name", "t"),
                 ("git", "config", "user.email", "t@example.com"),
                 ("bash", "scripts/install-hooks.sh"), ("git", "add", "-A"),
                 ("git", "commit", "-qm", "start")]:
        r = run(*args, cwd=tmp_path)
        assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def scan(folder):
    return run(sys.executable, "scripts/secrets_scan.py", cwd=folder)


def test_this_folder_holds_no_key():
    r = scan(ROOT)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("kind", sorted(SHAPED))
def test_the_scan_and_the_hook_refuse(repo, kind):
    assert scan(repo).returncode == 0
    (repo / "notes.txt").write_text(f"token: {SHAPED[kind]}\n")
    found = scan(repo)
    assert found.returncode == 1 and "notes.txt:1" in found.stderr
    assert SHAPED[kind] not in found.stdout + found.stderr
    assert run("git", "add", "notes.txt", cwd=repo).returncode == 0
    r = run("git", "commit", "-m", "x", cwd=repo)
    assert r.returncode != 0 and SHAPED[kind] not in r.stdout + r.stderr


def test_an_ignored_file_is_scanned_too(repo):
    (repo / "logs").mkdir()
    (repo / "logs/run.log").write_text(f"sent {SHAPED['groq']}\n")
    assert scan(repo).returncode == 1


def test_the_staged_copy_is_what_counts(repo):
    (repo / "notes.txt").write_text(SHAPED["groq"])
    assert run("git", "add", "notes.txt", cwd=repo).returncode == 0
    (repo / "notes.txt").write_text("clean now")
    assert run("git", "commit", "-m", "x", cwd=repo).returncode != 0


def test_an_env_file_cannot_be_committed(repo):
    assert run("git", "add", "-f", ".env", cwd=repo).returncode == 0
    r = run("git", "commit", "-m", "x", cwd=repo)
    assert r.returncode != 0 and "never committed" in r.stderr


def test_a_commit_message_cannot_carry_a_key(repo):
    (repo / "notes.txt").write_text("fine")
    assert run("git", "add", "notes.txt", cwd=repo).returncode == 0
    assert run("git", "commit", "-m", f"key {SHAPED['groq']}", cwd=repo).returncode != 0
    assert run("git", "commit", "-m", "fine", cwd=repo).returncode == 0


def test_env_must_stay_ignored(repo):
    (repo / ".gitignore").write_text("logs/\n")
    r = scan(repo)
    assert r.returncode == 1 and ".env is not ignored" in r.stderr


def test_the_hooks_are_installed_here():
    assert run("bash", "scripts/install-hooks.sh", cwd=ROOT).returncode == 0
    for name in ["pre-commit", "commit-msg"]:
        path = run("git", "rev-parse", "--git-path", f"hooks/{name}", cwd=ROOT).stdout.strip()
        assert "secrets_scan.py" in (ROOT / path).read_text()
