#!/usr/bin/env bash
# Milestone 11 mutant: save crisis alerts below urgent. The live check's non-scam branch saves
# at same_day instead of urgent, so the crisis alert lands below the same-day alerts on
# needs-a-person and test_success and test_error go red.
set -euo pipefail
python3 - <<'PY'
path = "voice/guardrails.py"
text = open(path).read()
old = ('        else:\n'
       '            level = contract.AlertLevel.URGENT\n')
new = ('        else:\n'
       '            level = contract.AlertLevel.SAME_DAY\n')
assert old in text, "guardrails.py no longer saves crisis at urgent; update the 11 mutant"
open(path, "w").write(text.replace(old, new, 1))
PY
