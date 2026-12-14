
## 2026-12-14T06:14:05Z · B-sim · B1 · locked test changed
Symptom: fixtures/golden/resident/fallback_01.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_02.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_03.wav: locked on main but the lock is gone here; fixtures/golden/resident/fallback_04.wav: locked on main but the lock is gone here; fixtures/golden/scripts/fallback.json: locked on main but the lock is gone here
Root cause: no test was edited. Main gained 6d17150 (new locked golden fixtures) after this branch's last merge, and `audit --against main` reads a branch that is behind as one that dropped the locks.
Rule: run `git log HEAD..main --oneline` right before `progress.py check`; if it lists anything, the orchestrator merges main first (ORCHESTRATOR.md step 0).
Enforced by: not yet (progress.py could say "behind main" instead of blocking)

## 2026-12-14 · B-sim · B1 · make verify-sim failed
Symptom: same seed, two different transcript hashes; the run before it had passed 13 of 13.
Root cause: temperature 0 and a fixed seed do not fix Ollama's answer across cache states; a freshly loaded llama3.1:8b and a warm one diverged on an identical request (request 6 of a call).
Rule: a model-backed reproducibility check must be tried cold and warm before it is trusted, and the sim must put the model in the same state before each call.
Enforced by: sim/llm.py reset() unloads the model at the start of each run (5 of 5 `make verify-sim` passed after it); the test still catches a regression only sometimes

## 2026-12-13 · B-sim · B1 · make verify failed on hand-typed enum values
Symptom: test_no_enum_value_is_typed_by_hand listed 'worried' and 'system' in sim/.
Root cause: only `make verify-sim` had been run, which leaves out tests/contract; a chat role and a keyword happen to be spelled like enum values.
Rule: run the whole `make verify` before calling code ready, not only the area's target.
Enforced by: tests/contract/test_02_promises.py in `make verify`

## 2026-12-14T07:35:35Z · B-sim · B1 · locked test changed
Symptom: fixtures/golden/sample_call.deepgram.json: locked on main but the lock is gone here; fixtures/golden/sample_call.txt: locked on main but the lock is gone here
Root cause: main gained e5369e3 while the last merge's verify ran (3+ min); I ran the check without rechecking.
Rule: after any merge of main, run `git log HEAD..main` again right before `progress.py check`; merge if it lists any.
Enforced by: not yet (progress.py could say "behind main" instead of blocking)

## 2026-12-14T07:44:14Z · B-sim · B1 · review failed
Symptom: test_b1_one_day.py:193 off by one: the unload request from llm.reset (llm.py:55) is counted as a chat, so the turns-plus-one assert passes with a hard-coded rating or one canned line (needs TEST-CHANGE). test_b1_one_day.py:201 same-hash check can pass with llm.reset removed; nothing asserts the unload comes before the first chat. companion.py:24,26 contract.Tone.WORRIED and Move.LAUGH used as sear
Root cause: the flake fix added a non-chat model request the locked test counts; enum members were borrowed as words.
Rule: after adding a request or changing code a locked test counts, recheck its counts; never reuse an enum as a string.
Enforced by: tests/sim/test_b1_one_day.py (counts /api/chat alone; unload before the first chat); enum borrowing by review only
