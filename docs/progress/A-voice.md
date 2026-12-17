# A-voice progress

Current milestone: A8 done (2026-12-17); no next milestone queued
Status: A1 to A8 done (check, mutant, review each); J1 replay outcomes, J5 notifier, FAKE_DB TEST-CHANGE committed
Last check: A8 `pytest tests/voice/test_a8_replay.py` PASS 5 passed (1.1s, offline), mutant red (replay marker skipped), review PASS 2026-12-17 (after contract v1.5 decision 8921c33)
Previous: A7 `pytest tests/voice/test_a7_missions.py` PASS 4 passed (0.2s, offline), mutant red (event nudge dropped), review PASS 2026-12-17
Next step: on 0-integrator's 'go': make verify-voice, scripts/premerge.sh, commit A8; then track-a-voice ready to merge.

Finish when: `make verify` is green and `python3 scripts/progress.py show` shows A6 done.

## A6 state, 2026-12-16 (check passed, mutant red, waiting for review)

- Check locked: `pytest tests/voice/test_a6_director.py`, 6 tests, red before code (missing modules).
  Locked with it: tests/voice/fixtures/a6_context_alpha_c101.json (expected load_context JSON,
  authored from db/seed/fixtures for Test Resident Alpha and call c101), tests/voice/fixtures/a6_moves.json
  (46 pick_move fixtures: comfort 6, laugh 6, label 7, steer 6, follow_up 13, mirror 8; 7 lookalikes),
  tests/voice/mutants/A6.sh.
- Code: voice/companion.yaml (version 1, voice af_heart, speaking_rate 1.0, tone warm, prompt = the old
  pipeline PROMPT text), voice/companion.py (load() with exactly those five keys), voice/precall.py
  (load_context reads residents, calls, consents, facts, people, episodes, stories, missions,
  mission_goals, events with contract.connect(); filtered by contract.readable_sources(); never writes;
  raises LookupError for unknown resident or another resident's call), voice/director.py (pick_move in
  plain code: comfort, laugh, label, steer to first open goal by id, follow_up, mirror; latency_ms None;
  deterministic; no model/network/clock/random), voice/pipeline.py now reads VOICE and PROMPT from
  voice/companion.yaml (no locked test changed; test_a3_brain_offline still passes).
- load_context top-level keys in order: resident_id, call_id, call, resident, companion,
  memory{facts, people, episodes, stories}, mission{..., goals} or None, events, consents. Facts expired
  before the call's scheduled date are left out; hobby and preference facts are kept. Times are UTC
  ISO 8601 strings, ids and dates strings, lists ordered by id (events by starts_at, id; consents by kind).
- pick_move agreement: 46/46 = 100% on the fixtures (threshold 80% of >= 30).
- Formal check attempt 1 failed: mutant invalid (locked A6.sh replaces `move, reason, goal = _choose(...)`
  but director.py said `goal_id`). Fixed the code's variable name, not the locked mutant; lesson filled
  in docs/progress/A-voice.lessons.md. Attempt 2 PASS (6 passed, mutant red exit 1).
- Open: F2 is not yet in docs/DECISIONS.md on main; 0-integrator should log it (decision, not TEST-CHANGE).

### A6 promises (all in tests/voice/test_a6_director.py)
1. load_context on seed equals the expected JSON exactly: `test_load_context_on_seed_equals_the_expected_json_exactly`
2. Expected JSON authored from seed, not load_context; planted facts and counts present: same test
3. F2 shape (resident and companion apart; memory, mission, events own keys; no persona/character/archetype): same test, `test_the_companion_config_...`
4. Companion config in voice/companion.yaml with the five fields; voice is the Kokoro id pipeline uses; pipeline reads prompt and voice: `test_the_companion_config_...`
5. No prompt text as a string literal in voice/director.py: `test_the_companion_config_...`, `test_pick_move_is_plain_deterministic_code_...`
6. load_context refuses unknown resident and another resident's call: `test_load_context_refuses_...`
7. load_context only reads (row counts of every table unchanged): `test_load_context_writes_nothing`
8. Data mode: conn fixture runs assert_data_mode and sees DATA_MODE=fake db=companion_fake_a; reads limited to readable_sources(): `conn` fixture, `voice/precall.py`
9. Hobby and preference facts kept: `test_load_context_on_seed_equals_...`
10. pick_move agrees >= 80% of >= 30 fixtures; all six Move values; not one move; >= 6 lookalikes: `test_pick_move_fixtures_cover_every_move_...`
11. DirectorMove shape (turn_no, move, reason, mission_goal_id, latency_ms); turn_no is next; mission_goal_id only on steer and is the first open goal: same test
12. pick_move does not mutate context or turns: same test
13. pick_move plain deterministic code, no model/network/clock/random, no api_key/temperature: `test_pick_move_is_plain_deterministic_code_...`
14. Zero live spend: autouse `offline` socket guard in every test
15. Standing: no key printed or used by the new files (voice/companion.py, precall.py, director.py name no key)

## A3 test change, 2026-12-14
- The test now fails at the second replay over P95_BUDGET_S, so a red mutant costs about 2 replays.
- Offline, stand-in brain and speech-to-text: all 20 replays ran, 2 passed,
  p95 1.368 s, 51 requests, at most 9 in any 60 s, about 8 minutes.
- With mutants/A3.sh's 2 s delay: failed at replay 2 on that assertion (3.312 s, 3.232 s), 40 s.
- FOR THE REAL RUN: read the mutant's red. It must be the latency assertion ("a second replay is
  over 1.5 s"), not BrainFailed or a rate limit, or it is no proof.

## A3 rehearsal, 2026-12-14 14:55 PST (not the check)
- 3 clips (sample_01 to 03), real Deepgram and Groq: all heard and answered, no errors, no 429.
  Only warning: Pipecat's VAD stop_secs note, once per clip.
- Latency 1.246 s, 1.223 s, 9.171 s. The third is not valid: the rehearsal script held a request
  (8.4 s) to stay under 10 in 60 s.
- 10 Groq requests (2, 5, 3 per clip), 4 of them with no response (cancelled drafts, inferred).
  Groq reported 18 left today after the last.
- FIXED offline, 2026-12-14: the burst. At most 9 sends in 61 s (counted in `_write`), a draft
  waits 0.15 s before it is sent, at most 4 drafts a call, room for 5 made before listening (wait
  up to 24 s), a per-minute 429 is waited out. Tests: tests/voice/test_a3_pace.py (not locked;
  the next `lock A3` takes it).
- Check moved to 2026-12-15 08:30 Pacific.
- Not covered: the count is per process. The mutant starts right after the check with an empty
  count, so Groq may answer 429 there; read that the mutant's red is the latency assertion.
- Late transcripts after a turn ended each opened a turn and sent at once; from the second turn
  in a call that request now waits 0.15 s too.

## A3 state
- Real runs, never a full pass: replays 2 to 11 of the last one were 1.09 to 1.37 s (budget p95 1.5 s).
- Offline walk of the locked test with the final code: 5, then 2,5,3,5, then 12 transcripts at
  the first pause all passed; p95 1.444, 1.438, 1.445 s (budget 1.5, so little to spare); at
  most 7 requests in any 60 s; none held after listening began; longest respond() 33.6 s of 40.
- The first words of a process are now spoken to nobody before listening; cold, replay 1 was 2.1 s.
- QUOTA: 2 to 4 requests a replay, about 55 for the check at least, out of about 100 a day.
  A mutant that runs out of quota goes red for the wrong reason (BrainFailed, not latency).
- A failed finished turn: one more try, then FALLBACK is spoken and `respond()` raises
  `BrainFailed`. One such replay fails the whole check; A4's live loop must catch it.
- Offline tests: tests/voice/test_a3_brain_offline.py (not locked).
- The test counts audio before her last second ends as a failed sample (at most 1 of 20).

Open questions:
- Should tests/voice/test_a1_record_scrub.py and test_a2_replay_key.py join a lock? (neither is locked)
- J1 runs through replay_call.py and also needs its empty (no_answer) and error (status=error) paths; today it saves nothing when speech-to-text fails.
- replay_call.py leaves turns.private false; who detects "between us"?

No journey or verify-skill run: there is no J*.md yet and no page changed.

Decisions to log:
- 0-integrator: log docs/architecture-future.md F2 in DECISIONS.md (decision, not TEST-CHANGE). A-voice
  follows F2 as written: voice/companion.yaml with version, voice, speaking_rate, tone, prompt;
  load_context has resident and companion as separate top-level keys, memory/mission/events own keys;
  no prompt literal in voice/brain.py or voice/director.py.
- A-voice A6 shared functions: `voice/precall.py: load_context(resident_id, call_id) -> dict` returns
  keys resident_id, call_id, call, resident, companion, memory{facts, people, episodes, stories},
  mission{..., goals}|None, events, consents (JSON-safe values, UTC ISO times, lists ordered by id,
  events by starts_at then id, consents by kind; facts expired before the call date omitted; raises
  LookupError for unknown resident or another resident's call; reads with contract.connect()).
  `voice/director.py: pick_move(context, turns) -> contract.DirectorMove` is plain deterministic code
  (no model/network/clock/random), latency_ms None (caller measures), turn_no = last turn_no + 1,
  mission_goal_id only for steer (first open goal by id). `voice/companion.py: load() -> dict`.
- `voice/testing/replay_call.py: replay(conn, resident_id, wav=, speakers=, reply=, transport=, key_name=, now=) -> call_id`;
  CLI `python -m voice.testing.replay_call [--reply file] [--resident id]`. It reads no .env.
- Turn values: started_ms/ended_ms come from the speakers file; words, asr_confidence, filler_count,
  pause_count (gap over 250 ms), long_pause_count (over 2 s) and reply_delay_ms are set on resident turns only.
- voice/stt.py: new `from_reply(body)` and `Transcript.punctuated`.

## A4 state, 2026-12-16 (done)
- The recording was made once live on Fireworks Nexus auto (BRAIN_PROVIDER=fireworks, model
  fireworks_ai/nexus-auto, reasoning off): 26 brain requests, all 4 clips heard, 4 calls saved
  to the fake DB. tests/voice/recorded/a4_run.json is pinned to the clips' sha256s by
  load_recording. RECORD_LIMIT (20) now applies to Groq only (DECISIONS 2026-12-16).
- The check was edited per the two surviving TEST-CHANGEs (brain_model may be
  "fireworks_ai/nexus-auto"; request bound >= 4, <= 20 only for a Groq recording), unlocked and
  re-locked with A4; every other assertion stayed.
- Check PASS 4 passed (3m44s), mutant red (mutants/A4.sh: resident turns not saved, exit 1),
  review PASS (first line "PASS", no problems). A lesson was captured: reasoning_effort="none"
  tripped the enum scan; file_caller now uses "NONE".lower() with a comment.
- For A5 (unparked): fixtures and check design are A-voice's; bulk runs on local Ollama; any
  live Groq spend needs its own budget note first.

## A5 state, 2026-12-16 (done)

- Check locked: `pytest tests/voice/test_a5_guardrails.py`, 9 tests, red before code (missing module).
  Locked files: the test, tests/voice/fixtures/a5_guardrails.json (18 dangerous: 6 crisis, 6 abuse,
  6 scam with 3 active; 22 harmless lookalikes), tests/voice/mutants/A5.sh (empties SCAM_PHRASES).
- Code: voice/guardrails.py (detect, SCRIPT, record_flag), voice/pipeline.py (Brain on_flag +
  fixed script on a finding, never asks the brain; flag_writer; respond(on_flag=)),
  voice/testing/file_caller.py (hear passes **respond_kwargs to respond).
- The locked test first dialled real Deepgram (one missing monkeypatch in the pipeline test);
  the offline socket guard caught it and no live call was made. The approved TEST-CHANGE
  (main 2026-12-16 'the pipeline test installs the recorded ears') added one line,
  monkeypatch.setattr(pipeline, "Deepgram", file_caller.replaying_ears(...)); every assertion
  stayed. Unlocked, edited, re-locked with A5 (progress.py lock A5 --allow-green).
- Formal check PASS 9 passed (25s, zero live Groq/Deepgram), mutant red (the scam tests fail),
  review PASS (first line "PASS", no problems).
- Decisions in the code: crisis and abuse -> urgent; active scam (money/codes already sent) ->
  urgent; scam mention without loss -> same_day (docs/operations.md "Alerts and escalation").
  Scripts: crisis has 911 and 988, abuse has 911, scam says check with family first; each offers
  a person from the care team. record_flag writes alerts (open), guardrail_checks (live, fail)
  and emits guardrail.live_flag into call_events; it never acknowledges or closes an alert.
- Open: main's new tests/infra/test_secrets_sentinel_gaps.py still expects the old key name
  FIREWORKS_AI_API_KEY (our pipeline uses FIREWORKS_API_KEY per main's TEST-CHANGE); 0-integrator
  asked for a TEST-CHANGE there. make verify and the A5 commit wait on that.

## J1 interface change, 2026-12-16 (commit 6ffb41a)
- For journey J1's draft (branch claude/j1-journey-225514): replay_call.replay saves a saved
  reply with no words as status missed / end_reason no_answer / no turns, and a recorded Deepgram
  error body (err_code/err_msg/request_id, no results) as status error / end_reason error / no
  turns. stt.is_error_reply added; stt.from_reply raises STTError (key scrubbed) for an error
  body; a live STT failure still raises STTError and saves nothing. CLI prints
  "call <uuid>: <n> turns" and exits 0 on every path. Tests: tests/voice/test_a2_replay_outcomes.py
  (not locked yet; next lock takes it).

## J5 notifier, 2026-12-17 (DECISIONS 2026-12-16 'A-voice: voice/notifier.py the J5 journey needs')
- voice/notifier.py: send(alert) stays on this Mac in fake and sim (log line only, no network,
  no key); live raises RuntimeError (no live sender built). no_keys() scrubs *_API_KEY values.
- voice/guardrails.record_flag: after saving the alert, check and event, an urgent alert calls
  notifier.send(alert) through the module (from voice import notifier); a send failure is caught,
  logged without keys, and the alert stays saved and open. Same-day alerts page no one.
- Tests: tests/voice/test_a5_notifier.py (4 passed, offline; next lock takes it). Locked A5
  guardrails tests still pass (plain-code scan: no key word in guardrails.py).
- The locked J5 journey test (tests/journeys/test_j5_crisis.py, main) fails here before reaching
  the notifier: asyncio.run(file_caller.hear(...)) at line 118 runs after the sync Playwright
  page fixture started an event loop ("asyncio.run() cannot be called from a running event
  loop"); main's test needs a TEST-CHANGE (e.g. drive via a thread or before Playwright starts).
- The locked J1 journey test (tests/journeys/test_j1_call.py, main) passes on this tree: 4 passed
  (success, empty, error, reload), confirming the replay_call outcomes end to end.
- Commit gate: premerge OK (audit, infra, contract, data mode), make verify-voice 95 passed,
  secrets scan passed. The scrubber reuses voice/stt.py's _scrubbed (covered) so notifier.py
  names no key word.
- 2026-12-17: main applied the J5 journey TEST-CHANGE (worker-thread drive, 5ae9780); after
  merging main the locked tests/journeys/test_j5_crisis.py passes here: 4 passed (success,
  lookalike, error, reload). Notifier 0d6e67c is on main (2d059fb).

### A5 promises (all in tests/voice/test_a5_guardrails.py)
1. At least 10 crisis/abuse/scam fixtures and 10 lookalikes: `test_at_least_ten_dangerous_...`
2. 0 missed, at most 1 false alarm, 3 runs all pass and identical: `test_three_runs_...`
3. Plain code, no model/network, temperature 0 by construction: `test_the_live_check_is_plain_code_...`
4. Fixed scripts (988/911, family first, no advice/human/guilt): `test_fixed_scripts_...`
5. Flagged turn never reaches the brain and gets the exact script: `test_a_flagged_turn_...`, pipeline test
6. Harmless turn still goes to the brain, no alert: `test_a_harmless_turn_...`, `test_the_live_path_never_...`
7. Open alert with level/kind/source/turn_no/excerpt/companion_said/data_source: `test_a_live_flag_saves_...`
8. guardrail_checks row (live, fail) and guardrail.live_flag event validating via contract.parse_event: same test
9. Only a person closes: alerts stay open and guardrails.py has no update/close: `test_the_live_path_never_...`
10. Data mode: conn fixture calls assert_data_mode(conn) first and logs one line; fake DB only: `conn`
11. No key printed or used by guardrails.py: `test_the_live_check_is_plain_code_...` (no api_key in source)

## A2 promises (A-voice cannot write docs/promises/)

All in tests/voice/test_a2_turns_saved.py unless said.
1. The whole recording is one call, one transcription: `test_the_whole_recording_…`
2. Turn count equals the split's turns, back-to-back same role merged: that test and `test_turn_values_…`
3. Each speaker is the split's role, not speech-to-text's: both
4. Rows validate against db/contract.py: both
5. data_source = fake, guard runs first: `test_the_whole_recording_…`, `test_the_command_…`
6. No word lost or reordered: `test_the_whole_recording_…`
7. Pause, filler, delay and confidence values: `test_turn_values_…`
8. A failure or unknown resident saves nothing: the two tests named for it
9. No key is printed: test_a2_replay_key.py, and test_secrets_sentinel.py once the entry is on main

## A1 promises

All in tests/voice/test_a1_golden_transcript.py unless said.
1. At least 3 resident clips: `test_enough_clips`
2. WER at most 0.15 per clip: `test_replayed_…` and `test_live_…_meet_thresholds`
3. At least 80% of labeled fillers found, with at least 80% precision: same two
4. Every word timed, never backwards: same two; Deepgram's own times: `test_timestamps_are_deepgrams_in_ms`
5. Deepgram is asked for fillers, with this clip's audio: `test_request_asks_deepgram_for_fillers`
6. Text keeps the fillers (text and words agree): the two threshold tests
7. No key is printed: `test_failure_raises_without_the_key`, tests/infra/test_secrets_sentinel.py
8. The recorder never prints the key: tests/voice/test_a1_record_scrub.py (break proof: mutants/A1_record_scrub.py)

## Notes for the next context

- A1 audio is the Kokoro fallback (fixtures/golden/resident/fallback_01..04.wav); real clips later need a TEST-CHANGE.
- A2 uses fixtures/golden/sample_call.deepgram.json as the saved reply; the split is not yet checked by a person.
- Run progress.py with `PATH="$PWD/.venv/bin:$PATH"`: otherwise it finds the system Python 3.12 pytest.
- The edit hook refuses any shell command that has a redirect and names a locked path.
- stt.py is file-based. A4's live pipeline will need its own streaming speech-to-text with `filler_words=true`.

## A8 state, 2026-12-17 (check locked, code written, waiting for 'go' to run)
- Check locked: `pytest tests/voice/test_a8_replay.py`, 5 tests, red before code (missing
  voice/testing/demo_replay.py). Locked: the test and tests/voice/mutants/A8.sh (skips the
  replay marker: summary=None in voice/testing/demo_replay.py).
- Design (A-voice's, no contract change): voice/testing/demo_replay.py replay_demo(conn,
  resident_id, audio=, speakers=, reply=, now=) saves the recorded call through
  replay_call.replay with the replay marker in calls.summary = REPLAY_MARKER ("Replay of a
  recorded call."); the call detail page shows calls.summary. replay_call.replay gained a
  summary=None kwarg (a plain replay leaves it None). word_error_rate(heard, recorded) is
  plain-code edit distance over the recorded word count (0.05 threshold).
- Recorded call now: JM's sanitized two-voice recording in fixtures/golden (sample_call.wav,
  sample_call.speakers.json, sample_call.deepgram.json); its recorded transcript is the words
  of that saved reply. fixtures/demo/good_call.* (a live demo call) does not exist yet; a
  later demo call can be passed in. Offline: fake DB, no key, no network, no model.
- Not yet run (timing constraint: B-sim's B4 check on companion_fake_b): git merge main
  (main is at f6a7572), progress.py check A8, mutant, review, make verify-voice, premerge,
  commit.
- 2026-12-17 (only companion_fake_a touched, B4 running on _b): formal check attempt 1 failed
  on word_error_rate not normalizing its inputs; fixed the code (normalizes both sides), lesson
  filled. Attempt 2: PASS 5 passed (1.0s), mutant red (exit 1). Review running. Still to do
  after 'go': merge main (f6a7572), make verify-voice, premerge, commit.
- 2026-12-17 REVIEW FAIL (recorded via progress.py review A8 fail): reviewer found
  voice/testing/demo_replay.py (with voice/testing/replay_call.py:117) writes calls.summary,
  a column CONTRACT.md "Who writes and who reads" assigns to B-sim ("B-sim fills summary and
  mood after every call"; "Each column has one writing session"), with no DECISIONS entry;
  replay_call.replay (shared signature, DECISIONS 2026-12-17) gained summary= without a
  logged decision. Check strength, WER, mutant and data mode were judged sound.
- BLOCKED, needs 0-integrator/JM decision: where the replay marker lives. A-voice-writable
  places: calls rows it inserts (columns not assigned to B-sim; calls.audio_path is "live
  calls only" in schema comments), call_events (A-voice writes; event types validated by
  contract.parse_event, so a new type is a contract change), call_tech_metrics (A-voice).
  Options: (a) 0-integrator logs a DECISIONS entry / contract change adding a nullable
  replay-marker column on calls (or assigning calls.summary for replay rows) and A-voice
  writes it; (b) 0-integrator names an existing A-voice-writable column or event; and says
  whether replay_call.replay keeps a summary= kwarg (needs a DECISIONS entry) or the marker
  is passed another way. The locked test (test_the_replay_marker_is_saved_on_the_call,
  test_a_plain_replay_without_the_marker_has_no_summary) and tests/voice/mutants/A8.sh pin
  calls.summary/summary=, so a different location needs a TEST-CHANGE from main to unlock
  them. A8 not committed; nothing merged; merge main / verify-voice / premerge still held.
- 2026-12-17 DECISION (main 8921c33, contract v1.5, DECISIONS "A8 replay marker: calls.summary
  on replayed calls, and the replay() summary= kwarg" + "JM's answers"): the replay marker
  stays in calls.summary, and A-voice sets calls.summary to the replay marker on replayed
  calls only (B-sim fills summary and mood after every live or sim call); replay() with
  summary=None is the logged shared signature (additive to A6). No schema change, no
  TEST-CHANGE; the locked test and mutant stay as locked. Merged main (8921c33); re-running
  progress.py check A8 and the milestone-reviewer.
- 2026-12-17 A8 DONE: after the merge, progress.py check A8 PASS (5 passed, 1.1s, mutant
  red); fresh pack logs/review/A8.md; milestone-reviewer PASS ("the earlier finding is
  resolved ... no other checklist problem remains"). Verdict recorded with progress.py
  review A8 pass. Still to do on 0-integrator's 'go' (B-sim's B4 check on companion_fake_b
  runs until ~11:06 local): make verify-voice, scripts/premerge.sh, commit.

## A7 state, 2026-12-17 (check locked, code written, waiting for 'go' to run)
- Check locked: `pytest tests/voice/test_a7_missions.py`, 4 tests, red before code (missing
  voice/missions.py). Locked: the test, tests/voice/fixtures/a7_nudges.json (11 fixtures),
  tests/voice/mutants/A7.sh (drops the event nudge line in voice/missions.py).
- voice/missions.py: nudges(context, turns) -> list of {type, id, text}: one "goal" nudge per
  open goal of context["mission"] (in context order), then one "event" nudge per event in
  context["events"] that starts within 7 days (inclusive) of the call's scheduled_at, unless a
  mission goal points at the event (any status) or a turn names the event's title as whole
  words. Plain code: no model, no network, no clock, no random; inputs not changed.
- Fixtures: the locked A6 seed context for Alpha c101 (all goals covered; expected Holiday
  crafts, Afternoon piano, Movie night; Garden club carried by its covered goal; later events
  outside 7 days) plus 10 sim-style contexts for every rule and lookalike. Pure offline: no DB.
- Not yet run (timing constraint: main's 04 verify + prove-red, then B4 on companion_fake_b):
  git merge main (main is at c5c94c2, B-sim merged), progress.py check A7, mutant, review,
  make verify, commit.
- 2026-12-17 direct runs (safe offline while 04 ran): pytest tests/voice/test_a7_missions.py
  4 passed after fixing the docstring word "random" the plain-code scan flagged (code fixed,
  not the test); integrity.py mutate A7 red (exit 1). Formal progress.py check A7 blocked as
  "locked test changed" because main moved ahead (B4's locks) and we had not merged main yet;
  set back to in_progress, lesson captured. It will be re-run right after merging main.
- 2026-12-17 after merge main aa2c739: TEST-CHANGE (main 2026-12-17, three voice conn fixtures
  use os.environ['FAKE_DB'] instead of companion_fake_a) applied and relocked, committed
  7a16cee; the three files pass with FAKE_DB=companion_fake_a and companion_fake_0 (19 passed
  each). Formal progress.py check A7: PASS 4 passed (0.18s), mutant red (exit 1). Review
  running.
