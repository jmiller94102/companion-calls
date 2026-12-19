#!/usr/bin/env bash
# C9 mutant: the cohort reader drops its data-mode filter, so a live-mode portfolio response
# carries fake cohort rows (fake data leaks into live).
python3 - <<'PY'
import pathlib

path = pathlib.Path("dashboard/portfolio.py")
old = '        "select * from cohort_residents where data_source = any(%s) "'
new = '        "select * from cohort_residents where %s::text[] is not null "'
text = path.read_text()
assert text.count(old) == 1, "the mutant no longer matches the code"
path.write_text(text.replace(old, new))
PY
