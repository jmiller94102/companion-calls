"""Write docs/promises/<ID>.md from the audit results, one promise per line with its test.

usage (from the companion folder): python3 docs/promises/audit/report.py
A later run of the same case replaces an earlier one. A promise counts as guarded only when
its last run was red."""
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
RUNS = {"00": ["00", "00b"], "01": ["01", "01b"], "02": ["02", "02b", "02c"],
        "03": ["03", "03b", "03c", "03d"], "12": ["12", "12b", "12c"]}
# Cases that are not a promise of the milestone, with why.
DROPPED = {"event_v_checked": "no doc says another version is refused; CONTRACT.md only says "
                              'events carry "v": 1'}
KEYS = ("No key is ever printed, logged, committed or served (standing promise)",
        "tests/infra/test_secrets_sentinel.py, tests/infra/test_secrets_scan.py")
NOTES = {"02": ["Fake phone numbers are 555-01xx: not counted, the schema stores no phone number."]}


def test_of(row):
    found = re.search(r"tests/[\w/]+\.py(::\w+)?", row["why"]) if row["state"] == "red" else None
    return found.group(0) if found else row["tests"] or "none"


total = guarded_total = 0
for mid, names in RUNS.items():
    rows = {}
    for name in names:
        for row in json.loads((HERE / f"out{name}.json").read_text()):
            rows[row["key"]] = row
    kept = [r for k, r in rows.items() if k not in DROPPED]
    lines = [f"- [{'x' if r['state'] == 'red' else ' '}] {r['promise']} | {test_of(r)} | {r['key']}"
             for r in kept]
    if mid in ("01", "02", "12"):  # 00 and 03 audit their own key promises
        lines.append(f"- [x] {KEYS[0]} | {KEYS[1]} | proven in 00 and 03")
    n, g = len(lines), sum(l.startswith("- [x]") for l in lines)
    total, guarded_total = total + n, guarded_total + g
    notes = NOTES.get(mid, []) + [f"Not counted: {k}, {why}." for k, why in DROPPED.items() if k in rows]
    (HERE.parent / f"{mid}.md").write_text("\n".join(
        [f"# Milestone {mid}: {n} promises, {g} guarded", "",
         "[x] means a deliberate break turned the named test red. Format: promise | test | case in "
         "audit/.", "", *lines, *([""] + notes if notes else []), ""]))
    print(f"{mid}: {n} promises, {g} guarded")
print(f"all: {total} promises, {guarded_total} guarded")
