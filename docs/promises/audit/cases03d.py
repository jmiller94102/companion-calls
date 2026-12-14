# The three 03 cases that could not be judged while the clone's own audit failed.
HERE = 'docs/promises/audit'  # run from the companion folder
import pathlib
HERE = str(pathlib.Path(HERE).resolve())
exec(open(HERE + "/cases03.py").read())
CASES = [c for c in CASES if c[0] in ("merge_hook", "verify_audits", "feature_map")]
