# C-dash progress

JM resumed C-dash for C5, C7 and C6 (docs/DECISIONS.md); C4 is left as committed.
Current milestone: C5, check passed (25 passed, mutant red), waiting for review; not committed. C3 is done (59ec51a).
C5 (2026-12-14): dashboard/sim.py, two templates, three queries, home links. Sweep before lock: 41 breaks, all red.
C5 verify: fresh app on 8768, doctor exit 0 in fake and sim; 9 paths, 21 checks, 0 failed, under logs/evidence/C5/
(20261215T032142 success and reload, T032143 error, T032148 empty, T032208 sim on an empty companion). No cancel action.
C5 lock also picked up tests/dash/verify_c4_changed.py (a C4 helper). No feature file or journey covers these pages.
C5 `make verify`: 736 passed, 30 deselected.
C5 next step: milestone review, then commit, then C7.
C5 after the failed review: fixed a kappa just below zero printing "-0.00", and live mode pooling sim and live labels on
/agreement (now one block per source, sim tagged). Cases: tests/dash/test_c5_review.py (unlocked).
A TEST-CHANGE to the locked C5 check would fold in its four cases: kappa just below zero, live split and tag, a non-empty
sim mission list, last pass over a newer row. The list case plants sim rows in the fake database; the real start reads
`companion`, which a test cannot write, so requiring a non-empty list there needs a real sim run first.
Open for 0-integrator: compare the sim residents' private ratings too? Build missions on vs off somewhere?
C4 is BLOCKED after its second failed review; committed as unfinished work.
Decisions to log (C5):
- Ratings agreement = judge's last pass vs each human label, quadratic weighted kappa; sim_private ratings not compared.
- /missions and /agreement are linked from the home page only; missions on vs off is not built.
DO NOT rely on the family preview's guard yet, and C7 must not send through it. Open from the second review:
- Private text can leak: "Will Harris" passes "Will came by"; private "He is dying" passes "someone who died".
- people.relationship is not hidden (queries.py): a private person's "boyfriend" still shows.
- Finding and health words pass: pausing, repetition, unwell, cancer, stroke, tripped, nurse, prescription.
- Unverified quotes pass in ornament quotes and nested single quotes.
- Stale locked files: mutants/C4_sweep.py (no data-mode guard, old patterns), verify_c4.py (expects a 500).
- No feature file for /family (0-integrator).
C4 status (2026-12-14): locked check 251 passed, mutant red; `make verify` 711 passed, 30 deselected; main merged (e0ea990).
C4 verify: fresh app on 8768, doctor exit 0. tests/dash/verify_c4.py (locked) now gives 28 checks, 2 failed: its
error-crash step still expects the old 500 from a badly shaped note (logs/evidence/C4/20261215T020817-*).
tests/dash/verify_c4_changed.py covers that and a real crash: 9 checks, 0 failed (logs/evidence/C4/20261215T020838-*).
verify_c4.py's crash step needs a TEST-CHANGE. The locked test's seeded-week word check still misses words beside
punctuation; test_no_finding_word_on_the_seeded_week_even_beside_punctuation in the same file covers it.
C4 lock: locked while dashboard/family.py existed but was not loaded by the app (red), then wired, as for C3.
C4 sweep: the full run left five survivors. Three were weak cases (two test cases and one sweep pattern, fixed before lock);
all five are red on rerun. The other breaks were not rerun after those edits.
C4 after the failed review (2026-12-14): privacy, finding-word, quote and note-shape findings fixed in dashboard/family.py;
the review cases were added to the locked test under JM's TEST-CHANGE. A badly shaped note now withholds only itself.
C4 guard limits: any one telling word shared with a private or sensitive text withholds the note (so real notes will often
be withheld); a synonym or a paraphrase with no shared word is not caught. C7 reuses `family.passes`.
C4 still open: tests/dash/mutants/C4_sweep.py (locked) copies .env and never calls assert_data_mode(), and some of its
edit patterns no longer match family.py, so it stops at startup. Both need a TEST-CHANGE.
C4 next step: milestone review, then commit.

Decisions to log
- C7's family note must pass dashboard/family.py `passes(note, lines, hidden)`: one shared telling word withholds it.

Earlier (C3), kept for reference:
Status (2026-12-14): locked check 44 passed, mutant red; `make verify` 460 passed, 30 deselected.
The review cases are now inside tests/dash/test_c3_trends.py (test_c3_review.py deleted); whole-page and painted-chart
assertions run at the end of every check_trends and check_alerts; "from 1 call" is fixed in trends.html. A full run takes about 3 minutes.
Banner fix (separate commit): refused and failed requests are now pages with the mode banner; test tests/dash/test_c2_banner.py (7 passed, was 7 failed).
Verify skill redone (fresh app on 8768, doctor exit 0, stopped afterwards; 73 checks, 0 failed), all under logs/evidence/C3/20261214T225743-*:
success, one-call-wording, reload, empty, error-not-found, error-not-allowed, error-crash, error-database-down-trends,
error-database-down-alerts. C3 has no cancel action. C3_review_sweep.py now runs against the merged file (not rerun).
How C3 was locked: check written first and seen red; code written in dashboard/panels.py, not loaded by the app; swept in temporary
copies (120 of 120 breaks red); locked while still unloaded (red); then wired in app.py and the nav.
Next step: milestone review, then commit, then C4.
Open questions:
- Each chart scales to its own values and baseline, so ordinary variation looks large. Scale to baseline plus or minus spread?
- Weekly trend and system alerts cannot be acknowledged anywhere (acknowledge is only on needs-a-person).
- For 0-integrator: no docs/features/J*.md or journey covers these pages, so a journey path is missing.
- test_c2_review.py and mutants/C2_sweep.py were locked by the earlier relock; does 0-integrator want that?
Decisions to log:
- C4: the family preview renders from family_updates.sections, not body_md, so C7 must keep the two in step.
- C4: /family is linked from the home page, not the nav, because the locked C3 test fixes the nav list.
- C3: speech trend lines and baselines need her own speech_analysis consent shared with a clinician.
- C3: trends draws words_per_minute, long_pause_count, fillers_per_100w, reply_delay_ms_median, repeats_across_days; B-sim writes their speech_baselines rows; quality_ok=false calls are left out.
- C3: /alerts lists every alert not closed, all four levels, read-only.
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

## C5 promises
Locked check: test_c5_sim.py. Each was broken once in a throwaway copy before the lock (sweep script kept out of git).
- /missions lists every mission of this mode's sources, oldest call first, each card and the whole page equal to its rows.
- Each card: resident, SIM tag, her local call time, call status, call link, sim run label, day and missions on or off.
- Each goal: its words, kind, status, covered turn (0 included), who added it, why; none of another mission's.
- /agreement: judge's last pass against each human label, weighted kappa (quadratic), overall and per score, equals SQL.
- A score either side left empty is not compared; no variation is "not defined"; counts of calls, labelers, same, pairs.
- Sim mode: amber SIMULATED banner, every mission tagged SIM, no fake row. A real sim start reads companion.
- Each query filters by source; empty messages; database down or a crash is a banner page; words never run as HTML.
- Opening either page writes to no table; both linked from the home page (not the nav, which the C3 test fixes).

## C4 promises
Locked check: test_c4_family.py. Each was broken on purpose by mutants/C4_sweep.py (run by hand, breaks temporary copies only).
- Every resident's section, line by line and nothing else on the page; her own words, recipients and family name; newest note only.
- Mode is the strictest of the stored status, the note's mode and db/contract.py family_update_mode; hold shows no email and none of its words.
- Quiet: at most two moments, things to talk about, the days line, a plain subject; no week sentence, story, people or gentle note.
- No email without her own family_update consent, an active recipient and written sections; the reason is said.
- Never findings: a note holding a finding word is withheld. Quotes are hers, word for word, not private, from that week in her time.
- Nothing private or sensitive of hers (turns, facts, episodes, stories, people) reaches a preview.
- Only this mode's sources; sim rows tagged SIM; viewing writes to no table; database down or a crash is a banner page.
- Text never runs as HTML; banner; linked from the home page. No key printed (tests/infra/test_secrets_sentinel.py).

## C3 promises
Locked check: test_c3_trends.py. Each was broken on purpose by mutants/C3_sweep.py (run by hand, breaks temporary copies only).
- Every resident has five trend lines; every value equals its own row, rounded as SQL rounds; oldest first; her local time; call link.
- Baseline median, spread, call count and window are her own; a missing or partial baseline is said, never invented.
- Drawn lines: time left to right, higher number higher, baseline on the same scale.
- A missing value is never zero; poor-quality calls are left out and counted.
- Speech measures only with her own speech_analysis consent, on the page and in each query.
- Alerts panel: every alert not closed, all levels, urgent first then oldest; each card equals its row; no button.
- Only this mode's sources, on pages and queries; sim rows tagged SIM; opening a page writes nothing.
- Empty messages; database down gives the banner and no stack trace; names and her words never run as HTML.
- Banner on both pages; both linked from every page; no illness or decline words; "not a diagnosis".
- Standing: enum strings from db/contract.py (test_c2_review.py scan); no key printed (tests/infra/test_secrets_sentinel.py).
- Banner fix (test_c2_banner.py): 403, 404, 405, 422, 500 are pages with the banner and no detail.

## C3 after the first failed review (2026-12-14)
Product fix: dashboard/queries.py reads words_per_minute, fillers_per_100w, median and spread as `::numeric`, so the page
rounds the number SQL rounds. Added cases: tests/dash/test_c3_review.py (14). Sweep: tests/dash/mutants/C3_review_sweep.py.
The wider pass found no further product bug.
After the fix: locked check 29 passed, C3.sh red (run in a temporary copy), `make verify` 459 passed, 30 slow/live deselected.
Sweep: 47 breaks, 46 red on the first run; the spread one survived a weak planted value, which was strengthened, and the
four rounding breaks then went red. The verify skill was not rerun after the rounding fix.

TEST-CHANGE (JM approved, docs/DECISIONS.md) applied 2026-12-14: unlocked, review cases moved in, "1 call" wording and its
case added (seen red before the template fix), relocked at 44 with --allow-green, gate PASS. The old four-table
writes check is kept; the all-table one (test_no_page_writes_to_any_table) is added beside it.
Open, seen during verify: a 500 (not a database error) writes the full traceback, exception message included, to the
server log. Database errors do not. The page itself shows no detail.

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

## C3 accepted by JM as is (2026-12-14), for 0-integrator to log
No product defect found. Known test gaps, to fix after the demo:
- Chart lines drawn flipped or shifted still pass (painting is checked by column count only).
- No baseline has spread 0, so a "(spread 0.0)" could be dropped unnoticed.
- The assert that the resident list has 4 entries cannot fail.
