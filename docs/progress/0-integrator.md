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
| 03 | 37 | first run: 20 red, 14 green, 2 bad setup, 1 unwritten; checks committed | read the rerun; re-prove with cases03b.py |
| 12 | 24 | rerun: 21 red, 3 green: doctor_mode, doctor_schema, local_only | write the 3 checks, re-prove |
The case lists are the breaks tried, not yet a full list of promises: docs/promises/<ID>.md is
not written. Writing it (skill promise-audit, step 1) may turn up more promises.

### Job still running when this was written
- The 12 and 03 audit rerun: task id b3ml02f1g of the old session, `pgrep -fl runall.sh` to see
  if it still runs. Output:
  /private/tmp/claude-501/-Users-joromini-python-projects-voice-companion/5e56c20e-f26e-4d00-a4e9-294d3c519f90/tasks/b3ml02f1g.output
  Results: /private/tmp/claude-501/s/594535606890/scratchpad/out12.json and out03.json (12 finished;
  03 finished when pgrep finds nothing). If lost, rerun cases03.py from docs/promises/audit.
  It clears its own "Working on now" job line when it ends.

### Throwaway database (port 5499)
- Data in /private/tmp/claude-501/s/594535606890/scratchpad/pg. Stop it when the job is done:
  `/Applications/Postgres.app/Contents/Versions/latest/bin/pg_ctl -D /private/tmp/claude-501/s/594535606890/scratchpad/pg stop`
  Then delete that folder. Never stop or touch the real Postgres on 5432.
- Some early audit runs could reach the server on 5432 (01's tests use it directly). Checked
  afterwards: `companion` is empty and all schemas have their 318 columns.

### Open items
- No reviewer has looked at the key guards, the accepted state, the now line or the audit checks.
- integrity.py copy_repo copies .env into a temp folder for mutants (undecided).
- No track progress files yet, so the board's console shows three 404s.
- The new test files are not all locked yet (step 3 below).

### Exact steps left
1. Read the 03 rerun. Add any missing 03 and 12 checks in NEW test files (ask JM before
   changing a locked test).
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
