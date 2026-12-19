#!/usr/bin/env bash
# scripts/premerge.sh
# Fast gate a track runs on its branch BEFORE asking 0-integrator to merge it into main.
# The merge hook runs Tier 1 on main (scripts/hook-gate.sh: the base gate plus the area tests
# for the merged paths, or the full make verify when a shared/risky file changed); the
# failures that kill it are almost always main-only fast checks: the lock audit, the sentinel
# and sentinel-gaps rules, unlock/relock, contract and data-mode checks. This runs those in
# about a minute.
#
# It does NOT replace your area check (make verify-voice | verify-sim | verify-dash |
# verify-contract) or main's Tier 1 hook gate. Run it after `git merge main` on your branch.
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"  # same as the Makefile: checks run with the venv's python3
fail=0
echo "premerge: audit"
python3 scripts/integrity.py audit || fail=1
echo "premerge: tests/infra tests/contract tests/test_data_mode.py"
.venv/bin/pytest tests/infra tests/contract tests/test_data_mode.py \
  -q -m "not slow and not live" || fail=1
if [ "$fail" -ne 0 ]; then
  echo "premerge: FAILED — fix before asking main to merge" >&2
  exit 1
fi
echo "premerge: OK — safe to ask 0-integrator to merge"
