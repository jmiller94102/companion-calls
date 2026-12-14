# C-dash progress

Current milestone: C2 done, accepted by JM, not reviewed (2026-12-14). Uncommitted: the orchestrator commits.
Status: check passed (62 passed, mutant red); `make verify` passed (409 passed); verify skill done.
Three word assertions added (sensitive fact, wrong memory, retold story), each red with its call.html value blanked in a throwaway copy.
Evidence (fresh app, port 8767, stopped afterwards; all checks ok): logs/evidence/C2/20261214T090832-success,
20261214T090834-acknowledge-reload, 20261214T090835-empty, 20261214T090836-error-refused, 20261214T090836-error-database-down
(the 2026-12-14 0908 folders are a first run cut short by a bug in the temporary walk script). C2 has no cancel action.
Next step: commit, then C3.
Open questions:
- An unknown call (404) answers with bare JSON and no mode banner (CLAUDE.md: always shown). Not fixed, code unchanged since acceptance; fix in C3 unless told otherwise. 403 and 404 on acknowledge are bare too.
- For 0-integrator: no docs/features/J*.md or journey covers these pages, so a journey path is missing.
- test_c2_review.py and mutants/C2_sweep.py were locked by the earlier relock; does 0-integrator want that?
Decisions to log:
- Dashboard page test ids and the acknowledge route are what journeys J1, J2 and J5 will drive.
- Clinician flags show only with speech_analysis consent shared with the clinician.
- Needs-a-person lists urgent and same_day alerts not closed; weekly_trend and system are left for the C3 alerts panel.
- acknowledged_by is the fixed text "dashboard" until there is a sign-in.
- "Last check-in answer" counts only resident_ratings with source = checkin, never sim_private.
Notes for the next context:
- Code: dashboard/{app,queries,actions}.py and dashboard/templates/. Locked: tests/dash/test_c2_pages.py (62 tests).
- Also locked since the relock: tests/dash/test_c2_review.py and tests/dash/mutants/C2_sweep.py (run by hand, edits dashboard/ while it runs).
- Run tests and progress.py with `.venv/bin` first on PATH, or lock says "collects 0 tests" and doctor.py finds no psycopg. Keep /usr/sbin on PATH too (tests use lsof).
- Every public function in queries.py must take (conn, sources[, call_id]) and return rows for c304 (locked tests/test_data_mode.py).
- Not built: closing an alert, audio player, trend arrow and sort on residents.

## C2 promises (kept here: docs/promises/ is outside this session's folders)
Locked check: test_c2_pages.py (includes the scope sweep). Added cases: test_c2_review.py. Each was broken on purpose by mutants/C2_sweep.py.
- Needs-a-person shows exactly the planted alerts and flag; closed ones nowhere; urgent first, then oldest; empty message only when both lists are empty.
- Each alert shows resident, quoted turn, what the companion said, level, status, resident-local time, call link.
- A flag is "changes in conversation", not a diagnosis (page's own words); only while new and only with her own speech_analysis consent.
- Acknowledge saves only its three columns, survives reload, never reopens, refuses other origins and other modes' alerts.
- Every page leaves out rows outside the mode's sources.
- Residents: planted family modes, note statuses, missed calls; newest mood, check-in (never a private rating) and note; answered counts leave out calls still to come.
- Call detail: every turn and move; private, sensitive, wrong memory, guardrail (failed, unsure, whole-call), alert, retold-story and needs-a-person marks.
- Empty messages; database down gives an error banner, no stack trace, no message in the log; her words are never run as HTML.
- Sim rows are tagged SIM. Fake rows never reach sim or live (tests/test_data_mode.py).
- Enum strings come from db/contract.py, SQL and templates included.
- No key is ever printed, logged, committed or served (tests/infra/test_secrets_sentinel.py).

## C2 blocked after the fourth failed review (2026-12-14), waits for JM
Check passes (62 passed, mutant red). C2 is uncommitted. The reviewer found the locked test never
compares the words of the sensitive fact, the wrong memory or the retold story (call.html lines 19,
22, 46), so blanking them passes. The page renders all three correctly today. JM's choice:
- accept C2 without a passing review (as 02 was), adding those three assertions later; or
- one more TEST-CHANGE, after sweeping every displayed value against its database row, then review.

## C2 scope sweep (2026-12-14, after the third review; approved by JM)
152 breaks, one condition at a time, in a throwaway copy. The locked test_c2_pages.py caught 80. It let 72 through: 19 were caught only by test_c2_review.py (marked R), 53 by nothing. All 72 went red with the 32 added cases, now part of the locked test_c2_pages.py. No product bug found, no product code changed.

Gaps, by the case that catches them (test names shortened):
- every_call_page_holds_its_own_things: flag quote of any call (third review's finding); other marks read as flag quotes; passing guardrails shown (R); call guardrail list takes turn guardrails; needs-a-person on a review always (R) and never (R); evidence never; end reason, duration never shown; duration, summary when none; alert turn never; every speaker named as her; move reason never; acknowledge button on a call page (R); error banner leak (also caught by the locked file).
- no_page_shows_a_row_from_another_source: source filter dropped for residents (R), calls (R), alerts (R), flags (R), family note, check-in, call (R), flag quote, call alert, sensitive fact, story; missing call renders instead of 404 (R).
- each_call_query_refuses_another_source: source filter dropped for turns and for reviews; marks() without its call guard.
- every_resident_card_says_exactly_her_own: calls oldest first (R); page-level and no-calls empty messages always; missed colour everywhere and nowhere; story line leaking onto residents.
- resident_with_nothing_yet: "not set" family mode lost; note block without a note; "None" as last name.
- needs_a_person_cards_say_their_own_row: urgent colour everywhere and nowhere; flag quote links to the wrong call.
- card_with_parts_missing: alert with no resident dropped by join; "System" name lost; call link, companion words and flag summary when none; plain metric shown as before/after.
- one_empty_list_is_not_an_empty_page: empty message when only alerts (R) or only flags (R) are empty.
- check_in_answer_is_the_newest_real_one: private rating counted (R); empty answer counted; oldest answer (R).
- family_note_is_the_newest: oldest note (R).
- only_calls_that_were_due_count: pending calls counted as due (R); mood taken from a call that did not complete.
- mood_is_the_newest_one_recorded: empty mood taken as the newest.
- every_alert_not_closed_counts: resident count limited to urgent and same day.
- alerts_of_every_level_show_on_their_call: weekly_trend and system hidden on the call (R); alert with no turn read as a call guardrail.
- whole_call_guardrail: failed guardrail hidden (R); call-wide guardrail repeated on every turn.
- move_shows_only_on_companion_turns: director move on her turn.
- reviews_show_in_order: pass order reversed; empty notes shown as None.
- story cases: retold on a missed call; UTC date instead of hers; another resident's timezone.
- acknowledging_one_alert: the update acknowledges every open alert.
- lookalike_address: origin matched by host prefix only (another port or a longer host passed).
- only_a_sim_row_is_tagged_sim: live rows tagged SIM.
