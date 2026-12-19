#!/usr/bin/env bash
# scripts/merge-queue.sh branch [branch ...]
# Merge branches into main in the order given, unattended, from main's folder (companion).
# For each branch:
#   1. scripts/wait-quiet.sh — wait for other sessions' runs.
#   2. git merge --no-ff --no-edit — the pre-merge hook runs the Tier 1 gate
#      (scripts/hook-gate.sh: base gate plus the area tests for the merged paths; the full
#      make verify when a shared/risky file changed).
#      On failure: git merge --abort and stop; earlier merges stay, the failed branch is reported.
#   3. If docs/locks/0-integrator.json has unlocked entries, run integrity.py relock and commit
#      the lock file at once (committed main's lock must never be left stale).
# Never pushes. Only 0-integrator runs this, on main.
set -uo pipefail
cd "$(dirname "$0")/.."

if [ "$#" -eq 0 ]; then
  echo "usage: scripts/merge-queue.sh branch [branch ...]" >&2
  exit 2
fi
if [ -f .git/MERGE_HEAD ]; then
  echo "merge-queue: a merge is already in progress; finish or abort it first" >&2
  exit 2
fi

unlocked_entries() {
  python3 - <<'PY'
import json, sys
lock = json.load(open("docs/locks/0-integrator.json"))
files = lock.get("files", lock)
print(sum(1 for v in files.values() if isinstance(v, dict) and v.get("unlocked")))
PY
}

for branch in "$@"; do
  attempt=0
  while :; do
    attempt=$((attempt + 1))
    echo "merge-queue: [$branch] waiting for quiet"
    if ! scripts/wait-quiet.sh 1800; then
      echo "merge-queue: [$branch] FAILED: never got quiet; stopping" >&2
      exit 1
    fi
    echo "merge-queue: [$branch] merging --no-ff (hook runs the Tier 1 gate)"
    out=$(mktemp)
    if git merge --no-ff --no-edit "$branch" 2>&1 | tee "$out"; then
      rm -f "$out"
      break
    fi
    git merge --abort 2>/dev/null || true
    # A track dropping its fake DB mid-run fails only the shared-DB checks. Retry once.
    failed=$(grep '^FAILED ' "$out" | awk '{print $2}')
    rm -f "$out"
    if [ "$attempt" -eq 1 ] && [ -n "$failed" ] && \
       [ -z "$(printf '%s\n' "$failed" | grep -v -E '^tests/contract/(test_fake_dbs\.py::test_all_four_exist_with_the_schema|test_02_entry_points\.py::test_create_all_runs_the_guard_on_each_database)$')" ]; then
      echo "merge-queue: [$branch] hook failed only on shared-DB race checks; retrying once after abort" >&2
      continue
    fi
    echo "merge-queue: [$branch] FAILED hook gate; aborted, stopping" >&2
    exit 1
  done
  echo "merge-queue: [$branch] merged at $(git rev-parse --short HEAD)"
  if [ "$(unlocked_entries)" -gt 0 ]; then
    echo "merge-queue: [$branch] relocking unlocked entries"
    if python3 scripts/integrity.py relock; then
      git add docs/locks/0-integrator.json
      git commit -m "0: relock after merging $branch" || {
        echo "merge-queue: [$branch] FAILED to commit lock file; stopping" >&2
        exit 1
      }
    else
      echo "merge-queue: [$branch] FAILED relock; stopping" >&2
      exit 1
    fi
  fi
done
echo "merge-queue: all done: $*"
