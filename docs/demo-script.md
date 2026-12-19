# Every Voice Heard — teleprompter script (about 2 min 10 sec)

Read the **READ** lines as written. Stage directions are in italics. Target 2:00–2:20.
Tone: plain and calm, like explaining your project to a colleague.

## Before you record

- Call page: **http://127.0.0.1:8766/** (live call server: Korean hearing on, health alerts on).
- Dashboard: **http://127.0.0.1:8013/app** only — live mode, the redesigned app with the big
  animated numbers. Do NOT show :8000 or :8012 (both are in fake mode, "Test Resident Alpha" /
  "FAKE DATA" banner).
- **Name check**: the live dashboard's "Who needs us today" card is **Howard Cohort** (our live
  resident who has taken today's calls). The card in the fake-mode screenshot is "Harold Cohort"
  — only on :8012. The script below says **Howard**; if the card on your screen says something
  else, say that name instead.
- The companion's opening line is: "Hi, this is Elise, your AI companion. Is this still a good
  time for a short chat?"
- After you hang up, wait ~20–30 s for the post-call job, then refresh the dashboard.
- Rehearse the health line once: after the call, "Needs a person" should show a same-day
  "Health concern" alert with your quote. If it doesn't appear, stop and tell Claude.

---

### 1. 0:00–0:25 — Title card or you on camera

*Show the title "Every Voice Heard" (or yourself).*

**READ:**
"Imagine a senior living community of about a hundred residents. Each one is a real person, and
many of them are lonely. Checking on every one of them, every day, is nearly impossible with the
caregivers a community has. Every Voice Heard is an AI companion that calls each resident daily for a
short conversation, and shows caregivers who might need a person today. It helps two people: the
resident, who gets a daily call that remembers them, and the community, whose caregivers can see who
to check on first."

---

### 2. 0:25–0:55 — Main dashboard: http://127.0.0.1:8013/app

*Show the dashboard. Point at the top numbers (minutes in conversation, calls completed).
Then click the **Howard Cohort** card in "Who needs us today". Show the call summary, transcript
and the alert with his exact words.*

**READ:**
"This is the caregiver dashboard for that hundred-person community. At the top: minutes in
conversation this week, and calls completed today. Below is 'Who needs us today' — the
residents the system suggests a person check on. I'll click on Howard. This is his call from
today: the conversation, what he said, and a health concern raised after the call, with his
exact words: 'My knees are a little bit sore.' It's not a diagnosis — a person decides what to
do next."

---

### 3. 0:55–1:25 — A real 15-second conversation on http://127.0.0.1:8766/

*Switch to the call page. Press **Start call**. The companion speaks first: "Hi, this is Elise,
your AI companion. Is this still a good time for a short chat?"*

**You (the resident) say:**
"Hi, yes. My hip's been a little sore since yesterday."

*Let the companion answer — it labels the feeling ("It sounds like…"), mirrors your words, gives
no advice.*

**You say:**
"I've been a bit lonely this week, too."

*Let the companion answer. Then press **Stop**.*

**READ (voice-over or on camera):**
"It waits while I finish my thought, repeats some of my own words, and names the feeling —
'It sounds like…' — without giving advice. It doesn't promise to tell caregivers; it just listens.
About twenty seconds after the call ends, the review reads the transcript and flags the concern
for the wellness director."

---

### 4. 1:25–1:40 — Back to the dashboard: http://127.0.0.1:8013/app

*Refresh the dashboard. Show the new "Health concern" alert in "Who needs us today" with the
quote from the call you just had.*

**READ:**
"After a refresh, there's a new same-day health concern, with my exact words from the call. It
was raised automatically when the call ended."

---

### 5. 1:40–2:05 — Fireworks, Nexus and Claude Code desktop

*Show the settings / code. Point at `FIREWORKS_BRAIN_MODEL=openai/auto` in `.env`, and the
Fireworks URL in `voice/pipeline.py`.*

**READ:**
"The companion's brain runs on Fireworks through Nexus. The reply model is one setting:
FIREWORKS_BRAIN_MODEL equals openai/auto. The Nexus router picked the model for the call — it
routed to deepseek-v4p1-flash-1214-ultrafast, and answered in under a second. I could change
models without touching code. I built the project with Claude Code desktop — the agent wrote the
pipeline, ran the tests, and we adjusted the voice, the tone and the Korean support as we went.
The fast responses matter for a voice call: the brain answers in well under a second, so the
companion keeps up. One API key and one router for the brain."

---

### 6. 2:05–2:15 — Close

**READ:**
"Every Voice Heard — so no one in your community is alone."

---

## What's true today (and what isn't yet)

- Live call with reflection, mirroring, emotion labeling ("It sounds like…", "It feels like…"),
  waiting through pauses: yes.
- Korean: the companion hears Korean and answers in Korean (spoken slowly, word by word).
  Optional extra shot: ask "Can you speak in Korean?" and say a line in Korean.
- Post-call health-concern alert with the resident's quote on the dashboard: yes, raised
  automatically after the call ends (gated by `HEALTH_ALERTS=on` on the call server).
- Companion saying "I'll let the caregivers know" during the call: no — product rule says the
  resident is never told about flags.
- Fireworks models in the project: the **reply brain** is the Fireworks Nexus router
  (`FIREWORKS_BRAIN_MODEL=openai/auto`, reasoning effort `none`), which routed to
  `deepseek-v4p1-flash-1214-ultrafast` in 0.83 s. The code's default Fireworks model
  (`voice/pipeline.py`) is `accounts/fireworks/models/gpt-oss-20b`. The judge (Groq qwen) and
  the memory extractor (local Ollama) are not Fireworks — don't claim they are.
- The Nexus plan returns 403 for the direct `accounts/fireworks/models/deepseek-v4p1-flash` id;
  the router (`auto`) is the way in. Don't name a specific model as "the" model — say the router
  picked it.
- Family weekly note in live data: not set up yet (no family recipient/consent, no note
  generated). Either drop that line or ask Claude to set it up.
- Clinician flags (two-week trends): none in live data — the alert on screen is the same-day
  health concern alert, not a clinician flag.
