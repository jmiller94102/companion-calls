#!/usr/bin/env bash
# C10 mutant: the motion kit ignores prefers-reduced-motion, so CountUp/Rise animate under
# reduced motion instead of rendering the final state at once.
set -euo pipefail
# dashboard/web/node_modules is gitignored, so the temp copy has none: link this worktree's.
nm="${WEB_NODE_MODULES:-/Users/joromini/python-projects/voice-companion/companion-dash/dashboard/web/node_modules}"
if [ ! -d "$nm" ]; then
  echo "C10 mutant: node_modules not found at $nm (set WEB_NODE_MODULES)" >&2
  exit 1
fi
ln -s "$nm" dashboard/web/node_modules
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/web/src/lib/motion.ts")
old = '    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;'
new = '    return false;'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
