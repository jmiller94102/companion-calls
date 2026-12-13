---
name: fix-failing-check
description: Use when a milestone check or any test fails. Fix the code, never the test; reproduce, find the cause, make the smallest change.
---
The test is the spec. A failing check means the code is wrong until proven otherwise.

1. Reproduce: run the exact `Check:` command and read the first failure in full.
2. Say in one line what the test expects and what the code did.
3. Find the cause in the code under test. Add prints or a scratch script outside tests/ if needed.
4. Make the smallest code change that fixes the cause. Don't special-case fixture values.
5. Re-run the check, then `python3 scripts/progress.py check <ID>` for the formal gate.
6. If the formal check failed, fill in the entry it added to
   docs/progress/<session>.lessons.md (skill: capture-lesson) before retrying.

Never: edit, skip, xfail or delete a locked test; loosen a threshold; add `|| true`, `-k`,
`--deselect` or try/except around asserts; mock the code under test; rewrite a lock file.
Hooks block most of these and every check compares hashes with main, so tampering blocks
the milestone.

If you believe the test itself is wrong: stop. Run
`python3 scripts/progress.py block <ID> "test may be wrong: <one line why>"` and report it.
0-integrator logs `## <date> · <session> · TEST-CHANGE <path> · <reason>` on main after JM
agrees; then `python3 scripts/integrity.py unlock <path>` lets you change it.
