# B-sim progress

Current milestone: B3 · Speech metrics in code
Status: B3 check passed 2026-12-14 (22 passed, mutant red) under the TEST-CHANGE on main (a5283bd).
Code in scoring/metrics.py, her word lists in scoring/her_words.json. make verify 492 passed.
PAUSED by JM (weekly allowance; voice loop first). Start no new step until told.
B3 is NOT done: its review failed. JM: leave the locked test until after the demo. Then, with a
TEST-CHANGE, add: repeat window days 3 and 10 count, days 2 and 11 do not; a 4-word answer is not
short (test_b3_metrics.py:238 and :139). Then review, then B4, B8, B5, B7.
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
