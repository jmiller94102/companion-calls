#!/usr/bin/env bash
# Milestone 09 mutant: send the note in hold mode. The hold branch in the weekly job is removed,
# so a held week is drafted and stored as a draft instead of a skipped_hold row.
set -euo pipefail
python3 - <<'PY'
path = "dashboard/family_note.py"
text = open(path).read()
old = ('    if mode == UpdateMode.HOLD:\n'
       '        return dict(result, outcome="held",\n'
       '                    row=dict(base, status=contract.UpdateStatus.SKIPPED_HOLD))\n')
assert old in text, "family_note.py no longer has the hold branch; update the 09 mutant"
open(path, "w").write(text.replace(old, "", 1))
PY
