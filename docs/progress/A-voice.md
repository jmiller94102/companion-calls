# A-voice progress

Current milestone: A1 · Golden audio through speech-to-text
Status: blocked
Last check: none run (no check written or locked yet; 0 attempts)
Next step: 0-integrator puts one of the two file sets below on main; then merge main, `make verify`, and A1 needs unblocking.
Open questions: for 0-integrator, see "Needed from 0-integrator".
Decisions to log: A1/A4 replay responses need a path A-voice may write (item 3 below).
Notes for the next context: `fixtures/golden/raw/` and `fixtures/golden/resident/` hold only `.gitkeep`, here and on main. No feature code written.

## Needed from 0-integrator

1. Either milestone 13 (preferred; A2 needs it anyway):
   - `fixtures/golden/raw/sample_call.wav` (JM, both voices acted)
   - `fixtures/golden/sample_call.deepgram.json`, `sample_call.txt` (corrected, fillers written in),
     `speaker_roles.json`, `sample_call.handlabels.csv`, `sample_call.speakers.json`
   - at least 3 clips of 10 to 60 s in `fixtures/golden/resident/`
   - `tests/golden/test_13_speaker_split.py` passing
2. Or the Kokoro fallback (plan.md 11.0), enough for A1 and A4 only:
   - a script with labeled filler words in `fixtures/golden/scripts/`
   - at least 3 Kokoro resident clips made from it in `fixtures/golden/resident/`
3. Either way: a ruling on recorded responses. plan.md 11.0 puts replayed Deepgram and Groq
   answers in `fixtures/recorded/`, written by the milestone's own run, but A-voice may edit only
   `voice/` and `tests/voice/`. Allow `fixtures/recorded/` for A, or name a path under `tests/voice/`.

A2 also needs `sample_call.wav` and `sample_call.speakers.json`; the Kokoro fallback does not cover it.
