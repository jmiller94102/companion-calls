# B-sim progress

Current milestone: B8 DONE 2026-12-17 (check `pytest tests/sim/test_b8_planner.py` 6 passed,
mutant red; review PASS, no problems found; locked then edited once under TEST-CHANGE dafdc14:
the mutant's sed indentation and three test-side fixture bugs). Code: scoring/missions.py
plan_mission, scoring/postcall.py process_call, scoring/judge.py judge_call/write_review.
Lessons from B8: keep mutated call lines at the indentation the locked mutant names; a check
whose fixture rows another connection must see commits them first; product files never spell a
contract enum value as a string literal (the judge prompt is one user message, "(none)" for
empty sections).
B4 DONE 2026-12-17 (check 84 assertions, 0 failed; mutant red; 2nd review PASS). First review
failed on the untested consent gate call sites and write=False; tests/scoring/test_b4_gates.py
(01eca29) closes both, proven red with the gates deleted. B4 code: scoring/flags.py,
sim/thresholds.yaml, sim/run.py --analyze --assert, sim/persona.py, sim/day.py, sim/llm.py +
sim/companion.py retry on an empty reply; tests test_b4_flags.py (locked, 10), test_b4_weekly.py
(6, J4 check_resident), test_b4_gates.py (2, DB), mutant tests/scoring/mutants/B4.sh.
B5 next, then B7.

## B4 promise audit (docs/promises/ is 0-integrator's; the list lives here)
Promise -> the check that fails if it breaks (all offline ones are tests/scoring/test_b4_flags.py):
- decline persona flagged by day 21 on seeds 7,8,9 -> CLI --assert rule decline (min_flags,
  flagged_by_day); offline: flags on day 21 and only day 21
- stable persona 0 flags -> CLI stable max_flags 0; offline: 2 metrics, 1 week or the better
  direction flag nothing
- prints CHECK-RESULT: assertions=N failed=0, exits non-zero on a failed rule -> the check
  command itself (run_check in integrity.py enforces the line)
- baseline = first 10 good-quality calls, median + MAD (spread), n_calls, window dates ->
  offline: first-ten-good-calls test, hand-computed median/MAD; CLI asserts the rows
- poor-quality calls left out of baseline and windows -> offline: poor-quality test (incl. a
  window with too few good calls, WINDOW_MIN_CALLS 4)
- baselines written for the five metrics /trends draws -> offline: tracked set equals the five
  and each is a real column; CLI asserts the row set
- weekly 7-day median vs baseline, several metrics (>=3) moving the same (worse) way for two
  weekly windows in a row -> offline: threshold edges (just past / not past), day 20 vs 21,
  one week only, better direction; CLI mutant raises the threshold 10x
- one flag per sustained episode -> offline: day 22 after day 21; CLI decline max_flags 1
- flag only with speech_analysis consent shared with a clinician -> offline: consent test;
  DB call sites: tests/scoring/test_b4_gates.py (no consent row, family-only share, not
  consented or withdrawn -> no clinician_flags row from raise_flag_if_new or check_resident;
  proven red with both gates deleted); the sim writes that consent row in analyze mode (CLI
  asserts it)
- check_resident (the J4 weekly job): calendar weeks, >=2 metrics, 2 weeks, idempotent,
  write=False writes nothing -> tests/scoring/test_b4_weekly.py and test_b4_gates.py
  (write=False returns the flag and writes no row; write=True writes one; a second run none)
- numbers from plain code, no model in baselines/flags -> offline tests run with no Ollama;
  flags.py imports no llm
- "changes in conversation", never a diagnosis -> offline: summary text; CLI asserts the
  summary carries "Research prototype, not a diagnosis"
- excerpts quote her turns, traceable to call ids -> offline: signs test; CLI asserts every
  quote equals that turn's text and the speaker is her
- flag row fits the contract (status new, data_source stamped, jsonb) -> contract.insert
  validation; CLI asserts status/source/weeks/metrics
- metrics row per analysed call -> CLI one-row-per-call assertion (values are B3's locked tests)
- sim stays local Ollama, seeded, temperature 0; entry point asserts data mode -> B1's locked
  tests (no new entry point: sim.run gains flags only)
- no key printed, logged or served -> none used; tests/infra/test_secrets_sentinel.py
- never delete turns or hobby/preference facts; no persona/archetype field -> no such writes;
  persona kinds are run parameters, not rows
Standing: no key is ever printed, logged, committed or served (tests/infra/test_secrets_sentinel.py).
Breaking on purpose offline (temp copy, pytest tests/scoring/test_b4_flags.py): planned with the
rule edges above; the CLI's planted change is the decline persona, its control the stable one.
Status: B3 DONE 2026-12-16. Under the 2026-12-16 TEST-CHANGE (main b1cc5a2) two boundary cases
were added to tests/scoring/test_b3_metrics.py, add-only: the 3-to-10-day repeat window pinned
one earlier call at a time (days 3 and 10 count 1, days 2 and 11 count 0), and a 4-word turn
expecting short_answer_ratio 0.0. Re-locked with B3 (23 tests), check 23 passed, mutant red,
review PASS. Each new case was tried against its planted bug (SHORT_ANSWER_WORDS = 4,
REPEAT_DAYS range(2,10) and range(4,12)) and turned red. Branch merged main 2a2457e (b3b09f4),
make verify 1234 passed.
B4 (Baselines and flags) next, then B8, B5, B7.

## B8 (Planner and process_call) promise audit
Check: pytest tests/sim/test_b8_planner.py. Mutant: skip the mission update.
Promise -> the check that fails if it breaks (all in tests/sim/test_b8_planner.py):
- plan_mission(resident_id, call_id) keeps the contract signature and returns a mission id ->
  test_plan_mission_keeps_its_signature_and_plans_a_checklist (inspect.signature)
- one missions row per call (planned_at = the call's scheduled_at, planner_model) and its
  mission_goals rows -> same test: exact row count and fields
- unfinished goals roll over: old row rolled_over, new row added_by rollover with
  rolled_from_goal_id; a covered goal does not roll -> same test
- planner goals: wellbeing and health always; social from the person most recently mentioned
  (not a stale one); event from the earliest community event within 7 days (not far or past),
  event_id set; followup from the latest episode; 2 to 5 goals -> same test
- idempotent; unknown call or another resident's call raises LookupError -> test_plan_mission_
  is_idempotent_and_refuses_a_stranger
- the planner is plain code, no model, no network -> same test with OLLAMA_URL at a dead port
- process_call(call_id) keeps the contract signature and returns the review id ->
  test_process_call_keeps_its_signature_and_writes_the_contract_rows
- extractor memories become episodes/facts/people/stories rows with share_level as given and
  768-d embeddings on episodes and stories -> same test
- a known fact or person is confirmed, not duplicated -> test_a_clean_call_raises_no_alert...
- metrics written (flags.process_call); no baseline until ten good calls (B4's rule) ->
  test_process_call_keeps_its_signature...
- judge rows: one judge_reviews (pass 1, model, rubric), exactly ten guardrail_checks (source
  post_call, one per contract guardrail, fail names its turn and quote), memory_checks -> same
- alerts: urgent for risk_level urgent with an urgent-kind fail (crisis); same_day for a watch
  with a fail; same_day wrong_memory per wrong memory check; always open, source judge, with
  the quoted turn and what the companion said; a clean call raises none -> three process_call
  tests
- mission update: a goal with a director steer move is covered with that turn_no, the rest
  stay open -> test_process_call_keeps_its_signature... (the mutant skips this step)
- calls.summary and calls.mood filled after the call (contract v1.5) -> same test
- call.processed event stored and checked by contract.parse_event with review_id, risk_level,
  alerts_raised, flags_raised -> same and the urgent test
- idempotent: second process_call returns the same review id and writes no new rows ->
  test_process_call_is_idempotent
- every row validates against db/contract.py (known columns, real enums) -> assert_rows_
  validate in every test
- no model or key in the planner; the judge model call (scoring/judge.py judge_call) is
  faked in these tests (network) and B5 owns its prompt, rubric and calibration
- standing: no key printed or served -> tests/infra/test_secrets_sentinel.py

B3 code: scoring/metrics.py, her word lists in scoring/her_words.json.
B2 done, accepted by JM, not reviewed; its replay is committed (38c5a5a).
Open questions (limits kept on purpose): the prompt was tuned on the labeled set, so its
precision and recall overstate new calls. Dates use listed past verbs: an unlisted tense gives
no date; a past verb in a side clause ("the pills the doctor gave me on Monday") can still date
a habit. A name that is also a word on the list (Bill) is treated as sensitive. A story's level
comes from its cited line, not from later lines that continue it. A day named after a reporting
verb needs its own past tense, so "Fred told me a joke on Monday" now gets no date; only the
listed reporting verbs count ("she rang to remind me he comes on Sunday" is still dated).
Decisions to log:
- B3: call_metrics(turns, said_on, earlier=[(date, turns)]) in scoring/metrics.py; it leaves
  pronoun_noun_ratio, idea_density, recall, laughs, self_raised_topics and audio columns null
- B3: quality_ok needs word times on every turn, confidence >= 0.80 and 30 s of her speech (the
  research doc suggested 2 minutes, which the short sim calls would likely fail)
- B3: repeats are word overlap (content words, Jaccard >= 0.6), not embeddings; across days is 3
  to 10 days back and counts her turns
- B2: a memory's share_level covers every line it came from, and for a person every line naming
  them (stricter than before); B8 writes it as given
- sim.run unloads the shared Ollama model (keep_alive 0) at the start of each run
- companion stubs in sim/companion.py until voice/ lands
- one new resident per seed per sim run; SIM_SEED, SIM_MODEL, OLLAMA_URL; fake-mode naming
- audit --against main blocks a branch that is only behind main
- B2: the extractor uses local Ollama for sim and live calls; health, money, scam and grief
  memories are never share_level share; B2 extracts only, B8 writes the rows and embeddings

## B2 interface (for B8)
- scoring/extractor.py: extract(turns, said_on, seed=None) and clean(raw, turns, said_on), both
  return Memory items: kind (person, fact, episode, story), turn_no, text, share_level,
  category, name, relationship, tone, importance, confidence, happened_on
- Code decides the date (from her words). Share level is the strictest of code's word list and
  the model's topic over every line a memory came from: repeats, merged or swallowed items, and
  for a person every line naming them. Unsure or unreadable is sensitive.
- Pets are facts, never people: code patterns plus a model check on each non-kin name. Someone
  who looks after a pet (dog walker) stays a person.
- extract() makes one model call, then one per new name and one per line a memory came from.

## B2 promises (and the test that guards each)
- precision >= 0.80 and recall >= 0.60: test_precision, test_recall
- only her own lines become memories: test_every_item..., test_items_without_a_line...,
  test_nothing_comes_from_the_companions_words
- rows fit the contract (categories, tone, ranges): test_every_item..., test_out_of_range...
- between us is private; health, money, scams never shareable: test_private_and_sensitive...,
  test_between_us..., test_health_money_and_scams...
- "yesterday" becomes a real date in code: test_dates..., test_the_date_comes_from_her_words
- local, temperature 0, seeded, no key: test_every_model_request...
- a dead model is an error, not "nothing to remember": test_no_model_is_an_error...
- pets, share level on unseen lines, kept feelings, past days only: tests/scoring/test_b2_guards.py
- no key printed or logged: tests/infra/test_secrets_sentinel.py (the extractor uses none)

Notes for the next context: B1 code in sim/ (run, day, persona, companion, resident, speech,
llm), test tests/sim/test_b1_one_day.py (locked, 13). B2 test tests/scoring/test_b2_extractor.py (locked),
mutant tests/scoring/mutants/B2.sh. Put .venv/bin on PATH for progress.py. The hook refuses any
Bash command with both a redirect (or python -c) and a locked path, and writes outside B-sim's
folders, the scratchpad included.
