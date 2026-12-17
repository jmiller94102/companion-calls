
## 2026-12-16T23:50:00Z · C-dash · J3 staff surface · locked test blocks the new surface
Symptom: locked tests/dash/test_c4_family.py fails 2 of 359 after adding the J3 hold reason and lift form: test_the_contract_rule_applies_to_her_and_only_her[urgent alert just now--hold] and [urgent alert closed, six days old--hold]. Its check_shown compares each /family section whole (lines, every test id) and asserts no form.
Root cause: C4 locked the whole staff page before J3 existed; the J3 contract (docs/features/J3.md, DECISIONS 2026-12-16) adds [data-testid='family-reason'] and form[data-testid='lift-hold'] to a held section, so a resident held by a recent urgent alert must show both.
Rule: a new surface on a page with a whole-page locked check needs its TEST-CHANGE requested before (or with) the code; render it only under the contract's exact conditions (the two ReasonCodes J3 names) so unrelated locked cases such as the seeded system hold stay green, and never weaken the surface to dodge the locked test.
Enforced by: TEST-CHANGE requested for tests/dash/test_c4_family.py (expected() adds the reason line, form lines and tags; check_shown allows exactly the lift-hold form where tagged). New behaviour is covered by unlocked tests/dash/test_family_staff_surface.py (21 cases).

## 2026-12-14T06:15:16Z · C-dash · C2 · locked test changed
Symptom: fixtures/golden/resident/fallback_01.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_02.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_03.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_04.wav: locked on main but the lock is gone here; fixtures/golden/scripts/fallback.json: locked on main but the lock is gone here
Root cause: not a changed test. main gained commit 6d17150 (five locked golden fixtures) after this branch's last merge, and `audit --against main` reads every lock main has that the branch lacks as "lock is gone".
Rule: before `progress.py check`, run `git log --oneline HEAD..main`; if it lists anything, ask for main to be merged into the track first.
Enforced by: the gate already refuses (integrity.py against). Proposed to 0-integrator: report "branch is behind main, merge first" without blocking or calling it a changed locked test.

## 2026-12-14T07:07:51Z · C-dash · C2 · review failed
Symptom: dashboard/queries.py:10 consent kind and share_with strings retyped; import ConsentKind and ShareWith from db/contract.py. templates needs.html:9,16, call.html:40, residents.html:27, macros.html:1 retype enum strings; pass the db/contract.py enums in. tests/dash/test_c2_pages.py:139 'not a diagnosis' assert cannot fail, seeded flag summary already contains it (needs TEST-CHANGE, as do the next two
Root cause: enum values were typed by hand in SQL and templates, and the locked check was written without breaking each promise, so several asserts could not fail (seed data already satisfied them, or no row exercised the filter).
Rule: enum values come from db/contract.py everywhere, SQL and templates included; before lock, break each promise on purpose and seed the row that makes the break visible.
Enforced by: tests/dash/test_c2_review.py (enum scan and the missing cases) and tests/dash/mutants/C2_sweep.py.

## 2026-12-14T07:24:42Z · C-dash · C2 · review failed
Symptom: test_c2_pages.py line 139 'not a diagnosis' assert cannot fail, seeded summary already says it; first review raised this, no TEST-CHANGE. test_c2_pages.py lines 145-160 consent changes hit every resident, so dropping the resident filter in queries.py line 10 passes; only unlocked test_c2_review.py line 92 catches it. actions.py line 10 removing the source filter passes the locked check; only unloc
Root cause: the fixes went into an unlocked side file, so the gate's own check still could not fail on three promises.
Rule: a finding about a locked test needs a TEST-CHANGE before the next review; an added file does not fix the gate.
Enforced by: the three cases are now in the locked tests/dash/test_c2_pages.py (TEST-CHANGE 2026-12-14).

## 2026-12-14T08:34:03Z · C-dash · C2 · review failed
Symptom: test_c2_pages.py lines 307-346: the all-calls loop never checks flag-quote (only c304 and consent-off cases do, here and in test_c2_review.py), so dropping the call_id filter at dashboard/queries.py line 112 passes every C2 test while Charlie's flag quote shows on other calls with a turn 7, including other residents'. Assert across all 28 calls that only c304 turn 7 has it (locked file, needs a TE
Root cause: each check asserted a mark on its one planted example, never its absence everywhere else, and the earlier sweeps broke only the promises already listed, not each filter and join.
Rule: for anything scoped to a call or resident, compare every page whole (every test id, every line) on all calls and residents, and break each filter, join and template condition one at a time before lock.
Enforced by: the scope sweep cases in the locked tests/dash/test_c2_pages.py (TEST-CHANGE 2026-12-14).

## 2026-12-14T16:52:11Z · C-dash · C2 · review failed
Symptom: test_c2_pages.py line 338: sensitive fact checked by id only, so dropping its text from call.html line 19 passes. Line 331: wrong memory checked by marker and turn only, so dropping the claim at call.html line 46 passes. Line 339: retold story only counted, so dropping its summary at call.html line 22 passes. Product renders all three correctly. Fix needs a TEST-CHANGE, assertions only.
Root cause: the sweep broke filters, joins and conditions but never the displayed values, so a mark could be found by id, marker or count while its words were blank.
Rule: compare every value a page shows with the words of its own database row, and before lock blank each template expression one at a time.
Enforced by: three word assertions in the locked tests/dash/test_c2_pages.py (accept decision, DECISIONS.md), each shown red with its call.html expression blanked in a throwaway copy. Only these three values are covered by this entry.

## 2026-12-14T20:32:48Z · C-dash · C3 · review failed
Symptom: panels.py line 25 rounding differs from SQL (real::numeric keeps 6 significant digits; 128.49998 shows 128, SQL gives 129). test_c3_trends.py line 206 planted values are exact fractions so cannot catch it. Line 96 invisible trend or baseline lines pass. Lines 182 and 384 untagged text outside sections and cards never asserted. Line 441 writes-nothing compares only 4 tables. trends.html line 25 rea
Root cause: the planted numbers were exact binary fractions, so Python and SQL could not disagree; the drawing check read attributes and computed stroke, never what was painted; the whole-page comparison stopped at the sections and cards; writes-nothing named four tables by hand.
Rule: plant numbers that tell two roundings apart (assert that they do); prove graphics by the pixels they paint; compare the whole page, not only its parts; take the table list from the database.
Enforced by: tests/dash/test_c3_review.py, each case shown red by tests/dash/mutants/C3_review_sweep.py (not yet locked; TEST-CHANGE asked in C-dash.md).

## 2026-12-14T23:00:33Z · C-dash · C3 · review failed
Symptom: test_c3_trends.py lines 640-647 line painting checked by column count only, a transform flipping or shifting the lines passes (trends.html lines 29-30). Lines 204-212 no baseline has spread 0, so a falsy test at panels.py line 56 passes and drops (spread 0.0). Line 807 assert on a constant list cannot fail. C3 decisions not yet in DECISIONS.md. No product defect found.
Root cause: the check proved things were present, not placed or distinct: line painting by column count, no planted zero spread, and one assert on a constant.
Rule: plant the zero and the empty value of every number shown; never assert what cannot fail; give each mode and resident distinct words so a swap or leak shows.
Enforced by: tests/dash/test_c4_family.py plants distinct words per resident and mode. The three C3 gaps stay open until after the demo (JM accepted C3 as is).

## 2026-12-14 · C-dash · C4 · surviving breaks in the hand sweep, before lock
Symptom: breaks "open quote allowed", "private words quotable" and "UTC day" left the C4 check green.
Root cause: the unclosed-quote case used words that fail anyway; the private turn was the quoted words exactly, so the hidden-words rule withheld it too; the UTC-day pattern edited an earlier query (queries.marks) first.
Rule: a case for one rule must pass every other rule, and a break's pattern must match only the line it means to break.
Enforced by: the two changed quote cases and the "as day" sweep pattern, locked with C4; the five survivors are red on rerun.

## 2026-12-15T01:40:31Z · C-dash · C4 · review failed
Symptom: family.py line 51 catches private text only when the whole stored string appears, partial private text reaches the email. family.py line 16 finding list misses memories, fall, fell, worry, flagged, scored. Line 17 pain pattern also matches painting. Line 45 quotes match as substrings and single-quoted speech is unchecked. Line 63 a non-string section value gives 500 for every resident. test_c4_fam
Root cause: the cases used only the examples that the first code already handled (whole secret, one form of each finding word, a quote never said, well-formed sections).
Rule: a case for what may never reach a family must try parts, other forms and other punctuation of it, and a wrongly shaped value; unsure means withheld.
Enforced by: the cases added to tests/dash/test_c4_family.py under JM's TEST-CHANGE of 2026-12-14.

## 2026-12-15T02:10:47Z · C-dash · C4 · review failed
Symptom: family.py private text leaks: Will Harris passes Will came by; private He is dying passes someone who died. queries.py lines 114-116 people.relationship not hidden. Finding words pass: pausing, repetition, unwell, cancer, stroke, tripped, nurse, prescription. Curly ornament quotes and nested single quotes pass unverified. C4_sweep.py and verify_c4.py are locked and stale. No feature file for /fami
Root cause: the guard matches shared words and fixed word lists, and the cases tried only the forms those lists already held, so first names, short private sentences, people.relationship, other health words and other quote marks were never tried.
Rule: list every stored column and every word form that may not reach a family and try each; a word list cannot prove privacy, so the guard is not relied on until it is redesigned.
Enforced by: not enforced yet. C4 stays blocked and unfinished (DECISIONS.md, C-dash resumes); nothing from the family preview is sent or demoed. New cases need a TEST-CHANGE.

## 2026-12-15T03:31:13Z · C-dash · C5 · review failed
Symptom: test_c5_sim.py line 396 real-sim check compares two empty lists, passes with a mission hidden. sim.py line 28 kappa just below zero prints -0.00 where SQL gives 0.00. queries.py line 94 live mode pools sim and live labels with no SIM tag, and neither new page is tested in live mode. test_c5_sim.py line 300 last pass not pinned. Test additions need a TEST-CHANGE.
Root cause: the real-sim case ran against an empty database so two empty lists matched; the planted values never sat just beside a rounding edge (a kappa a hair below zero); the pages were never run in live mode, where sim and live labels meet; and the newest-row case had the newest row also be the one expected.
Rule: a "list equals database" case needs a non-empty database or it is not a case; plant values on both sides of every rounding edge; run each new page in all three modes; when ordering matters, make the wanted row not the newest.
Enforced by: tests/dash/test_c5_review.py covers the two bug cases; the gaps in the locked test are logged by JM's ACCEPT C5 (DECISIONS.md) to fix after the demo.

## 2026-12-15T19:10:17Z · C-dash · C6 · review failed
Symptom: docs/features has no J file for the live view (/live, /live/feed, home-page link); only TEMPLATE.md. docs/ belongs to 0-integrator. No product, test or mutant problem found; 30 of 30 locked tests passed.
Root cause: C-dash can't write docs/, and every new page of C2 to C7 was built and checked without its feature file or journey; nobody asked 0-integrator for one when the milestone started, so the review found it at the end.
Rule: when a milestone adds a page a person will notice, ask 0-integrator for its feature file (docs/features/J*.md) and journey at the start of the milestone, not at review.
Enforced by: review check 7 (feature map) caught it; J6.md and tests/journeys/test_j6_live_view.py now exist on main. C2 to C5 and C7 still have none, logged for after the demo.

## 2026-12-16T21:38:21Z · C-dash · C4 · review failed (second review) · fix landed
Symptom: C4's second review found private names and short phrases, people.relationship, eight finding words, ornament and nested quotes passing dashboard/family.py.
Root cause: the guard was a hand-kept word list and regex set; C7's family_note.py had already solved names and forms on main, but C4 kept its own weaker copy.
Rule: when a sibling module on main already passes the cases a guard misses, port that proven logic (telling_words, same_root, IRREGULAR, IRREGULAR die) instead of extending the old list; add the new cases in an unlocked review file first, red then green.
Enforced by: tests/dash/test_c4_review.py (60 cases, unlocked, red on the old code); needs a TEST-CHANGE to fold into locked tests/dash/test_c4_family.py and C4_sweep.py.

## 2026-12-16T21:42:35Z · C-dash · C4 · review failed (third review)
Symptom: family.py FINDING_WORDS misses most of dashboard/banned_words.txt; stem lying gives ly while lies gives li; queries.py family_hidden misses alerts and clinician_flags; no feature file.
Root cause: the fix added only the words the second review named, not the locked banned list C7 already enforces; hidden text still omitted alerts and flags that C7's hidden_of holds.
Rule: one banned list for the family note and the preview (family_note.banned_hits); hidden_of's tables are the reference for family_hidden, and if a locked test collides, report a TEST-CHANGE instead of dropping the guard.
Enforced by: family.passes calls family_note.banned_hits; family_hidden adds alerts; tests/dash/test_c4_review.py (105 cases). clinician_flags needs a TEST-CHANGE (seeded flag summary says "story"/"two", colliding with the locked test's planted "Cedar story."/"Cedar joy two.").

## 2026-12-16T22:27:54Z · C-dash · C4 · third-review fix, TEST-CHANGE applied
Symptom: adding clinician_flags to family_hidden would withhold the locked test's planted Charlie note, because its filler words ("Cedar story.", "Cedar joy two.") share "story" and "two" with the seeded flag summary.
Root cause: a word-based guard over hidden text collides with any planted filler word that appears in seeded alerts, flags or private rows; the locked plant was written before flags were hidden.
Rule: before adding a new hidden source, run every planted word through the guard against the seeded hidden text; if a locked plant collides, ask for a TEST-CHANGE to rename the filler (same assertions), never weaken the guard or drop the source.
Enforced by: the locked C4 test (sections_for filler renamed to tale/second/next/third; flag excerpt and summary cases) and C4_sweep.py breaks for flags and alerts.

## 2026-12-17T01:38:49Z · C-dash · C4 · check failed
Symptom: exit 1; ImportError while importing test module '/Users/joromini/python-projects/voice-companion/companion-dash/tests/dash/test_c4_family.py' (No module named 'psycopg').
Root cause: progress.py check was run with the system python3 (3.12, no project packages) instead of the locked venv; the check itself never ran, and the second attempt was refused only because this lesson stub was still open.
Rule: run progress.py and the check with the project venv (.venv/bin/python scripts/progress.py check <ID>, or PATH as make verify sets it); never conclude anything from a check that failed at collection.
Enforced by: the check gate refuses an open lesson stub before running; rerun with .venv/bin/python.

## 2026-12-17T01:39:25Z · C-dash · C4 · check failed
Symptom: exit 1; ImportError while importing test module '/Users/joromini/python-projects/voice-companion/companion-dash/tests/dash/test_c4_family.py' again, run as .venv/bin/python scripts/progress.py check C4.
Root cause: progress.py runs the milestone's check command (`pytest ...`) by name on PATH; the venv python did not put .venv/bin first, so the system pytest 3.12 ran without psycopg. The Makefile's PATH export is what selects the locked venv.
Rule: run progress.py check with PATH="$PWD/.venv/bin:$PATH" (or through make), never bare python3/.venv/bin/python without the venv bin first on PATH.
Enforced by: rerun with PATH="$PWD/.venv/bin:$PATH" python3 scripts/progress.py check C4.
