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

## 2026-12-16 · 0-integrator · wait loop that matches itself
Symptom: sessions waited an hour for check 04 that had already ended; the wait loop never exited
Root cause: `pgrep -f 'tests/integration/test_04_merge.py'` matches the loop's own shell command line
Rule: wait with scripts/wait-quiet.sh, or write the pattern as '[t]ests/...' so it cannot match itself
Enforced by: scripts/wait-quiet.sh, CLAUDE.md "Commits"
Promoted: yes, CLAUDE.md "Commits", 2026-12-16

## 2026-12-16 · 0-integrator · committed main's lock left stale after a merge
Symptom: every track's git merge main failed make audit on scripts/integrity.py until 0-integrator re-locked
Root cause: unlock wrote the fixed lock only in the working tree; the merge commit left the old sha in committed main
Rule: after merging a branch that changes a locked file, run integrity.py relock and commit the lock file at once
Enforced by: CLAUDE.md "Commits"; integrity.py relock (TEST-CHANGE 2026-12-16)
Promoted: yes, CLAUDE.md "Commits", 2026-12-16

## 2026-12-19 · C-dash · orchestration · redesign work invisible on the board
Symptom: in-flight redesign work had no kanban card and the board's "now" line was 9 hours stale
Root cause: the work never became milestones in docs/MILESTONES.md (the draft sat in redesign/), and nothing updated progress.py when a fork started or finished
Rule: on every fork start and phase change run progress.py now/beat; cards exist only for milestones in docs/MILESTONES.md (init loads them)
Enforced by: .claude/skills/orchestrate-forks section 1; C9–C14 in docs/MILESTONES.md
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · orchestration · finished work shown as "Running in the background"
Symptom: the jobs list showed completed desks next to the two really running ones
Root cause: --job was used to advertise finished work and nothing called now --done
Rule: --job only while work is running, --done when it lands; finished news goes in beat "..."
Enforced by: .claude/skills/orchestrate-forks section 1
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · orchestration · parallel forks editing one worktree at once
Symptom: two forks edited the same CSS and tests and reset the same fake DB; 2 family-desk tests failed mid-edit
Root cause: several forks shared one folder and one fake DB with no file or DB ownership agreed up front
Rule: before launching parallel forks assign file and DB ownership; one builder at a time on shared CSS/tests; verify on a scratch DB when another session uses the fake one
Enforced by: .claude/skills/orchestrate-forks section 3
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · orchestration · fork reports were stale by the time the orchestrator read them
Symptom: a fork offered to fix live defects another fork had already fixed
Root cause: the fork was briefed from memory, not from the current files, and not rebriefed after other forks landed
Rule: brief a fork with what changed since its context was cut and which files are taken; reconcile duplicate fixes before acting
Enforced by: .claude/skills/orchestrate-forks section 4
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · demo · a real live call was started from curl with no browser
Symptom: POST /api/v2/demo/call for the live resident spawned live_call with no page connected; the session ended "failed" after 21 s and spent provider quota for nothing
Root cause: the API starts the real child but only a human in a browser allows the mic; a script-only check can never complete a live call
Rule: never place a real call from a script or headless test; only a human presses Call again in a browser; in Playwright mock /api/v2/demo/call instead of clicking Call again on Howard
Enforced by: .claude/skills/orchestrate-forks section 5; CLAUDE.md keys/servers rule
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · demo · two servers, two data modes, confused roles
Symptom: the full 100-resident Today view was missed because the two servers had swapped modes and nobody recorded which port was fake and which live
Root cause: no written port -> mode -> DB table; the full cohort view only exists in the fake DB
Rule: keep the port table written (8013 fake companion_fake_c full cohort view; 8012 live companion live_today); the fake server's Howard still launches the real call
Enforced by: .claude/skills/orchestrate-forks section 5
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · seeds · reset wiped the 60-day story overlay
Symptom: after seed.py --reset the fake flag evidence showed "the rule does not raise this flag"; the rule-consistent flag f101 was gone
Root cause: the story overlay is a separate fake-only seed step; a reset drops it and nothing re-ran the chain
Rule: after any seed.py --reset in the demo DB run seed_story.py, seed_cohort.py and seed_history.py; expect f101 and the overlay flag
Enforced by: .claude/skills/orchestrate-forks section 5; CLAUDE.md commands
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · orchestration · a question for JM buried in prose, or answered by the orchestrator
Symptom: a fork's open question sat as the last paragraph after screenshots and was nearly missed; later the orchestrator answered a fork's "your call" question itself without a card
Root cause: the question was relayed as closing text instead of an input card, and a procedural-looking question was treated as the orchestrator's own call although the fork addressed it to JM
Rule: every question for JM is an AskUserQuestion card (options + recommendation) or wrap_up ask; never end a reply with a prose question mark; a question a fork says is for JM is always a card
Enforced by: .claude/skills/orchestrate-forks section 2
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · C-dash · demo · tool calls sent with the wrong arguments
Symptom: two SendUserFile calls went out with a placeholder caption and the same file
Root cause: the tool name was chosen before the arguments were composed; the call was repeated with the same wrong body
Rule: compose every tool call's arguments fully before sending; when a send lands wrong, stop and fix the call rather than retrying the same body
Enforced by: .claude/skills/orchestrate-forks section 7
Promoted: yes, .claude/skills/orchestrate-forks, 2026-12-19

## 2026-12-19 · 0-integrator · C9–C14 · frontend checks need a CHECK-RESULT runner and a quiet machine
Symptom: the draft C10/C12/C14 checks (`cd dashboard/web && npx vitest run ...`) print no CHECK-RESULT line, so integrity.run_check refuses them; and a vitest subset run beside a full make verify failed 21 tests by timeout that passed 70/70 when re-run alone
Root cause: integrity.py's non-pytest branch requires `CHECK-RESULT: assertions=N failed=0`; jsdom findByTestId timeouts are load-sensitive
Rule: run frontend checks through scripts/check_run.py (it prints CHECK-RESULT from the real passed/failed counts and exits non-zero on any failure or empty run); never run vitest concurrently with make verify or another heavy suite
Enforced by: scripts/check_run.py; docs/MILESTONES.md C10/C12/C13/C14 check commands
Promoted: no
