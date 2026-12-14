# 0-integrator progress

Current milestone: Phase 0 (00, 01, 02, 03, 12)
Status: waiting on JM
Last check: 00 check PASS (15), review FAIL (1st), 2026-12-13
Next step: on JM's yes, fix the two findings, re-check and review 00, make verify-phase0, commit, add promise-audit
Open questions: approve the TEST-CHANGE for tests/infra/test_00_connections.py (and test_seed.py judge family)?
Notes for the next context:
- Done: 01, 02 (ACCEPTED BY JM WITHOUT A FINAL REVIEW), 03, 12. 00: review failed once; a second fail blocks it.
- Brain: openai/gpt-oss-20b. Judge: qwen/qwen3.8-27b. Both on Groq.
- Searched the project, transcripts and temp output on 2026-12-13: no key value found in any file.

## Open items (keep until done; delete a line only when it is finished)
1. 00 review findings: a failing test prints the key; .env can swap the approved models.
2. C7: every family-note sentence must trace to a moment id; the seed traces only quoted lines.
3. LESSONS.md: enum scan and narrow-test rules are not enforced outside 02.
4. Phase 0 work is uncommitted (only docs/DECISIONS.md is in git). Commit when verify-phase0 passes.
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
16. AFTER Phase 0 is committed (JM): copy the shared-notes file promise-audit-SKILL.md to
    .claude/skills/promise-audit/SKILL.md (exact text), mention it in docs/HARNESS.md and CLAUDE.md, commit. Do not run the audit yet.
