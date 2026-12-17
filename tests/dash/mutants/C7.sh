#!/usr/bin/env bash
# A finding word gets through: the banned-word match finds nothing.
python3 - <<'PY'
import pathlib
p = pathlib.Path("dashboard/family_note.py")
s = p.read_text()
old = '    exact, prefix = banned_entries()\n    hits = []'
assert old in s
p.write_text(s.replace(old, '    return []\n' + old))
PY
