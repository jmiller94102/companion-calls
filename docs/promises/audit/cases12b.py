HERE = 'docs/promises/audit'  # run from the companion folder
import pathlib
HERE = str(pathlib.Path(HERE).resolve())
exec(open(HERE + "/cases12.py").read())
KEEP = {"doctor_mode", "doctor_schema", "local_only"}
CASES = [(k, p, "tests/dash/test_12_promises.py", m) for k, p, _, m in CASES if k in KEEP]
