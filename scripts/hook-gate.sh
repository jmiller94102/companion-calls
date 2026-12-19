#!/usr/bin/env bash
# scripts/hook-gate.sh — the Tier 1 gate (JM's decision 2026-12-19). Runs on EVERY commit
# (pre-commit hook, --staged) and EVERY merge into main (pre-merge-commit hook, --merge), and
# by hand with `make verify-gate` (--auto). About 2 minutes of base checks plus the area tests
# for the changed paths, instead of the 15-minute full make verify:
#   1. the base gate, always: lock audit, audit against main, the sentinel/key rules and the
#      rest of tests/infra, the contract checks and the root tests;
#   2. scripts/verify_gate.py maps the changed paths to make verify-voice | verify-sim |
#      verify-dash | verify-contract | verify-board, and the dashboard/web vitest suite when
#      dashboard/web changed. A shared or risky file (db/contract.py, db/schema.sql,
#      tests/conftest.py, Makefile, scripts/integrity.py, .claude/ ...) or an unmapped code
#      path runs the full suite (make verify) instead.
# Tier 2: full make verify runs at milestone close, the final handoff and nightly.
# The secrets scan (scripts/secrets_scan.py) runs in the pre-commit hook before this script.
#
# Usage: scripts/hook-gate.sh [--staged | --merge | --auto]   (default --auto)
set -uo pipefail
cd "$(dirname "$0")/.."
if [ -d .venv/bin ]; then export PATH="$PWD/.venv/bin:$PATH"; fi
PYTEST="$( [ -x .venv/bin/pytest ] && echo .venv/bin/pytest || echo pytest )"
MODE="${1:---auto}"
fail=0
echo "hook-gate: base — audits, tests/infra, tests/contract, root tests"
python3 scripts/integrity.py audit || fail=1
python3 scripts/integrity.py audit --against main || fail=1
$PYTEST tests/test_*.py tests/infra tests/contract -q -m "not slow and not live" || fail=1
if [ "$fail" -ne 0 ]; then
  echo "hook-gate: FAILED — fix before committing or merging into main" >&2
  exit 1
fi
python3 scripts/verify_gate.py "$MODE" || {
  echo "hook-gate: FAILED — the area tests for the changed paths failed" >&2
  exit 1
}
echo "hook-gate: OK"
