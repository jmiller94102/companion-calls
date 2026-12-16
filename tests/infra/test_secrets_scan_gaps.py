"""The holes a read-only review found in scripts/secrets_scan.py, closed and proved."""
import base64
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
# Built from parts, so this file holds nothing key-shaped itself.
VALUE = "planted-" + "value-1234567890"
SHORT = "pl4nt"  # short and not a plain lowercase word: checked on word boundaries
WORD = "abcde"  # short lowercase word: too noisy to check
URL_PW = "pg17fake"
HEX_LOWER = "0a1b2c3d" * 5
HEX_UPPER = "0A1B2C3D" * 5
B64_PLAIN = "YWJjZGVmZ2hpamtsbW5vcA=="  # "abcdefghijklmnop": no value inside


def run(*cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "scripts").mkdir()
    for name in ["secrets_scan.py", "install-hooks.sh"]:
        shutil.copy(ROOT / "scripts" / name, tmp_path / "scripts" / name)
    (tmp_path / ".gitignore").write_text(".env\n.env.*\nlogs/\n")
    (tmp_path / ".env").write_text(f"DEEPGRAM_API_KEY={VALUE}\n")
    for args in [("git", "init", "-q", "-b", "main"), ("git", "config", "user.name", "t"),
                 ("git", "config", "user.email", "t@example.com"),
                 ("bash", "scripts/install-hooks.sh"), ("git", "add", "-A"),
                 ("git", "commit", "-qm", "start")]:
        r = run(*args, cwd=tmp_path)
        assert r.returncode == 0, r.stdout + r.stderr
    return tmp_path


def scan(folder):
    return run(sys.executable, "scripts/secrets_scan.py", cwd=folder)


def env_add(repo, line):
    with (repo / ".env").open("a") as f:
        f.write(line + "\n")


def test_a_value_split_across_two_lines_is_caught(repo):
    (repo / "notes.txt").write_text("planted-value-\n1234567890\n")
    r = scan(repo)
    assert r.returncode == 1 and "notes.txt:1" in r.stderr and "DEEPGRAM_API_KEY" in r.stderr
    assert VALUE not in r.stdout + r.stderr


def test_a_value_split_with_quotes_and_plus_is_caught(repo):
    (repo / "notes.txt").write_text('x = "planted-value-" +\n    "1234567890"\n')
    r = scan(repo)
    assert r.returncode == 1 and "DEEPGRAM_API_KEY" in r.stderr
    assert VALUE not in r.stdout + r.stderr


def test_the_base64_of_a_value_is_caught(repo):
    encoded = base64.b64encode(VALUE.encode()).decode()
    (repo / "notes.txt").write_text(f"nothing\nblob {encoded}\n")
    r = scan(repo)
    assert r.returncode == 1 and "notes.txt:2" in r.stderr and "base64" in r.stderr
    assert VALUE not in r.stdout + r.stderr and encoded not in r.stdout + r.stderr


def test_a_value_base64_encoded_inside_a_larger_blob_is_caught(repo):
    blob = base64.b64encode(f'{{"key": "{VALUE}"}}'.encode()).decode()
    (repo / "notes.txt").write_text(f"{blob}\n")
    r = scan(repo)
    assert r.returncode == 1 and "base64" in r.stderr and "DEEPGRAM_API_KEY" in r.stderr
    assert VALUE not in r.stdout + r.stderr


def test_uppercase_hex_is_a_deepgram_token_too(repo):
    (repo / "notes.txt").write_text(f"token: {HEX_UPPER}\n")
    r = scan(repo)
    assert r.returncode == 1 and "notes.txt:1: looks like a Deepgram token" in r.stderr
    assert HEX_UPPER not in r.stdout + r.stderr


@pytest.mark.parametrize("hex_id", [HEX_LOWER, HEX_UPPER])
def test_a_token_wrapped_as_head_or_base_is_not_exempt(repo, hex_id):
    (repo / "notes.txt").write_text(f'{{"head": "{hex_id}"}}\n')
    r = scan(repo)
    assert r.returncode == 1 and "looks like a Deepgram token" in r.stderr


def test_recorded_commit_ids_in_a_lock_file_are_still_exempt(repo):
    (repo / "docs/locks").mkdir(parents=True)
    (repo / "docs/locks/0-integrator.json").write_text(
        f'{{"head": "{HEX_LOWER}", "base": "{HEX_LOWER}"}}\n')
    r = scan(repo)
    assert r.returncode == 0, r.stderr


def test_a_short_value_is_caught_on_word_boundaries_only(repo):
    env_add(repo, f"FAKE_TOKEN={SHORT}")
    (repo / "notes.txt").write_text("value is expl4ntx here\n")
    assert scan(repo).returncode == 0
    (repo / "notes.txt").write_text("value is pl4nt here\n")
    r = scan(repo)
    assert r.returncode == 1 and "notes.txt:1" in r.stderr and "FAKE_TOKEN" in r.stderr
    assert SHORT not in r.stdout + r.stderr


def test_a_short_lowercase_word_is_not_treated_as_a_key(repo):
    env_add(repo, f"POSTGRES_PASSWORD={WORD}")
    (repo / "notes.txt").write_text(f"the word {WORD} appears in ordinary text\n")
    assert scan(repo).returncode == 0


def test_the_password_in_a_database_url_is_checked(repo):
    env_add(repo, f"DATABASE_URL=postgresql://user:{URL_PW}@localhost/db")
    (repo / "notes.txt").write_text(f"connect with {URL_PW}\n")
    r = scan(repo)
    assert r.returncode == 1 and "DATABASE_URL password" in r.stderr
    assert URL_PW not in r.stdout + r.stderr


def test_an_ordinary_word_password_in_a_url_is_not_noise(repo):
    env_add(repo, "DATABASE_URL=postgresql://user:postgres@localhost/db")
    (repo / "notes.txt").write_text("Postgres 17 runs on localhost\n")
    assert scan(repo).returncode == 0


def test_a_nested_env_file_is_read_for_values(repo):
    (repo / "voice").mkdir()
    (repo / "voice/.env").write_text("FAKE_SECRET=planted-secret-1234\n")
    (repo / "notes.txt").write_text("leaked planted-secret-1234\n")
    r = scan(repo)
    assert r.returncode == 1 and "FAKE_SECRET" in r.stderr
    assert "planted-secret-1234" not in r.stdout + r.stderr


def test_ordinary_files_with_base64_like_text_still_pass(repo):
    (repo / "notes.txt").write_text(
        f"a long identifier_with_underscores_and_digits_123456\n{B64_PLAIN}\n")
    r = scan(repo)
    assert r.returncode == 0, r.stderr
