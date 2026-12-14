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

## Handoff (written 2026-12-13, session context nearly full)

### Done and committed (on main, nothing pushed)
- Phase 0 (00, 01, 02, 03, 12) done; `make verify-phase0` passed at 75bae5d.
  Run it again before the worktrees: many tests were added since.
- Key guards (scan, git hooks, sentinel test, safe board server), commit and key rules, promise-audit skill.
- Board: 02 shows "accepted by JM, not reviewed" (`progress.py accept`); "Working on now" line
  (`progress.py now`). The new board server runs on 127.0.0.1:8765 (started outside this session).
- Audit checks: tests/contract/test_02_promises.py, test_02_entry_points.py, test_01_promises.py,
  tests/board/test_03_promises.py. Commit 2343414 went in with one failing test; 1fbb80d fixed it.

### Promise audit so far (docs/promises/audit/, see its README)
| ID | cases | result | still to do |
|----|-------|--------|-------------|
| 00 | 26 | 26 red | promises file |
| 01 | 33 | 29 red, 4 gaps; checks committed | re-prove with cases01b.py; promises file |
| 02 | 87 | 77 red + 10 re-proven red (cases02b.py) = 87 guarded | promises file |
| 03 | 37 | rerun: 19 red, 13 green (checks committed), 3 bad setup, 1 not applied, 1 unwritten | re-prove with cases03b.py; fix the cases below |
| 12 | 24 | rerun: 21 red, 3 green: doctor_mode, doctor_schema, local_only | write the 3 checks, re-prove |
The case lists are the breaks tried, not yet a full list of promises: docs/promises/<ID>.md is
not written. Writing it (skill promise-audit, step 1) may turn up more promises.

### Jobs
- None running. The 12 and 03 audit rerun finished; results are in docs/promises/audit/out12.json
  and out03.json.
- The throwaway database on 5499 is stopped. To audit again, start a new one as
  docs/promises/audit/README.md says. Never stop or touch the real Postgres on 5432.
- Some early audit runs could reach the server on 5432 (01's tests use it directly). Checked
  afterwards: `companion` is empty and all schemas have their 318 columns.
- 03 cases still to fix before they prove anything:
  - merge_hook, verify_audits, feature_map fail in the clone before any break (likely because the
    clone has no git hooks installed, which a secrets test requires). Run
    `bash scripts/install-hooks.sh` in the clone from audit.py, then rerun them.
  - board_review did not apply (the board's review text moved to reviewText); rewrite its break.

### Open items
- No reviewer has looked at the key guards, the accepted state, the now line or the audit checks.
- integrity.py copy_repo copies .env into a temp folder for mutants (undecided).
- No track progress files yet, so the board's console shows three 404s.
- The new test files are not all locked yet (step 3 below).

### Exact steps left
1. Write the 3 missing 12 checks in a NEW test file (ask JM before changing a locked test),
   and fix the 03 cases above.
2. Commit, then re-prove: audit.py with cases01b.py, cases03b.py and the 12 gap cases.
3. Lock the new test files: `python3 scripts/progress.py lock 00 --allow-green "audit checks added"`;
   make verify; commit.
4. Write docs/promises/00.md, 01.md, 02.md, 03.md, 12.md (one promise per line, with its test) and
   report "N promises, N guarded" for each here and to JM.
5. `make verify-phase0`, then set up the worktrees: plan 12.2 steps 3 and 4.
   - Branches and folders: track-a-voice ../companion-voice, track-b-sim ../companion-sim,
     track-c-dash ../companion-dash.
   - .env.tracks does not exist yet and may not be ignored by git. Make sure .gitignore covers it,
     then ask JM to create it (TEST and SIM keys only). Copy it without opening it; add
     FAKE_DB=companion_fake_a / _b / _c. Settings or hooks may refuse the copy: give JM the commands.
   - Each folder needs its own .venv from requirements.lock, and `python3 scripts/progress.py init`.
   - A-voice waits for milestone 13 (JM's recording) or starts on the Kokoro fallback clips.
