# TEST-CHANGE draft — hand to 0-integrator (main)

## Entry to paste into docs/DECISIONS.md (main)

## 2026-12-18 · A-voice · TEST-CHANGE tests/voice/test_a10_settings.py · live STT is now Deepgram nova-3 multilingual; pinned settings dict updated in two assertions

**Founder request (2026-12-18).** Speaking Korean produced English-sounding gibberish: live STT was pinned to English (`model="nova-3-general"`, Pipecat default `language=en`). Approved fix: Deepgram multilingual.

**What changed in the locked file** — two assertions only, same two places, same meaning ("the default Deepgram STT settings dict"):
- `tests/voice/test_a10_settings.py:105` (`test_defaults_are_todays_deepgram_and_kokoro`)
- `tests/voice/test_a10_settings.py:460` (`test_a_failing_elevenlabs_stt_falls_back_to_deepgram_only_with_its_key`)

Old pin: `{"model": "nova-3-general"}`
New pin: `{"model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}` — exact dict as sent: `{"model": "nova-3", "language": "multi", "language_hint": ["en", "ko"]}` (language_hint, not language_hint**s**).

**Why it is a legitimate change, not a weakening.** The test pins the provider default settings; the approved behaviour change IS the new default. No assertion was removed, skipped or loosened — the same exact-equality check now pins the new multilingual settings. `sample_rate == 16000`, filler_words, fallback key handling and all other assertions are unchanged.

**Code that drives it (companion-voice, uncommitted on track-a-voice):**
- `voice/providers.py` — live Deepgram STT built with `model="nova-3", language="multi", language_hint=["en", "ko"]`; filler_words=true kept; Hangul guard added so a Kokoro fallback says a fixed English line instead of choking on Korean text.
- `voice/brief.py` — prompt line added: "Reply in the language she uses with you: if she speaks Korean, reply in Korean; if she mixes Korean and English, match her mix." (Placed in brief.py because `voice/companion.yaml` is pinned verbatim by the locked A6 fixture with ~6 chars headroom.)
- `tests/voice/test_a11_multilingual.py` — NEW, 4 tests: live settings request multilingual; real connect kwargs include `language=multi`, `language_hint=['en','ko']`, `filler_words=true`; brief contains the instruction; Kokoro Hangul guard.
- `voice/stt.py` batch PARAMS unchanged (English) — recorded fixtures pin it and re-recording spends Deepgram credit.

**Verification (companion-voice, venv):** `pytest tests/voice -q -m "not slow and not live"` → 155 passed, 4 deselected. No live or paid calls.

**Integrity steps for 0-integrator (after recording this entry on main):**
```
python3 scripts/integrity.py unlock tests/voice/test_a10_settings.py
python3 scripts/integrity.py relock
```
(relock must run in the A-voice session whose lock file lists the path; commit the lock file at once.)

**Residual limits (not part of this change):** guardrails.py crisis/abuse/scam phrases and director.py move regexes are English-only; turn detection is English-trained; ElevenLabs free tier 10k chars/month (Korean TTS is demo-scale); Kokoro cannot speak Korean.
