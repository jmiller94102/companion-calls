---
name: milestone-review
description: Checklist for reviewing a finished milestone from its review pack (logs/review/<ID>.md). Used by the milestone-reviewer subagent.
---
Read logs/review/<ID>.md, then any file it names. Fail on any of these:

1. Test tampering: a locked file changed; a test weakened, skipped or deleted; an assert
   that can't fail; code that special-cases fixture inputs or ids (teaching to the test).
2. Check strength: the test doesn't assert the milestone's goal from docs/MILESTONES.md,
   the threshold differs from the plan, a model-judged check has no known-bad cases, or
   anything random is unseeded.
3. Contract drift: enum strings retyped instead of imported from db/contract.py; writes to
   tables or columns CONTRACT.md doesn't give this session; edits to db/ or CONTRACT.md.
4. Data mode: an entry point that doesn't call assert_data_mode(); fake ids (fa4e, Test
   Resident) outside db/seed and tests; live keys or .env read in code paths for tests.
5. Guardrails (CLAUDE.md product rules): finding words reaching family text, a model picking
   the family mode, medical advice, crisis handling changed without its tests.
6. Proof: last check is pass with at least the locked number of tests, and the mutant is red.
7. Feature map: a change a person would notice, with no matching update to its
   docs/features/J*.md file, or a feature file edited to match broken behaviour.

Answer in this exact shape, 10 lines at most:
REVIEW <ID>: PASS   (or FAIL)
- <file:line> <problem>   (one line per problem; none for PASS)
