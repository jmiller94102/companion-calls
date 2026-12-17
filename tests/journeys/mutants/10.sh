#!/usr/bin/env bash
# Milestone 10 mutant: raise a flag without the weeks-sustained rule.
# SUSTAINED_WEEKS drops from 2 to 1, so one moved week is enough to raise a flag; the blip
# resident (one week moved, three metrics) then gets a flag and test_empty turns red.
set -euo pipefail
python3 - <<'PY'
path = "scoring/flags.py"
text = open(path).read()
old = "SUSTAINED_WEEKS = 2"
assert old in text, "scoring/flags.py no longer has SUSTAINED_WEEKS = 2; update the 10 mutant"
open(path, "w").write(text.replace(old, "SUSTAINED_WEEKS = 1", 1))
PY
