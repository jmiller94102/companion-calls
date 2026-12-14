# B-sim progress

Current milestone: B2 · Memory extractor
Status: B2 done 2026-12-14, accepted by JM, not reviewed (ACCEPT entry on main, 7d77cbd); check 96
passed, mutant red. Next: replay the model in make verify (main 413c4bc), then B3.
Open questions (limits kept on purpose): the prompt was tuned on the labeled set, so its
precision and recall overstate new calls. Dates use listed past verbs: an unlisted tense gives
no date; a past verb in a side clause ("the pills the doctor gave me on Monday") can still date
a habit. A name that is also a word on the list (Bill) is treated as sensitive. A story's level
comes from its cited line, not from later lines that continue it. A day named after a reporting
verb needs its own past tense, so "Fred told me a joke on Monday" now gets no date; only the
listed reporting verbs count ("she rang to remind me he comes on Sunday" is still dated).
Decisions to log:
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
