#!/usr/bin/env bash
# scripts/serve.sh --restart | --stop   the dashboard on 127.0.0.1:${PORT:-8000}
# Stops only the dashboard this folder started (logs/serve-<port>.pid).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
port="${PORT:-8000}"
pidfile="logs/serve-$port.pid"
log="logs/serve-$port.log"

stop() {
  [ -f "$pidfile" ] || return 0
  pid="$(cat "$pidfile")"
  if ps -p "$pid" -o command= | grep -q "dashboard.app"; then
    kill "$pid"
    for _ in $(seq 50); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
  fi
  rm -f "$pidfile"
}

case "${1:-}" in
  --stop) stop; exit 0 ;;
  --restart) stop ;;
  *) echo "usage: scripts/serve.sh --restart | --stop" >&2; exit 2 ;;
esac

if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null; then
  echo "port $port is in use by another program; stop it or set PORT" >&2
  exit 1
fi
mkdir -p logs
PORT="$port" nohup python -m dashboard.app >"$log" 2>&1 &
pid=$!
echo "$pid" >"$pidfile"
for _ in $(seq 100); do
  kill -0 "$pid" 2>/dev/null || break
  if curl -fsS "http://127.0.0.1:$port/health" >/dev/null 2>&1; then
    echo "dashboard: http://127.0.0.1:$port"
    exit 0
  fi
  sleep 0.2
done
echo "the dashboard did not start:" >&2
tail -20 "$log" >&2
rm -f "$pidfile"
exit 1
