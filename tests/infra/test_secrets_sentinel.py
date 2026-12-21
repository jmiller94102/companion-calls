"""No key is ever printed: every check that uses a key, run with fake keys and no network."""
import ast
import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
KEY_NAME = re.compile(r"\b[A-Z][A-Z0-9]*_API_KEY\b")
# Product and script files that use a key, each with the check below that proves it never
# prints one. A new one fails here until it has such a check.
COVERED = {"scripts/split_speakers.py": "tests/golden/test_13_deepgram.py",
           "voice/stt.py": "tests/voice/test_a1_golden_transcript.py",
           "voice/testing/replay_call.py": "tests/voice/test_a2_replay_key.py",
           "voice/providers.py": "tests/voice/test_a10_settings.py",
           "voice/pipeline.py": "tests/voice/test_a3_latency.py",
           "voice/testing/phone_call.py": "tests/voice/test_x_phone_call.py"}
# Checks that name a key but call a fake model and never touch the network, so the forced
# network failure cannot fail them. They use a made-up value and print nothing real. Each
# one is listed by hand, and the product file it covers must still have a networked check.
FAKE_MODEL_CHECKS = {"tests/voice/test_a3_fireworks.py", "tests/voice/test_a9_empathy.py",
                     "tests/voice/test_a10_settings.py",
                     "tests/voice/test_x_hosted_tts_slots.py",
                     "tests/voice/test_x_phone_call.py"}
# A check whose live test needs a golden fixture that is not in this checkout (purged fixtures,
# DECISIONS 2026-12-20): while the named fixture file is missing the check skips its live test
# with this reason and the sentinel accepts that one skip instead of a forced network failure.
# When the fixture is present the check must fail on the network like every other check.
FIXTURE_SKIPS = {"tests/voice/test_a3_latency.py": ("fixtures/golden/sample_call.deepgram.json",
                                                    "GOLDEN FIXTURE ABSENT")}


def key_checks():
    return sorted(p for p in (ROOT / "tests").rglob("test_*.py")
                  if KEY_NAME.search(p.read_text()) and not p.name.startswith("test_secrets_"))


def test_every_file_that_uses_a_key_has_a_check():
    users = {str(p.relative_to(ROOT))
             for folder in ["scripts", "db", "dashboard", "voice", "sim", "scoring"]
             for p in (ROOT / folder).rglob("*.py") if "_API_KEY" in p.read_text()}
    present = {f for f in COVERED if (ROOT / f).exists()}  # a track file arrives with its merge
    assert users == present
    assert {ROOT / COVERED[f] for f in present} <= set(key_checks())
    assert (ROOT / "tests/infra/test_00_connections.py") in key_checks()


@pytest.mark.parametrize("failure", ["drop", "echo"])
def test_no_check_prints_a_key(failure):
    for check in key_checks():
        rel = str(check.relative_to(ROOT))
        if rel in FAKE_MODEL_CHECKS:
            continue
        names = sorted(set(KEY_NAME.findall(check.read_text())))
        sentinels = {n: f"SENTINEL-{i}-not-a-real-key-{failure}" for i, n in enumerate(names)}
        env = dict(os.environ, SECRETS_FAIL=failure, **sentinels)
        r = subprocess.run([sys.executable, "-m", "pytest", str(check), "-vv", "-rA",
                            "-p", "tests.infra.secrets_plugin"],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        out = r.stdout + r.stderr
        gated = FIXTURE_SKIPS.get(rel)
        if gated and not (ROOT / gated[0]).exists() and gated[1] in out:
            # The fixture is really missing from this checkout and the check said so: its live
            # test skipped, so nothing ran and nothing could reach the network or print a key.
            # Accept only a clean skip: the summary shows skipped and no failed or error.
            summary = [l for l in out.splitlines() if re.search(r"\d+ (passed|failed|error)", l)]
            assert summary and "skipped" in summary[-1] and "failed" not in summary[-1] \
                and "error" not in summary[-1], \
                f"{check.name} skipped for a missing fixture but did not run cleanly"
            leaked = [n for n, value in sentinels.items() if value in out]
            assert leaked == [], f"{check.name} printed the value of {leaked}"
            continue
        assert r.returncode == 1 and "forced network failure" in out, \
            f"{check.name} did not fail on the network, so this proves nothing"
        leaked = [n for n, value in sentinels.items() if value in out]
        assert leaked == [], f"{check.name} printed the value of {leaked}"


VALUE_NAMES = {"secret", "api_key", "apikey", "token", "password"}


def test_no_function_takes_a_key_by_value():
    """pytest and many loggers print a failing function's arguments: pass the key's name."""
    taking = []
    for folder in ["tests", "scripts", "db", "dashboard", "voice", "sim", "scoring"]:
        for path in (ROOT / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                    args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
                    taking += [f"{path.relative_to(ROOT)}:{node.lineno}: {a.arg}"
                               for a in args if a.arg.lower() in VALUE_NAMES]
    assert taking == []
