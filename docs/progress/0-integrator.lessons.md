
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
