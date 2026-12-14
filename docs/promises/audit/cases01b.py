HERE = 'docs/promises/audit'  # run from the companion folder
import pathlib
HERE = str(pathlib.Path(HERE).resolve())
exec(open(HERE + "/cases01.py").read())
KEEP = {"enum_doc_only", "event_v", "notify", "event_mode"}
T = "tests/contract/test_schema.py tests/contract/test_events.py tests/contract/test_01_promises.py"
CASES = [(k, p, T, m) for k, p, _, m in CASES if k in KEEP]
