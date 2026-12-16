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
