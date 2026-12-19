#!/usr/bin/env bash
# C11 mutant: a simulated call completes but never deletes the resident's missed_streak
# exception row, so he stays in the not-reached alert and never reaches doing_fine.
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/demo_session.py")
old = '"delete from cohort_exceptions where resident_id = %s and kind = \'missed_streak\' "'
new = '"delete from cohort_exceptions where resident_id = %s and kind = \'never_this\' "'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
