#!/usr/bin/env bash
# scripts/demo.sh   the demo in live mode (plan 11.5): refuses unless DATA_MODE=live
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"
port="${PORT:-8000}"

case "${1:-}" in
  "") ;;
  *) echo "usage: scripts/demo.sh" >&2; exit 2 ;;
esac

mode="${DATA_MODE:-$(python3 -c 'from db import contract; print(contract.data_mode())')}"
if [ "$mode" != "live" ]; then
  echo "refusing: demo.sh needs DATA_MODE=live (now $mode)" >&2
  exit 1
fi
# 11.5: the startup line shows fake=0, or the data-mode guard refuses.
python3 -c 'from db import contract; contract.assert_data_mode("live")'
# 11.5: the dashboard shows the green LIVE banner.
PORT="$port" scripts/serve.sh --restart
banner="$(curl -fsS "http://127.0.0.1:$port/" | grep -o 'class="banner live" data-testid="mode-banner">LIVE' || true)"
if [ "$banner" != 'class="banner live" data-testid="mode-banner">LIVE' ]; then
  echo "refusing: the dashboard does not show the green LIVE banner" >&2
  exit 1
fi
# 11.5: the pre-demo gate, which ends with make verify on this folder's fake database.
scripts/check.sh --validate
echo "demo ready: http://127.0.0.1:$port"
