# Every Voice Heard

*So no one in your community is alone.*

An AI voice companion that phones an older adult every day for a 5 to 10 minute chat,
remembers them over weeks, and notices gentle changes for care staff to review.
Built for the Fireworks Ultra-fast Buildathon, with Fireworks and Fireworks Nexus.
Research prototype, not a medical device.

## The problem

Imagine a 100-resident senior living community. Short-staffed caregivers want to check on
every resident, every day, but can't. Meanwhile lonely residents decline unseen.

## The solution

A warm AI voice checks in on every resident daily, easing loneliness and showing staff who
needs a person today.

- **For residents:** a daily call with a companion that remembers them, waits through
  pauses, reflects their feelings back and gives no advice. It also hears and answers in
  Korean.
- **For staff:** a dashboard for the executive director or wellness director. "Who needs
  us today" lists the residents to check on first, with each call's summary, transcript
  and any health concern in the resident's own words. A person decides what happens next.
- **Missions:** staff can give the companion a gentle follow-up goal for a resident's next
  calls.
- **Safety:** crisis, abuse or scam talk gets a fixed, never improvised, script and an alert
  for staff.
- **For the community, which pays:** the dashboard makes the case in NOI terms, with staff
  hours saved and residents kept (both marked as estimates) and engagement measured from
  call records.
- **Planned:** a warm weekly note to family, with the resident choosing what is shared. It
  is designed but not switched on yet.

## Built with Fireworks Nexus

Fireworks is more than the runtime here: Fireworks Nexus also helped us create Every Voice
Heard. While building it, we used Fireworks open models through the Nexus router (model
`auto`) to help write and test the project. The same router writes the companion's replies
on calls when the Fireworks switch below is on.

## How a call flows

```mermaid
flowchart LR
    R(["Resident on the phone"]) -->|"her words"| STT["Speech to text<br/>Deepgram nova-3, English and Korean<br/>or ElevenLabs Scribe (STT_PROVIDER)"]
    STT --> SAFE{"Safety check<br/>in plain code"}
    SAFE -->|"ordinary talk"| DIR["Her memory brief<br/>and one gentle intention"]
    DIR --> BRAIN["Reply model<br/>Fireworks Nexus router, or Groq gpt-oss-20b<br/>(BRAIN_PROVIDER)"]
    SAFE -->|"crisis, abuse or scam talk"| SCRIPT["Fixed safety script<br/>and alert for staff"]
    BRAIN --> TTS["Voice<br/>Cartesia Rory or Inworld Kelsey;<br/>Kokoro, ElevenLabs or a local voice<br/>(TTS_PROVIDER)"]
    SCRIPT --> TTS
    TTS -->|"spoken reply"| R
    BRAIN -.->|"after the call"| POST["Post-call review<br/>memories, health concerns, judge"]
    SCRIPT -.-> DB
    POST --> DB[("Postgres")]
    DB --> DASH["Staff dashboard<br/>Who needs us today, alerts, NOI"]
```

The reply model drafts while she is still talking, so the answer is ready when her turn
ends. Her turn only ends when the turn model is sure she has finished (or after the
longest-pause timer), so a thinking pause mid-sentence no longer cuts her off. After the
call, memories come from a local Ollama model and the judge runs on Groq Qwen, a different
model family from the brain.

## The voice on a call

The December 20–21 sprint replaced the single voice and single brain with settings and
fallbacks. Every provider is a switch, and plain code, never a model, decides what serves
each call.

**Voices (text to speech).** The companion's picked voice is **Cartesia** "Rory - Maternal
Vibe" (`sonic-3.6`; `CARTESIA_VOICE_ID`, `CARTESIA_SPEED` 0.6–1.5), with **Inworld** Kelsey
(`inworld-tts-2`; `INWORLD_VOICE`, delivery mode `BALANCED`) as the fallback voice. Both are
picked by ear from blind listening sheets: Cartesia scored highest on warmth, naturalness
and pace. Local **Kokoro** (no key, runs on this Mac) is still the code default, and
**ElevenLabs** Flash is still a switch. A local voice server (Marvis on this Mac, outside
this repo) can stand in for the hosted voices for a bench run. Our live setup runs Cartesia
with `TRAFFIC_VOICE_FALLBACK=inworld`, and the phone bridge was last tested with Inworld
Kelsey (`TTS_PROVIDER=inworld`).

**Voice fallback mid-call.** With `TRAFFIC_VOICE_FALLBACK` set (for example `inworld`),
every voice in the chain is connected and warm when the call starts. If the serving voice
errors or makes no sound for `TRAFFIC_FALLBACK_WAIT_MS` (800 ms by default), the text it
has not spoken yet is sent to the next voice, in under a second. `TRAFFIC_BRAIN_FALLBACK`
and `TRAFFIC_LISTENING_FALLBACK` do the same for the brain and for listening at call start.

**One tag language, translated per voice.** The brain writes only seven neutral tags
(`[breath]`, `[deep breath]`, `[sigh]`, `[chuckle]`, `[laugh]`, `[short pause]`,
`[long pause]`). Just before synthesis, `voice/tags.py` translates them into the active
voice's own markup and drops any tag that voice does not support, so raw provider syntax
never reaches the brain or the transcript. On Inworld, `[sigh]`, `[chuckle]`, `[laugh]` and
the breath markup `[takes a breath in]` were each confirmed by ear; a tag stretches the
whole sentence, so tags are used sparingly. `TTS_TAGS_ENABLED` is off by default.

**Breath rules.** `voice/breaths.py` can place breaths by plain rules (about every
`TTS_BREATHS_WORDS_PER_GROUP` words, at line breaks, before long sentences, a deeper one
before a story), capped per text by `TTS_BREATHS_MAX_PER_REPLY`. A breath never falls
inside a name, a number, a medicine and its dose, a time or day phrase, or an existing tag.
Off by default (`TTS_BREATHS_ENABLED`).

**The traffic dial.** `voice/traffic.py` can split each piece of a call between providers
by weight (`TRAFFIC_VOICE`, `TRAFFIC_BRAIN`, `TRAFFIC_LISTENING`), sticky for each resident
for `TRAFFIC_ASSIGNMENT_DAYS` days, and can switch breaths, tags and filler words on or off
per call. `TRAFFIC_KILL_SWITCH=on` sends every call back to the default provider. Every
live call writes one provider-log line (`logs/traffic/providers.jsonl`) saying who served
what and every fallback. All `TRAFFIC_*` settings are optional; unset, nothing changes.

**Brain.** The reply model is Groq `openai/gpt-oss-20b` (code default) or Fireworks
(`BRAIN_PROVIDER=fireworks`, `FIREWORKS_BRAIN_MODEL=openai/auto`). The companion's prompt
was tuned to stop parroting: the first sentence reacts in fresh words and never repeats
hers, questions are rare (about one turn in three), and `voice/variety.py` adds one plain
line per request telling the brain how its recent replies opened and whether a question is
allowed this turn. On a 20-turn bench with the real Fireworks brain, replies that repeated
three or more of her words went from 12 of 20 to 0 of 20, and questions from 7 to 2. A test
call with no planned mission now gets one gentle default goal, "Ask what she did today, or
about a memory from her week". The Groq brain has its own fix: when Groq refuses a reply
because the model tried to call a tool it was never offered, it retries at once without
tools instead of dropping the turn. Known limit: `gpt-oss-20b` sometimes answers a short
English turn in Korean (about one in three in our test); the live brain is Fireworks.

**Listening.** Speech to text is Deepgram `nova-3` in multilingual mode (English and
Korean, with a language hint), filler words on, word timings kept. Every Deepgram lever is
a setting in `voice/deepgram.py`: per-community name lists (`DEEPGRAM_KEYTERMS_COMMUNITY`,
a file in `voice/keyterms/`), punctuation, and two privacy switches, `DEEPGRAM_REDACT_USAGE`
(hides the name lists from Deepgram's usage records) and `DEEPGRAM_OPT_OUT` (opts out of
model improvement); both are on in our live setup. The turn-end fix above adds
`TURN_MODEL_SURE_P`: the turn model must be that sure (0 to 1) to end her turn, and
`PAUSE_S` and `LONGEST_PAUSE_S` set the two timers around it.

**A real phone call.** `voice/testing/phone_call.py` is a small Twilio bridge that puts the
same voice loop on an ordinary phone line:

```
python -m voice.testing.phone_call --port 8768 --call
```

It places one call through Twilio's REST API, converts the phone's 8 kHz audio to the
pipeline's 16 kHz audio and back with Pipecat's own Twilio serializer, speaks the same
opening line as the browser call page, and hangs up cleanly when the caller does. It
records nothing: no audio, no transcript, no database rows. Settings, by name only:
`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, `TWILIO_TO_NUMBER`,
`TWILIO_PUBLIC_URL`. Twilio has to reach this Mac, so a temporary public tunnel
(`cloudflared`) is opened to port 8768 for the call and stopped afterwards; the bridge
still listens on 127.0.0.1 only and refuses to place a call from the public side.
`voice/testing/PHONE_CALL.md` has the run steps. A new Twilio trial account can only call
verified numbers and plays a short trial message before the call connects; we have placed a
real test call to our own phone. A small local launcher page (voice buttons and a Phone
call card, kept outside this repo) wraps the same commands for demos.

**Call scorecard and evaluation kit.** `voice/scorecard.py` prints one plain-code score
line for every saved call: time to first sound, reply latency (median, p95, max), talk-overs,
cut-off turns, call length, and which provider and switches served the call
(`python -m voice.scorecard --call CALL_ID`, `--all`, `--report`). `voice/wer.py` samples
saved calls for a person to correct by ear and reports word error per listening provider
(`python -m voice.wer sample`, `score`, `report`). The blind listening sheets and tag tables
used to pick the voices were kept locally outside this repo.

## How it uses Fireworks AI

**What runs on Fireworks:** the companion's reply model, its "brain". In our live setup
every line the companion says on a call is written by a model served by Fireworks. Groq
`gpt-oss-20b` is the code default and the other option.

**Which model:** the Fireworks Nexus router (`FIREWORKS_BRAIN_MODEL=openai/auto`), with
reasoning turned off. The router picks the model for each request. In our recorded test
run it sent all 26 requests to DeepSeek V4.1 Flash (`deepseek-v4p1-flash-1214-ultrafast`),
as written in `tests/voice/recorded/a4_run.json`.

**Why Fireworks:** on a phone call, a long silence after someone stops talking feels like
the line went dead. The voice loop starts drafting the reply while the resident is still
speaking and holds it until her turn ends, so the model has to answer in a fraction of a
second, every turn.

- Warm Fireworks calls took 0.15 to 0.29 s, and the reply was ready before she finished
  speaking. The very first router call answered in 0.83 s.
- Fireworks has no daily request cap on our plan. The free Groq tier we started on stopped
  at 100 requests a day, which a calling product can't live with.

**How to turn it on:** it's a setting, not a code change. In `.env`:

```
BRAIN_PROVIDER=fireworks
FIREWORKS_API_KEY=<your Fireworks key, never committed>
FIREWORKS_BRAIN_MODEL=openai/auto
FIREWORKS_REASONING_EFFORT=none
```

Remove `BRAIN_PROVIDER` and the brain goes back to the code default, Groq `gpt-oss-20b`.
That covers the reply model only; [Setup for a full call](#setup-for-a-full-call) lists the rest.
Without `FIREWORKS_BRAIN_MODEL`, the Fireworks model is
`accounts/fireworks/models/gpt-oss-20b` with reasoning effort `low`. On a Nexus plan, use
the router (`openai/auto`): direct model ids can be refused.

### Every provider is a switch

| Part of the call | Setting | Default | Other options |
|---|---|---|---|
| Reply model (brain) | `BRAIN_PROVIDER` | Groq `gpt-oss-20b` | `fireworks` (Nexus router) |
| Hearing (speech to text) | `STT_PROVIDER` | Deepgram `nova-3` | `elevenlabs` (Scribe realtime) |
| Voice (text to speech) | `TTS_PROVIDER` | Kokoro, runs locally | `cartesia`, `inworld`, `elevenlabs`, or a local voice server (`marvis`, `orpheus`, `chatterbox`) |

If the chosen speech provider fails when a call starts and ElevenLabs is set up, the call
falls back to ElevenLabs on its own; a failed hosted voice falls back to local Kokoro.
`TRAFFIC_VOICE_FALLBACK`, `TRAFFIC_BRAIN_FALLBACK` and `TRAFFIC_LISTENING_FALLBACK` add the
chains described above. Keys stay in `.env` and are read by name only. The brain switch
lives in `voice/pipeline.py` and `voice/slots.py`; the speech switches live in
`voice/providers.py`, `voice/slots.py` and `voice/deepgram.py`.

### Fireworks in the demo

The demo call carries a gentle goal, "Feedback on the Fireworks Nexus Buildathon": the
companion asks the resident what they thought of the Buildathon session, and the dashboard
shows the feedback report after the call (`scripts/demo_call.py`,
`dashboard/demo_session.py`).

### What does not run on Fireworks

- The call-quality judge uses a different model family from the brain on purpose
  (Groq Qwen by default).
- The memory extractor and the demo feedback report run on a local Ollama model.
- Speech runs on Deepgram, Cartesia, Inworld, Kokoro or ElevenLabs, as set above.

### Where to look

- `voice/pipeline.py`: the brain, its Fireworks settings and endpoint, the turn-end timers.
- `voice/slots.py`: the listening, brain and voice slots and the Groq tool-call retry.
- `voice/providers.py`: the hosted and local voices, speech prep and call-start failover.
- `voice/tags.py`, `voice/breaths.py`, `voice/traffic.py`: tags, breath rules and the dial.
- `voice/variety.py`, `voice/companion.yaml`: the anti-parroting prompt and variety line.
- `voice/deepgram.py`, `voice/keyterms/`: every listening setting and the name lists.
- `voice/scorecard.py`, `voice/wer.py`: the call score line and word error tool.
- `voice/testing/phone_call.py`, `voice/testing/PHONE_CALL.md`: the Twilio phone bridge.
- `tests/voice/`: the offline checks, including `test_a3_fireworks.py` (the switch is off
  unless a run turns it on), `test_x_hosted_tts_slots.py`, `test_x_tag_translator.py`,
  `test_x_breath_rules.py`, `test_x_traffic_dial.py`, `test_x_brain_variety.py`,
  `test_x_live_call_mission.py`, `test_x_groq_tool_retry.py`,
  `test_x_listening_settings.py`, `test_x_turn_end.py`, `test_x_phone_call.py`,
  `test_x_scorecard.py` and `test_x_word_error.py`.
- `tests/voice/recorded/a4_run.json`: the recorded run through the Nexus router.
- `docs/DECISIONS.md`: why and when each provider decision was made.

## Setup for a full call

Everything a call needs, end to end. Keys go in `.env` only, never in git.

| Part | What to set | Needed when |
|---|---|---|
| Reply model | `BRAIN_PROVIDER=fireworks`, `FIREWORKS_API_KEY`, `FIREWORKS_BRAIN_MODEL=openai/auto`, `FIREWORKS_REASONING_EFFORT=none` | Always (or `GROQ_API_KEY` alone for the Groq brain) |
| Hearing (speech to text) | `DEEPGRAM_API_KEY` | Always, with the default Deepgram |
| Listening privacy and names | `DEEPGRAM_REDACT_USAGE=on`, `DEEPGRAM_OPT_OUT=on`, `DEEPGRAM_KEYTERMS_COMMUNITY` | Recommended; the name list is optional |
| Turn taking | `PAUSE_S`, `LONGEST_PAUSE_S`, `TURN_MODEL_SURE_P` | Optional; our live values stop a mid-sentence pause from ending her turn |
| Post-call judge | `GROQ_API_KEY` | Always: the review after each call runs on Groq Qwen |
| Cartesia voice | `CARTESIA_API_KEY`, `CARTESIA_VOICE_ID`, `CARTESIA_SPEED` (0.6–1.5), `TTS_PROVIDER=cartesia` | Our picked voice |
| Inworld voice | `INWORLD_API_KEY`, `INWORLD_VOICE`, `TTS_PROVIDER=inworld` | Fallback voice, or the voice for a phone test |
| Voice fallback | `TRAFFIC_VOICE_FALLBACK=inworld` (or `cartesia`, etc.) | Optional; moves unspoken text to the next voice mid-call |
| Kokoro voice | Nothing: runs locally | The code default; needs no key |
| ElevenLabs voice or hearing | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, plus `TTS_PROVIDER` or `STT_PROVIDER=elevenlabs` | Only when ElevenLabs is switched on. The dashboard's start-a-call button also checks for the key |
| Database | `DATABASE_URL` (Postgres 17 with pgvector), `DATA_MODE=live` | Always; the demo uses live mode |
| Memories | A local Ollama with `llama3.1:8b` and `nomic-embed-text` (`OLLAMA_URL` if not the default) | Always; no key |
| Health concern alerts | `HEALTH_ALERTS=on` | To raise same-day health alerts after a call |
| Real phone call | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`, `TWILIO_TO_NUMBER`, `TWILIO_PUBLIC_URL`, plus a temporary `cloudflared` tunnel to port 8768 | Only for the phone bridge; not needed for the browser call page |

By default the call runs in the browser on this computer (`python -m voice.testing.live_call`)
and needs no phone service. The Twilio bridge above is the optional path to a real phone
line. Kokoro, the code default voice, runs locally and needs no key.
