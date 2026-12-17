#!/usr/bin/env bash
# scripts/hook-gate.sh — what the pre-merge-commit hook runs on every --no-ff merge into main.
# A fast gate (~2 min) that catches the failures that used to kill the 14-minute full verify
# after the fact: lock audits, sentinel/key rules, contract, data mode and the root tests.
#
# Full `make verify` (all area suites) runs at milestones: progress.py check 04 / the evening
# merge, before locking a milestone, and whenever a track asks for a merge it has run its own
# area check (make verify-voice | verify-sim | verify-dash | verify-contract).
set -uo pipefail
cd "$(dirname "$0")/.."
if [ -d .venv/bin ]; then export PATH="$PWD/.venv/bin:$PATH"; fi
PYTEST="$( [ -x .venv/bin/pytest ] && echo .venv/bin/pytest || echo pytest )"
fail=0
python3 scripts/integrity.py audit || fail=1
python3 scripts/integrity.py audit --against main || fail=1
$PYTEST tests/test_*.py tests/infra tests/contract -q -m "not slow and not live" || fail=1
if [ "$fail" -ne 0 ]; then
  echo "hook-gate: FAILED — fix before merging into main" >&2
  exit 1
fi
echo "hook-gate: OK"
