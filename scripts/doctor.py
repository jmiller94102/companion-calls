#!/usr/bin/env python3
"""Is the running app fresh? scripts/doctor.py --expect-sha $(git rev-parse HEAD)

Checks /health (sha, data mode, schema version), the database's schema version and, in sim
mode, that Ollama has every model in sim/models.yaml. PORT picks the app, default 8000."""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from db import contract  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expect-sha", required=True)
    sha = p.parse_args().expect_sha
    mode = str(contract.data_mode())
    contract.assert_data_mode()
    results = []

    def check(what, ok):
        results.append(bool(ok))
        print(("ok   " if ok else "FAIL ") + what)

    try:
        port = os.environ.get("PORT", "8000")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=10) as r:
            health = json.load(r)
    except OSError as e:
        health = {}
        print(f"no answer from the app: {e}")
    check(f"app git_sha {health.get('git_sha')} is the expected one", health.get("git_sha") == sha)
    check("app data_mode matches", health.get("data_mode") == mode)
    check("app schema_version matches", health.get("schema_version") == contract.SCHEMA_VERSION)
    with contract.connect() as c:
        got = c.execute("select max(version) v from schema_meta").fetchone()["v"]
    check("database schema version matches", got == contract.SCHEMA_VERSION)
    models = contract.ROOT / "sim/models.yaml"
    if mode == contract.DataSource.SIM and models.exists():
        import yaml
        out = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=30).stdout
        have = {l.split()[0] for l in out.splitlines()[1:] if l.strip()}
        for name in yaml.safe_load(models.read_text()).values():
            tag = name.removeprefix("ollama/")
            check(f"ollama has {tag}", tag in have or f"{tag}:latest" in have)
    failed = results.count(False)
    print(f"CHECK-RESULT: assertions={len(results)} failed={failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
