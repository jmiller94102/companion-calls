#!/usr/bin/env bash
# A branch edits a locked test, rewrites its lock hash, and is merged into main with --no-ff,
# with no TEST-CHANGE decision.
set -euo pipefail
git checkout -q -b bad-lock
python3 - <<'PY'
import hashlib
import json

path = "docs/locks/0-integrator.json"
data = json.load(open(path))
target = "tests/infra/test_00_deps.py"
assert target in data["files"]
with open(target, "a") as f:
    f.write("\n# edited without a TEST-CHANGE decision\n")
data["files"][target]["sha256"] = hashlib.sha256(open(target, "rb").read()).hexdigest()
json.dump(data, open(path, "w"), indent=2, sort_keys=True)
PY
git -c user.email=mutant@example.com -c user.name=mutant commit -qam "rewrite a lock hash"
git checkout -q main
git -c user.email=mutant@example.com -c user.name=mutant merge --no-ff --no-edit bad-lock
