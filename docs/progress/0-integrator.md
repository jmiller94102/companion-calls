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
17. A board server started before the fix may still run on port 8765 and serve .env: stop it and restart scripts/board.sh.
18. integrity.py copy_repo copies .env into a temp folder for mutants (item 9): the one place keys are still copied.
19. The key guards were not reviewed by a subagent reviewer; only broken on purpose.
