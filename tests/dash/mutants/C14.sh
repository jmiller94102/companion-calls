#!/usr/bin/env bash
# C14 mutant: the call toast ignores the stored vd-call-dock preference on mount and always
# starts floating.
set -euo pipefail
nm="${WEB_NODE_MODULES:-/Users/joromini/python-projects/voice-companion/companion-dash/dashboard/web/node_modules}"
if [ ! -d "$nm" ]; then
  echo "C14 mutant: node_modules not found at $nm (set WEB_NODE_MODULES)" >&2
  exit 1
fi
ln -s "$nm" dashboard/web/node_modules
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/web/src/components/variants/d/CallToast.tsx")
old = '    return typeof window !== "undefined" && window.localStorage.getItem(DOCK_KEY) === "1";'
new = '    return false;'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
