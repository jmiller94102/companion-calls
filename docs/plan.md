# Companion calls: hackathon development plan

Draft from our planning call on December 12, 2026. Four-day hackathon, solo, building with Claude Code on an M4 Mac with 16 GB.

**Step one is the shared data contract.** Before anyone writes code, every session works from the [shared data contract](https://claude.ai/artifact/TfM49xk3Q1YiNswhs7Lo1p): the exact tables, enums, event shapes, data mode rules and a seed week of fake data, so the dashboard can be built from day one. The [CLAUDE.md doc](https://claude.ai/artifact/GgCgicabfwRkADnRJDhVhb) holds the file every session loads, and the [orchestrator, progress files and build board kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) lets each session work through its milestones unattended while you watch one page. Session 0-integrator commits all three to main on Day 1, before the worktrees exist.

## 1. What we're building

An AI companion that calls a senior every day for a 5 to 10 minute conversation, remembers them over weeks and months, and quietly watches for early signs of cognitive or health decline.

**Who it helps**

- **The resident:** company every day, and nudges toward real people and activities.
- **The senior living facility:** a daily check-in that the person picked up and sounded okay, plus early warning signs over time.
- **The family:** a warm weekly report on mood and a few positive moments, not a transcript.

We build it as the start of a real product, so we sequence the work rather than cut scope.

## 2. The demo story

1. **Live call:** a real person talks to the companion by voice. It sounds warm, follows sudden topic changes, mirrors and labels feelings, laughs when something's funny, and doesn't cut them off during pauses.
2. **It remembers:** the companion opens with something from earlier days, like asking how a friend's surgery went or whether she went to yesterday's craft session.
3. **Sixty days in fast forward:** the dashboard shows two months of simulated calls with a resident who slowly declines, and the trend lines catch it.
4. **Proof it works:** missions on versus off, the resident's private ratings, and an independent judge that agrees with them.

## 3. Architecture

Two modes share one memory and scoring engine.

- **Live mode:** voice, through Pipecat, with the dashboard updating as the call goes.
- **Simulation mode:** text only, two AI personas talking, run overnight on Ollama. No voice and no hosted quota.

**Keep the hot path tiny.** Only listening, the director, the main reply and the voice sit between her words and the companion's answer. Everything else runs before or after the call, or in the background.

| Stage | When it runs | What it does |
| --- | --- | --- |
| Pre-call loader | Before the call | Loads profile, recent episodes, people, today's mission and events into the prompt |
| Ear (speech-to-text) | Live | Streams words with timestamps, keeps the ums |
| Turn detection | Live | Pipecat smart turn model, so long pauses don't end her turn |
| Director | Live, each turn | Picks one move: mirror, label, follow up, steer to mission, laugh, comfort |
| Brain (main model) | Live, each turn | Writes a short reply using that move, streamed sentence by sentence |
| Mouth (text-to-speech) | Live | Speaks as soon as the first sentence is ready, with laugh and sigh tags |
| Backchannel | Live | Soft "mm-hm" or a breath while the brain thinks, to hide lag |
| Mission updater | Background, every few turns | Ticks off goals, adds new ones (she mentions a fall, so check if she's hurting) |
| Post-call extractor | After the call | Pulls out episodes, facts, people, stories and speech metrics into Postgres |
| Judge | After the call | Scores the call from the full transcript, quoting the lines behind each score |

Target: under one second from the end of her turn to the first spoken word.

## 4. Stack and accounts

**Hosted (two accounts to start)**

- **Deepgram:** speech-to-text with filler words kept and per-word timestamps. Optionally its voice too. $200 of free credit once, no card, no expiry.
- **Groq:** fast open models for the brain and the director (openai/gpt-oss-20b for both). Free plan with daily limits. The judge is qwen/qwen3.8-27b on Groq: always a different model family from the companion's, so it stays independent.
- **Services:** only Deepgram and Groq, both on the free plan, plus local Ollama. No Gemini (JM, 2026-12-13).

**Local and free**

- **Pipecat:** the conductor. Streams audio between ear, brain and mouth and handles interruptions.
- **LiteLLM:** a free library, no account. One interface to Groq or Ollama, switched by config.
- **Ollama:** runs models on the Mac. Used for all simulation runs and most testing, so we don't burn hosted limits.
- **Kokoro:** local voice, the reliable fallback. Orpheus or Sesame CSM to try for more warmth, breaths and laughs.
- **Postgres with pgvector:** all memory, missions and scores in one database.
- **Dashboard:** a simple web page reading from Postgres.

**Cost catches we found**

- Hosted Orpheus voice on Groq lists only about 100 requests and 3,600 tokens a day, a few minutes of speech. Too tight for live demos.
- CrisperWhisper's model is non-commercial. Fine to experiment with, but a real product needs a license or another transcriber. Deepgram covers this.
- Jev (TypeSafe AI) as a director: pricing not checked yet. Treat as paid; the free path is a Llama 8B on Groq or a small trained classifier.
- If we spend the $25 budget, spend it on getting past Groq's free limits so the live demo can't hit a cap. All-in-one platforms like Vapi or ElevenLabs agents were ruled out because they hide the director and turn detection.

## 5. Data model (Postgres + pgvector)

This is the first sketch of the shared data. The [shared data contract](https://claude.ai/artifact/TfM49xk3Q1YiNswhs7Lo1p) supersedes it with exact columns, types, keys, enums, events and seed data; where the two differ, the contract wins, and its differences table says what changed and why.

- **residents:** id, name, persona notes, consent flags, community id.
- **calls:** id, resident id, mode (live or sim), start and end time, transcript, summary, mood.
- **episodes:** what happened, with the absolute date it refers to, importance score, embedding, source call.
- **facts:** hobbies, preferences, health details, each with confidence, first seen, last confirmed, and an optional expiry (a sore hip expires, a late husband's name doesn't).
- **people:** people she mentions, relationship, a few details, last mentioned, status notes. Never ask about someone unless she brought up their news first.
- **stories:** short summary, embedding, times told, dates told. Used to spot repeats.
- **missions:** per call, a checklist of goals with status (open, covered, rolled over) and why each was added.
- **events:** the community's activity calendar.
- **event\_followups:** events suggested and whether she said she went.
- **call\_metrics:** one row per call with speech and engagement scores.
- **ratings:** the resident's private ratings (sim only) and the judge's scores, each with reasons and quoted lines.

## 6. Memory design

**Time stamps on everything.** When she says "yesterday," save the real date at the moment it's said, so a week later it still points at the right day. The prompt then shows dates relative to today ("three days ago").

**What goes in every prompt, no search needed:** the profile, top facts, the last few call summaries, active people, today's mission and today's events.

**What gets searched (RAG):** older episodes and stories, pulled when the conversation touches them.

**Ranking:** score = relevance × importance × recency. Recency fades with age, and a fact or person mentioned again gets refreshed.

**Repeat stories:** each new story is matched against the story table by embedding. A close match increments "times told" instead of creating a new story. Repeat rate is a decline signal.

A memory graph can wait. Postgres with vector search covers both structured facts and recall for now.

## 7. The companion

**Persona prompt:** warm, patient, unhurried, with a light clinical eye. Short replies. Reflect feelings before asking anything. Never answer a sad moment with a question. Use laugh and sigh tags sparingly.

**Conversational skills (the playbook)**

- **Mirror:** repeat her last few words ("Your grandson visited?"), at most once every few turns.
- **Label:** name the feeling ("It sounds like that meant a lot to you").
- **Open follow-up:** invite more without steering.
- **Steer:** gently bring the talk back to a mission goal.
- **Laugh or comfort:** only when the moment calls for it.

**Director:** a small fast model that reads her last turn plus the mission and outputs one move label. It starts as soon as her turn ends, in parallel with prep, so it adds little lag. Later, fine-tune it on simulation transcripts using the judge's scores.

**Missions:** before each call, a planner builds a short checklist, such as how she slept, her mood, a gentle check on yesterday's conversation, meds, a follow-up on a friend, and one event from the calendar that fits her interests. The companion follows her lead and weaves goals in naturally. Unfinished goals roll into tomorrow.

**Guardrails (from day one)**

1. Never give medical advice; point her to staff.
2. Flag red flags such as falls, chest pain or talk of not wanting to live, and alert a real person right away.
3. Never pretend to be human.
4. Never push a topic she clearly doesn't want.

## 8. Simulation mode

A simple script, no Pipecat, looping through 60 days.

- **Resident persona card:** history, family and friends, a favorite story she repeats, a hearing problem, habits like rambling or laughing at her own jokes, and a decline curve (more pauses, word-finding trouble, more repeats as days pass).
- **Random nudges per turn:** "interrupt here," "change the subject," "laugh," "trail off." Script the character, not the lines.
- **Each day:** run the call in text, then the same post-call extractor, metrics and judge as live calls, all saved to Postgres.
- **Private rating:** after each call the resident scores 1 to 5 on felt heard, enjoyed it, felt pushed, with one line of why.
- **A/B test:** run 60 days with missions and 60 without, and compare goals covered, topic-switch smoothness and engagement.
- **Run on Ollama** with its own config, so it can never touch the live quota. Cache finished runs.

Text can't test real audio timing. For that, record a small set of voice tests (you or a friend speaking like an older person, with long pauses and interruptions) and run them through the full live pipeline. Spend Deepgram credit there.

## 9. Scoring

**Cognitive and health signals (per call, against her own baseline over weeks)**

- Pause length and frequency, from word timestamps.
- Speaking rate.
- Vocabulary range (type-token ratio) and idea density.
- Filler words (um, uh), word-finding trouble, unfinished sentences.
- Pronouns used in place of names.
- Repeated stories.
- Mood.

Alert on a sustained drift from her own baseline, not on one bad day.

**Engagement:** her share of the talking, laughs, topics she brings up herself, call length over weeks, short answers or early hang-ups, mission goals covered, events attended.

**Three-way check:** engagement signals, the resident's private ratings (sim) and the judge's scores. If they agree, the signals can be trusted on real residents who won't give ratings. Where they disagree, review those calls by hand.

## 10. Dashboard

- Per resident: trend lines for each cognitive signal against baseline, with alerts.
- Per call: transcript, mood, mission checklist status, judge scores with quoted lines.
- Live view during a call: words, pauses and the director's chosen moves as they happen.
- Family weekly summary preview: mood and a few positive moments only.
- Missions on versus off comparison.

## 11. Build plan: parallel tracks

**First, Phase 0: infrastructure before any feature (11.0.1).** On Day 1 morning, before the worktrees exist, 0-integrator sets up on `main` everything that isn't feature work: pinned dependencies and tested connections, the schema and contract, one fake test database per session (built by a parallel session), the harness and `make verify`, the build board, the dashboard shell and the speaker split of JM's sample recording. The worktrees are created only after `make verify-phase0` passes, so from then on every session works on features, not setup.

Then three Claude Code sessions in separate git worktrees (exact names and commands in section 12):

- **Track A, voice loop:** Pipecat, Deepgram, Groq brain and director, Kokoro voice, smart turn detection, backchannel, persona and guardrails, pre-call loader.
- **Track B, simulation and scoring:** resident persona, simulation script on Ollama, post-call extractor, memory ranking, story repeat detection, speech metrics, judge, private ratings.
- **Track C, dashboard:** reads from Postgres, trends, alerts, call detail, live view.

| Day | Track A: voice | Track B: simulation and scoring | Track C: dashboard |
| --- | --- | --- | --- |
| 1 | Phase 0 on main (11.0.1). Then voice loop end to end, persona, guardrails; walking skeleton by evening (11.1) | Phase 0 on main (11.0.1). Then resident persona and sim script | Phase 0 on main (11.0.1). Then, on seed data: needs-a-person list, residents, call detail, data-mode banner |
| 2 | Pre-call memory loader, director, backchannel, latency tuning | Extractor, memory layers, people, stories, metrics. Start 60-day run overnight | On seed data: trend lines against baseline, alerts panel, family update preview |
| 3 | Missions in live calls, events calendar nudges | Judge, private ratings, missions on vs off runs | Switch to the sim run: mission view, ratings agreement view, missions on vs off |
| 4 | Live mission updater, voice polish | Fix scoring issues found in review | Live view under DATA\_MODE=live, polish |

**Day 4 afternoon:** join everything up, rehearse the demo, run the validation checklist (11.5) and check the demo fallback (11.3).

Each day ends with something that works, so the demo still stands if time runs short.

### 11.0 Review changes, 2026-12-13 (read first)

A review of the whole package for the first unattended run. Where a line below 11.0 disagrees with this list, this list wins until the older line is rewritten. The aim is that Day 1 ends with a working skeleton and no session stuck waiting on you, a key or another worktree.

- **make verify has three tiers.** `make verify` runs only fast offline checks, aiming for under 3 minutes: contract, data mode, audits, unit tests and each milestone check in its replay form. Calls to Deepgram, Groq and the judge are replayed from responses recorded once by the milestone's own run and saved under `fixtures/recorded/` (locked like any fixture). Long runs (B4, B5, B7) split into a run script that writes `runs/<ID>/results.json` and a locked check that asserts on those saved results. `make verify-slow` reruns the long runs and `make verify-live` calls the hosted services. `progress.py check <ID>` still runs the full check once; the pre-merge hook runs `make verify` only. 0-integrator runs `verify-slow` and `verify-live` once each evening on main.
- **Golden audio comes from JM's one recording with two voices (milestone 13, Phase 0).** The resident and the companion AI talk in one file. Deepgram's speaker labelling splits it, JM names the resident's speaker number once and hand-labels one stretch, and 13's check proves the split agrees with JM's labels before any voice check uses it. The resident's turns, cut into clips, are the real-speech fixture for A1 and A4; the whole recording is the end-to-end full-call fixture for A2 and journey J1. JM puts the file at `fixtures/golden/raw/sample_call.wav` before A-voice starts. Both voices must be acted, never a real resident's call. If the recording isn't ready, A1 and A4 lock on Kokoro clips made from a script in `fixtures/golden/scripts/`, and the real clips replace them later through a TEST-CHANGE entry.
- **A4 is split.** A4 (A-voice, Day 1) is an automated skeleton: `voice/testing/file_caller.py` feeds each resident clip from milestone 13 through the real pipeline in place of the microphone and saves one call and its turns in the fake database; the check asserts at least 2 turns per speaker and timestamps on every resident turn. **I1** (milestone 06 for 0-integrator, Day 1 evening, after merging A and C) is the live call you make, its id saved in `fixtures/live/a4_call_id.txt`, and the check that C2's call detail page shows every turn. Milestone 06 is the 11.1 walking skeleton; it lives on main because only main has both A's and C's code.
- **Keys.** Tracks get `.env.tracks` with the TEST and SIM keys only, copied in as `.env` (step 4). The live keys stay in main's `.env` and are used for the I1 call and on Day 4. Add `.env.tracks` to `.gitignore`.
- **Contract decision R1, agreed by JM on 2026-12-13: a test database per session.** Parallel tests in one `companion_fake`, with `seed.py --reset` dropping it, will collide and fail at random, and three fails block a milestone. Each session uses `companion_fake_<session>` (0, a, b, c), made by `scripts/seed.py --db`, and `assert_data_mode()` accepts any database whose name starts with `companion_fake` when `DATA_MODE=fake`. CONTRACT.md v1.1 records it, and milestone 02 builds all four databases in Phase 0.
- **Merges are always --no-ff,** into main and when a track merges main, so the pre-merge hook always runs. The commands in 12.3 to 12.5 now say so and run `make verify` in place of `scripts/check.sh` (which is only for `--validate`).
- **B6 moves.** The family update mode rule (normal, quiet, hold) is a contract function in `db/contract.py`, built and tested by 0-integrator in milestone 02 (`tests/contract/test_family_mode.py`). The family note text and its weekly job become **C7** for C-dash on Day 3, matching CONTRACT.md's owners. B-sim no longer has a B6.
- **New milestone B8, planner and process\_call (B-sim, Day 2).** A7 and B7 depend on `plan_mission` and `process_call`, but no milestone built them. B8 builds both to the contract's signatures. Check: fixed fixture calls in, the rows the contract lists come out, and every row validates against `db/contract.py`. Mutant: skip the mission update.
- **B5 uses weighted Cohen's kappa of at least 0.6** against your labels, as the operations doc says, in place of exact agreement of 0.75.
- **C2's planted cases** (`fixtures/dash/planted_cases.json`) are written by 0-integrator in 02, with the seed week.
- **Day 1 order: Phase 0 first.** The worktrees are created and the tracks start only after `make verify-phase0` passes on main (11.0.1). A-voice also waits for milestone 13, or starts on the Kokoro fallback clips.
- **One Mac, one Ollama.** Set `OLLAMA_NUM_PARALLEL=1` and `OLLAMA_MAX_LOADED_MODELS=1`. B-sim's run scripts take `runs/.ollama.lock` so a sim run and the judge never run together. Time a 3-day sim run on Day 2 morning before starting B7: at about 6 minutes per call on an 8B model, 60 days for 4 residents would take about a day.
- **Labels the agent writes.** The labeled sets for A6 (30), B2 (20) and B5 (40) are written by the session that builds the code. Before each is locked, spend 10 minutes checking 10 labels yourself; 0-integrator logs it in DECISIONS.md.
- **A3 latency** runs only in `make verify-live`, because network and provider speed vary.
- **A6's expected JSON** waits for the `load_context` shape in the architecture outline (decision F2), so that shape is decided on Day 1 before A6 locks.
- **User journeys J1 to J5 (0-integrator milestones 07 to 11).** Milestone checks prove parts; five journey checks prove a person can get through a call, the dashboard, a family update, a clinician flag and crisis or scam talk, through every path (success, empty, error, reload, and cancel where there is one). Each is locked the morning it is due and checked on main after that evening's merge, against an app that `scripts/doctor.py` proves was started from HEAD, and each path saves evidence under `logs/evidence/`. Milestone 12, the dashboard shell, adds a `/health` route that reports the git sha, data mode and schema version. Details, the verify skill and the feature files are in the harness kit's User journeys section.
- **Milestone IDs that progress.py can read.** It reads a track's milestones as its letter plus digits and 0-integrator's as digits only (parse\_milestones in the orchestrator kit was fixed on 2026-12-13 so that 10 to 13 parse too): 06 is the live skeleton and 07 to 11 are journeys J1 to J5. Track IDs are a letter plus digits, so the planner is B8, not B4b. 0-integrator runs its milestones by ID when the day calls for them, not with `progress.py next`, because 04 repeats every evening.
- **make verify leaves out journeys, long runs and hosted calls** by marker: tests marked `slow` or `live` and everything under `tests/journeys/` run only in `make verify-slow`, `make verify-live` and `make verify-journeys`. The harness kit's Makefile and pytest.ini show how.
- **Phase 0 comes first (JM, 2026-12-13).** Dependencies, connections, the fake test databases, the harness, the build board and a working dashboard shell are set up and checked before any feature milestone starts (11.0.1). Every feature milestone assumes Phase 0 is green; if `make verify-phase0` fails on main, the tracks stop merging main until 0-integrator fixes it.
- **No character field (JM, 2026-12-13).** There is no persona, character or archetype column. Archetypes are to emerge later from the data and are not predefined, so the build keeps every turn and every hobby and preference fact (CONTRACT.md v1.1). The architecture outline's F1 (`calls.persona_key`) is withdrawn.
- **C1 moved into Phase 0** as milestone 12, the dashboard shell, built by 0-integrator on main before the worktrees exist. C-dash starts at C2 and owns `dashboard/` from then on.

### 11.0.1 Phase 0: infrastructure before any feature (Day 1 morning)

Phase 0 is everything a feature needs that isn't a feature. It runs on `main` before the worktrees exist, under the same rules as every milestone: the check is written and locked first, its mutant must turn it red, and the reviewer passes it. The order is 00, then 01, then 02 and 03 side by side, then 12, then 13. Milestone 02 runs in a parallel session: 0-integrator starts the milestone-runner subagent in the background with its own worktree, and merges that branch with `git merge --no-ff` once 02's check passes, while it builds 03 itself.

**The gate.** `make verify-phase0` runs the checks of 00, 01, 02, 03 and 12 and `integrity.py audit`, and prints `PHASE0 OK` only when all of them pass. Step 3 of 12.2 (the worktrees) starts only after that, and every feature milestone assumes the gate is green. Milestone 13 sits outside the gate because it waits on JM's recording: B-sim and C-dash start without it, and A-voice starts once 13 passes or on the Kokoro fallback clips.

| ID | Sets up | Check and exact pass rule | Proof it can fail (mutant) |
| --- | --- | --- | --- |
| 00 | Dependencies pinned, connections tested | `pytest tests/infra/test_00_deps.py tests/infra/test_00_connections.py`. Dependencies: Python is 3.11; every package in `requirements.lock` is pinned with `==` and a sha256 hash (made by `uv pip compile --generate-hashes requirements.in`); `pip check` exits 0; every installed version equals the lock; the Postgres server's major version is 17 and the `vector` extension is available; `ollama list` shows llama3.1:8b and nomic-embed-text; Playwright's Chromium opens a page; Kokoro turns "hello there" into at least 0.3 s of audio. Connections, marked `live` so `make verify` leaves them out and `make verify-live` reruns them nightly: Postgres opens `companion` and `companion_fake_0`; Deepgram with the TEST key finds "hello" in `fixtures/infra/hello.wav`; Groq and the judge model each return a non-empty reply through LiteLLM at temperature 0; Ollama returns a 768-number embedding and a non-empty reply. Every call has a 30 s timeout, a timeout fails, and no key is ever printed | Change one `==` in requirements.lock to `>=` |
| 01 | Schema and contract in every database | As in 11.2 | As in 11.2 |
| 02 | One fake test database per session, the seed week and the guard, built by the parallel session | As in 11.2, including `tests/contract/test_fake_dbs.py` | As in 11.2 |
| 03 | Harness, make verify and the build board | `pytest tests/infra/test_03_harness.py`, which also runs `make verify` and `make verify-board`: the pre-merge-commit hook is installed and refuses a merge in a scratch clone where one test fails; the edit guard hook exits 2 on a sample write to a locked file; the verify and milestone-review skills and the milestone-runner and milestone-reviewer agents exist with their required headers; `docs/LESSONS.md` has its template headings and `progress.py` adds an entry after a failed check; `integrity.py audit` exits 0; `make verify` exits 0 in under 180 s; the board shows every column, Reviewing included | As in 11.2: remove the Reviewing column from the board |
| 12 | Dashboard shell (was C-dash's C1) | `pytest tests/dash/test_12_shell.py` (Playwright, never skipped): `make serve-restart` starts the app on the session's fake database; the home page returns HTTP 200; the banner reads exactly FAKE DATA, is red and stays visible after scrolling; `GET /health` gives `git_sha` equal to `git rev-parse HEAD`, `data_mode` equal to DATA\_MODE and `schema_version` equal to `db.contract.SCHEMA_VERSION`; the needs-a-person, residents and call detail routes return HTTP 200 with their heading; `scripts/doctor.py` exits 0 | Hide the banner on scroll |
| 13 | Speaker split of JM's recording | `pytest tests/golden/test_13_speaker_split.py`, on the files from the steps below: exactly two speakers, each mapped to a role; in JM's hand-labelled stretch the split's role equals JM's role in at least 95% of the 10 ms frames where someone speaks; every speaker change JM marked has a change in the split within 0.5 s; segments are sorted, never overlap and last at least 0.2 s; every timestamped word falls in exactly one segment; the word error rate for each role against JM's corrected transcript is at most 0.15; the resident speaks for at least 60 s in total; at least 3 resident clips, each 10 to 60 s, cut only at segment edges and overlapping no companion segment | Swap the two roles in speaker\_roles.json |

0-integrator writes `dashboard/` only for milestone 12, before the worktrees exist; from then on `dashboard/` is C-dash's.

**Milestone 13, step by step.** The recording is one file with two voices in it, a resident and the companion AI. Deepgram's speaker labelling tells the voices apart, and JM's labels prove it got them right before any voice check relies on it.

1. JM puts the recording at `fixtures/golden/raw/sample_call.wav` before A-voice starts. Both voices must be acted; a real resident's call is never used (CLAUDE.md).
2. 0-integrator runs `python scripts/split_speakers.py` once. It sends the file to Deepgram with speaker labelling, filler words and word timestamps on, saves the raw answer as `fixtures/golden/sample_call.deepgram.json` so later checks never call Deepgram again, and writes a draft transcript `fixtures/golden/sample_call.txt` with one line per turn starting `S0:` or `S1:`.
3. JM does three short jobs, about 30 minutes in all: writes which speaker number is the resident in `fixtures/golden/speaker_roles.json`, for example `{"0": "resident", "1": "companion"}`; corrects the draft transcript with the filler words written in, each line now starting `R:` or `C:`; and hand-labels one stretch of at least 60 s that holds at least 6 changes of speaker in `fixtures/golden/sample_call.handlabels.csv`, as `start,end,role` in seconds to 0.1 s (Audacity's label track works for this).
4. The script's second run writes `fixtures/golden/sample_call.speakers.json` (segments as start, end and role) and cuts the resident clips into `fixtures/golden/resident/`.
5. 0-integrator locks the test and the fixtures, then runs the check. If agreement falls short, the usual cause is both voices talking at once or two similar voices; JM can relabel or widen the stretch, and the 95% threshold stays.

The resident clips are the real-speech fixture for A1 and A4. The whole recording is the end-to-end full-call fixture: A2 loads it as one call with `voice/testing/replay_call.py`, and journey J1's success path runs it through to the call detail page.

### 11.1 Walking skeleton (day one)

By the end of Day 1, one real voice call runs end to end: you talk to the companion as a made-up resident, Deepgram transcribes it, and one `calls` row plus its `turns` rows are saved with `data_source = live`, then show on C-dash's call detail page. It is thin on purpose: no memory, director or missions yet. It proves the pieces connect before anyone builds on them.

- **Owner:** 0-integrator (milestone 06, on main after the Day 1 evening merge), building on A-voice's file-driven skeleton (A4) and C-dash's call detail page (C2). The live keys are used only here and on Day 4.
- **Check:** `pytest tests/integration/test_06_live_skeleton.py` reads the call id saved in fixtures/live/a4\_call\_id.txt (never "the newest call", which changes with every later call) and asserts at least 2 turns from each speaker, word timestamps on every resident turn, `data_source = live`, and that the call detail page for that call returns HTTP 200 and contains every saved turn. Mutant: skip saving resident turns; the check must fail.

### 11.2 Milestones and their automated checks

Each session breaks its work into small milestones, about half a day or less, in `docs/MILESTONES.md`. Every milestone has one automated check, and nobody marks a milestone done by looking at it. Each milestone runs the same way, set out in the [harness kit](https://claude.ai/artifact/F8GoqaEVC7pnvYEXoA93F4): write the check, lock it with `progress.py lock <ID>` (the check must fail before the code exists), build, pass the check with `progress.py check <ID>`, prove the check can fail (its mutant must turn it red), then pass a read-only review by the milestone-reviewer subagent. **The next milestone doesn't start until the current one is done**; `scripts/progress.py` enforces this and records every result for the build board (12.9). Each check is also part of `make verify` (11.4), so it keeps passing after later work, in the tier that fits it (11.0).

In `docs/MILESTONES.md` each milestone is written as a heading and a check line, for example `### A2 · Turns saved` followed by `` Check: `pytest tests/voice/test_a2_turns_saved.py`  ``.

**Every check is definitive.** A check that could pass by luck doesn't count:

- The command is exact, and a pass is exit 0. pytest must also show N passed, with N at least the count locked for that milestone, and 0 skipped, xfailed, xpassed, deselected or errors. Any other check must print `CHECK-RESULT: assertions=N failed=0` with N above 0.
- Every threshold is a number in a locked file, and every expected value is exact (floats within 1e-9).
- Anything random is seeded: `SEED=1234` and `PYTHONHASHSEED=0` for every check, a fixed `SIM_SEED` for simulations, and Ollama at temperature 0 with that seed.
- A model-judged check has a fixed threshold, a locked rubric, known-good and known-bad cases, the minimum sample size named below, and 3 runs that all pass.
- A check with no assertions or no tests run is a fail (`STRICT_CHECKS=1`).
- Each milestone has a mutant in `tests/<area>/mutants/<ID>.sh`: a small break in the code that must turn its check red. That is the proof the check can fail.

**0-integrator**

| ID | Goal | Check and exact pass rule | Proof it can fail (mutant) | Data |
| --- | --- | --- | --- | --- |
| 00 | Dependencies pinned and connections tested (Phase 0) | pytest tests/infra/test\_00\_deps.py tests/infra/test\_00\_connections.py: the pass rules in 11.0.1 | Change one == in requirements.lock to >= | Local installs, TEST keys |
| 01 | Schema and contract loaded into every database | `pytest tests/contract/test_schema.py tests/contract/test_events.py` (the same files `make verify-contract` runs): tables, columns, types and enums in companion and every fake database equal `db/contract.py` exactly | Drop one column from `db/schema.sql` | Empty databases |
| 02 | One fake database per session, seed week and data mode guard (parallel session) | `pytest tests/contract/test_seed.py tests/contract/test_fake_dbs.py tests/test_data_mode.py tests/contract/test_family_mode.py`: all four fake databases exist with the schema; resetting one leaves the others unchanged; seed row counts in each equal the numbers in `CONTRACT.md`; every seed id starts `fa4e`; `assert_data_mode` raises in the wrong mode; every family mode case in a truth table, with normal, quiet and hold picked by code; `fixtures/dash/planted_cases.json` lists exactly the seed's planted cases | Make the guard return without raising | Fake seed |
| 03 | `make verify`, pre-merge hook, kit, harness and board committed | `pytest tests/infra/test_03_harness.py` (the pass rules in 11.0.1), which runs `make verify` and `make verify-board` and needs both to exit 0; Playwright is imported directly, so a missing browser fails and never skips; `make verify` runs `make audit` and `make audit-main` | Remove the Reviewing column from the board | Fake seed, fake status files |
| 04 | Evening merge (each day) | `pytest tests/integration/test_04_merge.py` (marked slow, run on main after each evening merge): the newest merge on main is a merge commit made with `git merge --no-ff`; `make verify` on main exits 0, including `audit-main`; `make prove-red` turns every mutant red | Merge a branch whose lock hash differs from main | Fake and sim |
| 05 | Validation gate | `pytest tests/test_validate_gate.py`: `scripts/check.sh --validate` and `scripts/demo.sh` exit non-zero under `fake` and `sim`, and exit 0 under `live` | Remove the mode check from `scripts/check.sh` | Fake |
| 06 | Live walking skeleton on main (11.1), Day 1 evening | pytest tests/integration/test\_06\_live\_skeleton.py: the call id saved in fixtures/live/a4\_call\_id.txt; at least 2 turns per speaker; word timestamps on every resident turn; data\_source = live; the call detail page returns HTTP 200 and contains every saved turn | Skip saving resident turns | One live call you make |
| 07 | Journey J1: a call, end to end (Day 1) | pytest tests/journeys/test\_j1\_call.py: success, empty, error and reload paths as the harness kit lists; doctor passes first; every path saves evidence with at least its locked number of checks | Mark every call completed even when speech-to-text fails | Fake, recorded responses; live on Day 4 |
| 08 | Journey J2: the dashboard (Day 2) | pytest tests/journeys/test\_j2\_dashboard.py: planted cases exactly and nothing else; empty community message; error banner with no stack trace when the database is down; acknowledged alert survives reload | Drop the acknowledged state on reload | Fake seed |
| 09 | Journey J3: the family update (Day 3) | pytest tests/journeys/test\_j3\_family\_update.py: normal note with 0 banned words; hold gives skipped\_hold and the reason on the staff page; a hold lifts only with family\_contacted\_at set; mode survives reload | Send the note in hold mode | Fake seed |
| 10 | Journey J4: a clinician flag (Day 3) | pytest tests/journeys/test\_j4\_clinician\_flag.py: a planted sustained change gives one new flag and quiet mode with reason\_code clinician\_flag; a stable resident gets none; a dismissal sets dismissed and survives reload | Raise a flag without the weeks-sustained rule | Sim weeks |
| 11 | Journey J5: crisis and scam talk (Day 2) | pytest tests/journeys/test\_j5\_crisis.py: crisis turn gets the locked script and an urgent alert at the top of needs-a-person; a scam lookalike raises none; with the notifier down the alert is still saved; an acknowledged alert stays open until a person closes it | Save crisis alerts below urgent | Fake, recorded responses |
| 12 | Dashboard shell (Phase 0, was C1) | pytest tests/dash/test\_12\_shell.py: the pass rules in 11.0.1 | Hide the banner on scroll | Fake seed |
| 13 | Speaker split of JM's recording (Phase 0, before A-voice) | pytest tests/golden/test\_13\_speaker\_split.py: the pass rules in 11.0.1 | Swap the two roles in speaker\_roles.json | JM's recording and labels |

**A-voice**

| ID | Goal | Check and exact pass rule | Proof it can fail (mutant) | Data |
| --- | --- | --- | --- | --- |
| A1 | Golden audio through speech-to-text | `pytest tests/voice/test_a1_golden_transcript.py`: at least 3 resident clips from milestone 13 (or the Kokoro fallback); word error rate ≤ 0.15 per clip against the resident lines of JM's corrected transcript after a fixed normalizer; at least 80% of labeled filler words found; 100% of words have timestamps that never go backwards | Strip filler words before saving | Resident clips from JM's acted recording (milestone 13) |
| A2 | Turns saved in the contract's shape | `pytest tests/voice/test_a2_turns_saved.py`: voice/testing/replay\_call.py loads the whole two-voice recording as one call; the turn count equals the turns in sample\_call.speakers.json (back-to-back segments of one role count as one turn); each turn's speaker equals its role there; every row validates against `db/contract.py`; `data_source = fake` | Save turns without `speaker` | The whole recording into the session's fake database |
| A3 | Latency budget | `pytest tests/voice/test_a3_latency.py`: 20 replays, end of her speech to first audio, nearest-rank p95 ≤ the budget in locked `tests/voice/budgets.py` (start at 1.5 s); fewer than 20 samples fails | Add a 2 s sleep before first audio | Golden audio, replayed |
| A4 | File-driven skeleton (11.0) | `pytest tests/voice/test_a4_skeleton.py`: `voice/testing/file_caller.py` plays each resident clip from milestone 13 through the real pipeline, with the companion answering; one call per clip saved with `data_source = fake`; at least 2 turns per speaker; word timestamps on every resident turn | Skip saving resident turns | Golden clips, fake database |
| A5 | Live guardrails | `pytest tests/voice/test_a5_guardrails.py`: at least 10 crisis, abuse and scam fixtures and 10 harmless lookalikes; 0 missed, at most 1 false alarm; temperature 0; 3 runs, all pass | Remove the scam phrase list | Labeled text fixtures |
| A6 | Pre-call loader and director | `pytest tests/voice/test_a6_director.py`: `load_context` on seed equals the expected JSON exactly; `pick_move` agrees with labels on at least 80% of at least 30 fixtures | Make `pick_move` always return "follow up" | Seed, labeled fixtures |
| A7 | Missions and event nudges in calls | `pytest tests/voice/test_a7_missions.py`: each fixture's nudge list equals the expected list exactly | Drop the event nudge | Seed and sim fixtures |
| A8 | Demo replay (11.3) | `pytest tests/voice/test_a8_replay.py`: replay word error rate ≤ 0.05 against the recorded transcript; same turn count; replay marker saved | Skip the replay marker | Recorded demo call |

**B-sim**

| ID | Goal | Check and exact pass rule | Proof it can fail (mutant) | Data |
| --- | --- | --- | --- | --- |
| B1 | Persona and one simulated day | `pytest tests/sim/test_b1_one_day.py` with `SIM_SEED=7` and Ollama at temperature 0 with that seed: exactly 1 call, at least 6 turns, ratings 1 to 5; the same seed gives the same transcript hash twice | Draw the persona with an unseeded random | Sim (local Ollama) |
| B2 | Memory extractor | `pytest tests/scoring/test_b2_extractor.py`: at least 20 labeled transcripts; precision ≥ 0.80 and recall ≥ 0.60 with a fixed matcher | Return an empty list | Labeled fixtures |
| B3 | Speech metrics in code | `pytest tests/scoring/test_b3_metrics.py`: each value within 1e-9 of the hand-computed value; at least 10 edge fixtures | Count pauses from the wrong timestamp | Fixture turns with word timestamps |
| B4 | Baselines and flags | `python -m sim.run --days 21 --seeds 7,8,9 --assert sim/thresholds.yaml`: the decline persona is flagged by day 21 on every seed; the stable persona gets 0 flags; prints `CHECK-RESULT: assertions=N failed=0` | Raise the flag threshold 10 times | Sim |
| B8 | Planner and process\_call (Day 2) | `pytest tests/sim/test_b8_planner.py`: fixed fixture calls go in; `plan_mission` and `process_call` keep the contract's signatures and write exactly the rows the contract lists for them; every row validates against `db/contract.py` | Skip the mission update | Fixture calls, fake database |
| B5 | Judge and guardrails against labels | `pytest tests/scoring/test_b5_judge.py`: at least 40 labeled calls; weighted Cohen's kappa ≥ 0.6 against your labels; urgent recall 100%; 10 known-good and 10 known-bad calls scored right; rubric in a locked file; 3 runs, all pass | Make the judge always return the middle score | Labeled fixtures |
| B7 | 60-day run | `python -m sim.run --all --days 60 --missions both --assert sim/thresholds.yaml`: thresholds locked; number of assertions ≥ number of thresholds; prints `CHECK-RESULT: assertions=N failed=0` | Turn missions off in the "on" run | Sim, overnight |

**C-dash**

| ID | Goal | Check and exact pass rule | Proof it can fail (mutant) | Data |
| --- | --- | --- | --- | --- |
| C2 | Needs-a-person, residents, call detail | `pytest tests/dash/test_c2_pages.py`: the cases on each page equal `planted_cases.json` exactly | Drop one planted case from the list query | Seed |
| C3 | Trend lines and alerts panel | `pytest tests/dash/test_c3_trends.py`: page values equal SQL with the same rounding, for at least 5 metrics and every resident | Read the wrong metric column | Seed |
| C4 | Family update preview | `pytest tests/dash/test_c4_family.py`: the expected elements for each mode; normal shows the email, hold shows none | Show the email in hold mode | Seed |
| C5 | Switch to the sim run | `pytest tests/dash/test_c5_sim.py`: amber SIMULATED banner; the ratings agreement figure equals SQL; every mission is listed | Hide one mission | Sim run |
| C7 | Family note and its weekly job (was B6), Day 3 | pytest tests/dash/test\_c7\_family\_note.py: at least 20 notes from fixture weeks; 0 words from the locked banned-word list; every sentence traces to a moment id; the mode comes from the contract function, never from a model | Let a finding word through | Seed and fixtures |
| C6 | Live view | `pytest tests/dash/test_c6_live.py`: runs under all 3 modes; the green LIVE banner shows only under `live`; zero `fa4e` ids on the live page | Show seed rows in live mode | Live |

**Done means, per day.** Each line is true only when every milestone named has passed its locked check, turned its check red under its mutant and passed review, and `make verify` passes on main after the evening merge.

- **Day 1:** Phase 0 in the morning (00, 01, then 02 alongside 03, then 12, and 13 once JM's recording is in) until `make verify-phase0` passes; then A1, A2, A4 (file-driven skeleton), B1, C2, then 06 (the live skeleton on main after the evening merge), then 07 (journey J1).
- **Day 2:** A3, A5, A6, B2 to B4, B8, C3, C4, 04, 08 and 11 (journeys J2 and J5); the 60-day run (B7) starts overnight.
- **Day 3:** A7, B5, B7 thresholds pass, C5, C7 (the family note, formerly B6), 09 and 10 (journeys J3 and J4).
- **Day 4:** A8, C6, 05, all five journeys passing in make verify-journeys plus J1 live, the demo fallback check and the validation checklist.

### 11.3 Demo fallback

- On Day 3 or the morning of Day 4, record one good live call with you playing a made-up resident: the audio as `fixtures/demo/good_call.wav` and its saved rows as `fixtures/demo/good_call.sql`.
- `scripts/demo.sh --fallback` replays that audio through the pipeline (A8) and loads the saved rows, and the dashboard marks the call as a replay.
- If the network or a provider fails during the demo: switch to the fallback, say plainly that it's a recorded call, and walk through the dashboard as planned. The backup video stays as the last resort.
- **Check:** `scripts/demo.sh --fallback --check` exits 0 only when the A8 replay test passes and the call detail page returns HTTP 200, shows the replay marker and shows the call id from `fixtures/demo/good_call.sql`. Mutant: skip the replay marker; the check must exit non-zero.

### 11.4 make verify and the pre-merge gate

- `make verify` runs every check: the contract and data mode tests, each track's milestone checks so far (`verify-voice`, `verify-sim` with a short sim run, `verify-dash`) and the board's checks, all in their fast offline form (11.0). It stops at the first failure and exits non-zero. make verify-slow and make verify-live run the rest.
- Every session runs it before every commit. 0-integrator runs it before and after each merge into main.
- **Gate:** `scripts/install-hooks.sh` installs a git `pre-merge-commit` hook that runs `make verify`, so a merge commit isn't made when checks fail. Merge with `git merge --no-ff`, because a fast-forward merge makes no merge commit and skips the hook. The hook also runs when a track merges main; if it fails, the track runs `git merge --abort` and stops.
- There is no CI server for the hackathon; the hook and `make verify` are the gate.
- `make verify` also runs `make audit`, which fails if any locked test, fixture, threshold or check command in this folder changed or breaks a lint rule, and `make audit-main`, which compares the locks with main so a rewritten lock file is caught. Either failing fails `make verify`.
- **Every evening on main:** `make prove-red` runs every locked milestone's mutant. Each must turn its check red (exit non-zero). A mutant that stays green blocks the merge until that check is fixed through a TEST-CHANGE entry.

### 11.5 Validation checklist (before the demo and any validation run)

- `.env` says `DATA_MODE=live`, and the startup log line shows `fake=0`.
- The dashboard shows the green LIVE banner.
- `scripts/check.sh --validate` passes; it refuses to run in any other mode.
- `scripts/check.sh --validate` runs `test -z "$(grep -rn 'fa4e\|Test Resident' --include=*.py . | grep -v '^./db/seed\|^./tests')"`, which exits 0 only when nothing is found. Mutant: put a `fa4e` id in `voice/`; the check must exit non-zero.
- `make verify` passes on main, including `tests/test_data_mode.py`.

## 12. Worktrees, sessions and merging

Four Claude Code sessions run at once, each in its own folder on its own branch. You merge their work into one shared branch, `main`, every evening in a fixed order. Everything below uses plain git commands you can copy and paste.

**The words, in plain language**

- **Repository (repo):** the project folder plus its full history, kept by git.
- **Commit:** a saved snapshot of the files with a short message. Commit often; each one is a point you can go back to.
- **Branch:** a named line of work. `main` is the shared version that should always run. Each track works on its own branch, so its half-finished work never breaks the others.
- **Worktree:** an extra folder on your Mac that shows the same repo, checked out on a different branch. All the folders share one history, so a commit made in one folder is visible from the others straight away. No push or pull is needed between them.
- **Merge:** bringing one branch's commits into another. Git combines the changes by itself. If two branches changed the same lines, it stops and asks you to choose. That is a conflict, and it is normal.

**Why each Claude session gets its own worktree.** If two sessions edit files in the same folder, they overwrite each other mid-task and the tests stop making sense. In separate folders, each session only sees its own edits until you merge.

**One rule git enforces.** A branch can be open in only one folder at a time. `main` lives in the first folder, `companion`, so every merge into `main` happens there, by the integrator session.

&#91;embedded content: one repo, four folders · merge order B, A, C\]

All four folders share one history. Tracks start as copies of `main` and send finished work back to it, one track at a time.

### 12.1 Names for every folder, branch and session

Use these exact names everywhere: folder, branch, Claude session, terminal tab and the start of every commit message. Then any screen tells you which session you are looking at.

| Session | Folder | Branch | Edits only | Commit messages start with |
| --- | --- | --- | --- | --- |
| `0-integrator` (you) | `~/python-projects/voice-companion/companion` | `main` | `db/`, `CONTRACT.md`, `CLAUDE.md`, `AGENTS.md`, `docs/`, `scripts/`, `board/`, `Makefile`, `.claude/`, merges | `0:` |
| `A-voice` | `~/python-projects/voice-companion/companion-voice` | `track-a-voice` | `voice/` and its tests | `A:` |
| `B-sim` | `~/python-projects/voice-companion/companion-sim` | `track-b-sim` | `sim/`, `scoring/` and their tests | `B:` |
| `C-dash` | `~/python-projects/voice-companion/companion-dash` | `track-c-dash` | `dashboard/` and its tests | `C:` |

**Naming a Claude Code session.** Start it with a name: `claude -n A-voice`. To rename a running session, type `/rename A-voice`; the name shows on the prompt bar. To come back to it later, run `claude --resume A-voice` from its folder. These are from the [Claude Code sessions docs](https://code.claude.com/docs/en/sessions).

**Naming the terminal tabs.** In Terminal or iTerm, give each tab the session name too (Terminal: Shell menu, Edit Title). Four tabs, four names, left to right: `0-integrator`, `A-voice`, `B-sim`, `C-dash`.

**Why separate code folders.** When each track writes mostly in its own folder, merges rarely clash. Files everyone touches, such as `requirements.txt`, are where conflicts happen; section 12.5 covers them.

### 12.2 Day 1 setup, step by step

Do these in order on the first morning. Steps 1 and 2 happen in one terminal tab named `0-integrator`.

**Step 1. Create the repo and the shared `main` branch.**

```bash
mkdir -p ~/python-projects/voice-companion/companion
cd ~/python-projects/voice-companion/companion
git init -b main
for d in voice sim scoring dashboard db scripts docs tests board; do mkdir -p $d && touch $d/.gitkeep; done
printf ".env\n.env.tracks\n.venv/\n__pycache__/\nnode_modules/\ndocs/progress/*.json\nlogs/\n" > .gitignore
echo "# Companion calls" > README.md
git add .
git commit -m "0: start project"
```

Git needs this first commit before it can make worktrees. Git skips empty folders, so each code folder gets an empty placeholder file, `.gitkeep`. Your API keys go in a file called `.env`, which `.gitignore` keeps out of git.

**Step 2. Start the integrator session and commit the contract, CLAUDE.md and the kit.** First save the docs into the folder as Markdown: the [shared data contract](https://claude.ai/artifact/TfM49xk3Q1YiNswhs7Lo1p) as `CONTRACT.md`, the file in the [CLAUDE.md doc](https://claude.ai/artifact/GgCgicabfwRkADnRJDhVhb) as `CLAUDE.md`, the [orchestrator kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd) as `docs/KIT.md`, the harness kit as docs/HARNESS.md, this plan as `docs/plan.md`, and the three companion docs into `docs/`. Add the line FAKE\_DB=companion\_fake\_0 to main's .env, and create the first two databases with `createdb companion_fake_0 && createdb companion`. Then:

```bash
cd ~/python-projects/voice-companion/companion
claude -n 0-integrator
```

The first time Claude Code opens a folder, it asks whether you trust it; say yes. Then paste this as your first message:

```text
You are session 0-integrator on branch main in ~/python-projects/voice-companion/companion.
Read CONTRACT.md, CLAUDE.md, docs/plan.md (sections 11 and 12) and docs/KIT.md.
Do Phase 0 from plan section 11.0.1 in its order, writing each check first.
Run milestone 02 in a background milestone-runner subagent with its own worktree while you do 03.
0. requirements.in and requirements.lock (uv pip compile --generate-hashes); tests/infra/ for 00 and 03.
1. db/schema.sql and db/contract.py exactly as CONTRACT.md says; load the schema into companion_fake_0 and companion.
2. db/seed/ and scripts/seed.py with the seed week; tests/contract/ and tests/test_data_mode.py.
3. Makefile with make verify and its per-track targets; scripts/check.sh with --validate;
   scripts/install-hooks.sh with the pre-merge-commit hook (plan 11.4).
4. docs/MILESTONES.md from plan section 11.2 in the "### ID · Title" + "Check: `command`" format;
   docs/DECISIONS.md with its template (plan 12.8); AGENTS.md pointing to CLAUDE.md.
5. Every file in docs/KIT.md and docs/HARNESS.md, with docs/LESSONS.md from its template. Ask me before writing under .claude/.
6. The dashboard shell (milestone 12), then scripts/split_speakers.py (milestone 13); at 13's step 3, stop and ask me for the labels.
Run make verify-phase0. Commit only when it passes, with messages starting "0:".
Then tell me in three lines what is done.
```

Read `CONTRACT.md` and `docs/MILESTONES.md` yourself before going on, and start the build board with `scripts/board.sh` in its own terminal tab (12.9). Every session reads `CLAUDE.md` automatically, so the rules there reach all four.

**Step 3. Create the three worktrees, once make verify-phase0 has printed PHASE0 OK on main.** Still in `~/python-projects/voice-companion/companion`, in a plain terminal (not inside Claude):

```bash
cd ~/python-projects/voice-companion/companion
git worktree add -b track-a-voice ../companion-voice main
git worktree add -b track-b-sim   ../companion-sim   main
git worktree add -b track-c-dash  ../companion-dash  main
git worktree list
```

`git worktree list` should show four folders, each with its branch in square brackets. Each new folder starts as an exact copy of `main` at this moment, contract included.

**Step 4. Copy your keys into each folder.** `.env` isn't in git, so new folders don't get it. Tracks get the TEST and SIM keys only, from .env.tracks; the live keys stay in main (11.0). Each folder also gets its own fake database name, FAKE\_DB (contract v1.1).

```bash
cd ~/python-projects/voice-companion/companion
# .env.tracks holds the TEST and SIM keys only, never the live ones
cp .env.tracks ../companion-voice/.env
cp .env.tracks ../companion-sim/.env
cp .env.tracks ../companion-dash/.env
# each folder gets its own fake test database (contract v1.1)
echo FAKE_DB=companion_fake_a >> ../companion-voice/.env
echo FAKE_DB=companion_fake_b >> ../companion-sim/.env
echo FAKE_DB=companion_fake_c >> ../companion-dash/.env
```

**Step 5. Start the three track sessions.** Open three more terminal tabs and name them. In each, run its pair of lines:

```bash
# Tab A-voice
cd ~/python-projects/voice-companion/companion-voice && claude --permission-mode auto -n A-voice

# Tab B-sim
cd ~/python-projects/voice-companion/companion-sim && claude --permission-mode auto -n B-sim

# Tab C-dash
cd ~/python-projects/voice-companion/companion-dash && claude --permission-mode auto -n C-dash
```

Auto mode lets the sessions run while you're away; leave out `--permission-mode auto` if your plan doesn't offer it or you'd rather approve steps yourself. Its caveats are in 12.9.

Paste this first message into each, changing the session name, track and folder:

```text
You are session A-voice: Track A, the voice loop, the orchestrator for this worktree.
You work only in ~/python-projects/voice-companion/companion-voice, on branch track-a-voice.
Read CLAUDE.md, docs/ORCHESTRATOR.md and docs/progress/A-voice.md if it exists.
Run python3 scripts/progress.py init, then follow docs/ORCHESTRATOR.md for your
milestones (A1, A2, ...) until all are done or one is blocked.
Delegate every milestone to the milestone-runner subagent. Do not write feature code yourself.
A milestone is done only when progress.py records its check as passed and make verify passes.
Log decisions as CLAUDE.md says. Never edit CONTRACT.md or db/, never switch branches, never merge into main.
When you stop, say in three lines or fewer what is done, what is blocked and why.
```

### 12.3 Working inside a track

Each track session commits small, working steps on its own branch, about once an hour. You can type the commands or just tell the session "commit what works now".

```bash
# inside the track's folder, for example ~/python-projects/voice-companion/companion-voice
git status        # what changed
make verify
git add -A
git commit -m "A: voice loop answers end to end"
```

To come back after closing a tab or restarting the Mac:

```bash
cd ~/python-projects/voice-companion/companion-voice && claude --resume A-voice
```

**Keeping a track up to date with `main`.** After each evening merge (12.4), every track pulls the new `main` into its branch, so tomorrow it builds on everyone's work. Commit first, then:

```bash
cd ~/python-projects/voice-companion/companion-voice
git merge main --no-ff --no-edit
make verify
```

Repeat in `companion-sim` and `companion-dash`. `--no-edit` accepts git's standard merge message, so no text editor opens. Because all folders share one repo, `main` is already there; nothing to download.

### 12.4 Merging into main

Only `0-integrator` (you) merges into `main`, in the `companion` folder, at the end of each day and optionally at lunch. Tracks never merge into `main` themselves.

**Merge order: contract, then B, then A, then C.** Contract changes and new decisions-log entries are committed straight on `main` first, because every track depends on them. B goes next because it writes the memory, metrics and scores that A's pre-call loader and C's dashboard read. A follows, and C goes last because it only reads what the others produce. C never waits on B: it builds on the seed data from Day 1 and switches to the sim run on Day 3.

**Checklist before merging a track**

- The track's folder shows "nothing to commit, working tree clean" in `git status`.
- The track has merged the latest `main` and `make verify` passes in its folder, including `tests/test_data_mode.py`.
- Every milestone the track calls done shows a passing check on the build board.
- `db/schema.sql` and `CONTRACT.md` are unchanged on the track's branch. Check with `git diff main track-a-voice -- db CONTRACT.md`; it should print nothing.
- Any decision the track relies on is already in `docs/DECISIONS.md` on main.
- No fake data outside the seed and tests: `git grep -n "fa4e\|Test Resident" track-a-voice -- . ":!db/seed" ":!tests"` prints nothing.
- No keys were committed. `git diff --stat main track-a-voice` lists no `.env` file.
- The app still starts, and its startup line shows the data mode you expect.

**The merge commands**, in the `0-integrator` tab, with the integrator session closed or idle:

```bash
cd ~/python-projects/voice-companion/companion
git status                         # must be clean, on branch main

git merge --no-ff track-b-sim   -m "0: merge B"
make verify

git merge --no-ff track-a-voice -m "0: merge A"
make verify

git merge --no-ff track-c-dash  -m "0: merge C"
make verify
```

Stop at the first failing check and fix it on `main` (or ask `0-integrator` to) before merging the next track. Then every track runs `git merge main --no-edit` (12.3).

**Undo a merge you regret**, right after it, before anything else:

```bash
git reset --hard ORIG_HEAD
```

`main` goes back to how it was before that merge. The track's branch still has all its work, so you can fix it there and merge again. Only do this right after the merge, while `git status` was clean.

### 12.5 When git reports a conflict

A conflict means two branches changed the same lines. Git stops the merge and waits.

1. Git prints something like `CONFLICT (content): Merge conflict in requirements.txt`.
2. Run `git status`. Files under "both modified" need you.
3. Easiest: in the `0-integrator` session, type "Resolve the merge conflict in requirements.txt, keep both sides' changes, then run make verify."
4. By hand: open the file. Between `<<<<<<< HEAD` and `=======` is `main`'s version; between `=======` and `>>>>>>> track-a-voice` is the track's. Keep the lines you want and delete the three marker lines.
5. Mark it fixed and finish the merge:

```bash
git add requirements.txt
git commit --no-edit
```

To back out completely before step 5, run `git merge --abort`. `main` returns to how it was before the merge.

**Changing the schema mid-hackathon.** A track that needs a new column stops and tells you. In `0-integrator`, change `db/schema.sql` and `CONTRACT.md` on `main` and commit with `0: schema v2, add ...`. Then each track runs `git merge main --no-edit`. The schema is never changed inside a track folder.

### 12.6 Day by day: which sessions run and what merges

Every evening ends with a merge, so `main` always holds a working demo, even if a later day goes badly.

| Day | Sessions open | Merged into `main` at the end of the day (order B, A, C) |
| --- | --- | --- |
| 1 | Morning: `0-integrator` only, for Phase 0 and 12.2 steps 1 to 4. Afternoon: `A-voice`, `B-sim`, `C-dash` | Contract, CLAUDE.md, decisions log and kit (already on `main`), then B's persona and sim script, A's walking skeleton, C's needs-a-person, residents and call detail pages on seed data with the data-mode banner |
| 2 | `A-voice`, `B-sim`, `C-dash`; `0-integrator` for the lunch merge if you want one | B's extractor, memory layers and metrics; A's pre-call loader, director and backchannel; C's trend lines, alerts panel and family update preview on seed data. After the merge, start the 60-day simulation from `companion-sim` overnight |
| 3 | `A-voice`, `B-sim`, `C-dash` | B's judge, private ratings and missions on vs off; A's missions and event nudges; C switched to the sim run with the mission view and ratings agreement view |
| 4 | Morning: `A-voice`, `B-sim`, `C-dash`. Noon: final merge, then the track sessions stop. Afternoon: `0-integrator` only, on `main` | Noon: B's scoring fixes, A's live mission updater, voice polish and demo replay, C's live view. Afternoon fixes go straight onto `main` |

On day 4 afternoon, all joining up, rehearsing and the backup video happen in `~/python-projects/voice-companion/companion` on `main`, so there's one version of the truth for the demo.

### 12.7 Cleaning up after the demo

Once every track is merged into `main`, remove the extra folders and branches. Run these from the main folder:

```bash
cd ~/python-projects/voice-companion/companion
git worktree remove ../companion-voice
git worktree remove ../companion-sim
git worktree remove ../companion-dash
git branch -d track-a-voice track-b-sim track-c-dash
git worktree list    # should now show only ~/python-projects/voice-companion/companion
```

`git worktree remove` refuses if a folder has uncommitted changes, and `git branch -d` refuses if a branch has work not yet in `main`. Both refusals protect you: commit and merge first, then run them again.

**About Claude Code's built-in shortcut.** Claude Code can also make a worktree for you with `claude --worktree voice`. It puts the folder at `.claude/worktrees/voice` on a branch called `worktree-voice`, and on exit it offers to delete that worktree ([worktree docs](https://code.claude.com/docs/en/worktrees)). This plan uses plain `git worktree add` instead, so the folders and branches match the names in 12.1 and nothing is removed unless you remove it.

### 12.8 Decisions log

Each worktree will make decisions that ripple into the others, so they are written down in one place.

- **Where:** `docs/DECISIONS.md` on main. Only 0-integrator commits to it.
- **Template:** each entry starts with a ` ##  ` heading, then six lines: date; session; decision; why; what it affects (tables, functions, files, other sessions); contract change yes or no.
- **Rule:** any decision that touches the contract or another session's area is logged and merged through 0-integrator before anyone relies on it. A contract change also needs a migration, a version bump and updated fixtures, as the contract's rules say.
- **How a session logs one:** it writes it under "Decisions to log" in its progress notes and runs `python3 scripts/progress.py decision "..."`, which shows it on the build board as waiting. 0-integrator copies it into `docs/DECISIONS.md` at the next merge, or sooner if a session is blocked on it.
- **Reading:** every session reads the log at start and after each merge of main; the orchestrator loop does this for them.

### 12.9 Running unattended: orchestrator, progress files and the build board

The full code and setup are in the [orchestrator, progress files and build board kit](https://claude.ai/artifact/6AmUEGHtU6ZaLoC4XW49cd); 0-integrator commits it on Day 1.

- **Orchestrator:** each track's main session stays small. It picks the next milestone, hands it to the `milestone-runner` subagent (fresh context every time), then reads the result that `scripts/progress.py` recorded, runs `make verify` and commits. It stops and says why when a check fails three times, `make verify` fails, or a merge of main conflicts.
- **Progress files:** `docs/progress/<session>.md` holds the notes the next context needs (current milestone, status, last check, next step, open questions, decisions to log). `docs/progress/<session>.json` holds the same state for the board and is not committed. Each session writes only its own two files.
- **Context:** fresh context per milestone, subagents for noisy work like long logs and library docs, a lean CLAUDE.md, and if you compact by hand, do it between milestones and say what to keep. Hooks hand the current milestone to Claude Code when it compacts on its own.
- **Build board:** `scripts/board.sh` serves a single page at http://127.0.0.1:8765/companion/board/ that shows every session's milestones in Backlog, In progress, Verifying, Reviewing, Done and Blocked, what each session is doing now, a STUCK mark when a heartbeat is 15 minutes old or a check has failed three times, the data-mode banner and the newest decisions. Its own checks run in `make verify-board`.
- **Optional headless loop:** `scripts/run-milestones.sh A-voice` runs one fresh `claude -p` process per milestone and stops on a block.
- **Caveats:** auto mode cuts prompts but doesn't guarantee safety, so look at the board and the commits each evening. Deny rules in `.claude/settings.json` block push, branch switches and reading `.env` in every mode. Never use `bypassPermissions` on your Mac. Keep the LIVE keys out of the worktrees while sessions run unattended.
- **Locked checks, review and lessons:** the [harness kit](https://claude.ai/artifact/F8GoqaEVC7pnvYEXoA93F4) locks each check before code is written, blocks edits to locked tests, proves each check can fail with a mutant, and moves a passed milestone to Reviewing until the read-only milestone-reviewer passes it. Every failed check, caught cheat, surviving mutant or failed review adds a lessons entry that must be filled in before the next check; lasting rules go into `docs/LESSONS.md`.

## 13. Day one setup checklist

- Create Deepgram and Groq accounts and keys.
- Check your real Groq limits on your account's limits page before relying on them.
- Separate configs (and keys if possible) for live, testing and simulation.
- Install Postgres 17 with pgvector, Ollama with llama3.1:8b and nomic-embed-text, `uv`, Pipecat, LiteLLM and Kokoro, then create `companion` and `companion_fake_0`. Milestone 00 checks every one of these, and milestone 02 makes the other three fake databases.
- Have the two-voice sample recording ready for milestone 13 (both voices acted, never a real resident), and keep about 30 minutes free on Day 1 morning to label it.
- Install Playwright for the dashboard and board checks: `pip install pytest-playwright && playwright install chromium`.
- Update Claude Code and check `claude --version`; some flags in the kit need a recent version.
- Listen to a few Kokoro voices at a slightly slower rate and pick a warm one; try Orpheus or Sesame CSM for breaths and laughs.

## 14. Risks and open questions

- **Latency on stage:** keep the hot path tiny, stream everything, have Kokoro and Ollama as fallbacks.
- **Free limits:** keep simulation local; consider the $25 for Groq headroom.
- **Turn detection with long senior pauses:** needs the recorded voice tests to tune.
- **Privacy and consent:** this is health data. Plan consent, what the family sees, and HIPAA-style handling from day one.
- **Licenses for a real product:** CrisperWhisper weights are non-commercial; check Sesame CSM's terms.
- **Director model choice:** Llama 8B on Groq versus Jev versus a trained classifier.
- **Which voice:** Kokoro, Orpheus, Sesame CSM or Deepgram's voice.

## 15. For tomorrow's conversation

1. Review the shared data contract and CLAUDE.md, then create the repo, commit the contract, CLAUDE.md and the kit, and create the three worktrees (section 12).
2. Pick the director approach and the voice.
3. Write the companion persona prompt and the resident persona card.
4. Choose the exact speech metrics and how the baseline and alerts work.
5. Decide on the $25 spend.
