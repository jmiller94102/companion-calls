# A-voice progress

Current milestone: A3 · Latency budget
Status: A1 and A2 done (check, mutant, review); A3 next
Last check: A2 `pytest tests/voice/test_a2_turns_saved.py` PASS, 5 passed, mutant red, 2026-12-14
Next step: run A3 with milestone-runner.
Open questions:
- Should tests/voice/test_a1_record_scrub.py and test_a2_replay_key.py join a lock? (neither is locked)
- J1 runs through replay_call.py and also needs its empty (no_answer) and error (status=error) paths; today it saves nothing when speech-to-text fails.
- replay_call.py leaves turns.private false; who detects "between us"?

No journey or verify-skill run: there is no J*.md yet and no page changed.

Decisions to log:
- `voice/testing/replay_call.py: replay(conn, resident_id, wav=, speakers=, reply=, transport=, key_name=, now=) -> call_id`;
  CLI `python -m voice.testing.replay_call [--reply file] [--resident id]`. It reads no .env.
- Turn values: started_ms/ended_ms come from the speakers file; words, asr_confidence, filler_count,
  pause_count (gap over 250 ms), long_pause_count (over 2 s) and reply_delay_ms are set on resident turns only.
- voice/stt.py: new `from_reply(body)` and `Transcript.punctuated`.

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
