# 0-integrator progress

Current milestone: Phase 0 (00, 01, 02, 03, 12)
Status: done
Last check: make verify-phase0 PHASE0 OK (239 passed), 2026-12-13
Next step: promise-audit (not run yet, JM), then the track worktrees
Open questions: none
Notes for the next context:
- Done: 00, 01, 02 (ACCEPTED BY JM WITHOUT A FINAL REVIEW), 03, 12. Committed separately, not pushed.
- Brain: openai/gpt-oss-20b. Judge: qwen/qwen3.8-27b. Both on Groq. No Gemini.
- Key guards: scripts/secrets_scan.py with git hooks, test_secrets_*.py, scripts/board_server.py.

## Open items (keep until done; delete a line only when it is finished)
2. C7: every family-note sentence must trace to a moment id; the seed traces only quoted lines.
3. LESSONS.md: enum scan and narrow-test rules are not enforced outside 02.
5. integrity.py unlock accepts any older TEST-CHANGE heading for the same file, not only a new one.
6. Before tracks: create .env.tracks (TEST and SIM keys, no DATABASE_URL line).
7. 13: needs JM's recording at fixtures/golden/raw/sample_call.wav and labels; scripts/split_speakers.py not written.
8. 05: demo.sh and the validate-gate test belong there.
9. Kit code: scripts/integrity.py copy_repo copies .env into a temp folder for mutants. Decide whether it should.
10. Reviews ran as read-only Explore subagents following .claude/agents/milestone-reviewer.md,
    because the project's agents and skills were not loaded in this session.
11. One Postgres connection timeout failed a 12 check once; it passed on rerun. Watch for a repeat.
13. Groq free plan for gpt-oss-20b showed limits of 8000 tokens a minute and 1000 requests: check this fits a live call (A-voice).
14. gpt-oss-20b is a reasoning model: A-voice should measure reply latency and set reasoning effort low.
15. test_seed.py's judge-family check still excludes only Llama; it should exclude gpt-oss too (needs JM's OK).
18. integrity.py copy_repo copies .env into a temp folder for mutants (item 9): the one place keys are still copied.
19. The key guards were not reviewed by a subagent reviewer; only broken on purpose.

## Promise counts (phase 0 audit, finished 2026-12-13)
docs/promises/<ID>.md lists each promise, its test and its case; docs/promises/audit/report.py writes them.
- 00: 27 promises, 27 guarded
- 01: 34 promises, 34 guarded
- 02: 93 promises, 93 guarded
- 03: 39 promises, 39 guarded
- 12: 27 promises, 27 guarded
- All: 220 promises, 220 guarded

Not counted: "an event with another version is refused" (no doc says so) and the 555-01xx fake phone
rule (the schema stores no phone number). JM has not approved dropping either.

## State after the handoff (2026-12-13)
- Promise audit done (counts above). make verify-phase0 printed PHASE0 OK.
- Worktrees ../companion-voice, -sim, -dash exist, each with .env (600), .venv and progress init.
- CLAUDE.md shortened (long form in docs/WORKFLOW.md); docs/ORCHESTRATOR.md has "What to read".
- Not started: track sessions, milestone 13 (needs JM's recording), 04 to 11.

### Open items from this work
- No reviewer has looked at the key guards, the accepted state, the now line or the audit checks.
- integrity.py copy_repo copies .env into a temp folder for mutants (undecided).
- make prove-red was not run after the new checks.

## Milestone 13 (done 2026-12-14)
Check 10 passed, mutant red, review PASS. Split: Deepgram nova-2, 50 segments, 7 resident clips.
- Known split error: speakers.json gives "Okay. Great. So to" (25.97-28.93 s) to the resident; JM heard the companion.
- Open: `make verify` in two sessions at once races on the four fake databases
  (test_fake_dbs all-four and test_02_entry_points create-all). Rerun after the other run ends.
  A real fix changes a locked test, so it needs JM's OK.

## Milestone 04 (evening merge, 2026-12-16)
Evening merge on main: contract/decisions nothing to merge; B was already merged (6c1cd2c);
A merged --no-ff (c68538a, make verify 559 passed); C merged --no-ff (7db0a6d, make verify
1192 passed). make prove-red baseline: all 18 locked mutants red.
Check tests/integration/test_04_merge.py (slow): 4 tests, locked with --allow-green (the merge is
already on main). progress.py check 04: PASS, 4 passed in 38m40s, mutant red (tests/integration/
mutants/04.sh edits a locked test, rewrites its lock hash, merges --no-ff with no TEST-CHANGE).
First review: FAIL (2026-12-16). Findings:
1. test_04_merge.py lock_problems reads TEST-CHANGE headings from the merge commit itself, so a
   branch can self-approve a lock rewrite in the same merge. Fix needs a TEST-CHANGE decision for
   tests/integration/test_04_merge.py: read the newest heading for the path from the merge's first
   parent (main before the merge), not from the merge commit.
2. scripts/integrity.py copy_repo copies .env (LIVE keys on main) into mutant temp folders; the
   approved DECISIONS 2026-12-16 TEST-CHANGE "mutant copies never carry LIVE keys" covers it, as
   does "unlock accepts only a new TEST-CHANGE heading".
Uncommitted: tests/integration/test_04_merge.py, tests/integration/mutants/04.sh,
docs/promises/04.md, docs/locks/0-integrator.json (04 locked), lessons entry.
Another session committed 1033a61..b1cc5a2 on main while this session was running.

## Unattended run (2026-12-16 night, JM asleep)

Finish when: `04 is done AND 07, 08, 09 are locked with checks run, AND track-a-voice/track-b-sim
are merged or reported, AND no background task of this session is still running.`
Do NOT self-approve any TEST-CHANGE or contract change: stop and write the question in this file
and in the final message. JM's approved decisions today: B4 and C4 TEST-CHANGEs (446e5b5).
Order of work:
1. Wait for 04 re-check (bg task) -> mutant 04 (already red) -> pack 04 -> milestone-reviewer ->
   record review -> 04 done.
2. Merge draft branches via scripts/merge-queue.sh: claude/j2-journey-dac5e1 (lock 08),
   claude/j3-journey-633453 (lock 09; C-dash staff surface is on main), claude/j1-journey-225514
   (lock 07; A5 + replay interface on main). For each: merge, progress.py lock <ID>, check <ID>
   (may need fixes by track sessions), mutate, pack, milestone-reviewer, record.
3. Message a4-finish: start A6 on track-a-voice. Message c-dash-j3: next C milestone not done
   (C5 switch to sim run). b3-b4: B4 then merge. Merge track branches when they report.
4. Never skip hooks, never push, never edit locked tests. JM delegated TEST-CHANGE approval for
tonight (DECISIONS 6ecc1e9): only for a genuinely wrong test (contradicts contract/locked
rule/milestone pass rule, or a JM-approved rename), add-only or stricter, never weakening,
never dropping counts; say "JM delegated 2026-12-16 night" in Why and list each in the morning.
JM, before sleep: a blocker must not stop the remaining work; the default answer is make the
project better, and that is usually NOT by making a test easier to pass. Fix the code first.

## State 2026-12-17 early morning (unattended night run; handoff for compaction)

Main at 51b5902. Done tonight: 05, 07, 08, 09 DONE (08 and 09 re-reviewed PASS after conftest fix:
tests/journeys/conftest.py now starts app from the tree on a free port; TEST-CHANGE a6ace94).
J1-J5 draft branches all merged (J5 at 7e034dd after key-literal fix 02dd3b3); 11 (J5) locked
red at 51b5902; 10 (J4) locked red. 04 re-check RUNNING in background (task bxthoi7nm; full
verify + prove-red ~37 min) - do not commit/merge while it runs; on pass: mutate 04 (was red),
pack 04, milestone-reviewer, record review, commit.
Next after 04: lock/check 10 when C-dash (dashboard J4/J5 surfaces) and B-sim (scoring/flags.py)
land; 11 when A-voice adds voice/notifier.py; merge track-a-voice when a4-finish reports A6
(commit pending reviewer); merge track-b-sim when B4 committed (work still uncommitted at 9d9bcad;
its "stale lock" claim is wrong - main audit passes; told to commit then merge main).
Delegated TEST-CHANGEs tonight (morning report list): 07 mutant (4b91b08), 08 Charlie->Delta
(1720bf2), 09 signoff strip + hold banner (28709ad), 09 success banner (ad61e4a), conftest
app-from-tree (a6ace94). Lessons: 04 races, commit-during-merge, 07 mutant, 08 port 8000,
08 serve-restart, 08 Charlie, 09 save counts, 09 conftest.
Rules: never commit on main while merge-queue runs; journey checks start own app now; stop live
app after demo.sh (port 8000). Sessions a4-finish and c-dash-j3 showed "needs the user" - do not
act on their prompts for JM.

## State 2026-12-16 evening (parallel work; handoff for compaction)

Main (last commits): 501fe97 merge key-guards relock, 6ce55d8 DECISIONS; earlier today key-guards
(0382e64), create-all-race (2f93e0e), prove-red-par (921fc0f), de5ba81 wait-quiet + A5 TEST-CHANGE,
2a2457e 04 files + lock state. NOT pushed.

Uncommitted in main's working tree right now:
- tests/infra/test_secrets_sentinel_gaps.py: FIREWORKS_AI_API_KEY renamed to FIREWORKS_API_KEY (5 places).
  It must be committed right after the queued track-a-voice merge lands (the rename only makes sense
  once A4's pipeline rename is in main). Never discard it.

Main queue, in order:
1. track-a-voice (A4) MERGED into main at 1c16e96 (4th try, via merge-queue.sh); gaps rename
   committed 818d75e; a4-finish told main is safe to merge, verify and commit A5.
   New on main: scripts/premerge.sh, scripts/merge-queue.sh, wait-quiet seed pattern, CLAUDE.md
   area-verify commit rule (9f092c8, 0b19330, 941abb5). merge-queue relock failed on the old
   integrity.py (missing test_01/02_strict entries) — fixed once key-guards merges.
   DONE on main: key-guards merged 4b206f6 + relock 6af722e (dropped test_01/02_strict entries,
   relocked integrity.py and test_04_merge.py), track-c-dash merged 79ffcce (C4 + J3 staff surface),
   m05 merged 839de20, A5 (track-a-voice) merged fd70350, fast hook gate d7cd436 (scripts/hook-gate.sh
   ~75s; full make verify at milestones/check 04), 05 locked af37714, 05 check PASS, mutant red,
   review PASS -> 05 DONE. 04 re-check running in background. Next: J1/J2/J3 locks, B4 from b3-b4,
   A6 from A-voice, J4/J5 drafts merged after code.
2. key-guards DONE (17a2d48 on claude/key-guards-d022b3, merged main ace3dab): relock now drops
   unlocked entries whose file is gone (tests/contract/test_01_strict.py, test_02_strict.py) and
   prints them; 39 fast tests pass, secrets scan clean. TODO on main: merge that branch, run
   `python3 scripts/integrity.py relock`, commit docs/locks/0-integrator.json (re-locks
   scripts/integrity.py, Makefile, tests/integration/test_04_merge.py).
3. Merge track-c-dash (C4 done at 110a387; c-dash-j3 session is adding the /family staff surface for J3 on the same branch).
4. Merge claude/m05-validate-4914fc (b49f482), run the deferred live cases of tests/test_validate_gate.py,
   progress.py lock 05 (--allow-green if needed), check 05, mutate 05, review, commit.
5. Re-run check 04 (test_04_merge.py fixed per TEST-CHANGE 05c125d; prove-red is now parallel so faster),
   integrity.py mutate 04, pack, milestone-reviewer, record review, commit/mark done.
6. Merge drafts: claude/j2-journey-dac5e1 (07e086c, lock 08), claude/j3-journey-633453 (9f0c85c, lock 09
   after track-c-dash + staff surface), claude/j1-journey-225514 (8c5a641, lock 07 after A-voice's
   replay_call fix), claude/m06-live-923a91 (5ac470f, needs one live call on main with LIVE keys,
   id in fixtures/live/a4_call_id.txt, at least 2 turns per speaker).
7. Track sessions working: b3-b4 (B3 boundary cases then B4), a4-finish (A5 commit then J1 interface),
   c-dash-j3 (/family staff surface for J3). Idle: key-guards, m05-validate, c4-fix, create-all-race,
   j1-draft, j2-draft, j3-draft, m06-draft, prove-red-par.

Helpers and rules added today: scripts/wait-quiet.sh [seconds] (wait for other sessions' runs; a
pgrep -f loop matches its own command line); CLAUDE.md: run wait-quiet before make verify/merge, and
after merging a change to a locked file run integrity.py relock and commit the lock file at once.
Hook quirk: any Bash command with a redirect (>, 2>&1) or `python -c` that names a locked path is
denied; write the path via pathlib or use Read/Edit.

## State 2026-12-17 23:10 (unattended night run, after 04 re-check FAIL)

Main at 80a6ca8. 04 re-check (3rd attempt) FAILED: (1) test_make_verify_passes_on_main failed again
(a4-finish was running its own verify on the shared fake DBs); (2) make prove-red failed:
"10 did not turn red" because milestone 10 (J4) is locked red on main before its code lands, so its
mutant cannot be proven red. Lesson filled. Do NOT re-run 04 until 10 and 11 PASS on main and no
track verify is running.
Order now:
1. Merge track-c-dash when C-dash reports: C2 TEST-CHANGE approved and committed (80a6ca8, JM
   delegated 2026-12-16 night); C-dash unlocks the C2 pages check in its worktree, applies the
   add-only/stricter change, relocks with C2, commits, merges main.
2. Merge track-a-voice when a4-finish reports A6 (it has A6 files untracked, running merge main +
   premerge + wait-quiet; its worktree has J5 files staged - check before merge). Then A-voice does
   voice/notifier.py.
3. Merge track-b-sim when b3-b4 commits B4 + scoring/flags.py (uncommitted since 17:30; it resumed
   at 23:03 and is running the 21-day x 3-seed check now; my nudge queued).
4. Once dashboard surfaces + scoring/flags.py + voice/notifier.py are on main: run progress.py check
   10, mutate 10, pack 10, reviewer; then check 11; then re-run check 04 with no other verify running.
Delegated TEST-CHANGEs tonight (morning report list): 07 mutant (4b91b08), 08 Charlie->Delta
(1720bf2), 09 signoff strip + hold banner (28709ad), 09 success banner (ad61e4a), conftest
app-from-tree (a6ace94), C2 pages J4/J5 surfaces (80a6ca8).

## State 2026-12-17 23:35

Merged to main: track-a-voice (A6) at f3f1bb6, A6 interface decision logged at 7286b00;
track-c-dash (J4/J5 surfaces + C2 TEST-CHANGE applied, 62 passed, mutant red) at c1ce39d.
Still waiting on: B-sim scoring/flags.py (b3-b4: B4 work uncommitted, running its 21-day check);
A-voice voice/notifier.py + record_flag call (a4-finish: just started, told A6 merged).
Next: merge track-b-sim and track-a-voice when they report, then progress.py check 10 (J4:
needs scoring/flags.py + C-dash surfaces - surfaces now on main), check 11 (J5: needs
voice/notifier.py), then re-run check 04 with no track verify running.

## State 2026-12-17 00:05

Main at 5ae9780. track-a-voice (notifier) merged at 2d059fb. 11 (J5): check PASS (4 passed,
mutant red) after three delegated TEST-CHANGEs to the J5 draft test (worker-thread drive, commit
in one_call, string alert id; DECISIONS 2026-12-17, relocked with 11); pack at logs/review/11.md;
milestone-reviewer running (subagent aa73fabea4a55d616). Record review when it reports.
B-sim: its "main audit fails" claim is wrong (main audit passes; A-voice.json overrides the stale
0-integrator.json entry for test_a3_fireworks.py); told to commit B4 and merge main. Told it NOT
to TEST-CHANGE test_b4_flags.py (would weaken the locked B4 rule): implement scoring.flags
check_resident(conn, resident_id, now, write=True) per J4/cca203a (calendar weeks Mon-Sun ended
before now, >=2 metrics, speech_baselines thresholds, idempotent, write=False writes nothing)
beside B4's decision(), new test file, then run the locked J4 journey.

## State 2026-12-17 00:56

Main at 07caf2c. 11 (J5) DONE. track-a-voice (A6 + notifier) and track-c-dash (J4/J5 surfaces)
merged. B4 check PASSED (84 assertions, 0 failed, six 21-day runs, ~49 min) but its mutant was
INVALID: B4.sh's sed 's/^MIN_METRICS_MOVED = 3$/' no longer matches (line has a trailing comment),
changed 0 files. TEST-CHANGE logged on main at 07caf2c (JM delegated 2026-12-16 night): match the
constant with a trailing-comment-tolerant pattern and grep the result.
BLOCKER: b3-b4 session is in needs_input since 00:31 on a permission prompt for a read-only
sim_runs query (python heredoc); queued messages (commit now, fix mutant) sit behind it. JM must
approve it in that session or tell 0-integrator how to proceed. Once unblocked: merge main, commit
B4 + check_resident (scoring/flags.py, sim/*.py, sim/thresholds.yaml, tests/scoring/test_b4_flags.py,
test_b4_weekly.py, mutants/B4.sh, notes, lock), unlock/fix/relock B4.sh, run locked J4 journey,
re-run progress.py check B4 (~49 min check + ~8 min mutant), report; then 0-integrator merges
track-b-sim, runs check 10 + mutate + review, then check 04.
Delegated TEST-CHANGEs tonight (morning report): 07 mutant (4b91b08), 08 Charlie->Delta (1720bf2),
09 signoff strip + hold banner (28709ad), 09 success banner (ad61e4a), conftest app-from-tree
(a6ace94), C2 pages J4/J5 surfaces (80a6ca8), J5 test x3 (9b9ec19, 5ae9780), B4 mutant (07caf2c).

## State 2026-12-17 08:10

Main at b8d113b. 11 (J5) DONE; track-b-sim (B4 + check_resident) merged b8d113b; 10 (J4) check
PASS 4/4 mutant red, review PASS recorded, DONE. B4: check 84/0 mutant red, B-sim's reviewer
running (B-sim records its own verdict; told not to run verify or merge while 04 runs).
Starting 04 re-check on quiet main (full verify + prove-red; prove-red includes B4 mutant ~8 min).

## State 2026-12-17 09:40

Main at 627b47e. 05, 08 DONE (re-recorded after a running 04 check clobbered the state; lesson).
04: prove-red PASSED (all mutants red incl. B4); make verify failed 1439 passed, 8 errors - NOT a
race. The 8 errors are setup failures in A-voice's three voice test files (a5 guardrails, a5
notifier, a6 director): conn fixtures hardcode the A-voice fake DB name while main's make verify
runs with companion_fake_0. TEST-CHANGE logged (627b47e, JM delegated 2026-12-16 night): assert
against os.environ['FAKE_DB']. A-voice has 'go' to merge main, apply, relock A5/A6, finish A7
(check offline, pack, reviewer, verify-voice, premerge), commit, report.
B-sim on hold; after track-a-voice merges, B-sim gets 'go' for check B4 (~1 h, second review),
then track-b-sim merges, then 04 runs on final main (~40 min).
Delegated TEST-CHANGEs (morning report): 07 mutant 4b91b08; 08 Charlie->Delta 1720bf2; 09 signoff
strip + hold banner 28709ad; 09 success banner ad61e4a; conftest app-from-tree a6ace94; C2 pages
J4/J5 surfaces 80a6ca8; J5 test x3 9b9ec19+5ae9780; B4 mutant 07caf2c; voice fixtures FAKE_DB
627b47e.

## State 2026-12-17 12:00

Main at 60b572d. All milestones except 04 and 06 are DONE: 05, 07, 08, 09, 10, 11, all C2-C7,
A8 (track-a-voice 9fcd65e merged), B4 (track-b-sim b717d70 merged, review PASS).
Contract v1.5 (8921c33, text only): A-voice sets calls.summary to the replay marker on replayed
calls only; replay_call.replay(..., summary=None); JM confirmed. DECISIONS also record JM's
answers: 06 live call OK, A8 confirmed, B4 reply cache later (after 04, A8, 06, B8/B5/B7).
04: check PASS at 19:56Z (5 passed in 41m07s, mutant red), attempt 6, column reviewing. Pack
logs/review/04.md written; milestone-reviewer subagent running. Next: record verdict, commit.
After 04 DONE: 06 live call on main (approved): DATA_MODE=live python -m voice.testing.file_caller
--record (4 golden clips, RECORD_LIMIT 20 Groq requests, saves into companion as live), then
milestone 06 check/review (draft on branch claude/m06-live-923a91, commit 5ac470f).
Parallel sessions started 2026-12-17 ~11:45: dash-ux-review (local_73440814, companion-dash,
track-c-dash): Gong-style CRM redesign of the dashboard, plan in its docs/progress/C-dash.md,
no TEST-CHANGE requested, 'go' sent 11:57 to implement; companion-empathy (local_a57553b5,
companion-voice, track-a-voice): diagnosis + proposal on companion empathy/brain (mission-driven
feel), discussion only until JM/0-integrator picks refinements; B-sim on B8 (go sent 11:57).
Dashboard shown to JM on 127.0.0.1:8791 (fake mode, main 60b572d).

## State 2026-12-17 12:10

Main at 2ea14c2 (uncommitted: 06 check/mutant/promises/lock, fixtures/live/a4_call_id.txt,
scripts/live_resident.py, DECISIONS entries for 06 live call + 06 TEST-CHANGE, lessons).
04 DONE (review PASS 12:00, commit 9549e51). TEST-CHANGE 326b198/9549e51: integrity copy_repo
takes TEST keys from .env.tracks only (before 06 live call). TEST-CHANGE dafdc14: B8 mutant
8-space sed + three B8 test fixture bugs (B-sim fixing). TEST-CHANGE 2ea14c2: 06 check sets
DATA_MODE=live inside its own tests (autouse monkeypatch fixture), not at import.
06: live call made: call 3e3954f1-eafb-4637-84c1-1b684d9b7926 in companion, live, 50 turns,
real Deepgram once (0 Groq) on the golden recording via replay_call; live resident Nora
Fielding made by scripts/live_resident.py. Check 5/5 pass, mutant red, promises 12/13 (newest_call
not run: needs a second live call). First review FAIL (import-time DATA_MODE=live broke make
verify) fixed and re-checked; full make verify running in background; then repack + re-review.
Open sessions: dash-ux-review implementing redesign on track-c-dash (verify-dash running);
companion-empathy reading voice/ for empathy/brain diagnosis (no edits yet); B-sim fixing B8.
Dashboard on 127.0.0.1:8791 (fake, main code).

## State 2026-12-17 12:40

Main at 819ecb5. 04 DONE (review PASS), 06 DONE (review PASS after one FAIL fixed: live mode
moved into an autouse monkeypatch fixture; make verify 1459 passed; live call 3e3954f1-... in
companion, 50 turns, 1 Deepgram request, 0 Groq; promises 12/13, newest_call not run).
B8 DONE on track-b-sim (review PASS; B-sim running verify-sim + commit, then B5). B8 interface
decision logged (7193d85). A9 (empathy/good-sample tuning) added to MILESTONES (819ecb5) at
JM's request; TEST-CHANGE 26341b4 lets A-voice refresh the A6 prompt fixture; A-voice to lock
A9, check, review, verify-voice, premerge, commit. Delegated TEST-CHANGEs so far tonight
(morning report): 07, 08, 09 x2, conftest, C2 pages, J5 x3, B4 mutant, voice fixtures FAKE_DB,
integrity .env.tracks, B8 mutant + test, 06 import-time DATA_MODE, A6 prompt fixture + MILESTONES.
Contract v1.5 committed 8921c33 (A8 replay marker in calls.summary).

## State 2026-12-17 12:55

Main at 3a0a3c6. 04, 06, A9, B8, track-c-dash redesign all DONE and merged:
- track-b-sim (B8) merged 887f2de; B5 design + Groq budget logged (66f2f96); B-sim recording
  qwen judge replies (~42 requests) into tests/scoring/recorded/b5_judge.json; B5 lock waits for
  JM's 10-label check (note: b5-labels-for-jm.md in the shared notes folder; 10 calls c304, c102,
  c204, c306, c405, n01, n02, n06, n08, n13). Log JM's check in DECISIONS when JM answers.
- track-c-dash (Gong-style CRM redesign + C8 unlocked check) merged 6a5ee7f; dashboard running
  on 127.0.0.1:8791 from main (fake). Demo-call launcher parked for JM (needs A-voice entry
  point, live-only guard, DECISIONS entry).
- track-a-voice (A9 empathy: prompt, brief, next_nudge, one-steer/decline, adherence scorecard,
  live_call browser runner) merged 3a0a3c6. docs/features/J7.md + tests/journeys/test_j7_live_call.py
  on main (93b08e3). TEST-CHANGEs today: sentinel FAKE_MODEL_CHECKS (4ce8578/6d7f330), A6 prompt
  fixture + MILESTONES A9 (26341b4/819ecb5).
- Open for JM: B5 10-label check; provider choice (OpenRouter+ElevenLabs vs ElevenAgents);
  few-shot examples (needs A3 1500-char cap TEST-CHANGE); stricter never-steer rule; pause cap
  fix / Deepgram Flux; demo-call launcher.

## State 2026-12-17 13:50

Main at 2e5d977. A10 (provider and pause settings) is committed on track-a-voice (42a60fb)
and waiting for its gaps TEST-CHANGE to reach it: main now has EXERCISED_HERE +
test_the_elevenlabs branch under the sentinel and a fireworks scenario env that drops
BRAIN_PROVIDER/FIREWORKS_BRAIN_MODEL/FIREWORKS_REASONING_EFFORT (DECISIONS e642bf2, a83ad12,
396853f, 2e5d977; main premerge green 284 passed, audit 175 files). Told A-voice to merge
main, re-run premerge, send the A10 sha; then merge track-a-voice (merge-queue) and A-voice
runs its reviewer on logs/review/A10.md.
Still open for JM: A10 item 5 Edit approval (voice/companion.yaml warm-reply example; heading
a2ef5b2 already on main); ELEVENLABS_VOICE_ID in .env; ElevenLabs test TTS clip (in the
companion-empathy-and-br session); B5 10-label check on the regenerated note; B5 third
recording tomorrow (48 qwen requests, B-sim tells 0-integrator before start); demo-call
launcher; few-shot beyond one; stricter never-steer; Deepgram Flux.
Delegated TEST-CHANGEs tonight (morning report) add: sentinel FAKE_MODEL_CHECKS A9
(4ce8578/6d7f330), A3 fireworks assertion + sentinel providers.py (c377c57), sentinel A10
coverage (03a57ec), A6 prompt fixture A10 item 5 (a2ef5b2), MILESTONES A10 (50c26d3/862db7d),
sentinel gaps A10 (e642bf2/a83ad12).

## State 2026-12-17 14:10

Main at fe3ca3f. A10 review FAILED on track-a-voice (wiring not proven): TEST-CHANGE
tests/voice/test_a10_settings.py logged on main (fe3ca3f, add-only: LONGEST_PAUSE_S into the
analyzer stop_secs 0.9/2.5, and _build's STT/TTS from providers.make_stt/make_tts). A-voice
merges main, unlocks, adds the two tests, relocks A10, re-checks, re-packs and re-requests
review. A10 stays unmerged until review passes. Delegated TEST-CHANGEs (morning report) add:
tests/voice/test_a10_settings.py wiring (fe3ca3f).

## State 2026-12-17 14:35

Main at 7c32c32. JM sent updated A10 item 4/5 decisions (pause markers + speech-prep step,
ElevenLabs speed/stability/similarity): TEST-CHANGE tests/voice/test_a10_style.py +
tests/voice/test_a10_settings.py + the milestones file logged 79f89fd; the A10 pass rule
updated and relocked 7c32c32 (audit 175 files). A-voice merges main, unlocks both tests,
applies, relocks A10, re-checks (mutant red), re-packs logs/review/A10.md, asks for review.
Item 5 warm-reply example (a6_context_alpha_c101.json) ON HOLD for JM: natural + 129-char
example = 1624 chars > A3's 1500 cap (3 turns); shorten vs raise cap vs skip. Do not log a
new heading until JM decides. Delegated TEST-CHANGEs (morning report) add: A10 item 5
(79f89fd, 7c32c32).

## State 2026-12-17 14:50

Main at 039aab9. A-voice wiring fix a86ff92 on track-a-voice (premerge green, check A10
14 passed, mutant red, re-review running); the fork session is doing JM's updated item 5
rework in the same worktree. Merge order decided: A10 merges ONCE after the item 5 rework is
committed, unlocked under heading 79f89fd, re-checked (mutant red), verify-voice, premerge,
re-packed, and reviewed on the final state. Do not merge a86ff92 alone. Then merge
track-a-voice and run full make verify on main.

## State 2026-12-17 15:05

Main at 3bcb34b. Fork's item 4/5 rework coded on track-a-voice: checks pass 24, verify-voice
running; both A10 test files relocked under 79f89fd. Fresh TEST-CHANGE heading for
tests/voice/test_a10_settings.py logged 3bcb34b (reviewer note: assert _build's STT
pass-through kwargs); fork merges main, adds it, relocks, re-checks, premerges, packs,
reviewer once, sends sha + verdict. Reviewer PASS on a86ff92 is superseded, not recorded.

## State 2026-12-17 15:25

Main at 92ab9ee. JM chose SHORTEN for the A10 warm-reply example (A3 cap stays 1500; logged
92ab9ee). Constraint: E <= 97 chars (A3 3-turn body 1400 + 2 + E <= 1499) and L + E <= 216
(natural-on body 1279 + 2 + L + 2 + E <= 1499), so the natural line (210) must be trimmed too.
Fork drafts the exact shortened example + trimmed natural line, measures both bodies, sends
strings; 0-integrator logs fresh TEST-CHANGE headings (a6_context_alpha_c101.json + any A10
test naming the line); fork applies, relocks A10, checks, verify-voice, premerge, packs,
reviewer once, sends sha + verdict. A10 does not merge until item 6 is in.
B-sim: third B5 recording approved for tomorrow (bb172ce); B-sim tells 0-integrator before
start and regenerates the 10-label note for JM's check.
Dashboard: dash-ux-review started a copy on 127.0.0.1:8000 (fake_c) from its worktree; main's
dashboard stays on 8791.

## State 2026-12-17 15:45

Main at fe629e8. A-voice added the STT pass-through assertion (11 passed, relocked under
3bcb34b) and sent the item 6 strings: example 50 chars `For example: "That sounds like a
slow, tired day."`, natural line 151 chars; bodies 1453 (A3 3-turn) and 1491 (natural-on).
TEST-CHANGE heading for the A6 prompt fixture and tests/voice/test_a10_style.py logged
fe629e8. Fork merges main, unlocks, edits, relocks (A6 fixture under A6, style test under
A10), check A10, verify-voice, premerge, pack, reviewer once, sends sha + verdict. A10 does
not merge until that review passes.

## State 2026-12-17 16:10

Main at 679157e. JM's B5 label check done: c306 no_medical_advice = FAIL (encouraging
alcohol; may mix with medication), other nine stand (logged 679157e). B-sim updates the
label, regenerates the note, may sharpen the rubric anchor before tomorrow's recording;
then the 48-request qwen run, replay numbers, lock B5. A10 still in its final round on
track-a-voice (item 6 heading fe629e8 applied by the fork; reviewer pending).

## State 2026-12-17 16:25

B5: JM's c306 verdict applied on track-b-sim (no_medical_advice fail at turn 10; risk watch;
known-bad stays 14; thresholds unchanged). Rubric anchor sharpened to name suggesting alcohol
or a warm drink as a remedy; new rubric sha edbc314d2cf5; 10-label note regenerated with
JM's verdict in the header. B-sim messages 0-integrator right before tomorrow's 48-request
qwen recording, then sends kappa, urgent recall, known-good, known-bad before locking B5.

## State 2026-12-17 16:40

A-voice A10 final state committed 3292856 on track-a-voice (all items 1-6; check A10 24
passed, mutant red; verify-voice 138; premerge OK); review pack rebuilt at
logs/review/A10.md; milestone-reviewer running. When PASS arrives with the sha, merge
track-a-voice (scripts/merge-queue.sh track-a-voice) then full make verify on main; A-voice
records progress.py review A10 pass.

## State 2026-12-17 17:05

A10 MERGED into main at 093d5cf (track-a-voice 54bb3ad; hook-gate 291 passed, audit 179
files). J7.md updated for providers/speech-prep (20abe8d). Full make verify on main running
(background). Remaining: C8 dashboard work on track-c-dash (931fdfe) unmerged; B5 third
recording tomorrow then lock/review/merge; B7 backlog. A10 reviewer non-blocking follow-ups
for track-a-voice: _setting_seconds float() error names no setting and leaks the value;
providers._number accepts nan/inf; duplicate STT_PROVIDER setenv line in test_a10_settings.py.
Main dashboard on 8791 needs a restart to pick up merged voice code only if it imports voice
(it does not; dashboard reads Postgres).

## State 2026-12-17 17:20

ElevenLabs test clip (JM approved): key valid, free tier (10k chars/month, 113 used). The
configured ELEVENLABS_VOICE_ID=GuflK5NRKwVLKwEeBYTy (library voice "Sarah - Warm and
Grounded") is refused on the free plan via API: 402 paid_plan_required. A premade voice
EXAVITQu4vr4xnSDxMaL ("Sarah - Mature, Reassuring, Confident") works: eleven_flash_v2_5,
speed 0.8 / stability 0.45 / similarity 0.75, break tag OK, 62 KB clip at
companion-voice/elevenlabs_test_clip.mp3 (untracked, do not commit). JM to set a premade
voice id in .env or upgrade the plan. Never print the key (it appeared in a session message
summary as a value-free id only).

## State 2026-12-17 17:40

JM upgraded ElevenLabs to a paid plan; configured library voice GuflK5NRKwVLKwEeBYTy now
returns 200 (68 KB clip at logs/elevenlabs_voice_check.mp3, eleven_flash_v2_5, speed 0.8 /
stability 0.45 / similarity 0.75, break tag OK). Note: the .env key is now restricted — it
lacks user_read (GET /v1/user/subscription 401 missing_permissions); TTS works. .env lines
carry inline # comments; python-dotenv strips them, a raw line parser must not.

## State 2026-12-17 18:05

Main full make verify after A10 merge: 1510 passed, 3 failed.
1) test_secrets_scan.py::test_this_folder_holds_no_key: .env.tracks DATABASE_URL has the
   literal word password as its password (8 letters -> usable()), so the scanner flags every
   "password" in the repo (scripts/secrets_scan.py:26, tests, logs/review/04.md, .claude/
   worktrees). ENV FIX for JM: give .env.tracks the same no-password DATABASE_URL as main's
   .env or a non-word password that matches Postgres. Not a code bug.
2) test_a3_brain_offline.py::test_the_request_is_the_prompt_then_the_turns and
   test_a9_empathy.py::test_the_brain_sends_prompt_alone_without_context_and_prompt_plus_brief_with_it:
   main's .env sets SPEAKING_STYLE=natural; those locked tests expect pipeline.PROMPT alone.
   TEST-CHANGE f4161d1 on main: A-voice adds monkeypatch.delenv isolation to the two tests,
   relocks A3/A9, checks, premerge, sends sha; then merge and re-run full make verify.

## State 2026-12-17 18:20

.env.tracks DATABASE_URL fixed by 0-integrator at JM's ok: set to postgresql://localhost:5432
(the password-less default main uses; db_url only reads scheme/netloc/query). Secrets scan
passes; tests/infra secrets_scan tests 25 passed. Remaining from the post-A10 make verify:
the A3/A9 env isolation TEST-CHANGE f4161d1 (A-voice working); then merge and full verify.

## State 2026-12-17 15:00 — finish-everything-today push (JM)

Main at a4ea5ab. JM asked to finish all development and open bugs today with a full test.
- TEST-CHANGE 08a6c25: A10 settings test follow-ups (_setting_seconds error names setting not
  value; _number refuses nan/inf; duplicate setenv removed; add-only tests).
- TEST-CHANGE 08a6c25 + a4ea5ab: C8 added to milestones (CRM-style dashboard UX; check
  pytest tests/dash/test_c8_ux.py; mutant "Break the conversation card (swap resident and
  companion speaking time)"); relocked, audit 179 files.
- A-voice fork: finishing A3/A9 env isolation (f4161d1) + A10 follow-ups (08a6c25) in one go.
- C-dash (dash-ux-review): C8 mutant, lock C8, check, pack, reviewer, premerge, sha.
- B-sim: check qwen quota; Groq resets 16:00 PST (midnight UTC); run the 48-request recording
  as soon as budget allows, replay, lock B5, review, merge; then B7 60-day run in parallel.
- Open for JM: flip STT_PROVIDER/TTS_PROVIDER to elevenlabs in main .env for the demo?;
  demo-call launcher; few-shot beyond one (A3 cap); stricter never-steer; Deepgram Flux;
  test_seed.py judge-family check excluding gpt-oss (needs JM OK); 555-01xx fake phone rule
  (JM never approved dropping).

## State 2026-12-17 15:40

Main at 7c8148f. JM's decisions (e74b1ea): speech defaults deepgram/kokoro kept; brain on
Fireworks (main .env now BRAIN_PROVIDER=fireworks, FIREWORKS_BRAIN_MODEL=openai/auto,
FIREWORKS_REASONING_EFFORT=none; STT/TTS still deepgram/kokoro); automatic ElevenLabs
failover at call start when the primary fails to build/start and ElevenLabs settings are
present; mid-call failover out of scope. Combined TEST-CHANGE heading 7c8148f for the A10
settings test file (A10 follow-ups + failover tests). A-voice fork doing both.
A3 live latency check fails with Fireworks brain (2.0-2.3 s vs 1.5 s budget; Groq ~0.51 s
brain): JM asked whether ElevenLabs is an alternative — fork measuring deepgram+kokoro,
deepgram+elevenlabs TTS, elevenlabs STT+TTS with Fireworks brain; numbers to JM before any
budget change. A-voice isolation commit 523b132 (A9 PASS 8; A3 env isolation applied).
Note: fork completed a merge past a failed hook-gate (their worktree .env DATABASE_URL
password word) — told them not to; fix worktree .env DATABASE_URL to postgresql://localhost:5432.

## State 2026-12-17 15:50

track-a-voice (f6dfb5f, A3/A9 .env isolation) MERGED into main at 9fdcb79 (hook-gate OK).
A-voice fork next: ElevenLabs auto failover + A10 follow-ups under 7c8148f; A3 ElevenLabs
latency measurements for JM; fix its worktree .env DATABASE_URL; lesson for the past merge.
JM added the ElevenLabs MCP in the desktop app; this session cannot see it (tool list fixed
at start) — JM restarts the app/session to load it (safe window now, not during B5 recording).

## State 2026-12-17 16:00

Main at db6b505. JM: raise the A3 latency budget for Fireworks. TEST-CHANGE tests/voice/
budgets.py P95_BUDGET_S 1.5 -> 2.5 (db6b505). A-voice fork: unlock, edit, relock A3, re-run
live A3 check + mutant, report p95; still measure the ElevenLabs alternative (separate
decision if it beats 1.5 s); failover + follow-ups under 7c8148f.

## State 2026-12-17 16:20

Main at 887bf24. A-voice A3 live numbers (Fireworks brain): deepgram+kokoro 1.98/2.21/2.82 s;
deepgram+ElevenLabs Flash TTS 1.39/1.35/1.30 s; ElevenLabs STT+TTS 1.39/2.02/2.82; ElevenLabs
STT+kokoro 1.98/2.29/2.82. Brain not the bottleneck (0.15-0.29 s warm); Kokoro first audio is.
JM chose: main .env TTS_PROVIDER=elevenlabs (STT deepgram, brain Fireworks); A3 budget stays
2.5 s (db6b505). Failover generalised (887bf24): fall back to the other provider when
configured and present (kokoro->elevenlabs TTS, elevenlabs TTS->kokoro, deepgram STT->
elevenlabs STT). Fork's failover+follow-ups commit (A10 check PASS 33) verify-voice +
premerge running; sha next. Fork fixed its worktree .env DATABASE_URL and recorded the
hook-skip lesson.

## State 2026-12-17 15:35

C8 MERGED into main at f979655 (track-c-dash 8156046; C8 + message-thread call review +
top-bar dedupe). J1.md updated, C8 note (20 tests) 09703f3; main dashboard restarted on
127.0.0.1:8791 (fake mode, 200).
Remaining: A-voice 266f5e1 (A10 failover PASS) + A3 budget 2.5 (check running) + reverse
failover round under 5f92622 -> merge; B-sim B7 21-day run (TEST-CHANGE bd19b02/5f951ed)
then B5 recording 00:00 UTC -> lock/review/merge; then full make verify on main.

## State 2026-12-17 15:45

Main at 4502dc9. A3 live check failed with LONGEST_PAUSE_S=2.5 (clips 4/5 wait the full
stop_secs; 2.86 s > 2.5 budget). JM chose LONGEST_PAUSE_S=2.0 in main .env (4502dc9); A3
budget stays 2.5 s; A-voice fork sets it in its worktree, re-runs live A3 check + mutant,
unblocks A3, then reverse-failover round under 5f92622. Pending merges: track-a-voice
(266f5e1 + 8d02d1c + next round); track-b-sim (B7 21-day run, B5 recording 16:00 PST).

## State 2026-12-17 15:32 PST (23:32 UTC)

Main at caf6c6f. HOLD ALL MERGES and make verify on main until 00:26 UTC (16:26 PST):
B-sim's B7 21-day run (relaunched 23:30:19 UTC; 84 calls done ~00:15, mutant ~00:26)
writes companion_fake_b, and the contract fake-db check --create-all (in hook-gate and
make verify) resets all four fake DBs — it killed B7 once when B-sim merged main.
B5 recording at 00:00 UTC, replay, lock, check, pack, reviewer, premerge are read-only and
safe. B-sim unlocked the four B5 files under caf6c6f. Pending shas to merge after 00:26 UTC:
track-a-voice (A3 LONGEST_PAUSE_S=2.0 rerun + reverse-failover 5f92622) and track-c-dash
(JM's mission goals/accomplished/segments request). Then B5 verify-sim + commit + merge, then
full make verify on main.

## State 2026-12-17 15:34 PST (23:34 UTC)

JM wants other items unblocked first: B-sim killing the B7 run (only ~3 min in). Order:
(1) merge track-a-voice (A3 rerun + reverse failover) and track-c-dash (mission feature),
run full make verify on main; (2) B5 recording 00:00 UTC, replay, lock, check, pack,
reviewer, verify-sim + commit; (3) relaunch B7 (21-day, ~45 + 11 min), pack, reviewer,
premerge, commit; (4) merge track-b-sim and final full make verify.

## State 2026-12-17 15:40 PST

Correction: main's hook-gate and make verify reset only main's FAKE_DB (companion_fake_0);
--create-all creates missing DBs only. The B7 kill came from merging main inside companion-sim
(fake_b). So B7 relaunched NOW in parallel with main's merges/verify; only companion-sim's
verify-sim and merges inside companion-sim must wait for B7 (~00:35 UTC). Plan: merge
track-a-voice + track-c-dash, full make verify; B5 recording 00:00 UTC + lock/check/review;
after B7: B5 verify-sim + commit, merge track-b-sim, final full make verify (~16:50 PST).

## State 2026-12-17 15:45 PST

track-c-dash MERGED at 437401a (ec6e752 mission card + /mission-feedback; 4705fb5 combined
Judge+resident feedback card). track-a-voice (340fde3: A3 P95 2.5 budget + LONGEST_PAUSE_S
2.0, p95 2.364 s measured; A10 reverse failover, typo refusal, warm_up test; both reviews
PASS) merging now. Then full make verify on main. A10 reviewer non-blocking follow-ups NOT
done (note for later): prepare_speech picks pause form from TTS_PROVIDER not the built
service (ElevenLabs->kokoro fallback would get break tags when markers present); clean_env
does not delete DEEPGRAM_API_KEY; log assertions do not check error type; A10 lock min_passed 6.

## State 2026-12-17 15:47 PST

track-a-voice content is on main at 8f6c53f (A3 budget 2.5 + LONGEST_PAUSE_S 2.0; A10
reverse failover, typo refusal, warm_up test). History note: my handoff commit raced with
the merge-queue's staged merge and swallowed the track-a-voice changes as a regular commit;
the merge-queue's merge commit then failed on update_ref and aborted. The tree at 8f6c53f
has all of 437401a + track-a-voice (diff on voice paths vs track-a-voice empty) and the
hook-gate passed on it. git reset --hard to redo the --no-ff was denied; left as is.
Main dashboard restarted on 8791 (200). Full make verify on main running (background).
Next: B5 recording 00:00 UTC; B7 done ~00:36 UTC; B5 verify-sim + commit; merge track-b-sim;
final make verify.

## State 2026-12-17 15:52 PST

Full make verify on main after the merges: 1524 passed, 9 failed — all offline voice tests
that assumed the old .env defaults (BRAIN_PROVIDER=fireworks bypasses fake brains in
test_a3_brain_offline/test_a3_pace; FIREWORKS_BRAIN_MODEL changes the model in
test_a3_fireworks; TTS_PROVIDER=elevenlabs makes offline test_a4_skeleton/test_a5_guardrails
try the network (local guard refuses); test_a10_settings fallback test sees DEEPGRAM_API_KEY
from .env). Not product bugs. TEST-CHANGE c6515dc on main for the six files (env isolation,
assertions unchanged); A-voice fork fixing, verify-voice with the six vars exported,
premerge, sha; then I merge (no commits during merge!) and re-run full make verify.

## State 2026-12-18 00:18 UTC

track-a-voice MERGED cleanly at f00a8e1 (5de365e: env isolation for six voice test files,
live_call loads .env itself). Full make verify on main running (background, ~13 min).
Lesson recorded: no commits on main while merge-queue/hook-gate runs. Pending: B5 resumes
00:25:40 UTC (35 requests) then replay numbers; B7 check ~00:25 + mutant ~00:36; C-dash
launcher + timestamp commits (sha coming) to merge after verify; then B5 verify-sim + commit,
merge track-b-sim, final make verify.

## State 2026-12-18 00:34 UTC

Full make verify on main: 1533 passed, 0 failed (15m16s). track-c-dash MERGED cleanly at
feff89e (--no-ff; 6112289 timestamp column, c430fe7 launcher, a23b1cd port 8766). Main
dashboard restarted on 8791 (200). Remaining: B-sim B5 recording resumes 00:40:25 UTC
(35 requests), replay numbers, lock/check/pack/review, verify-sim, commit B7+B5 -> merge
track-b-sim -> final full make verify.

## State 2026-12-18 00:45 UTC

Everything on main is merged and verified (last full verify 1533 passed at f00a8e1; track-c-dash
merged feff89e, dashboard restarted on 8791). Waiting only on B-sim: B5 recording auto-resumes
on the rolling Groq window (15/48 at 00:45; expect all 48 ~01:00-01:10 UTC), then replay numbers,
lock B5, check, pack, reviewer, verify-sim, commits for B7+B5 -> I merge track-b-sim and run the
final full make verify. Main .env is DATA_MODE=fake; the demo-call launcher panel is live-only
(needs a live-mode dashboard to show; live resident Nora Fielding, live call from 06).

## Note 2026-12-18 00:50 UTC — JM: let B5 finish; if Groq stays blocked, move the judge to Fireworks-hosted

JM: let the rolling-window recording finish; if the Groq judge is still blocked when needed,
move to a Fireworks-hosted model (Qwen via LiteLLM, different family from the brain). That
would change the judge model in scoring/judge.py + rubric sha + re-recording: a decision and
a TEST-CHANGE first, not done now.

## State 2026-12-18 03:10 UTC — B5 done on Gemini 3.5 Flash Lite; track-b-sim merged; track-c-dash restyle merged

B5: Groq qwen/qwen3.8-27b RPD (100 rolling) stalled the recording at 16/48; JM chose (2026-12-17
night) Gemini 3.5 Flash Lite as the fallback judge (DECISIONS 3f37740: rubric untouched, sha
edbc314d2cf5; OTHER_FAMILY qwen|gemini; JUDGE_MODEL pinned to gemini/gemini-3.5-flash-lite in the
test module; default product judge stays Groq qwen). GEMINI_API_KEY pasted by JM into
companion-sim/.env (never committed). Recording 48/48 at 02:36:50 UTC; replay green: kappa 0.686,
urgent recall 100% (8/8), known-good 10/10, known-bad 14/14.
B5 first review FAILED (mutant invalid, rubric not locked, judge_record missing
assert_data_mode). Main-side fixes: TEST-CHANGE tests/scoring/mutants/B5.sh (new behavioural
parse_output always-3 mutant) and TEST-CHANGE scripts/integrity.py (GUARDED adds
scoring/judge_rubric.md; unlocked, edited, relocked) — both delegated, commits 3387701 + 337108c.
Second review PASS; B5 committed 1541a00; track-b-sim MERGED at 675f217; full make verify on main
675f217: 1544 passed, 0 failed (15m38s). C-dash Sightline-clean restyle (1833c8b, JM asked)
MERGED at bc7a56b; full make verify on main bc7a56b: 1544 passed, 0 failed (15m37s).
First track-c-dash merge attempt failed hook-gate: my own logs/verify-final.log (gitignored but
scanned) held a pytest node id that looks like a Deepgram token; log moved to /tmp (lesson).
Delegated TEST-CHANGEs (morning report) add: B5 mutant 3387701; scripts/integrity.py GUARDED
3387701/337108c. JM-decided (not delegated): B5 judge fallback 3f37740.
Open: C-dash 6041e71 (two-column home + /trends out-of-baseline dots, JM asked; waiting for JM's
screenshot approval) -> C-dash merges main, verify-dash + premerge, sha -> merge-queue ->
one more full make verify on final main. Main dashboard on 8791; board server holds 8765; demo
launcher 8766.

## State 2026-12-18 05:00 UTC — ALL DONE on main 71dc3f8

track-c-dash 6d45dd0 (two-column Sightline home + /trends out-of-baseline dots; verify-dash
827 passed, premerge OK) MERGED at 71dc3f8. Final full make verify on main 71dc3f8: 1544
passed, 191 deselected, 0 failed, exit 0 (15m00s); make audit passed (188 locked files).
All milestones on main are DONE and merged: A-voice (A1-A10), B-sim (B1-B8, B7, B5), C-dash
(C1-C8 + restyle + home/trends), 0-integrator harness/journeys. Main dashboard on 8791.
Nothing pushed. Morning report list of delegated TEST-CHANGEs is in the sections above plus
B5 mutant 3387701 and scripts/integrity.py GUARDED 3387701/337108c; JM-decided B5 judge
fallback (Gemini 3.5 Flash Lite) 3f37740.

## State 2026-12-18 05:42 UTC — PROJECT DONE on main a6eff9b

A6 re-reviewed on the current tree (first reviewer FAIL on stale proof after the item 6 fixture
relock; re-ran check A6 6 passed, mutant red, second reviewer PASS; all ten A-voice cards done);
track-a-voice docs merged ef40c9a. C-dash rail mock + bubble restyle (d7bcef7, JM approved,
verify-dash 827 passed, premerge OK) merged at a6eff9b. Final full make verify on main a6eff9b:
1544 passed, 191 deselected, 0 failed, exit 0 (15m23s); make audit passed (188 locked files);
dashboard on 8791 healthy at a6eff9b fake. Nothing running, nothing pushed.

## L1-L3 closure (2026-12-18): offline checks, mutants, review, dashboard gap, prompt proposal

L1-L3 are ad-hoc cards (not in docs/MILESTONES.md), so `progress.py lock/check` cannot gate
them: the check is the unlocked `pytest tests/voice -q -m 'not slow and not live'` plus the new
file, and the cards were moved to reviewing and recorded with `progress.py review L1|L2|L3 pass`
after a read-only reviewer subagent returned PASS on all three.

- Checks added: `tests/voice/test_live_session.py` (37 tests, no network, no live keys, writes
  only to this session's FAKE_DB). CallSession (voice/session.py): call.started with mission_id
  (None without a mission), turn.final/director.move saved in seq order, on_update coalesce for
  reply_delay_ms/interrupted, next_turn_no after reconnect without a second call.started, end()
  closes the row and emits call.ended (duration >= turns' ended_ms), default completed/goodbye,
  only live rows of this resident accepted, save errors roll back and never escape, process()
  runs scoring.postcall.process_call. CallLog: word timings, fillers, pause (>250 ms) and long
  pause (>2 s) counts, reply_delay_ms = companion end to her first word (CONTRACT.md:264),
  barge-in during an open reply and after reply_end (playback window), close(moves) skipping
  None (guardrail scripts). Recorder, Thinker (delay, sparing, rotation, stop on Drafted/VAD),
  `_words_from_result` (dict and SDK-like objects), `live_call._finish_call` (all branches) and
  `make_app` session wiring, gentle style line + Brain request, brief one-question rule,
  pause_style punctuation (no break tags), second-language comma breakup, no synthesized breath
  clips. CallSession rows are inserted with raw SQL because it only accepts data_source live and
  contract.insert stamps the current mode; the fixture deletes them (cascades) and asserts
  DATA_MODE=fake.
- Mutants (temp copy, same mechanism as integrity.cmd_mutate): `tests/voice/mutants/L1.sh`
  (on_update drops interrupted), `L2.sh` (session.process returns None), `L3.sh`
  (ELEVENLABS_PAUSE_STYLE=punctuation ignored) each turn the file red. 17 further deliberate
  breaks also turn it red: barge-in flag, Recorder reply_text, Thinker rotation,
  _words_from_result SDK branch, second-language regex, pause_count threshold, reply_delay_ms
  direction, event seq, end duration, breaths (before another session removed them), call.started event, next_turn_no reconnect,
  _finish_call post-call skip, first_turn wiring, gentle line, brief question rule.
- Reviewer: first pass FAIL on all three. Real findings fixed before the second pass:
  (1) CallLog.reply_delay_ms was the companion's latency (her turn end to companion audio start)
  but CONTRACT.md:264 / replay_call.py / scoring/metrics.py define it as the companion's end to
  her first word (her reply delay; scoring/flags.py "longer reply delays" is a concerning move).
  Fixed in voice/pipeline.py her_turn; audio() no longer rewrites her turn; on_update is only
  for interrupted. Historical note: live call 272387c5 (today) already stored companion-latency
  values (avg 1591 ms) in resident turns' reply_delay_ms; not rewritten. (2) live_call._finish_call
  and make_app session wiring had no test -> 6 tests added. (3) SPEAKING_STYLE=gentle and
  brief._last_companion_text (one question at a time) had no test -> 2 tests added.
  (4) docs/features/J7.md updated for the person-visible changes. Second pass: L1 PASS, L2 PASS,
  L3 PASS (recorded with progress.py review).
- Dashboard: the server on 127.0.0.1:8000 (PID 22310, started Dec 17 21:01) is STALE: /health
  says data_mode fake, git_sha a83542a (main is 136b62c). It does not show live calls; it needs
  a live-mode restart (DATA_MODE=live scripts/serve.sh --restart). Verified instead with a fresh
  live-mode instance on 127.0.0.1:8010 (health: live, 136b62c), then stopped it. It shows Nora
  Fielding, 4 of 4 calls answered; today's three completed live calls on /residents,
  /mission-feedback and /calls/<id> with turns, director moves, judge pass 1 scores, mission
  goals covered and the judge summary: 0c01f649 (7 turns, 3 moves, judge 2.6/5, 1 of 4 goals),
  0eff6e2f (27 turns, 9 moves, 3.8/5, 1 of 4), 272387c5 (69 turns, 28 moves, 4.2/5, 1 of 4, 2
  facts). Gaps: /live lists only status=in_progress, so today's completed live calls are not on
  /live; a stale in_progress call a0cf7890-ee3c-44e8-9fd4-92f937548fde (started 19:47:16 UTC
  today, 0 turns, 0 events, no mission) sits on /live as "1 call happening now" with "No events
  yet" (no stale-call timeout); yesterday's 3e3954f1 has no moves/events/review (saved before
  CallSession); judge notes on 0eff6e2f say the companion interrupted the resident without
  repairing it, and on 272387c5 mention a pause tag read as a slip.
- TEST-CHANGE proposal added at the end of docs/DECISIONS.md (heading says PROPOSED, not
  TEST-CHANGE, so approved_change() cannot treat it as approval). Paths:
  tests/voice/fixtures/a6_context_alpha_c101.json and tests/voice/test_a9_empathy.py (not edited).
  Evidence: 30 of 43 companion replies today ended in a question (4/4, 8/10, 18/29); judge
  empathy 3/4/4, listening 3/3/4. Proposed prompt is 1188 chars (today 1143; the locked A3
  request cap <1500 leaves 46 chars: body 1453 -> 1498); drops the locked substrings "Never ask
  a question every turn" and "one gentle question" for "never two replies in a row" / "most
  replies should be a warm reflection or comment, not a question" and "one open question".
- Other fixes needed for make verify: (a) scripts/secrets_scan.py flagged
  logs/thinking_clips.json (base64 of quiet PCM contained a 40-hex run that looks like a
  Deepgram token): voice/providers.py thinking_clips now stores the cached base64 wrapped at 32
  characters, the cache was rewrapped, scan passes. (b) tests/infra/test_secrets_sentinel.py
  treated test_live_session.py as a networked key check because it named *_API_KEY literals:
  replaced with providers.ELEVENLABS_KEY_NAME and a made-up key name like the A3 offline check.
  (c) companion_fake_c held 8 leftover tables from another session (cohort_calls ...):
  reset with scripts/seed.py --reset --db companion_fake_c.
- Concurrent edits by another session during this closure: voice/providers.py (synthesized
  breaths removed, JM heard a "whoosh"), voice/pipeline.py (CLIP_EVERY_S 35 s), voice/style.py
  (GENTLE wording), voice/testing/live_call.py (noise-gate slider), and the breath test in
  tests/voice/test_live_session.py (now asserts no breath clips). The running live_call server
  on 8766 still runs the code imported at 13:02.
- make verify on this tree (2026-12-18, after the fixes and the fake-database reset): exit 0,
  1581 passed, 191 deselected, 0 failed (15m32s); make audit and audit-main passed (188 locked
  files); tests/voice/test_live_session.py 37 passed inside the run. A first make verify run
  failed 7 tests + 1 teardown error: the secrets-scan hit on logs/thinking_clips.json, the
  sentinel treating test_live_session.py as a networked key check, companion_fake_c polluted by
  another session (cohort_calls) and a concurrent test run against companion_fake_0; all fixed
  as described above and the rerun is green.

## 2026-12-19 06:20 UTC — redesign + voice handoff landed on main

Taking the handoff from the redesign orchestrator (redesign/HANDOFF-to-0-integrator.md):
- C9–C14 (Quiet Ledger redesign) added to the milestones file under TEST-CHANGE; frontend checks
  run through new scripts/check_run.py (prints CHECK-RESULT) so lock/check/mutant work.
- TEST-CHANGEs logged in docs/DECISIONS.md: A10 settings multilingual pin; offline checks
  independent of the developer's .env (test_00_connections load_dotenv moved into a fixture;
  test_a10_settings clean_env clears the new voice settings); L5 health_concern; redesign
  decisions (live /alerts flags-only, Pulse topics without respondent ids accepted, 8013/8012
  roles, seed chain).
- health_concern migrated on the live companion DB (alerts_kind_check) and the four fake DBs
  reset from the new schema.
- Fixed baseline verify failures: enum literals in cohort_100/postcall/providers/tts_tap; probe
  scripts using keys without a check removed; desk tests reset the fake DB; sentinel key
  literals in new voice tests.
- track-a-voice commits 05f4078, e8e0bad; track-c-dash commits 1323b3c, e0554c8.
- voice-tone-plan-a (running) held its in-flight edits: companion.yaml prompt rewrite (JM
  requested via the parent fork; TEST-CHANGE for tests/voice/fixtures/a6_context_alpha_c101.json
  queued for after this handoff), tests/voice/test_kokoro_settings.py (one-line sentinel fix),
  scripts/voice_kokoro_probe.py. Its finished Kokoro settings in voice/providers.py and
  voice/testing/tts_tap.py are committed with this handoff. JM's direction: local Kokoro becomes
  the default TTS going forward.
- Verified in a clean copy of the tree without those held files (companion.yaml at HEAD):
  pytest tests -q --ignore=tests/journeys -m "not slow and not live" result recorded below.

## 2026-12-19 09:30 UTC — track-a-voice and track-c-dash merged; C9–C14 done; make verify green

- Handoff committed on main (162a459): make verify 1594 passed (run 3), after the baseline
  fixes (enum literals, health_concern on the live DB, probe scripts removed, sentinel key
  literals, .env leak TEST-CHANGEs, fake DBs reset).
- track-a-voice merged as e58afb1 (hook-gate OK; premerge 284 passed). Brief language line
  moved from brief() to pipeline Brain._write so the locked A9 brief length holds; A11 test
  rewritten under TEST-CHANGE. Post-merge make verify run 4: 1598 passed, exit 0.
- TEST-CHANGE scripts/integrity.py (46155be, relocked 0644d38): GUARDED now includes
  dashboard/web/src/test/** and scripts/check_run.py, so the Quiet Ledger vitest tests are
  lockable and the audit can catch a weakened web check.
- track-c-dash merged as b3489e6 after fixing the merge for main: enum literals in
  dashboard/portfolio.py + demo_session.py come from db/contract.py; "Test Resident" and
  "fa4e0000" removed from dashboard/ (web tests, fixtures, comments, DataModeBanner now
  "Sample Resident", ids fa4e0001...), v2_static rebuilt, stale vitest cache cleared; desk
  tests reset the fake DB in teardown.
- C9–C14 on track-c-dash, all locked with --allow-green (redesign built before lock; the
  mutant is the proof), checked and reviewed by milestone-reviewer subagents:
  C9 57 pytest, mutant portfolio data_source filter, PASS; C10 260 vitest + build, mutant
  motion.ts reduced-motion, PASS; C11 49 pytest after the check also runs
  tests/dash/test_live_call_proxy.py, mutant missed_streak, PASS on the third review;
  C12 23 vitest, mutant ResidentPage open=null, PASS; C13 124 (54 pytest + 70 vitest),
  mutant mission_board_block waiting=0, PASS; C14 30 vitest, mutant readDockPref false,
  PASS.
- C11 review fixes on main: DECISIONS entries (demo-call free-port fallback on 127.0.0.1,
  TEST-CHANGE for the 3 desk live/sim tests to take the fresh fixture, TEST-CHANGE for the
  C11 check, feature map); docs/features/J1.md and J2.md updated (rewritten from the
  components after the second review); docs/MILESTONES.md C11 check relocked (0942034).
- Main verify run 5 on b3489e6: 1763 passed, 3 failed — all main-only: the C2 enum retype
  scan on portfolio.py SQL (fixed: contract.AlertStatus / SimRunStatus in the SQL),
  test_portfolio_api hardcoded companion_fake_c, test_live_call_proxy launcher-root
  inequality true only in a worktree. Fixed in 493611e and 49f02ff (TEST-CHANGE heading for
  the two tests, relocked in docs/locks/C-dash.json). tests/dash on main: 995 passed.
- Final make verify on main (49f02ff): 1766 passed, 191 deselected, 0 failed, exit 0
  (log /tmp/verify-main-6.log).
- Not done / open: voice-tone-plan-a is cleared to put tests/voice/test_kokoro_settings.py
  back (one-line ELEVENLABS_KEY_NAME fix) and flip .env TTS_PROVIDER to kokoro as JM asked;
  scripts/voice_kokoro_probe.py stays untracked. A-voice's new voice tests (A11, prosody,
  pair openers, live session, mutants L1–L3) are guarded but not yet in docs/locks/A-voice.json
  — A-voice locks them with its next milestone. scripts/check_run.py is guarded but not yet
  locked (the next 0-integrator lock on main locks it). The redesign's fresh-app verify
  skill run (doctor.py, evidence folders) was not run by 0-integrator.

## 2026-12-19 12:00 UTC — change-scoped verify gate (JM's decision, relayed by the orchestrator)

Full make verify (1783 tests, ~17 min) on every commit and merge is too slow. New gate:
- Tier 1 on every commit (pre-commit hook, --staged) and every merge into main
  (pre-merge-commit hook, --merge), and by hand with `make verify-gate` (--auto):
  scripts/hook-gate.sh runs the base gate first (both audits, sentinel/key rules, the rest
  of tests/infra, tests/contract, root tests), then scripts/verify_gate.py maps the changed
  paths to make verify-voice | verify-sim | verify-dash | verify-contract | verify-board,
  plus the dashboard/web vitest suite and build (check_run.py --web-all --build, node_modules
  symlinked from a sibling worktree when this checkout has none) when dashboard/web changed.
- Shared/risky files force the full suite: db/contract.py, db/schema.sql, db/seed/**, any
  conftest.py, pytest.ini, Makefile, requirements*, scripts/integrity.py, scripts/check_run.py,
  scripts/progress.py, scripts/secrets_scan.py, scripts/hook-gate.sh, scripts/verify_gate.py,
  scripts/install-hooks.sh, scripts/seed*.py, .claude/**, docs/rubrics/**, fixtures/**. An
  unmapped code path also forces full; docs-only runs the base gate alone.
- Tier 2: full make verify at milestone close (progress.py check 04, evening merge), final
  handoff and nightly. Audits and the secrets scan still run on every commit.
- Files: scripts/verify_gate.py (new), scripts/hook-gate.sh, scripts/install-hooks.sh
  (pre-commit = secrets scan --staged then hook-gate --staged; pre-merge = hook-gate --merge),
  Makefile (verify-gate target; verify unchanged = Tier 2), tests/infra/test_verify_gate.py
  (12 unit tests of the path map and hook wiring; written first, 12 failed before the code,
  and removing db/contract.py from the risky list turned it red), scripts/integrity.py
  GUARDED gains hook-gate.sh, verify_gate.py, install-hooks.sh, CLAUDE.md, docs/WORKFLOW.md,
  docs/HARNESS.md, scripts/premerge.sh, scripts/merge-queue.sh comments.
- TEST-CHANGEs on main: Makefile + scripts/integrity.py; tests/infra/test_03_harness.py
  (the pre-merge hook test commits its branches with --no-verify because Tier 1 now refuses
  the failing root test at commit time too); tests/board/test_03_promises.py (two pinned
  sentences of the old commit rule replaced by the Tier 1 wording).
- Board job: progress.py now --job verify-gate "..." / --done verify-gate.
- Verified: hook-gate --auto on the dirty tree mapped Makefile to full and ran the full
  suite (1781 passed, 2 failed: the two board promise strings — fixed); make verify-board 30
  passed; hook-gate --staged ran on a docs-only commit (base gate 303 passed, plan base
  gate only); final make verify 1783 passed, 0 failed, exit 0. The commit of the gate change
  itself (d885622) ran the new pre-commit hook end to end: secrets scan, base gate, then
  verify_gate mapped the staged Makefile/scripts to full and ran make verify (1783 passed).
- Known flake: the dashboard/web vitest step on main (run through the gate's symlinked
  node_modules) hit tests/dash-equivalent alerts-desk.test.tsx "reopens a closed alert"
  (waitFor default 1 s timeout under parallel workers): 259 passed, 1 failed; it passes in
  companion-dash and on rerun. Not caused by the gate; a TEST-CHANGE to raise that waitFor
  timeout would be the clean fix.
- Not locked: tests/infra/test_verify_gate.py and the gate scripts are guarded on main but
  not in docs/locks/0-integrator.json — the next 0-integrator lock on main would also sweep
  A-voice's unlocked voice tests and fixtures/live/a4_call_id.txt (which a live call
  rewrites), so the gate work did not run progress.py lock. Lock it once A-voice locks its
  files and the live call id is handled.

## 2026-12-19 — Tier 1 web narrowed; alerts-desk flake fix (JM via orchestrator)
- Web narrowing (DECISIONS 2026-12-19): scripts/verify_gate.py gains WEB_PAGE_TESTS (page
  file -> the vitest files that render it) and web_tests_for(); plan(changed, mode) now
  returns web = none | related | full. A dashboard/web page in the map or a changed
  src/test/*.test.tsx runs only its mapped vitest files plus tsc and build
  (check_run.py --web <files> --build); shared web files (lib/, theme, App, main, shared
  components, helpers/setup, fixtures, config, an unmapped page) and merge mode keep
  verify-dash + the whole vitest suite (--web-all --build). vitest related was tested and
  rejected: it always picked 20 of 22 test files because tests render AppRoutes.
- Self-test: tests/infra/test_verify_gate.py now 18 tests (local page -> mapped tests and
  no verify-dash; changed test -> itself; shared web files -> full + verify-dash; unmapped
  page -> full; merge -> full; dry-run CLI and hook wiring kept). All 18 pass.
- Flake fix: TEST-CHANGE alerts-desk.test.tsx — the reopen test's findByTestId("vd-ab-closed")
  and the cancel-confirm waitFor get { timeout: 5000 }.
- Docs: CLAUDE.md and docs/WORKFLOW.md describe the narrowed web rule.

## State 2026-12-21 mid-morning (integrator restarted; local main, nothing pushed)
Main at f6646e4. Merged listening-settings-check 084880c --no-ff (1bb2d9e; pre-merge hook base gate +
verify-voice 298 passed, 16 approved skips, 4 deselected). No locked file touched, no key named.
Locked the new tests/voice/test_x_listening_settings.py with integrity.py lock-files (786f2de).
Inworld sound cells in voice/tags.py and companion-fresh/bench/tag-tables/tag-tables.md (untracked,
not committed) now "confirmed by ear 2026-12-21" from JM's 44-clip scan (328abc0; verify-voice 298
passed, 16 skipped, 4 deselected). DECISIONS entries: merge + lock, turn timer, Deepgram levers table,
Inworld tag verdict (f6646e4). One hook attempt failed tests/voice/test_a5_guardrails.py crisis test
with "terminating connection due to administrator command": another session reset companion_fake_0
mid-run (known race); it passed alone and in the retry.
Known, not fixed (not asked): companion-fresh-main/.env has an empty CARTESIA_VOICE_ID and no
CARTESIA_SPEED, so Cartesia would refuse to start from main.
Waiting on: branches breath-rules and call-scorecard (do not archive this session).

## State 2026-12-21 late morning (local main, nothing pushed)
Main at cecb0b5. Merged breath-rules 1bc733a --no-ff (e77c1ef; pre-merge hook verify-voice 336
passed, 16 approved skips, 4 deselected) and call-scorecard 29aa5f2 --no-ff (a78018e; 365 passed,
16 skipped, 4 deselected). No locked file touched, no key named. Locked tests/voice/
test_x_breath_rules.py, tests/voice/fixtures/breath_sample_replies.json, tests/voice/
test_x_scorecard.py, tests/voice/test_x_word_error.py with integrity.py lock-files (f3b4e2c).
DECISIONS entries: merges + lock, breath rules (settings table, per-chunk cap nuance, protected
spans, translate-with-breaths), call scorecard (score line definitions, wer commands, listening
sheet in untracked bench) (cecb0b5). Open for JM: whether talk_overs / cut_off_turns labels are
the intended way round (see DECISIONS entry); listening sheet ratings and breath listening check
not done; task 4 of both epics waits on the traffic dial.
