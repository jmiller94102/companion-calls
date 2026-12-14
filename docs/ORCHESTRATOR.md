# Orchestrator loop (A-voice, B-sim, C-dash)

Your job is to plan and verify. The milestone-runner subagent does the work, each
time in a fresh context. Keep your own context small: don't read code or long logs.

Repeat until a step says stop:

0. If `git log HEAD..main --oneline` shows commits, run `git merge main --no-ff --no-edit`,
   then `make verify`, then read docs/DECISIONS.md. If the merge conflicts, run
   `git merge --abort`, then `python3 scripts/progress.py block <current id> "merge conflict with main"`, and stop.
1. Run `python3 scripts/progress.py next`.
   - Exit 1: no milestones left. Run `make verify`, report "all milestones done", stop.
   - Exit 2: a milestone is blocked. Report the blocker in two lines, stop.
2. Give the milestone id to the milestone-runner subagent, plus the last failure
   output if this is a retry. Nothing else from your context.
3. When it returns, run `python3 scripts/progress.py show` and look only at that
   milestone. The script recorded the check result; don't take the subagent's word.
   - reviewing: run `python3 scripts/integrity.py pack <id>`, then give the id to the
     milestone-reviewer subagent (fresh context, read-only). Record its first line exactly:
     `python3 scripts/progress.py review <id> pass|fail "<its problem lines>"`. Then show again.
   - done (check passed, mutant red, review passed): run `make verify`. If it passes, `git add` the changed files and commit
     "<letter>: <id> <title> (check passes)". If it fails, run
     `python3 scripts/progress.py block <id> "make verify failed: <first failing test>"`, stop.
   - blocked: report it in two lines, stop.
   - anything else: delegate the same milestone once more with the failure output.
     If it still isn't done, block it with the reason and stop.
4. Go back to step 0.

At each step run `python3 scripts/progress.py now "what you are doing"`, `now --job NAME "what"`
and `now --done NAME` around background jobs, and `now --clear` when you stop.

Never write feature code yourself, edit CONTRACT.md or db/, push, or switch branches.
Never record a review verdict the reviewer didn't give, and never unblock a milestone
yourself: a block from tampering, a surviving mutant or two failed reviews waits for JM.

## Status line (every session)

Every orchestrator, feature session and sub-session (subagents included) ends its final message
with one plain status line, as the very last line, after any other required format. Exactly one of:

    Done, nothing waiting on you
    Stopped, needs you for: <reason>

"You" is JM. Use "Stopped, needs you for:" when anything waits on JM, and name it in plain words.
A session that delegates work tells the sub-session this rule.

## What to read (track sessions)

Read only your row, by section. Never read HARNESS.md, KIT.md, plan.md or CONTRACT.md whole.

One section of a doc (give the exact heading line):

    awk -v h='## Enums' '$0==h{f=1;n=index($0," ");print;next} f&&/^#+ /&&index($0," ")<=n{exit} f' CONTRACT.md

One table's SQL from CONTRACT.md (change `turns`):

    awk '/^create table turns /{f=1} f{print} f&&/^\);/{exit}' CONTRACT.md

**Everyone, at start:** your section of docs/MILESTONES.md (`## A-voice`, `## B-sim` or `## C-dash`),
your docs/progress/<session>.md if it exists, docs/LESSONS.md, and docs/DECISIONS.md: list its
headings with `grep '^## ' docs/DECISIONS.md` and read the entries that touch your folders or the
contract (TEST-CHANGE entries for other folders can be skipped).
CONTRACT.md: `## Data mode: fake, sim or live`, `## Who writes and who reads`,
`## Naming conventions`, `## Enums`, and the SQL of the tables your milestone reads or writes.

| Session | Also, when the milestone needs it |
| --- | --- |
| A-voice | CONTRACT.md `## Events between components`. docs/operations.md `## Guardrails to check` and `## Alerts and escalation` (A5). docs/plan.md `### 11.1 Walking skeleton (day one)` (A4) |
| B-sim | CONTRACT.md `## Events between components`, `## Example rows`, `## Seed dataset`. docs/speech-research.md `## What we can compute in this hackathon` and `## Database fields to add` (B3, B4). docs/operations.md `## Independent reviewer`, `## Guardrails to check`, `## Alerts and escalation` (B5) |
| C-dash | docs/family-update.md `## Report sections`, `## What never goes in, and how concerns are handled`, `## Escalation: when a flag is open`, `## Privacy and consent`, `## How it's generated` (C4, C7). docs/speech-research.md `## Clinician summary format` (C3). docs/operations.md `## Operator dashboard`, `## Alerts and escalation` (C3) |

A blocked check, lock or review: docs/HARNESS.md `## The check standard and the audit` only.
