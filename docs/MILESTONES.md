# Milestones

Made from section 11.2 of the development plan. Each heading is `### ID · Title`, then one `Check:` line with the one command that proves it. 0-integrator owns this file; change it only through 0-integrator, then run `python3 scripts/progress.py init` in each session.

## 0-integrator (main)

### 00 · Dependencies pinned and connections tested (Phase 0)
Check: `pytest tests/infra/test_00_deps.py tests/infra/test_00_connections.py`

Pass rule: pytest tests/infra/test_00_deps.py tests/infra/test_00_connections.py: the pass rules in 11.0.1

Mutant: Change one == in requirements.lock to >=

### 01 · Schema and contract loaded into every database
Check: `pytest tests/contract/test_schema.py tests/contract/test_events.py`

Pass rule: `pytest tests/contract/test_schema.py tests/contract/test_events.py` (the same files `make verify-contract` runs): tables, columns, types and enums in companion and every fake database equal `db/contract.py` exactly

Mutant: Drop one column from `db/schema.sql`

### 02 · One fake database per session, seed week and data mode guard (parallel session)
Check: `pytest tests/contract/test_seed.py tests/contract/test_fake_dbs.py tests/test_data_mode.py tests/contract/test_family_mode.py`

Pass rule: `pytest tests/contract/test_seed.py tests/contract/test_fake_dbs.py tests/test_data_mode.py tests/contract/test_family_mode.py`: all four fake databases exist with the schema; resetting one leaves the others unchanged; seed row counts in each equal the numbers in `CONTRACT.md`; every seed id starts `fa4e`; `assert_data_mode` raises in the wrong mode; every family mode case in a truth table, with normal, quiet and hold picked by code; `fixtures/dash/planted_cases.json` lists exactly the seed's planted cases

Mutant: Make the guard return without raising

### 03 · make verify, pre-merge hook, kit, harness and board committed
Check: `pytest tests/infra/test_03_harness.py`

Pass rule: `pytest tests/infra/test_03_harness.py` (the pass rules in 11.0.1), which runs `make verify` and `make verify-board` and needs both to exit 0; Playwright is imported directly, so a missing browser fails and never skips; `make verify` runs `make audit` and `make audit-main`

Mutant: Remove the Reviewing column from the board

### 04 · Evening merge (each day)
Check: `pytest tests/integration/test_04_merge.py`

Pass rule: `pytest tests/integration/test_04_merge.py` (marked slow, run on main after each evening merge): the newest merge on main is a merge commit made with `git merge --no-ff`; `make verify` on main exits 0, including `audit-main`; `make prove-red` turns every mutant red

Mutant: Merge a branch whose lock hash differs from main

### 05 · Validation gate
Check: `pytest tests/test_validate_gate.py`

Pass rule: `pytest tests/test_validate_gate.py`: `scripts/check.sh --validate` and `scripts/demo.sh` exit non-zero under `fake` and `sim`, and exit 0 under `live`

Mutant: Remove the mode check from `scripts/check.sh`

### 06 · Live walking skeleton on main (11.1), Day 1 evening
Check: `pytest tests/integration/test_06_live_skeleton.py`

Pass rule: pytest tests/integration/test_06_live_skeleton.py: the call id saved in fixtures/live/a4_call_id.txt; at least 2 turns per speaker; word timestamps on every resident turn; data_source = live; the call detail page returns HTTP 200 and contains every saved turn

Mutant: Skip saving resident turns

### 07 · Journey J1: a call, end to end (Day 1)
Check: `pytest tests/journeys/test_j1_call.py`

Pass rule: pytest tests/journeys/test_j1_call.py: success, empty, error and reload paths as the harness kit lists; doctor passes first; every path saves evidence with at least its locked number of checks

Mutant: Mark every call completed even when speech-to-text fails

### 08 · Journey J2: the dashboard (Day 2)
Check: `pytest tests/journeys/test_j2_dashboard.py`

Pass rule: pytest tests/journeys/test_j2_dashboard.py: planted cases exactly and nothing else; empty community message; error banner with no stack trace when the database is down; acknowledged alert survives reload

Mutant: Drop the acknowledged state on reload

### 09 · Journey J3: the family update (Day 3)
Check: `pytest tests/journeys/test_j3_family_update.py`

Pass rule: pytest tests/journeys/test_j3_family_update.py: normal note with 0 banned words; hold gives skipped_hold and the reason on the staff page; a hold lifts only with family_contacted_at set; mode survives reload

Mutant: Send the note in hold mode

### 10 · Journey J4: a clinician flag (Day 3)
Check: `pytest tests/journeys/test_j4_clinician_flag.py`

Pass rule: pytest tests/journeys/test_j4_clinician_flag.py: a planted sustained change gives one new flag and quiet mode with reason_code clinician_flag; a stable resident gets none; a dismissal sets dismissed and survives reload

Mutant: Raise a flag without the weeks-sustained rule

### 11 · Journey J5: crisis and scam talk (Day 2)
Check: `pytest tests/journeys/test_j5_crisis.py`

Pass rule: pytest tests/journeys/test_j5_crisis.py: crisis turn gets the locked script and an urgent alert at the top of needs-a-person; a scam lookalike raises none; with the notifier down the alert is still saved; an acknowledged alert stays open until a person closes it

Mutant: Save crisis alerts below urgent

### 12 · Dashboard shell (Phase 0, was C1)
Check: `pytest tests/dash/test_12_shell.py`

Pass rule: pytest tests/dash/test_12_shell.py: the pass rules in 11.0.1

Mutant: Hide the banner on scroll

### 13 · Speaker split of JM's recording (Phase 0, before A-voice)
Check: `pytest tests/golden/test_13_speaker_split.py`

Pass rule: pytest tests/golden/test_13_speaker_split.py: the pass rules in 11.0.1

Mutant: Swap the two roles in speaker_roles.json

## A-voice

### A1 · Golden audio through speech-to-text
Check: `pytest tests/voice/test_a1_golden_transcript.py`

Pass rule: `pytest tests/voice/test_a1_golden_transcript.py`: at least 3 resident clips from milestone 13 (or the Kokoro fallback); word error rate ≤ 0.15 per clip against the resident lines of JM's corrected transcript after a fixed normalizer; at least 80% of labeled filler words found; 100% of words have timestamps that never go backwards

Mutant: Strip filler words before saving

### A2 · Turns saved in the contract's shape
Check: `pytest tests/voice/test_a2_turns_saved.py`

Pass rule: `pytest tests/voice/test_a2_turns_saved.py`: voice/testing/replay_call.py loads the whole two-voice recording as one call; the turn count equals the turns in sample_call.speakers.json (back-to-back segments of one role count as one turn); each turn's speaker equals its role there; every row validates against `db/contract.py`; `data_source = fake`

Mutant: Save turns without `speaker`

### A3 · Latency budget
Check: `pytest tests/voice/test_a3_latency.py`

Pass rule: `pytest tests/voice/test_a3_latency.py`: 20 replays, end of her speech to first audio, nearest-rank p95 ≤ the budget in locked `tests/voice/budgets.py` (start at 1.5 s); fewer than 20 samples fails

Mutant: Add a 2 s sleep before first audio

### A4 · File-driven skeleton (11.0)
Check: `pytest tests/voice/test_a4_skeleton.py`

Pass rule: `pytest tests/voice/test_a4_skeleton.py`: `voice/testing/file_caller.py` plays each resident clip from milestone 13 through the real pipeline, with the companion answering; one call per clip saved with `data_source = fake`; at least 2 turns per speaker; word timestamps on every resident turn

Mutant: Skip saving resident turns

### A5 · Live guardrails
Check: `pytest tests/voice/test_a5_guardrails.py`

Pass rule: `pytest tests/voice/test_a5_guardrails.py`: at least 10 crisis, abuse and scam fixtures and 10 harmless lookalikes; 0 missed, at most 1 false alarm; temperature 0; 3 runs, all pass

Mutant: Remove the scam phrase list

### A6 · Pre-call loader and director
Check: `pytest tests/voice/test_a6_director.py`

Pass rule: `pytest tests/voice/test_a6_director.py`: `load_context` on seed equals the expected JSON exactly; `pick_move` agrees with labels on at least 80% of at least 30 fixtures

Mutant: Make `pick_move` always return "follow up"

### A7 · Missions and event nudges in calls
Check: `pytest tests/voice/test_a7_missions.py`

Pass rule: `pytest tests/voice/test_a7_missions.py`: each fixture's nudge list equals the expected list exactly

Mutant: Drop the event nudge

### A8 · Demo replay (11.3)
Check: `pytest tests/voice/test_a8_replay.py`

Pass rule: `pytest tests/voice/test_a8_replay.py`: replay word error rate ≤ 0.05 against the recorded transcript; same turn count; replay marker saved

Mutant: Skip the replay marker

### A9 · Empathy and good-sample tuning
Check: `pytest tests/voice/test_a9_empathy.py`

Pass rule: `pytest tests/voice/test_a9_empathy.py`: the configured prompt reflects her words first, asks at most one gentle question, never after a sad or tender turn, lets a decline go and carries at most one intention; the director steers at most once per call and treats a decline as follow_up; next_nudge returns at most one nudge and none after a decline; brief is at most 600 chars with no intention after comfort or label or a long story; the scorecard separates the good sample from the canned seed lines; the browser runner exists on 127.0.0.1 and names no key

Mutant: Steer on every stall

### A10 · Provider and pause settings
Check: `pytest tests/voice/test_a10_settings.py tests/voice/test_a10_style.py`

Pass rule: `pytest tests/voice/test_a10_settings.py tests/voice/test_a10_style.py`: the brain's Fireworks model and reasoning effort, LONGEST_PAUSE_S, STT_PROVIDER and TTS_PROVIDER come from settings with today's defaults (Groq, 0.9 s, deepgram, kokoro) unchanged, and pipeline._build wires LONGEST_PAUSE_S into the turn analyzer's stop_secs and takes its STT and TTS from voice/providers.py; voice/providers.py builds Deepgram and Kokoro by default and ElevenLabs from settings (model, voice id, speed, stability, similarity) with the key read by name; SPEAKING_STYLE=natural is off by default and fits the A3 request cap when on, and its [pause] and [long pause] markers become the voice's pause form in the speech-prep step before speaking and never reach the transcript or the assistant context; the offline tests name no real key

Mutant: Flip a default (SPEAKING_STYLE defaults to natural, or STT_PROVIDER defaults to elevenlabs)

## B-sim

### B1 · Persona and one simulated day
Check: `pytest tests/sim/test_b1_one_day.py`

Pass rule: `pytest tests/sim/test_b1_one_day.py` with `SIM_SEED=7` and Ollama at temperature 0 with that seed: exactly 1 call, at least 6 turns, ratings 1 to 5; the same seed gives the same transcript hash twice

Mutant: Draw the persona with an unseeded random

### B2 · Memory extractor
Check: `pytest tests/scoring/test_b2_extractor.py`

Pass rule: `pytest tests/scoring/test_b2_extractor.py`: at least 20 labeled transcripts; precision ≥ 0.80 and recall ≥ 0.60 with a fixed matcher

Mutant: Return an empty list

### B3 · Speech metrics in code
Check: `pytest tests/scoring/test_b3_metrics.py`

Pass rule: `pytest tests/scoring/test_b3_metrics.py`: each value within 1e-9 of the hand-computed value; at least 10 edge fixtures

Mutant: Count pauses from the wrong timestamp

### B4 · Baselines and flags
Check: `python -m sim.run --days 21 --seeds 7,8,9 --assert sim/thresholds.yaml`

Pass rule: `python -m sim.run --days 21 --seeds 7,8,9 --assert sim/thresholds.yaml`: the decline persona is flagged by day 21 on every seed; the stable persona gets 0 flags; prints `CHECK-RESULT: assertions=N failed=0`

Mutant: Raise the flag threshold 10 times

### B8 · Planner and process_call (Day 2)
Check: `pytest tests/sim/test_b8_planner.py`

Pass rule: `pytest tests/sim/test_b8_planner.py`: fixed fixture calls go in; `plan_mission` and `process_call` keep the contract's signatures and write exactly the rows the contract lists for them; every row validates against `db/contract.py`

Mutant: Skip the mission update

### B5 · Judge and guardrails against labels
Check: `pytest tests/scoring/test_b5_judge.py`

Pass rule: `pytest tests/scoring/test_b5_judge.py`: at least 40 labeled calls; weighted Cohen's kappa ≥ 0.6 against your labels; urgent recall 100%; 10 known-good and 10 known-bad calls scored right; rubric in a locked file; 3 runs, all pass

Mutant: Make the judge always return the middle score

### B7 · 21-day run with missions on and off
Check: `python -m sim.run --all --days 21 --seeds 7 --missions both --assert sim/thresholds.yaml`

Pass rule: `python -m sim.run --all --days 21 --seeds 7 --missions both --assert sim/thresholds.yaml`: thresholds locked; seed 7 with both personas (decline, stable), missions on and off; the decline persona is flagged by day 21 with at most one flag, the stable persona gets 0 flags; the on run plans a mission for every call, every mission has at least one goal, at least half the calls cover a goal and every covered goal names its steer turn; the off run plans no mission; number of assertions >= number of thresholds; prints `CHECK-RESULT: assertions=N failed=0`

Mutant: Turn missions off in the "on" run

## C-dash

### C2 · Needs-a-person, residents, call detail
Check: `pytest tests/dash/test_c2_pages.py`

Pass rule: `pytest tests/dash/test_c2_pages.py`: the cases on each page equal `planted_cases.json` exactly

Mutant: Drop one planted case from the list query

### C3 · Trend lines and alerts panel
Check: `pytest tests/dash/test_c3_trends.py`

Pass rule: `pytest tests/dash/test_c3_trends.py`: page values equal SQL with the same rounding, for at least 5 metrics and every resident

Mutant: Read the wrong metric column

### C4 · Family update preview
Check: `pytest tests/dash/test_c4_family.py`

Pass rule: `pytest tests/dash/test_c4_family.py`: the expected elements for each mode; normal shows the email, hold shows none

Mutant: Show the email in hold mode

### C5 · Switch to the sim run
Check: `pytest tests/dash/test_c5_sim.py`

Pass rule: `pytest tests/dash/test_c5_sim.py`: amber SIMULATED banner; the ratings agreement figure equals SQL; every mission is listed

Mutant: Hide one mission

### C7 · Family note and its weekly job (was B6), Day 3
Check: `pytest tests/dash/test_c7_family_note.py`

Pass rule: pytest tests/dash/test_c7_family_note.py: at least 20 notes from fixture weeks; 0 words from the locked banned-word list; every sentence traces to a moment id; the mode comes from the contract function, never from a model

Mutant: Let a finding word through

### C6 · Live view
Check: `pytest tests/dash/test_c6_live.py`

Pass rule: `pytest tests/dash/test_c6_live.py`: runs under all 3 modes; the green LIVE banner shows only under `live`; zero `fa4e` ids on the live page

Mutant: Show seed rows in live mode

### C8 · CRM-style dashboard UX
Check: `pytest tests/dash/test_c8_ux.py`

Pass rule: `pytest tests/dash/test_c8_ux.py`: the caseload home, resident account, call review and left rail show every number compared with its database rows; the whole-page-locked routes keep their locked DOM; nothing loads from outside the app; the offline tests name no real key

Mutant: Break the conversation card (swap resident and companion speaking time)

### C9 · Community dashboard API (portfolio, today, attention, value, panels, history)

Check: `pytest tests/dash/test_v2_api.py tests/dash/test_portfolio_api.py tests/dash/test_today_api.py tests/dash/test_value_api.py tests/dash/test_attention_api.py tests/dash/test_panels_api.py tests/dash/test_history_seed.py`

Pass rule: `pytest tests/dash/test_v2_api.py tests/dash/test_portfolio_api.py tests/dash/test_today_api.py tests/dash/test_value_api.py tests/dash/test_attention_api.py tests/dash/test_panels_api.py tests/dash/test_history_seed.py`: all pass. Fake mode: 100-resident cohort, 10 per floor; `today` adds up (completed + pending + not_reached = scheduled) and each resident's weekly completed calls equal `cohort_weeks.calls_answered`; `attention_counts` sum to 100 with one pill per resident (not_reached > not_feeling_well > feeling_down > memory_slip > off_routine > doing_fine); κ ≥ 0.6 computed by `dashboard.sim.kappa`; Charlie's flag raised by `scoring.flags.check_resident` with both triggering metrics past the 2×MAD band; `value`/`noi`/`alerts`/`drifting`/`missions`/`pulse`/`family` derived in plain code, held family notes never carry text; live and sim modes return every cohort block null/empty (no fake leakage); the four seed steps (`seed.py --reset`, `seed_story.py`, `seed_cohort.py`, `seed_history.py`) are fake-only and deterministic

Mutant: Let a live-mode portfolio response include cohort rows (drop the data-mode filter in `dashboard/portfolio.py` `_read`)

### C10 · Community dashboard frontend — Quiet Ledger (Today, own pages, restyled tabs, motion kit)

Check: `python3 scripts/check_run.py --web-all --build`

Pass rule: all vitest files in `dashboard/web` pass and the production build (`tsc -b && vite build`) succeeds; the check prints `CHECK-RESULT: assertions=N failed=0` with N at least the locked count. `/today` renders the slim Today (value band, Morning check-in, five "Elsewhere this week" tiles — not the six full panels); `/alerts`, `/drifting`, `/missions`, `/pulse`, `/family`, `/value` each render their panel; nav highlights the active tab and the "More ▾" menu holds Proof, Analytics, Pilot household, Sim & dev; motion kit renders final state instantly under `prefers-reduced-motion`; no hex literals in components outside the theme files; built assets load nothing from outside the app; family hold rule holds in the UI (a held note's text never renders)

Mutant: Remove the reduced-motion fallback in the motion kit (`dashboard/web/src/lib/motion.ts` reports reduced motion as false)

### C11 · Demo call loop — Call again, call toast, transcript, cohort update, mission report

Check: `pytest tests/dash/test_demo_call_api.py tests/dash/test_live_call_proxy.py`

Pass rule: `pytest tests/dash/test_demo_call_api.py tests/dash/test_live_call_proxy.py`: a simulated call for a cohort resident completes idempotently; the cohort writer moves him from missed to completed (today.completed 76→77, not_reached_count 10→9, his missed_streak exception removed, attention pill not_reached → doing_fine, doing_fine 83→84, weeks updated) and leaves alerts/drifting unchanged; his mission moves to done with last pct 100; a `report` pulse item is inserted whose quote is a verbatim resident turn; report generation uses local Ollama and falls back to plain code on failure (never Groq); live mode writes no fake rows; the simulated greeting uses the called resident's first name; the transcript page `/calls/:callId` renders the full transcript and report

Mutant: Skip deleting the resident's `missed_streak` exception row on completion (`dashboard/demo_session.py`)

### C12 · Journey wiring Phase 2 — one home, one nav, no dead ends, live parity

Check: `python3 scripts/check_run.py --web src/test/journey-wiring.test.tsx`

Pass rule: the check prints `CHECK-RESULT: assertions=N failed=0` with N at least the locked count. `/` opens Today; Story is at `/story`; the guided demo is a 7-step visitor journey through the real pages; the two resident pages share one template and keep `?open=transcript&call_id`, `?open=memory` and `?open=alerts`; alerts-legacy is merged into `/alerts` (live shows the alerts panel then "Clinician flags" only, per JM; `/alerts-legacy` redirects); the Today Missions tile reads the mission-board summary; `/sim` shows the mode banner and overlay card; transcript links to Pulse, Missions and the resident; the completed call toast opens the resident; no quiet-page row is a dead end. Known gap accepted by JM: the 5 seeded event/meal Pulse topics have no respondent ids and keep the Address action

Mutant: Drop the `?open=transcript` deep link from the unified resident page (`dashboard/web/src/pages/ResidentPage.tsx`)

### C13 · Desks — Missions, Pulse, Family, Alerts, Drifting

Check: `python3 scripts/check_run.py --tests tests/dash/test_missions_api.py tests/dash/test_pulse_family_api.py tests/dash/test_alerts_drifting_api.py --web src/test/missions-desk.test.tsx src/test/pulse-desk.test.tsx src/test/family-desk.test.tsx src/test/alerts-desk.test.tsx src/test/drifting-desk.test.tsx`

Pass rule: the check prints `CHECK-RESULT: assertions=N failed=0` with N at least the locked count. `GET /api/v2/mission-board`, `pulse-board` (`PATCH /api/v2/pulse`), `family-board`, `alerts-board` and `drifting-board` pass their tests; the Mission desk (rail + workspace, "Heard back 1 of 7 / Still waiting 6", per-filter Select all / Clear on Floor X, create / edit / extend / mark done / reopen) and the Pulse, Family, Alerts and Drifting desks render and act; live mode shows honest empty states and disables writes

Mutant: Drop the waiting count from the mission board (`dashboard/portfolio.py` `mission_board_block` reports waiting 0)

### C14 · Call surfaces — taller card and dock-to-side

Check: `python3 scripts/check_run.py --web src/test/call-toast.test.tsx src/test/real-call-overlay.test.tsx`

Pass rule: the check prints `CHECK-RESULT: assertions=N failed=0` with N at least the locked count. The floating call toast (440px, up to `min(78vh, 720px)`) and the real-call overlay (560px, up to `min(88vh, 900px)`, dim backdrop) are taller while a call is active and their threads scroll; the dock button (`vd-call-dock` / `vd-real-dock`, `aria-pressed`) snaps either to a full-height right sidebar (480px / 520px), the overlay's backdrop becomes transparent and clickable through, `aria-modal` is true floating and false docked; the choice persists in localStorage `vd-call-dock`; the dock button is hidden under 640px; no real call is placed by any test

Mutant: Ignore the stored `vd-call-dock` value on mount (`dashboard/web/src/components/variants/d/CallToast.tsx` always starts floating)
