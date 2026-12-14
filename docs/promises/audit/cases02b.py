HERE = 'docs/promises/audit'  # run from the companion folder
import pathlib
HERE = str(pathlib.Path(HERE).resolve())
exec(open(HERE + "/cases02.py").read())
KEEP = {"system_alert_text", "real_email", "create_all_guard", "generator_guard", "validate_guard",
        "validate_names", "rule_staff_hold", "enum_retyped", "delete_turns", "doctor_guard"}
CASES = [c for c in CASES if c[0] in KEEP]
