---
name: write-check
description: Use when writing or changing the automated check for a milestone, before any feature code. Makes the check definitive, proves it can fail, and locks it.
---
A check is done when it can only pass if the milestone works.

1. Write the test at the path the milestone's `Check:` line names. Assert exact values or a
   numeric threshold that is written in the test (or in a locked file such as
   sim/thresholds.yaml or tests/voice/budgets.py). "Runs without error" is not a check.
2. Pair metrics that can be gamed alone: precision with recall, agreement with recall on the
   urgent class, "shows the planted cases" with "shows nothing else" (exact set equality).
3. Make it repeatable: use the `SEED` env var (default 1234, seeded for you in
   tests/conftest.py), temperature 0 and a fixed seed for model calls, and a fixed "today"
   instead of the clock.
4. Model-judged checks: fixed rubric file, fixed threshold, plus known-good and known-bad
   fixtures that must each score correctly on every run. Run it 3 times; all 3 must pass.
5. Don't mock the thing under test. Fake only what is outside it (network, clock).
6. Non-pytest checks print `CHECK-RESULT: assertions=N failed=M` and exit non-zero on any failure.
7. Write `tests/<area>/mutants/<ID>.sh`: a few lines that break the code under test the way a
   real bug would (wrong formula, dropped field, missing guard). It runs in a temp copy.
8. Run `python3 scripts/progress.py lock <ID>`. It refuses skips, empty tests, constant
   asserts and a check that already passes before the code exists. Fix what it names.

After the lock, the test is frozen. Changing it later needs a TEST-CHANGE decision on main.
