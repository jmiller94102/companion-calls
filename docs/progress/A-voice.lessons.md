
## 2026-12-14T06:23:11Z · A-voice · A1 · review failed
Symptom: tests/infra/test_secrets_sentinel.py:15 COVERED is empty while voice/stt.py:44 uses a key, so make verify is red; 0-integrator must add the voice/stt.py entry as a TEST-CHANGE. tests/voice/record_a1.py:37 sends DEEPGRAM_API_KEY but no check runs it, so broken scrubbing at lines 19-24 and 41-44 would go unnoticed; cover it with a new check or get a 0-integrator ruling.
Root cause: A1 added key use in voice/ and a recorder script; main had no COVERED entry and nothing ran the recorder.
Rule: Give every script that sends a key a check that runs it with planted keys; ask main for COVERED before review.
Enforced by: tests/voice/test_a1_record_scrub.py for the recorder; test_secrets_sentinel.py for product folders only.
