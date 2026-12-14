#!/usr/bin/env bash
# scripts/check.sh             the fast offline checks (make verify)
# scripts/check.sh --validate  the pre-demo gate: refuses unless DATA_MODE=live (plan 11.5)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.venv/bin:$PATH"

case "${1:-}" in
  "") exec make verify ;;
  --validate) ;;
  *) echo "usage: scripts/check.sh [--validate]" >&2; exit 2 ;;
esac

mode="${DATA_MODE:-$(python3 -c 'from db import contract; print(contract.data_mode())')}"
if [ "$mode" != "live" ]; then
  echo "refusing: --validate needs DATA_MODE=live (now $mode)" >&2
  exit 1
fi
if [ -n "$(grep -rIn --exclude-dir=__pycache__ -e fa4e0000 -e 'Test Resident' voice sim scoring dashboard)" ]; then
  echo "refusing: fake ids or Test Resident names in feature code" >&2
  exit 1
fi
DATA_MODE=live python3 -c 'from db import contract; contract.assert_data_mode("live")'
# The tests run against this folder's fake database, whatever .env says.
DATA_MODE=fake make verify
