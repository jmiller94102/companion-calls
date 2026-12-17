#!/usr/bin/env bash
# scripts/wait-quiet.sh [max_seconds=1800]
# Wait until no other session is running make verify, pytest, a mutant, a lock, a seed or a
# merge that touches the shared databases, then exit 0. Exits 1 after max_seconds.
#
# Use this instead of `until ! pgrep -f 'tests/integration/test_04_merge.py'`, which
# matches its own command line and never exits. Each pattern below is written so it
# cannot match the text of this script or its pgrep child ("[m]ake" matches "make" in
# another process, not the literal "[m]ake" in the pattern itself).
#
# It waits for OTHER sessions: do not call it while your own make verify is running.
set -uo pipefail

max="${1:-1800}"
patterns=(
  "[m]ake verify"
  "[g]it merge --no-ff"
  "[i]ntegrity\.py (mutate|check|lock)"
  "\.venv/bin/[p]ytest"
  "[p]ython3? -m pytest"
  "[s]eed\.py"
)
start=$(date +%s)
last=""
while :; do
  busy=()
  for pat in "${patterns[@]}"; do
    while read -r pid; do
      [ -z "$pid" ] && continue
      [ "$pid" = "$$" ] && continue
      [ "$pid" = "$PPID" ] && continue
      full=$(ps -o command= -p "$pid" 2>/dev/null)
      # A shell that is itself waiting in wait-quiet.sh (for example "wait-quiet.sh && make
      # verify") only names the command it will run; counting it would deadlock two sessions.
      case "$full" in *wait-quiet.sh*) continue ;; esac
      line=$(printf '%s' "$full" | cut -c1-90)
      [ -n "$line" ] && busy+=("$line")
    done < <(pgrep -f "$pat" 2>/dev/null || true)
  done
  if [ "${#busy[@]}" -eq 0 ]; then
    [ -n "$last" ] && echo "wait-quiet: quiet after $(( $(date +%s) - start ))s"
    exit 0
  fi
  now=$(printf '%s\n' "${busy[@]}" | sort -u | paste -sd ';' -)
  if [ "$now" != "$last" ]; then
    echo "wait-quiet: waiting on: ${now}" >&2
    last="$now"
  fi
  if [ $(( $(date +%s) - start )) -ge "$max" ]; then
    echo "wait-quiet: still busy after ${max}s: ${last}" >&2
    exit 1
  fi
  sleep 15
done
