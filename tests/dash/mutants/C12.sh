#!/usr/bin/env bash
# C12 mutant: the unified resident page ignores ?open=, so the transcript/memory/alerts deep
# links (and guided demo steps) land on a closed page.
set -euo pipefail
nm="${WEB_NODE_MODULES:-/Users/joromini/python-projects/voice-companion/companion-dash/dashboard/web/node_modules}"
if [ ! -d "$nm" ]; then
  echo "C12 mutant: node_modules not found at $nm (set WEB_NODE_MODULES)" >&2
  exit 1
fi
ln -s "$nm" dashboard/web/node_modules
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/web/src/pages/ResidentPage.tsx")
old = '  const open = params.get("open");'
new = '  const open = null;'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
