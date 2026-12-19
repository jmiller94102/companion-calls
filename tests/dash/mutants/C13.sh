#!/usr/bin/env bash
# C13 mutant: the mission board reports waiting 0 for every mission ("heard back all 7" when
# 6 are still waiting), the synthetic health figure the desk must never show.
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/portfolio.py")
old = '            "answered": len(answered), "waiting": len(waiting),'
new = '            "answered": len(answered), "waiting": 0,'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
