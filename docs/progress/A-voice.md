# A-voice progress

Current milestone: A2 · Turns saved in the contract's shape
Status: blocked (milestone 13: recording and draft transcript are in, sample_call.speakers.json is not)
Last check: A1 `pytest tests/voice/test_a1_golden_transcript.py` PASS, 14 passed, mutant red, review PASS, 2026-12-13
Next step: 0-integrator finishes milestone 13 (speaker roles and labels, then sample_call.speakers.json); merge main, `make verify`, `progress.py start A2`.
Open questions: should tests/voice/test_a1_record_scrub.py join A1's lock? (not locked now)

A1 is done. No journey was run for it: docs/features has no J*.md and nothing a person sees changed.

Decisions to log:
- `voice/stt.py: transcribe(wav_path, key_name="DEEPGRAM_API_KEY", transport=None) -> Transcript(text, words: list[Word])`,
  raises `STTError` with no key in it. Deepgram nova-3, `filler_words=true`; fillers are um and uh.

## A1 promises (promise list kept here: A-voice cannot write docs/promises/)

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

- Audio is the Kokoro fallback (fixtures/golden/resident/fallback_01..04.wav); real clips later need a TEST-CHANGE.
- Run progress.py with `PATH="$PWD/.venv/bin:$PATH"`: otherwise it finds the system Python 3.12 pytest.
- The edit hook refuses any shell command that has a redirect and names a locked path.
- stt.py is file-based. A4's live pipeline will need its own streaming speech-to-text with `filler_words=true`.
- A2 needs sample_call.wav and sample_call.speakers.json (milestone 13); the Kokoro fallback does not cover it.
