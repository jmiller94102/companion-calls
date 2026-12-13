---
name: capture-lesson
description: Use when progress.py adds a lesson entry (failed check, caught tampering, surviving mutant, failed review) or when a mistake should not happen again.
---
Fill in the open entry in docs/progress/<session>.lessons.md. Replace each TODO:

Root cause: the real reason in one line (not "the test failed").
Rule: what to do differently, as an instruction another session could follow.
Enforced by: where it is enforced now: a test, a lint rule, a hook, a CLAUDE.md rule,
  this skill, or "not yet" if nothing enforces it.

Keep each line under 120 characters. 0-integrator merges these into docs/LESSONS.md each
evening. A lesson seen twice becomes enforced: a CLAUDE.md rule if it is a habit, a lint
rule or hook in scripts/integrity.py if a script can see it, a skill if it is a procedure.
