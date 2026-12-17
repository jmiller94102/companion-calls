#!/usr/bin/env bash
# scripts/merge-queue.sh branch [branch ...]
# Merge branches into main in the order given, unattended, from main's folder (companion).
# For each branch:
#   1. scripts/wait-quiet.sh — wait for other sessions' runs.
#   2. git merge --no-ff --no-edit — the pre-merge hook runs the full make verify.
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
  echo "merge-queue: [$branch] waiting for quiet"
  if ! scripts/wait-quiet.sh 1800; then
    echo "merge-queue: [$branch] FAILED: never got quiet; stopping" >&2
    exit 1
  fi
  echo "merge-queue: [$branch] merging --no-ff (hook runs make verify)"
  if ! git merge --no-ff --no-edit "$branch"; then
    echo "merge-queue: [$branch] FAILED hook verify; aborting merge and stopping" >&2
    git merge --abort 2>/dev/null || true
    exit 1
  fi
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
