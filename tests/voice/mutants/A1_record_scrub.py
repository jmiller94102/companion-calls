"""Proves tests/voice/test_a1_record_scrub.py can fail. Run: .venv/bin/python tests/voice/mutants/A1_record_scrub.py

Breaks record_a1.py's key scrubbing in a throwaway copy (no .env, so no real key) and expects the
check's offline tests to pass on the untouched script and fail on every break. Exits 1 otherwise."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parents[3]
SCRIPT = "tests/voice/record_a1.py"
BREAKS = {
    "untouched": ("", ""),
    "nothing replaced": ('text = text.replace(value.strip(), "***")', "pass"),
    "only Deepgram's key": ('name.endswith("_API_KEY")', 'name == "DEEPGRAM_API_KEY"'),
    "value not stripped": ('text.replace(value.strip(), "***")', 'text.replace(value, "***")'),
    "cut before scrubbing": ("    text = str(err)\n", "    text = str(err)[:300]\n"),
    "scrubbed() not used": ("failure = scrubbed(e)", "failure = str(e)"),
    "raised inside except": ("failure = scrubbed(e)", 'raise SystemExit(f"Deepgram: {scrubbed(e)}")'),
}


def main():
    wrong = 0
    env = dict(os.environ, PYTHONHASHSEED="0", STRICT_CHECKS="1")
    for label, (old, new) in BREAKS.items():
        with tempfile.TemporaryDirectory() as tmp:
            copy = pathlib.Path(tmp) / "repo"
            shutil.copytree(SRC, copy, ignore=shutil.ignore_patterns(".git", ".venv", ".env*", "logs"))
            source = (copy / SCRIPT).read_text()
            assert old in source, f"{label}: nothing to break"
            (copy / SCRIPT).write_text(source.replace(old, new, 1) if old else source)
            r = subprocess.run([str(SRC / ".venv/bin/pytest"), "tests/voice/test_a1_record_scrub.py",
                                "-q", "-m", "not live"], cwd=copy, env=env, capture_output=True,
                               text=True, timeout=120)
        ok = (r.returncode == 0) if not old else (r.returncode == 1)
        wrong += not ok
        print(f"{label}: exit {r.returncode} {'as expected' if ok else 'WRONG'}: "
              f"{r.stdout.strip().splitlines()[-1]}")
    print(f"CHECK-RESULT: assertions={len(BREAKS)} failed={wrong}")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
