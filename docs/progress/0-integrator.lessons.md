
## 2026-12-13T22:12:25Z · 0-integrator · 01 · review failed
Symptom: locked tests too loose (vector size, view body, nested fields, required fields); seed.py skips the guard; contract loads all of .env; emit_event trusts the event's mode
Root cause: 01's tests compared names and top-level keys only, so deeper breakage stayed green
Rule: before locking, compare full definitions (type size, view body) and break each nested field
Enforced by: tests/contract/test_01_strict.py for this contract; otherwise not yet

## 2026-12-13T22:17:18Z · 0-integrator · 02 · review failed
Symptom: family-mode DB tests miss flag, alert and previous-note queries; seed guard not first; Test Resident not counted; enums retyped; per-db counts; contract text
Root cause: the seeded cases let one input mask another, and code paths had no test of their own
Rule: give each input of a rule a case where it alone decides the result, and test each guard call
Enforced by: tests/contract/test_02_strict.py for these; otherwise not yet

## 2026-12-13T22:18:48Z · 0-integrator · 03 · check failed
Symptom: exit 1; FAILED tests/infra/test_03_harness.py::test_make_verify_passes_in_under_180_seconds
Root cause: the kit's tests/board/test_progress.py mutant uses GNU 'sed -i', which macOS sed rejects
Rule: mutant scripts edit files with perl -pi, never sed -i; run the kit's tests on the Mac before locking
Enforced by: not yet (the fix needs a TEST-CHANGE JM approves)

## 2026-12-13T22:21:21Z · 0-integrator · 12 · check failed
Symptom: exit 1; .venv/lib/python3.11/site-packages/playwright/_impl/channel_owner.py:410: TimeoutError
Root cause: one Postgres connection from the app timed out on localhost (maybe a macOS/Postgres.app prompt)
Rule: on a 500 in a shell test, read logs/serve-<port>.log before touching code
Enforced by: not yet

## 2026-12-13T22:23:55Z · 0-integrator · 12 · review failed
Symptom: shell test misses opacity/alpha, health in sim and live, stale sha after a commit, restart stopping the old app; a constant assert; two retyped enums
Root cause: the shell test trusted is_visible and tried one mode, a fresh port and one wrong sha
Rule: prove a page claim in every mode, and check what a person sees (opacity, alpha), not the DOM flag
Enforced by: tests/dash/test_12_strict.py for the shell; otherwise not yet

## 2026-12-13T22:35:55Z · 0-integrator · 02 · review failed
Symptom: no test with two earlier notes, so the previous-note ordering is unproved; Tone and FactCategory values retyped in build_seed.py
Root cause: the previous-note case had only one earlier note, so ordering never mattered; seed literals were written by hand
Rule: a query with order by needs a test with two rows in opposite orders; seed values come from db/contract.py
Enforced by: enum literals replaced in build_seed.py; the ordering test is not yet written

## 2026-12-13T22:35:55Z · 0-integrator · 12 · review failed
Symptom: restart test copies the real .env into a temp folder; filter:opacity banner passes; startup guard in dashboard/app.py untested
Root cause: the restart test copied .env to get settings it already passed in the environment; banner and guard cases were missed
Rule: a test never copies or reads .env; a start-up guard needs a test that starts the app and expects refusal
Enforced by: not yet (needs an approved change to tests/dash/test_12_shell.py)

## 2026-12-13T22:38:47Z · 0-integrator · 03 · review failed
Symptom: test clone copies the real .env; agent tools, lessons template and feature lint not actually checked
Root cause: the harness test checked that files and headings exist, not what they must say, and cloned .env
Rule: a harness check must fail when the rule it guards is removed
Enforced by: not yet (needs an approved change to tests/infra/test_03_harness.py)

## 2026-12-13T22:53:58Z · 0-integrator · 02 · review failed
Symptom: FactCategory values still typed inside category|text strings in build_seed.py (fixed after this review; not re-reviewed)
Root cause: after the first enum finding, only the words the reviewer named were replaced, not every value of the enum
Rule: fix a finding by scanning for every value of the enum, not the examples quoted
Enforced by: not yet

## 2026-12-13T23:21:15Z · 0-integrator · 02 · review failed
Symptom: DataSource.FAKE typed inside row_counts SQL in db/contract.py (fixed after review); enum values typed by hand in the 02 test files (needs TEST-CHANGE or a decision that expected values may be literal)
Root cause: earlier scans covered only the seed builder; SQL inside db/contract.py and the tests were never scanned
Rule: scan every file of a milestone, SQL text included, for every enum value
Enforced by: not yet

## 2026-12-13T23:51:46Z · 0-integrator · 02 · review failed
Symptom: no test catches a lost resident filter on the staff-setting query (confirmed by breaking it); two dictionary keys typed 'fake' (fixed after review)
Root cause: every test read only the resident it wrote to, so a query that ignores the resident still passed
Rule: a per-resident query is tested by writing to one resident and reading another
Enforced by: not yet (needs an approved change to tests/contract/test_family_mode.py)

## 2026-12-14T00:17:04Z · 0-integrator · 02 · review failed
Symptom: four test gaps: only Monday dates, planted alert level/kind, Bravo gentle note, private or sensitive text in family updates
Root cause: tests asserted ids, counts and one fixed Monday, not the planted content or the privacy rule
Rule: list every planted fact and product rule in CONTRACT.md and assert each before review
Enforced by: not yet (needs approved test changes)

## 2026-12-14T00:53:52Z · 0-integrator · 02 · review failed
Symptom: retold-story check filtered to one story; the planted Jane case not checked against the turn text
Root cause: planted cases were matched by id or a filtered query, not as the full list with their content
Rule: compare the whole set of planted cases, including the words that make each one
Enforced by: not yet

## 2026-12-14T02:08:45Z · 0-integrator · 00 · check failed
Symptom: exit 1; FAILED tests/infra/test_00_connections.py::test_groq_replies - AssertionError...
Root cause: Groq no longer offers llama-3.1-8b-instant, which the plan and tests name; the judge also failed once and passed on rerun
Rule: before naming a hosted model, list the provider's models with the TEST key
Enforced by: tests/infra/test_00_connections.py

## 2026-12-14T02:25:27Z · 0-integrator · 00 · check failed
Symptom: exit 1; FAILED tests/infra/test_00_connections.py::test_judge_model_replies - Asserti...
Root cause: the judge model (gemini-flash-latest, free plan) did not answer within 30 s
Rule: time a hosted model a few times before spending a formal check attempt on it
Enforced by: not yet

## 2026-12-14T02:38:42Z · 0-integrator · 00 · review failed
Symptom: a failing test prints the key (secret is a traceback argument); BRAIN_MODEL/JUDGE_MODEL env overrides let the test pass without the approved models
Root cause: the key was passed as a function argument, which pytest prints on failure; the approved model ids were only defaults that .env could override
Rule: pass a key's name, not its value, into any function that can fail; a check hard-codes the models it proves
Enforced by: tests/infra/test_00_connections.py

## 2026-12-16T21:58:47Z · 0-integrator · 04 · review failed
Symptom: lock_problems reads TEST-CHANGE headings from the merge commit itself, so a branch can self-approve a lock rewrite in the same merge; and integrity.py copy_repo copies .env into mutant temp folders (both need changes to locked files)
Root cause: the check read TEST-CHANGE headings from the merge commit itself, so a branch could approve its own lock rewrite inside the merge; approved_change() also returns the oldest heading for a path; and integrity.py copy_repo copies the whole .env, LIVE keys included, into every mutant temp folder.
Rule: read a merge's TEST-CHANGE allowance from the first parent (main before the merge) and use the newest heading for that path; mutant copies get only data-mode settings and TEST/SIM keys, never LIVE keys or the live DATABASE_URL line.
Enforced by: not yet (tests/integration/test_04_merge.py needs a TEST-CHANGE decision from JM; the .env filter and newest-heading unlock are approved in DECISIONS.md 2026-12-16 for scripts/integrity.py)

## 2026-12-16 · 0-integrator · parallel sessions · wait loop that matches itself
Symptom: three sessions waited an hour for check 04 that had already ended; the pgrep wait loop never exited
Root cause: `pgrep -f 'tests/integration/test_04_merge.py'` matches the loop's own shell command line
Rule: wait with scripts/wait-quiet.sh, or write the pattern as '[t]ests/...' so it cannot match itself
Enforced by: scripts/wait-quiet.sh, CLAUDE.md "Commits"

## 2026-12-16 · 0-integrator · merges · committed main's lock left stale after a merge
Symptom: every track's git merge main failed make audit on scripts/integrity.py until 0-integrator re-locked
Root cause: unlock wrote the fixed lock only in the working tree; the merge commit left the old sha in committed main
Rule: after merging a branch that changes a locked file, run integrity.py relock and commit the lock file at once
Enforced by: CLAUDE.md "Commits"; integrity.py relock (TEST-CHANGE 2026-12-16)

## 2026-12-17T06:05:48Z · 0-integrator · 04 · check failed
Symptom: test_make_verify_passes_on_main_including_audit_main: make verify gave 1390 passed, 3 errors in 13:59
Root cause: tracks ran their own verifies while 04's inner make verify ran; shared fake DBs raced and three tests errored at setup/teardown (not a code defect; all 1390 others passed)
Rule: run progress.py check 04 only when the queue is quiet and no track is running a verify; rerun after the queued draft merges, and ask tracks to run scripts/wait-quiet.sh before any full make verify
Enforced by: scripts/wait-quiet.sh; CLAUDE.md "Commits" (wait-quiet before make verify)

## 2026-12-17T06:10:00Z · 0-integrator · merges · committed while a merge-queue merge was mid-hook
Symptom: a plain lesson commit (530af8e) swallowed the staged J2 draft files of an in-flight git merge --no-ff, making a non-merge commit with draft files on main
Root cause: ran git add + git commit while merge-queue.sh had a merge waiting in its pre-merge hook (index held the staged merge tree); git merge was killed and main reset --soft to cca203a to repair
Rule: never run git add/commit on main while merge-queue.sh or a git merge --no-ff is running; wait for the queue to finish or stop it first; commit only when no merge is in progress
Enforced by: check `ps` / `.git/MERGE_HEAD` or queue output before committing on main; merge-queue is the only writer on main during a queue run

## 2026-12-17T06:16:45Z · 0-integrator · 07 · mutant survived
Symptom: check still passes with the code broken
Root cause: tests/integration/mutants/07.sh appended its replay wrapper after the `if __name__ == "__main__": main()` block of voice/testing/replay_call.py; the CLI ran main() with the original replay before the wrapper was defined, so the mutation never took effect
Rule: a mutant that wraps a function in a module with a __main__ block must insert the wrapper BEFORE that block (or replace the code in place); after any mutant change re-run integrity.py mutate <ID> and confirm red
Enforced by: TEST-CHANGE 2026-12-17 (JM delegated 2026-12-16 night), mutant 07 fixed and relocked; mutate 07 red

## 2026-12-17T06:18:49Z · 0-integrator · 08 · check failed
Symptom: exit 1; journey conftest doctor failed: CHECK-RESULT: assertions=4 failed=2 (app data_mode matches failed)
Root cause: the 05 live check (scripts/demo.sh in DATA_MODE=live) had left a live-mode dashboard running on port 8000 from an old sha (839de20); journey conftest doctor expects a fresh fake-mode app at HEAD
Rule: after any live check or demo.sh run, stop the dashboard it started (port 8000 must be free before journey checks); doctor/health on 8000 tells mode and sha
Enforced by: killed the stale server; re-run progress.py check 08; verify port 8000 free before journey checks

## 2026-12-17T06:19:29Z · 0-integrator · 08 · check failed
Symptom: exit 1; journey conftest doctor failed: CHECK-RESULT: assertions=4 failed=3 (no app answering on port 8000)
Root cause: journey checks expect a fresh fake-mode app started from main HEAD; after killing the stale live server nothing was listening on 8000 (make verify-journeys runs serve-restart first, progress.py check does not)
Rule: before progress.py check for a journey milestone, run `scripts/serve.sh --restart` on main and confirm /health shows HEAD + fake
Enforced by: ran serve.sh --restart; /health ok at ef7a3f7 fake; re-run check 08

## 2026-12-17T06:20:23Z · 0-integrator · 08 · check failed
Symptom: exit 1; test_success: "an alert's call link opens that call's page" failed
Root cause: the J2 draft test asserted "Charlie," on call c405, but the seed gives c405 and alert e003 to resident a004 (Delta); the test was wrong, the app was right
Rule: when a journey draft fails on seeded names, check db/seed and the DB row before touching product code; a wrong draft test needs a TEST-CHANGE (delegated 2026-12-16 night) with a one-word, stricter fix
Enforced by: TEST-CHANGE 2026-12-17 for tests/journeys/test_j2_dashboard.py (Charlie -> Delta), relocked; re-run check 08

## 2026-12-17T06:22:05Z · 0-integrator · 09 · check failed
Symptom: test_success "the previewed email holds 0 banned words" failed; test_hold save(8) with 7 checks
Root cause: the J3 draft checked banned words over the whole preview including the locked signoff "not medical information." (locked C4 strips that phrase first), and test_hold called save(8) while recording only 7 checks
Rule: a draft journey test must follow the locked rules it overlaps (mirror C4's signoff strip); save(N) must equal the record count; fix wrong drafts by TEST-CHANGE add-only/stricter, never by dropping the locked count
Enforced by: TEST-CHANGE 2026-12-17 for tests/journeys/test_j3_family_update.py (strip signoff phrase; add mode-banner check as 8th), relocked; re-run check 09

## 2026-12-17T06:23:36Z · 0-integrator · 09 · check failed
Symptom: test_success: 9 checks recorded, fewer than the locked 10
Root cause: same draft defect in test_success: it records 9 checks then calls save(10); the draft's save counts were one higher than its record calls on both success and hold
Rule: when fixing a draft's save(N) mismatch, count every record call first and add a meaningful assertion to reach N; never lower N
Enforced by: TEST-CHANGE 2026-12-17 (mode-banner check added as test_success's 10th), relocked; re-run check 09

## 2026-12-17T06:26:30Z · 0-integrator · 09 · review failed
Symptom: journey hits app on 8000 started from main, not the tree; in mutate's temp copy doctor --expect-sha HEAD fails before tests, so mutant red is vacuous; fix conftest to start app from the tree on a free port
Root cause: tests/journeys/conftest.py checked doctor against the PORT app (main's, or nothing) instead of starting an app from the tree; J1's own test already did it right, J2-J5 relied on the conftest
Rule: a journey check must start the app from the tree under test on a free port (like test_j1_call._start_app); a mutant that is red only because doctor failed proves nothing
Enforced by: TEST-CHANGE 2026-12-17 for tests/journeys/conftest.py (start app from tree on free port, stop at exit), relocked; re-run mutate and checks 08, 09; re-review 08 and 09

## 2026-12-17T07:08:38Z · 0-integrator · 04 · check failed
Symptom: test_make_verify_passes_on_main failed (again while a track verify ran its contract tests on the shared fake DBs) and test_make_prove_red_turns_every_mutant_red failed: "prove-red: 10 did not turn red" (0-integrator.10).
Root cause: 10 (J4) is locked red on main before its code has landed (C-dash surfaces, B-sim scoring/flags.py, A-voice voice/notifier.py), so its mutant cannot be proven red; and full make verify on main raced a4-finish's own verify on the shared fake DBs.
Rule: do not run the 04 check while any locked milestone on main is still red; land the track code and pass 10/11 first. Full make verify on main only when no track verify is running (wait-quiet before, and tracks must wait-quiet too).
Enforced by: re-run 04 after 10 and 11 pass on main, with wait-quiet and no track verify running

## 2026-12-17T16:45:47Z · 0-integrator · 04 · check failed
Symptom: test_make_verify_passes_on_main failed: 1439 passed, 8 errors in 856s; prove-red passed (all mutants red, B4 included).
Root cause: B-sim ran pytest tests/scoring/test_b4_gates.py against companion_fake_b at 08:18, overlapping main's make verify (08:05-08:20); contract tests reset all four fake DBs, so the shared fake DBs raced.
Rule: no session runs any DB-touching pytest, seed, merge or hook-gate on any fake DB while main's 04 verify or any full make verify runs; 0-integrator announces the window and tracks hold until 'go'.
Enforced by: 0-integrator messages tracks to hold before starting 04; re-run 04 on quiet main

## 2026-12-17T17:26:13Z · 0-integrator · 04 · check failed
Symptom: test_make_verify_passes_on_main failed: 1439 passed, 8 errors in make verify on quiet main (same 8 as the 16:45 run, so not a race); make: *** [verify] Error 1
Root cause: the locked voice tests test_a5_guardrails.py, test_a5_notifier.py and test_a6_director.py hardcoded `DATA_MODE=fake db=companion_fake_a rows: ` in their conn fixtures; main's make verify runs with FAKE_DB=companion_fake_0, so setup failed for 8 tests on correct code (contract says fake uses this session's own FAKE_DB)
Rule: a locked test must never hardcode another session's FAKE_DB; check the guard line against os.environ['FAKE_DB']; and when a verify fails, check first whether it fails on quiet main before blaming a race
Enforced by: TEST-CHANGE 2026-12-17 (627b47e), A-voice fixed and merged f6a7572 (19 passed under both fake_a and fake_0); re-run 04 on quiet main

## 2026-12-17T17:33:00Z · 0-integrator · progress state clobbered by a running check
Symptom: after review 05 and 08 printed DONE, the progress json showed them back in reviewing with the old review records (05 None, 08 the 06:22 pass).
Root cause: progress.py check 04 (started 08:05) held its own in-memory state from before the reviews and saved it whole when the check failed at 08:45, overwriting the later review saves.
Rule: never run progress.py review/now/lock/beat while a progress.py check is running in the same session; wait for the check to exit, then re-apply and verify the json.
Enforced by: re-recorded review 05 and 08 after the check exited; check the json after any concurrent progress.py command

## 2026-12-17T20:04:34Z · 0-integrator · 06 · review failed
Symptom: 06 review FAIL (2026-12-17): the check sets os.environ DATA_MODE=live at module import; pytest imports it during collection in make verify, so the whole verify runs in live mode (seed --reset refuses, dashboard tests get LIVE banner). Must set live mode only inside its own tests. Fixing under TEST-CHANGE.
Root cause: the draft 06 check set DATA_MODE=live at module level; pytest imports every collected module, so the setting leaked into the whole make verify process (and the draft was written in a worktree that never ran make verify with it)
Rule: a test that needs another data mode sets it inside its own tests only (monkeypatch fixture), never at module import; run make verify with a new check file in the tree before locking or reviewing it
Enforced by: TEST-CHANGE 2026-12-17 for tests/integration/test_06_live_skeleton.py (autouse monkeypatch fixture), relocked with 06; re-run check 06, make verify, re-review

## 2026-12-18T00:18:00Z · 0-integrator · merge commit swallowed by a concurrent commit on main
Symptom: merge-queue track-a-voice and track-c-dash both ended "FAILED hook verify; aborted" with `fatal: update_ref failed for ref 'HEAD' ... is at <my commit> but expected <old head>`; my docs commits 8f6c53f and 7db21ff each contained the track's staged files (8 and 5 files).
Root cause: I committed on main while merge-queue's `git merge --no-ff` was inside its hook-gate (changes staged in the index); my commit took the staged index and moved HEAD, so the merge's own commit could not update the ref and aborted. Content landed on main as a regular commit (tree identical, hook-gate passed on it), but no --no-ff merge commit.
Rule: never run git add/commit on main while a merge-queue, hook-gate or git merge is running; do doc edits in the working tree and commit only after the merge-queue has exited (its "all done" or "FAILED" line).
Enforced by: waiting for the merge-queue task notification before any commit on main; check `pgrep -fl "merge-queue|hook-gate"` first

## 2026-12-18T03:05:00Z · 0-integrator · hook-gate failed on my own verify log inside the repo
Symptom: merge-queue track-c-dash aborted: the secrets scan test test_this_folder_holds_no_key failed, "logs/verify-final.log:1781-1782: looks like a Deepgram token" — two pytest PASSED lines for parametrized tests in the sentinel gaps file whose ids carry a fake token string.
Root cause: I redirected `make verify` output into logs/verify-final.log. logs/ is gitignored but secrets_scan.py scans the folder, not only git-tracked files, so any fake key shape printed in a test id in my log fails the gate.
Rule: write verify/check logs outside the repo (/tmp), never into logs/ or anywhere under the repo root, and move any old log out before a hook-gate or audit run.
Enforced by: logs moved to /tmp; the retry of merge-queue track-c-dash passed hook-gate (merged bc7a56b).

## 2026-12-18T23:50:00Z · 0-integrator · dashboard layout broke and unit tests stayed green
Symptom: the redesigned Story page (live :8013/app) showed the right column squeezed into
slivers with the Clinician flag card dropped to the bottom-left; the redesign session's 15 files,
119 vitest tests passed on that build, and my API checks passed too. JM saw it first.
Root cause: jsdom unit tests and JSON API checks cannot see layout; I verified the data path
and the bundle strings, not the rendered pixels, and called it verified.
Rule: after any UI change or rebuild run scripts/check_dashboard_ui.py (1280 + 1570 px: overflow,
squeezed cards, console errors, screenshots) and look at the PNGs; green unit tests never count.
Enforced by: .claude/skills/verify/SKILL.md step 2 (page or layout) + scripts/check_dashboard_ui.py;
evidence in logs/evidence/demo-dashboard-2026-12-18/ui-check/

## 2026-12-19T02:40:00Z · 0-integrator · the companion called the resident "Howard" in the third person
- What happened: after the Nora → Howard rename, live calls from 17:21 local had the brain say
  "how Howard's knee and hips have been bothering him" and "Howard is someone I've been told
  about". The resident asked "who is Howard?". Post-call raised wrong_memory and guardrail_fail
  alerts on Howard Cohort.
- Why: voice/brief.py rendered "About Howard: Knee and hips have been hurting." The prompt is
  all "her/she" and Howard is a male name, so the brain resolved "Howard" as another person in
  her life. Before the rename "About Nora:" matched "her" and was read as the resident.
- Fix: the facts line now reads `About {name}: her own facts (that's her on this call — say
  "you"): ...` (keeps the locked A9 "About {name}:" prefix; brief still under 600 chars with
  the intention line).
- Lesson: renaming a resident is not a string replace. After any rename, render the real brief
  and read it as the brain would; "About {name}:" is ambiguous unless it says the name is her.
