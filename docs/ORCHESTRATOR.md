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
