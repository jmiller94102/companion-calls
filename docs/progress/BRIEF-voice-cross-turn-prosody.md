# Brief — cross-turn prosody continuity for the ElevenLabs voice

Date: 2026-12-18 · For: A-voice track (`companion-voice`, branch `track-a-voice`) · From: orchestrator, for JM

## The problem, measured

In a real live call (JM's conversation, 5 turns, `eleven_multilingual_v2`, stability 0.60,
style 0, speed 0.90, `SPEAKING_STYLE=natural`), the voice sounded "disjointed": **the tone
resets at every reply boundary.**

Per-turn median pitch in that call (call median 209.9 Hz):

| turn | reply | median | vs call median |
|---|---|---|---|
| 0 | greeting + "Is this still a good time…" | 212.6 Hz | +0.22 st |
| 1 | "Good, I'm glad. How's your day been so far?" | 263.0 Hz | **+3.90 st** |
| 2 | "Mm, so the hackathon's still going…" | 202.8 Hz | −0.60 st |
| 3 | "That sounds frustrating…" | 202.4 Hz | −0.63 st |
| 4 | "Oh, still all over the place…" | 198.9 Hz | −0.93 st |

- **Within** a turn the sentences are steady (spread 0.3–2.5 st) — same as the tuned offline
  harness (same-sentence repeats: mean |offset| 0.69 st, span 3.8–4.3 st).
- **Across** turns the voice jumps: turn 1 sits ~4.6–4.8 st (almost a fourth) above turns 2–4.
  That is what JM heard.
- Whole-call summary: pitch SD 2.12 st, span 7.61 st, mean |offset| 1.51 st, 4 outliers.
- Evidence: `../companion/logs/voice_consistency/call-9564548a-fd76-4a09-a506-87e454ce8d78.wav/.json`,
  `../companion/logs/voice_consistency/FINDINGS.md`, and the single-prompt call
  `live/call-523fa71f-reply.wav` (one turn: span 4.06 st once the exclamation is set aside).

**Root cause:** every reply is a fresh ElevenLabs generation. Pipecat's
`ElevenLabsTTSService` (websocket, `multi-stream-input`) opens a new `context_id` per turn
(`TTSService._turn_context_id`, `reuse_context_id_within_turn=True` is within a turn only),
sends the context init `{"text": " ", "context_id": …, "voice_settings": …}` and closes the
context at turn end (`on_turn_context_completed` → `close_context: True`). It never sends
`previous_text` or `previous_request_ids`. Pipecat's *HTTP* class (`ElevenLabsHttpTTSService`)
already accumulates `_previous_text` and sends it (its `run_tts` around line 1104); the
websocket class does not. So the model restarts its reading on every turn, and short bright
replies ("Good, I'm glad.") come out far higher than the calm storytelling ones.

Already ruled out as the main cause: stability/style (tuned 0.60 / 0.10 measured well in the
harness), per-sentence chunking within a reply (whole-paragraph generation and `previous_text`
stitching inside one reply gave no gain), and the Pipecat transport itself (median pitch and
pace match the harness).

## Goal (done when)

Two or more real live calls (≥4 turns each, `VOICE_CONSISTENCY_LOG=1`, current `.env`) show
the **turn-to-turn median pitch shift at most ~1.5 st** (today: 4.8 st), with within-turn
spread not worse than today (0.3–2.5 st), and a new locked check proves the wiring. JM
hears a voice that stays the same person across the call.

## Proposed approach (cheapest first)

### 0. Start from current main
This worktree is behind main: main's `voice/providers.py` has the `ELEVENLABS_STYLE`
setting, `thinking_clips()`, `ELEVENLABS_PAUSE_STYLE=punctuation` and the second-language
slowdown; this worktree's `_elevenlabs_tts` has no `style` parameter and no `thinking_clips`.
`git merge main` first (per WORKFLOW), keeping the uncommitted Korean STT work on top.
Also port the measurement tooling from main's working tree (untracked there, A-voice owns
`voice/`): `../companion/voice/testing/tts_tap.py` + the ~6-line hook in
`../companion/voice/testing/live_call.py`, and `../companion/scripts/voice_consistency.py`,
`../companion/scripts/voice_ab.py`. The tap is opt-in (`VOICE_CONSISTENCY_LOG=1`) and writes
`logs/voice_consistency/call-<call id>.wav/.json` (TTS frames only, 24 kHz).

### 1. Probe the API before building (small, ~600–1,000 chars)
Confirm ElevenLabs `multi-stream-input` accepts prosody context on the context init (or
first message) for `eleven_multilingual_v2` — check their API reference / OpenAPI for
`previous_text` / `next_text` and `previous_request_ids` / `next_request_ids` (Pipecat's
websocket class doesn't use them; its HTTP class uses `previous_text` only). A tiny probe
script in `voice/testing/` or `scripts/`: synthesize the same two short replies as two
separate contexts, once without and once with the previous reply's text as context, and
compare the turn-2 median pitch. If `previous_text` is ignored on the websocket endpoint,
try `previous_request_ids` (the response messages may carry a request id — check
`_receive_messages` in the installed Pipecat `services/elevenlabs/tts.py`), else fall back
to option B.

### 2. Subclass in `voice/providers.py` (the only place the provider name may appear)
Locked test `tests/voice/test_a10_settings.py::test_provider_names_live_only_in_the_adapter_module`
requires `elevenlabs` to stay out of `voice/pipeline.py`; `test_elevenlabs_starts_up_for_both_switches_from_the_environment`
asserts `isinstance(tts, ElevenLabsTTSService)`, so a subclass passes unchanged. Do not edit
any locked test.

- `class _StitchedElevenLabsTTS(ElevenLabsTTSService)` in `voice/providers.py`.
- Override `_send_context_init(context_id)` to include the previous reply's text (or request
  ids) alongside `voice_settings`; override `_send_text` (or `on_turn_context_completed`) to
  remember the text sent in the turn that just finished. Keep the carry-over small: the last
  sentence or last ~300 characters of the previous reply (the model only needs the prosody
  anchor; don't grow unbounded across a 10-minute call). Reset on a new call.
- Gate it behind an `.env` setting (e.g. `ELEVENLABS_CROSS_TURN=1`, default on/off per JM's
  choice) so it can be switched back without a code change — same pattern as the other
  ElevenLabs settings.
- Option B (only if the websocket endpoint won't take stitching): use Pipecat's
  `ElevenLabsHttpTTSService` (it already sends `previous_text` across calls) — measure the
  added first-audio latency before proposing it. Option C (keep one context open across
  turns) touches barge-in/flush semantics — do not attempt without checking interruption
  behaviour first.

### 3. Secondary fix: thinking clips use different voice settings
Main's `thinking_clips()` posts `{"text": text, "model_id": model}` with **no
`voice_settings`** — so "Hmm." / "Let me think." / "Well," are generated with ElevenLabs
defaults (speed 1.0, stability default) while replies use speed 0.90, stability 0.60, style
0.10. The cache stamp is `voice|model|rate`, so changing settings would reuse old clips.
Pass the same voice settings in that request and add the settings to the cache stamp so the
clips regenerate once. (Not measured in the call above; plausible contributor to
"disjointed" in the gaps before replies.)

### 4. Measure
- Offline probe first (cheap), then 2+ real calls with `VOICE_CONSISTENCY_LOG=1` on
  `127.0.0.1:8766` (respawn `python -m voice.testing.live_call --resident <Howard id> --call
  <fresh call row> --port 8766` with `DATA_MODE=live HEALTH_ALERTS=1 DEEPGRAM_MODEL=nova-3
  STT_LANGUAGE=multi STT_LANGUAGE_HINT=en,ko`), and
  `python scripts/voice_consistency.py logs/voice_consistency/call-<id>.wav --context N`.
  Report per-turn medians, whole-call SD/span/outliers, first-audio latency.
- ElevenLabs free tier: ~4,400 characters left this month (4,108 used in the harness + ~1,200
  + ~400 in JM's call) — check before running, keep probes small, don't loop.
- Current `.env`: `ELEVENLABS_TTS_MODEL=eleven_multilingual_v2`, `STABILITY=0.60`,
  `STYLE=0` (JM set it to 0; the harness tuned 0.10), `SIMILARITY=0.75`, `SPEED=0.90`,
  `SPEAKING_STYLE=natural`. Do not change settings for this task unless JM asks.

### 5. Checks and repo rules
- New check first (skill write-check), lock it, prove the mutant red, milestone-reviewer
  verdict, `make verify-voice` + audit; never edit/skip/weaken a locked test; keys never
  printed/logged/committed; servers on 127.0.0.1 only; DATA_MODE fake/live never mixed;
  no commit until checks pass; record in `docs/DECISIONS.md` only via 0-integrator on main.
- A new test should pin: the init message carries the previous turn's text (or ids), the
  carry-over is bounded and resets between calls, and the existing voice settings still come
  from `.env`.

## Evidence index
- `../companion/logs/voice_consistency/FINDINGS.md` — harness A/B + single-prompt live call.
- `../companion/logs/voice_consistency/call-9564548a-…wav/.json` — JM's 5-turn call (the table above).
- `../companion/logs/voice_consistency/live/` — driver, logs, reply-only WAVs.
- Installed Pipecat: `companion-voice/.venv/lib/python3.11/site-packages/pipecat/services/elevenlabs/tts.py`
  (websocket class `ElevenLabsTTSService` lines ~237–700; HTTP class ~700+; `_previous_text`
  at ~1104/1240) and `.../services/tts_service.py` (per-turn context, ~1414).
