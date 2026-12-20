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
    R(["Resident on the phone"]) -->|"her words"| STT["Speech to text<br/>Deepgram nova-3 or ElevenLabs Scribe<br/>(STT_PROVIDER)"]
    STT --> SAFE{"Safety check<br/>in plain code"}
    SAFE -->|"ordinary talk"| DIR["Her memory brief<br/>and one gentle intention"]
    DIR --> BRAIN["Reply model on Fireworks<br/>Nexus router, DeepSeek V4.1 Flash in tests<br/>(BRAIN_PROVIDER, Groq as the other option)"]
    SAFE -->|"crisis, abuse or scam talk"| SCRIPT["Fixed safety script<br/>and alert for staff"]
    BRAIN --> TTS["Voice<br/>Kokoro or ElevenLabs<br/>(TTS_PROVIDER)"]
    SCRIPT --> TTS
    TTS -->|"spoken reply"| R
    BRAIN -.->|"after the call"| POST["Post-call review<br/>memories, health concerns, judge"]
    SCRIPT -.-> DB
    POST --> DB[("Postgres")]
    DB --> DASH["Staff dashboard<br/>Who needs us today, alerts, NOI"]
```

The reply model drafts while she is still talking, so the answer is ready when her turn
ends. After the call, memories come from a local Ollama model and the judge runs on Groq
Qwen, a different model family from the brain.

## How it uses Fireworks AI

**What runs on Fireworks:** the companion's reply model, its "brain". Every line the
companion says on a call is written by a model served by Fireworks.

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

| Part of the call | Setting | Default | Other option |
|---|---|---|---|
| Reply model (brain) | `BRAIN_PROVIDER` | Groq `gpt-oss-20b` | `fireworks` (Nexus router) |
| Hearing (speech to text) | `STT_PROVIDER` | Deepgram nova-3 | `elevenlabs` (Scribe realtime) |
| Voice (text to speech) | `TTS_PROVIDER` | Kokoro, runs locally | `elevenlabs` (Flash) |

If the chosen speech provider fails when a call starts and ElevenLabs is set up, the call
falls back to ElevenLabs on its own. Keys stay in `.env` and are read by name only.
The brain switch lives in `voice/pipeline.py`; the speech switches live in
`voice/providers.py`.

### Fireworks in the demo

The demo call carries a gentle goal, "Feedback on the Fireworks Nexus Buildathon": the
companion asks the resident what they thought of the Buildathon session, and the dashboard
shows the feedback report after the call (`scripts/demo_call.py`,
`dashboard/demo_session.py`).

### What does not run on Fireworks

- The call-quality judge uses a different model family from the brain on purpose
  (Groq Qwen by default).
- The memory extractor and the demo feedback report run on a local Ollama model.
- Speech runs on Deepgram, Kokoro or ElevenLabs, as set above.

### Where to look

- `voice/pipeline.py`: the brain, its Fireworks settings and endpoint.
- `tests/voice/test_a3_fireworks.py`: the switch is off unless a run turns it on, and the
  model and reasoning effort come from settings.
- `tests/voice/recorded/a4_run.json`: the recorded run through the Nexus router.
- `docs/DECISIONS.md`: why and when each provider decision was made.

## Setup for a full call

Everything a call needs, end to end. Keys go in `.env` only, never in git.

| Part | What to set | Needed when |
|---|---|---|
| Reply model | `BRAIN_PROVIDER=fireworks`, `FIREWORKS_API_KEY`, `FIREWORKS_BRAIN_MODEL=openai/auto`, `FIREWORKS_REASONING_EFFORT=none` | Always (or `GROQ_API_KEY` alone for the Groq brain) |
| Hearing (speech to text) | `DEEPGRAM_API_KEY` | Always, with the default Deepgram |
| Post-call judge | `GROQ_API_KEY` | Always: the review after each call runs on Groq Qwen |
| ElevenLabs voice or hearing | `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, plus `TTS_PROVIDER` or `STT_PROVIDER=elevenlabs` | Only when ElevenLabs is switched on. The dashboard's start-a-call button also checks for the key |
| Database | `DATABASE_URL` (Postgres 17 with pgvector), `DATA_MODE=live` | Always; the demo uses live mode |
| Memories | A local Ollama with `llama3.1:8b` and `nomic-embed-text` (`OLLAMA_URL` if not the default) | Always; no key |
| Health concern alerts | `HEALTH_ALERTS=on` | To raise same-day health alerts after a call |

The voice defaults to Kokoro, which runs locally and needs no key. No phone service is
needed: the call runs in the browser on this computer.
