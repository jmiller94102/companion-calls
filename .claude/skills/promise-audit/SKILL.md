---
name: promise-audit
description: Use before write-check at the start of each milestone, before any bug fix or refactor, and at the end of each phase. Lists every promise the milestone makes, breaks each one on purpose, and adds the checks that are missing.
---
A check suite is only as good as the promises it guards. 02's tests missed 32 of 33 breaks.

1. List the promises in docs/promises/<ID>.md, one per line: the plan, CONTRACT.md and the
   seed data. Include each planted fact, product rule, per-resident limit and enum value.
2. For each promise, name the test that would fail if the promise broke, or write "none".
3. Break each one on purpose in a temp copy, run the check, and record red or green.
   Every green is a missing check. Add it through write-check (TEST-CHANGE if locked).
4. Bug fix: reproduce it with a failing test first, then rerun that same test after the fix.
   Refactor: record current behavior first (snapshot or equivalence test), then change.
5. Never make a promise pass by editing docs, the seed or the list. A promise is removed
   only by a DECISIONS.md entry that JM approved.
6. Phase end: run steps 1 to 3 across every milestone in the phase. Report "N promises,
   N guarded" in the progress file. Any unguarded promise blocks the phase.
7. Standing promise, in every milestone's list: no key is ever printed, logged, committed or served.
