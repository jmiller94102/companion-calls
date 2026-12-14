# Lessons

Every failed formal check, caught tampering, surviving mutant, failed review or revert adds
an entry (progress.py writes the stub into docs/progress/<session>.lessons.md). 0-integrator
merges them here each evening and promotes any lesson seen twice.

## <date> · <session> · <milestone> · <trigger>
Symptom: what was seen
Root cause: the real reason
Rule: what to do differently
Enforced by: test | lint rule | hook | CLAUDE.md | skill | not yet
Promoted: no | where, on <date>

## 2026-12-12 · harness · all · known risk
Symptom: a session makes a failing test pass by editing the test or lowering a threshold
Root cause: the test and the code are in the same hands with nothing frozen
Rule: a check is locked once written; only a TEST-CHANGE decision on main changes it
Enforced by: integrity.py lock + PreToolUse hook + hash check in every progress.py check + make audit-main
Promoted: yes, CLAUDE.md "Checks are locked", 2026-12-12

## 2026-12-13 · 0-integrator · 02 · tests too narrow (seen in several reviews)
Symptom: each review found one more planted fact or rule that no test guarded; 32 of 33 deliberate breaks went unnoticed
Root cause: tests checked ids, counts and filtered rows, not the planted words, links and whole sets
Rule: before review, list every planted fact and product rule, break each on purpose, and add the missing checks in one pass
Enforced by: tests/contract/test_seed.py for the seed; not yet for other milestones
Promoted: no

## 2026-12-13 · 0-integrator · 02 · per-resident queries
Symptom: a lost resident filter passed every test
Root cause: every test read only the resident it wrote to
Rule: test a per-resident query by writing to one resident and reading another
Enforced by: tests/contract/test_family_mode.py
Promoted: no

## 2026-12-13 · 0-integrator · 02 · enum values typed by hand
Symptom: reviews kept finding retyped enum strings, one example at a time
Root cause: only the quoted examples were fixed, and SQL text was never scanned
Rule: scan every product file, SQL text included, for every enum value
Enforced by: not yet
Promoted: no

## 2026-12-13 · 0-integrator · 02 · breaking a guard on purpose
Symptom: disabling check.sh's mode refusal made its test run make verify, which ran the test again
Root cause: a test of a gate let the script go on to the real work when the gate was broken
Rule: a test that runs a script must stop it from reaching make (MAKEFLAGS=n) or anything that runs the tests
Enforced by: tests/test_data_mode.py
Promoted: no
