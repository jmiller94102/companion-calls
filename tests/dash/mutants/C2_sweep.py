"""The C2 promise sweep: break one promise at a time in dashboard/, run its tests, restore.

Every case must go red. Run by hand with .venv/bin first on PATH:
    python tests/dash/mutants/C2_sweep.py
It edits product files while it runs, so run nothing else in this folder meanwhile."""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
NEW = "tests/dash/test_c2_review.py"
OLD = "tests/dash/test_c2_pages.py"
Q, A, ACT = "dashboard/queries.py", "dashboard/app.py", "dashboard/actions.py"
N, C, R, M = (f"dashboard/templates/{n}.html" for n in ["needs", "call", "residents", "macros"])
PENDING = "pending = (contract.CallStatus.SCHEDULED, contract.CallStatus.IN_PROGRESS)"
NONE = "%s::text[] is not null"  # keeps the parameter, drops the filter

# (name, test file, -k, [(file, old, new)])
CASES = [
    ("retype in template", NEW, "retypes", [(N, "AlertLevel.URGENT", "'urgent'")]),
    ("retype in SQL", NEW, "retypes", [(Q, "'{ConsentKind.SPEECH_ANALYSIS}'", "'speech_analysis'")]),
    ("retype in python", NEW, "retypes",
     [(ACT, "[AlertStatus.ACKNOWLEDGED, STAFF", "['acknowledged', STAFF")]),
    ("no 'not a diagnosis'", NEW, "not_a_diagnosis", [(N, ", not a diagnosis", "")]),
    ("quote unlabelled", NEW, "labelled", [(C, " (changes in conversation)", "")]),
    ("anyone's consent", NEW, "her_own", [(Q, "c.resident_id = f.resident_id\n    and ", "")]),
    ("any consent kind", NEW, "her_own",
     [(Q, "c.kind = '{ConsentKind.SPEECH_ANALYSIS}' and ", "")]),
    ("empty if no alerts", NEW, "empty_message", [(N, "not alerts and not flags", "not alerts")]),
    ("empty if no flags", NEW, "empty_message", [(N, "not alerts and not flags", "not flags")]),
    ("ack ignores sources", NEW, "cannot_be_acknowledged",
     [(ACT, 'data_source = any(%s)"', NONE + '"')]),
    ("alerts ignore sources", NEW, "outside_this_modes",
     [(Q, "a.data_source = any(%s)", NONE)]),
    ("flags ignore sources", NEW, "outside_this_modes",
     [(Q, "f.data_source = any(%s) and f.status = %s", NONE + " and f.status = %s")]),
    ("residents ignore sources", NEW, "outside_this_modes",
     [(Q, "r.data_source = any(%s)", NONE)]),
    ("call page ignores sources", NEW, "outside_this_modes",
     [(Q, "c.data_source = any(%s) and c.id = %s", NONE + " and c.id = %s")]),
    ("pending counted as due", NEW, "still_to_come", [(A, PENDING, "pending = ()")]),
    ("in progress counted", NEW, "still_to_come",
     [(A, PENDING, "pending = (contract.CallStatus.SCHEDULED,)")]),
    ("failed calls not due", NEW, "failed_is_counted",
     [(A, PENDING, "pending = tuple(s for s in contract.CallStatus "
                   "if s != contract.CallStatus.COMPLETED)")]),
    ("oldest mood", NEW, "newest", [(A, "for c in done if", "for c in reversed(done) if")]),
    ("oldest note", NEW, "newest",
     [(Q, "order by resident_id, week_of desc", "order by resident_id, week_of")]),
    ("oldest check-in", NEW, "newest",
     [(Q, "c.resident_id, c.scheduled_at desc", "c.resident_id, c.scheduled_at")]),
    ("private rating shown", NEW, "private_rating",
     [(Q, "r.source = %s and", "(r.source = %s or true) and")]),
    ("UTC call times", NEW, "her_timezone", [(R, "local(r.timezone)", "local('UTC')")]),
    ("failed guardrail hidden", NEW, "failed_guardrail",
     [(Q, "result <> %s order by", "result <> %s and result = 'unsure' order by")]),
    ("call guardrail hidden", NEW, "whole_call",
     [(C, 'data-testid="call-guardrail"', 'hidden data-testid="call-guardrail"')]),
    ("needs_human hidden", NEW, "needs_a_person_says",
     [(C, "{% if review.needs_human %} · needs a person{% endif %}", "")]),
    ("alert turn run", NEW, "never_run", [(N, "{{ q.text }}", "{{ q.text | safe }}")]),
    ("companion_said run", NEW, "never_run",
     [(N, "{{ a.companion_said }}", "{{ a.companion_said | safe }}")]),
    ("flag summary run", NEW, "never_run", [(N, "{{ f.summary }}", "{{ f.summary | safe }}")]),
    ("flag quote run", NEW, "never_run", [(N, "{{ e.quote }}", "{{ e.quote | safe }}")]),
    ("call quote run", NEW, "never_run", [(C, "{{ m.quote }}", "{{ m.quote | safe }}")]),
    ("error message logged", NEW, "logs_its_kind",
     [(A, "{type(error).__name__}", "{type(error).__name__} {error}")]),
    # promises the locked check already guards
    ("closed alerts listed", OLD, "planted_cases",
     [(Q, "a.status <> %s ", "a.status <> %s || 'x' ")]),
    ("not urgent first", OLD, "urgent_comes_first",
     [(Q, "(a.level = %s) desc,", "(a.level = %s),")]),
    ("turn not quoted", OLD, "who_what", [(N, "{{ q.text }}", "")]),
    ("any flag status", OLD, "only_while_new",
     [(Q, "f.status = %s and ", "f.status <> %s || 'x' and ")]),
    ("withdrawn consent ok", OLD, "only_while_new", [(Q, "and c.withdrawn_at is null", "")]),
    ("family sharing ok", OLD, "only_while_new",
     [(Q, "'{ShareWith.CLINICIAN}', ", "'{ShareWith.CLINICIAN}', '{ShareWith.FAMILY}', ")]),
    ("ack reopens", OLD, "never_reopens",
     [(ACT, 'where + " and status = %s",', 'where + " and %s::text is not null",')]),
    ("any origin", OLD, "another_web_page", [(A, "raise HTTPException(403)", "pass")]),
    ("no SIM tag", OLD, "sim_rows", [(M, "row.data_source == DataSource.SIM", "false")]),
    ("private unmarked", OLD, "planted_marks", [(C, "{% if t.private %}", "{% if false %}")]),
    ("sensitive unmarked", OLD, "planted_marks", [(C, "m.mark == 'sensitive_fact'", "false")]),
    ("wrong memory unmarked", OLD, "planted_marks", [(C, "m.mark == 'memory_error'", "false")]),
    ("retold unmarked", OLD, "planted_marks", [(C, "m.mark == 'story'", "false")]),
    ("no-turns message gone", OLD, "planted_marks",
     [(C, 'data-testid="no-turns"', 'data-testid="x"')]),
]


def main():
    env = dict(os.environ, PATH=f"{ROOT}/.venv/bin:{os.environ['PATH']}", SEED="1234",
               PYTHONHASHSEED="0")
    survivors = []
    for name, test, pick, edits in CASES:
        originals = {f: (ROOT / f).read_text() for f, _, _ in edits}
        try:
            for f, old, new in edits:
                text = (ROOT / f).read_text()
                assert old in text, (name, f, old)
                (ROOT / f).write_text(text.replace(old, new, 1))
            r = subprocess.run(["pytest", test, "-q", "-k", pick, "-p", "no:cacheprovider"],
                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=240)
        finally:
            for f, text in originals.items():
                (ROOT / f).write_text(text)
        tail = r.stdout.strip().splitlines()[-1]
        red = r.returncode == 1 and " failed" in tail
        if not red:
            survivors.append(name)
        print(f"{'red' if red else 'SURVIVED':8} {name}: {tail}", flush=True)
    print(f"{len(CASES) - len(survivors)} of {len(CASES)} red; survivors: {survivors}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
