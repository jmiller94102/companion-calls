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
