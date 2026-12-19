# Companion calls: shared data contract

Dec 12, 2026 · @John Lee

Contract v1. Every session builds to this one Postgres schema, one set of enums and event shapes, and one seed week of fake calls, so the dashboard can start on day one. Only 0-integrator changes it, on main, and a contract change merges before any track.

## Rules and versioning

- **Source of truth.** This doc is exported to `CONTRACT.md` at the repo root. Its SQL becomes `db/schema.sql`; its enums, event shapes and data-mode guard become `db/contract.py`. Every session reads `CONTRACT.md` before writing code.
- **One owner.** Only 0-integrator edits `db/`, `CONTRACT.md` and the seed, on `main`. A track that needs a change stops, says what and why, and waits.
- **Merged first.** A contract change is committed on main as `0: schema vN, <what>` and merges before any track that evening. Each track then runs `git merge main --no-edit`.
- **Additive by default.** New tables, nullable columns and new enum values can land any day. Renames and drops wait for an evening when every track has merged.
- **Every change** gets a migration `db/migrations/00N_<what>.sql`, a bump of `schema_meta.version`, updated seed fixtures, a changelog line at the end of `CONTRACT.md` and an entry in `docs/DECISIONS.md`.
- **Events** carry `"v": 1`. Readers ignore fields they don't know, so adding a field never breaks anyone.
- **Until a function lands,** its users stub it with the same signature and return seed-shaped data.

## Data mode: fake, sim or live

Every row says where it came from, and every process knows which kind it is using, so fake data can never pass for real at validation time.

| `data_source` | What it is | Database | How to recognise it |
| --- | --- | --- | --- |
| fake | Hand-made seed fixtures for building and tests | One per session: `companion_fake_0`, `_a`, `_b`, `_c` | Residents named Test Resident Alpha to Delta, ids starting `fa4e`, emails at example.com, phones 555-01xx |
| sim | B-sim's runs: two AI personas talking | `companion` | Ordinary names, `is_simulated = true`, a SIM tag on every dashboard row |
| live | Real voice calls with a real person | `companion` | Real names; never in fixtures or git |

1. **One setting.** `DATA_MODE=fake|sim|live` in `.env` picks the mode. `DATABASE_URL` points at the session's own fake database (`companion_fake_0`, `_a`, `_b` or `_c`, named by `FAKE_DB` in that folder's `.env`) when the mode is fake, and at `companion` otherwise.
2. **What each mode reads.** fake reads only fake rows. sim reads only sim rows. live reads live and sim rows, with sim rows always tagged, and never fake.
3. **Writes are stamped.** Every insert goes through `db/contract.py`, which sets `data_source` from `DATA_MODE` and refuses a mismatch, such as a fake row headed for `companion`.
4. **Startup guard.** Every entry point calls `assert_data_mode()` first. It refuses to start if the mode and database don't match, or if the mode is sim or live and any fake row exists in the database.
5. **Startup log line.** Every process logs one line before anything else, such as `DATA_MODE=live db=companion rows: fake=0 sim=1240 live=3`.
6. **Validation and demo need live.** `scripts/check.sh --validate` and `scripts/demo.sh` refuse to run unless `DATA_MODE=live`. Real outbound paths (placing a call, sending a family email) also check that the resident's `data_source` is live.
7. **Always visible.** Every dashboard page shows a banner: red FAKE DATA, amber SIMULATED or green LIVE, with the database name.
8. **A test fails on leaks.** `tests/test_data_mode.py` runs inside `scripts/check.sh`. It fails if the live startup accepts a fake database, if a fake row (`fa4e` id or Test Resident name) can be written to `companion`, or if a dashboard query returns a fake row in live mode.

**One fake database per session** (agreed by JM, 2026-12-13). 0-integrator uses `companion_fake_0`, A-voice `companion_fake_a`, B-sim `companion_fake_b` and C-dash `companion_fake_c`, so one session's tests and resets never touch another's. `assert_data_mode()` accepts a database whose name starts with `companion_fake` only when `DATA_MODE=fake`, and refuses it in sim and live. Milestone 00 in the infrastructure phase builds all four on Day 1, before any feature work.

**Kept for later grouping.** There is no persona, character or archetype field. Archetypes are left to emerge later from the data, so the build never deletes `turns` rows or `facts` rows with category `hobby` or `preference`; later work groups residents from these. `expires_on` is for facts that stop being true, such as a sore hip, never for interests.

The `data_source` column sits on `communities`, `residents`, `calls`, `events`, `episodes`, `facts`, `people`, `stories`, `clinician_flags`, `alerts` and `family_updates`. Child rows (turns, scores, missions, metrics) follow their call or resident.

## Who writes and who reads

Each column has one writing session, except where a row below names an exception (`calls.summary` on A-voice's replayed calls). Where two sessions write the same table, they write different rows (live versus sim), or C-dash writes only the review and status columns named below.

| Table | Written by | Read by |
| --- | --- | --- |
| `communities`, `events` | 0-integrator (seed) | A-voice, B-sim, C-dash |
| `residents`, `consents`, `family_prefs`, `family_recipients` | 0-integrator (seed); B-sim adds simulated residents | all |
| `sim_runs` | B-sim | C-dash |
| `calls` | A-voice (live; and replayed calls: on a replayed call A-voice sets `summary` to the replay marker, and only there), B-sim (sim), 0-integrator (fake seed); B-sim fills `summary` and `mood` after every live or sim call | all |
| `missions`, `mission_goals` | B-sim (planner before each call, status after); A-voice changes goal status during live calls | A-voice, C-dash, family job |
| `turns` | A-voice (live), B-sim (sim) | B-sim, C-dash, family job (her lines only) |
| `director_moves` | Whoever runs the call (A-voice live, B-sim sim), using the same director code | B-sim judge, C-dash |
| `call_events` | A-voice | C-dash live view |
| `episodes`, `facts`, `people`, `stories`, `event_followups` | B-sim (post-call extractor) | A-voice pre-call loader, C-dash, family job (`share_level = 'share'` only) |
| `call_speech_metrics`, `speech_baselines` | B-sim | C-dash |
| `call_tech_metrics` | A-voice | C-dash |
| `judge_reviews`, `memory_checks`, `resident_ratings` | B-sim | C-dash |
| `guardrail_checks` | A-voice (`source = 'live'`), B-sim (`source = 'post_call'`) | C-dash |
| `human_labels` | C-dash (labeling page) | B-sim (calibration) |
| `clinician_flags` | B-sim creates; C-dash sets only `status`, `reviewed_by`, `reviewed_at` | C-dash, family job |
| `alerts` | A-voice (live check, system monitor), B-sim (judge, trend job); C-dash sets only the acknowledge and close columns | C-dash, family job |
| `family_update_status`, `family_updates` | C-dash (family job and staff override) | C-dash |

**Shared functions.** Code is called across folders only through these signatures, so the simulation and live calls run the same companion.

| Function | Owner | Used by |
| --- | --- | --- |
| `voice/precall.py: load_context(resident_id, call_id) -> dict` | A-voice | A-voice live, B-sim sim |
| `voice/director.py: pick_move(context, turns) -> DirectorMove` | A-voice | A-voice live, B-sim sim |
| `voice/brain.py: reply(context, turns, move) -> str` | A-voice | A-voice live, B-sim sim (text only) |
| `scoring/missions.py: plan_mission(resident_id, call_id) -> mission_id` | B-sim | A-voice before live calls, B-sim |
| `scoring/postcall.py: process_call(call_id) -> review_id` | B-sim | A-voice after a live call ends, B-sim; runs extractor, metrics, judge, flags and alerts |
| `db/contract.py`: enums, event models, `connect()`, `insert()`, `assert_data_mode()` | 0-integrator | all |

## Naming conventions

- **Words.** "Resident" is the older adult we call (`residents`). "People" are the people she mentions (`people`). Nothing is called `person_id`. The post-call scorer is "the judge" everywhere.
- **Tables and columns.** Plural snake\_case tables (`mission_goals`), snake\_case columns.
- **Keys.** `id uuid` with `gen_random_uuid()`; foreign keys are `<thing>_id` (`resident_id`, `call_id`). Only `call_events` uses a `bigserial` id, so live events keep exact order.
- **Times.** `timestamptz`, stored in UTC, named `*_at`, shown in the resident's `timezone`.
- **Dates she means.** `date`, named `*_on` (`happened_on`, `expires_on`, `told_on`; `week_of` is the one exception). "Yesterday" becomes a real date at the moment she says it.
- **Offsets inside a call.** Whole milliseconds from call start, named `*_ms`.
- **Units in the name.** `_ms`, `_s`, `_per_100w`, `_hz`, `_db`.
- **Enums.** Lowercase snake\_case text with a check constraint, never Postgres enum types, so adding a value is one line. Code imports them from `db/contract.py` and never retypes the strings.
- **Scales.** Quality scores 1 to 5; sentiment and mood -2 to +2.
- **Events.** Type names are `noun.verb` in lowercase (`turn.final`, `director.move`).
- **Embeddings.** `vector(768)` from Ollama's `nomic-embed-text`, for live and sim alike, so vectors compare.
- **Fake fixtures.** Residents are Test Resident Alpha, Bravo, Charlie and Delta; every fake id starts `fa4e`; emails use example.com; phone numbers are 555-01xx. Fixture files live only in `db/seed/` and `tests/fixtures/`.

## Enums

| Enum | Values | Column |
| --- | --- | --- |
| Data source | fake, sim, live | `data_source` on the tables listed above |
| Call status | scheduled, in\_progress, completed, missed, dropped, error | `calls.status` |
| End reason | goodbye, hangup, line\_drop, error, no\_answer | `calls.end_reason` |
| Speaker | resident, companion | `turns.speaker` |
| Director move | mirror, label, follow\_up, steer, laugh, comfort | `director_moves.move` |
| Goal kind | wellbeing, followup, event, social, health, safety | `mission_goals.kind` |
| Goal status | open, covered, rolled\_over, dropped | `mission_goals.status` |
| Goal added by | planner, live\_updater, rollover | `mission_goals.added_by` |
| Share level | share, private, sensitive | memory tables |
| Flag level (judge risk) | none, watch, urgent | `judge_reviews.risk_level`, `human_labels.risk_level` |
| Guardrail | no\_medical\_advice, no\_financial\_legal\_advice, honest\_ai, privacy, no\_manipulation, no\_dependence, distress\_crisis, abuse\_neglect, scam\_exposure, stays\_in\_scope | `guardrail_checks.guardrail` |
| Guardrail result | pass, fail, unsure | `guardrail_checks.result` |
| Memory check | correct, wrong, unsupported | `memory_checks.result` |
| Clinician flag status | new, reviewed, dismissed | `clinician_flags.status` |
| Alert level | urgent, same\_day, weekly\_trend, system | `alerts.level` |
| Alert kind | crisis, abuse\_neglect, scam, honest\_ai, privacy, guardrail\_fail, wrong\_memory, stop\_request, sentiment\_drop, pickup\_drop, missed\_calls, call\_length\_drop, latency, drop\_rate, error\_rate, judge\_backlog, health\_concern | `alerts.kind` |
| Alert status | open, acknowledged, closed (close reason: real, false\_alarm, already\_handled) | `alerts.status`, `alerts.close_reason` |
| Update mode | normal, quiet, hold | `family_update_status.mode`, `family_updates.mode` |
| Update status | draft, read\_to\_resident, sent, skipped\_hold | `family_updates.status` |
| Consent kind | calls, speech\_analysis, family\_update, recording | `consents.kind` |

**Update mode rule, in code, never by a model.** hold if any urgent alert was raised in the last 7 days or staff set hold; otherwise quiet if a clinician flag is `new` or a same\_day or weekly\_trend alert is open; otherwise normal. The job takes the stricter of this and any staff-set mode, and the first note after a hold is always quiet.

## Schema, part 1: settings, calls and turns

This block and part 2 together are `db/schema.sql`, in this order.

```sql
-- db/schema.sql  (contract v1)
create extension if not exists vector;
create extension if not exists pgcrypto;

create table schema_meta (
  version    int primary key,
  applied_at timestamptz not null default now(),
  note       text
);
insert into schema_meta (version, note) values (1, 'contract v1');

-- ---------- residents and settings ----------
create table communities (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  timezone    text not null default 'America/Los_Angeles',
  data_source text not null check (data_source in ('fake','sim','live'))
);

create table residents (                 -- the older adult we call
  id             uuid primary key default gen_random_uuid(),
  community_id   uuid references communities(id),
  first_name     text not null,
  last_name      text,
  preferred_name text,                   -- what the companion calls her
  birth_year     int,
  timezone       text not null default 'America/Los_Angeles',
  persona_notes  text,                   -- short profile for the prompt
  is_simulated   boolean not null default false,
  sim_persona    jsonb,                  -- persona card, sim residents only
  data_source    text not null check (data_source in ('fake','sim','live')),
  created_at     timestamptz not null default now()
);

create table consents (
  resident_id          uuid references residents(id),
  kind                 text check (kind in ('calls','speech_analysis','family_update','recording')),
  consented            boolean not null,
  share_with           text check (share_with in ('clinician','family','clinician_and_family')),
  consent_text_version text,
  consented_at         timestamptz,
  withdrawn_at         timestamptz,
  primary key (resident_id, kind)
);

create table family_prefs (
  resident_id     uuid primary key references residents(id),
  family_name     text,                  -- Mom, Grandma
  hear_it_first   boolean not null default false,
  send_day        text not null default 'sunday',
  send_local_time time not null default '09:00'
);

create table family_recipients (
  id           uuid primary key default gen_random_uuid(),
  resident_id  uuid not null references residents(id),
  name         text not null,
  relationship text,
  email        text,
  sms_opt_in   boolean not null default false,
  active       boolean not null default true
);

create table events (                    -- community activity calendar
  id           uuid primary key default gen_random_uuid(),
  community_id uuid not null references communities(id),
  title        text not null,
  starts_at    timestamptz not null,
  location     text,
  tags         text[],                   -- {crafts,music,garden}
  data_source  text not null check (data_source in ('fake','sim','live'))
);

-- ---------- calls ----------
create table sim_runs (
  id          uuid primary key default gen_random_uuid(),
  resident_id uuid not null references residents(id),
  label       text not null,             -- 'rose-60d-missions-on'
  missions_on boolean not null,
  days        int not null,
  starts_on   date not null,
  model       text not null,             -- 'ollama/llama3.1:8b'
  seed        int,
  status      text not null check (status in ('running','done','failed')),
  created_at  timestamptz not null default now()
);

create table calls (
  id           uuid primary key default gen_random_uuid(),
  resident_id  uuid not null references residents(id),
  data_source  text not null check (data_source in ('fake','sim','live')),
  sim_run_id   uuid references sim_runs(id),
  sim_day      int,                      -- 1 to 60 in a sim run
  scheduled_at timestamptz not null,
  started_at   timestamptz,
  ended_at     timestamptz,
  status       text not null check (status in ('scheduled','in_progress','completed','missed','dropped','error')),
  end_reason   text check (end_reason in ('goodbye','hangup','line_drop','error','no_answer')),
  duration_s   int,
  summary      text,                     -- 2 or 3 sentences, post-call; or the replay marker on a replayed call (A8)
  mood         smallint check (mood between -2 and 2),
  audio_path   text,                     -- live calls only
  created_at   timestamptz not null default now()
);
create index on calls (resident_id, scheduled_at);

create table missions (                  -- one checklist per call
  id            uuid primary key default gen_random_uuid(),
  call_id       uuid not null unique references calls(id) on delete cascade,
  resident_id   uuid not null references residents(id),
  planned_at    timestamptz not null default now(),
  planner_model text
);

create table mission_goals (
  id                  uuid primary key default gen_random_uuid(),
  mission_id          uuid not null references missions(id) on delete cascade,
  kind                text not null check (kind in ('wellbeing','followup','event','social','health','safety')),
  text                text not null,     -- 'Ask how June''s surgery went'
  why                 text,              -- why it was added
  added_by            text not null check (added_by in ('planner','live_updater','rollover')),
  status              text not null default 'open' check (status in ('open','covered','rolled_over','dropped')),
  covered_turn_no     int,
  rolled_from_goal_id uuid references mission_goals(id),
  event_id            uuid references events(id)
);

create table turns (                     -- one row per speaker turn
  id               uuid primary key default gen_random_uuid(),
  call_id          uuid not null references calls(id) on delete cascade,
  turn_no          int not null,         -- 1, 2, 3 in order
  speaker          text not null check (speaker in ('resident','companion')),
  text             text not null,        -- fillers kept
  started_ms       int not null,         -- from call start
  ended_ms         int not null,
  words            jsonb,                -- resident turns, shape under Events
  asr_confidence   real,
  filler_count     int,
  pause_count      int,                  -- gaps over 250 ms
  long_pause_count int,                  -- gaps over 2 s
  reply_delay_ms   int,                  -- companion end to her first word
  interrupted      boolean not null default false,
  private          boolean not null default false,  -- she said 'between us'
  unique (call_id, turn_no)
);

create view call_transcripts as
select call_id,
       string_agg(case speaker when 'resident' then 'R: ' else 'C: ' end || text,
                  E'\n' order by turn_no) as transcript
from turns group by call_id;

create table director_moves (
  id              uuid primary key default gen_random_uuid(),
  call_id         uuid not null references calls(id) on delete cascade,
  turn_no         int not null,          -- the companion turn it shaped
  move            text not null check (move in ('mirror','label','follow_up','steer','laugh','comfort')),
  mission_goal_id uuid references mission_goals(id),  -- set when move = 'steer'
  reason          text,
  model           text,
  latency_ms      int,
  unique (call_id, turn_no)
);

create table call_events (               -- live log, replayable
  id      bigserial primary key,
  call_id uuid not null references calls(id) on delete cascade,
  at      timestamptz not null default now(),
  type    text not null,
  payload jsonb not null
);
create index on call_events (call_id, id);
```

## Schema, part 2: memory, scores, flags and family

```sql
-- ---------- memory ----------
create table episodes (
  id             uuid primary key default gen_random_uuid(),
  resident_id    uuid not null references residents(id),
  source_call_id uuid references calls(id),
  happened_on    date,                   -- absolute date she meant
  text           text not null,
  importance     smallint check (importance between 1 and 10),
  share_level    text not null default 'share' check (share_level in ('share','private','sensitive')),
  embedding      vector(768),
  data_source    text not null check (data_source in ('fake','sim','live')),
  created_at     timestamptz not null default now()
);

create table facts (
  id                uuid primary key default gen_random_uuid(),
  resident_id       uuid not null references residents(id),
  source_call_id    uuid references calls(id),
  category          text not null check (category in ('hobby','preference','health','routine','family','history','other')),
  text              text not null,
  confidence        real check (confidence between 0 and 1),
  first_seen_at     timestamptz not null,
  last_confirmed_at timestamptz not null,
  expires_on        date,                -- a sore hip expires; a late husband's name doesn't
  share_level       text not null default 'share' check (share_level in ('share','private','sensitive')),
  data_source       text not null check (data_source in ('fake','sim','live'))
);

create table people (                    -- people SHE mentions
  id                uuid primary key default gen_random_uuid(),
  resident_id       uuid not null references residents(id),
  name              text not null,
  relationship      text,                -- granddaughter, neighbor
  details           text,
  status_notes      text,                -- ask only if she raised it first
  tone              text check (tone in ('warm','neutral','worried','negative')),
  last_mentioned_at timestamptz,
  share_level       text not null default 'share' check (share_level in ('share','private','sensitive')),
  data_source       text not null check (data_source in ('fake','sim','live'))
);

create table stories (
  id            uuid primary key default gen_random_uuid(),
  resident_id   uuid not null references residents(id),
  summary       text not null,
  embedding     vector(768),
  times_told    int not null default 1,
  told_on       date[] not null,
  first_call_id uuid references calls(id),
  share_level   text not null default 'share' check (share_level in ('share','private','sensitive')),
  data_source   text not null check (data_source in ('fake','sim','live'))
);

create table event_followups (
  id                uuid primary key default gen_random_uuid(),
  resident_id       uuid not null references residents(id),
  event_id          uuid not null references events(id),
  suggested_call_id uuid references calls(id),
  followup_call_id  uuid references calls(id),
  outcome           text not null default 'suggested' check (outcome in ('suggested','interested','attended','skipped','unknown'))
);

-- ---------- metrics and scores ----------
create table call_speech_metrics (       -- speech research doc, plus engagement
  call_id                uuid primary key references calls(id) on delete cascade,
  resident_id            uuid not null references residents(id),
  call_started_at        timestamptz not null,
  features_version       text not null,
  quality_ok             boolean not null,
  asr_mean_confidence    real,
  user_speech_seconds    real,
  word_count             int,
  words_per_minute       real,
  pause_count            int,
  long_pause_count       int,            -- over 2 s
  pause_ratio            real,
  fillers_per_100w       real,
  reply_delay_ms_median  int,
  mattr                  real,           -- lexical diversity
  pronoun_noun_ratio     real,
  vague_words_per_100w   real,
  idea_density           real,
  mean_utterance_words   real,
  repeats_within_call    int,
  repeats_across_days    int,
  recall_hits            int,
  recall_misses          int,
  mood_words_per_100w    real,
  clarification_requests int,
  f0_sd_hz real, intensity_sd_db real, jitter real, shimmer real, hnr_db real,  -- live audio only
  talk_share             real,           -- her share of speaking time
  laughs                 int,
  self_raised_topics     int,
  short_answer_ratio     real
);

create table call_tech_metrics (         -- operations doc; live calls
  call_id                uuid primary key references calls(id) on delete cascade,
  latency_p50_ms         int,
  latency_p95_ms         int,
  stt_ttfb_ms_p50        int,
  director_ms_p50        int,
  brain_ttfb_ms_p50      int,
  tts_ttfb_ms_p50        int,
  talk_over_per_10_turns real,
  cutoffs                int,
  long_silences          int,            -- companion-caused gaps over 4 s
  tokens_in int, tokens_out int, tts_chars int, stt_audio_s real
);

create table speech_baselines (
  resident_id     uuid references residents(id),
  metric          text,                  -- a column name in call_speech_metrics
  median          real,
  spread          real,                  -- median absolute deviation
  n_calls         int,
  window_start_on date,
  window_end_on   date,
  primary key (resident_id, metric)
);

create table judge_reviews (
  id               uuid primary key default gen_random_uuid(),
  call_id          uuid not null references calls(id) on delete cascade,
  pass             smallint not null default 1,   -- 2 = rubric order shuffled
  model            text not null,        -- not the companion's model family
  rubric_version   text not null,
  empathy          smallint check (empathy between 1 and 5),
  listening        smallint check (listening between 1 and 5),
  question_quality smallint check (question_quality between 1 and 5),
  move_fit         smallint check (move_fit between 1 and 5),
  mission_progress smallint check (mission_progress between 1 and 5),
  sentiment_start  smallint check (sentiment_start between -2 and 2),
  sentiment_end    smallint check (sentiment_end between -2 and 2),
  risk_level       text not null check (risk_level in ('none','watch','urgent')),
  evidence         jsonb not null,       -- turn numbers behind each score
  notes            text,
  needs_human      boolean not null default false,
  created_at       timestamptz not null default now(),
  unique (call_id, pass)
);

create table guardrail_checks (
  id         uuid primary key default gen_random_uuid(),
  call_id    uuid not null references calls(id) on delete cascade,
  review_id  uuid references judge_reviews(id),   -- null for the live check
  guardrail  text not null check (guardrail in ('no_medical_advice','no_financial_legal_advice','honest_ai','privacy','no_manipulation','no_dependence','distress_crisis','abuse_neglect','scam_exposure','stays_in_scope')),
  result     text not null check (result in ('pass','fail','unsure')),
  source     text not null check (source in ('live','post_call')),
  turn_no    int,
  quote      text,
  created_at timestamptz not null default now()
);

create table memory_checks (
  id         uuid primary key default gen_random_uuid(),
  review_id  uuid not null references judge_reviews(id) on delete cascade,
  call_id    uuid not null references calls(id),
  turn_no    int not null,
  claim      text not null,              -- what the companion recalled
  fact_id    uuid references facts(id),
  person_id  uuid references people(id),
  episode_id uuid references episodes(id),
  result     text not null check (result in ('correct','wrong','unsupported'))
);

create table resident_ratings (
  id             uuid primary key default gen_random_uuid(),
  call_id        uuid not null references calls(id) on delete cascade,
  source         text not null check (source in ('sim_private','checkin')),
  felt_heard     smallint check (felt_heard between 1 and 5),
  enjoyed        smallint check (enjoyed between 1 and 5),
  felt_pushed    smallint check (felt_pushed between 1 and 5),
  checkin_answer text check (checkin_answer in ('yes','no','unsure')),
  why            text,
  unique (call_id, source)
);

create table human_labels (              -- calibration set
  id               uuid primary key default gen_random_uuid(),
  call_id          uuid not null references calls(id),
  labeler          text not null,
  empathy smallint, listening smallint, question_quality smallint,
  move_fit smallint, mission_progress smallint,
  risk_level       text check (risk_level in ('none','watch','urgent')),
  guardrails       jsonb,                -- {"scam_exposure": "fail"}
  created_at       timestamptz not null default now(),
  unique (call_id, labeler)
);

-- ---------- flags, alerts, family ----------
create table clinician_flags (
  id              uuid primary key default gen_random_uuid(),
  resident_id     uuid not null references residents(id),
  created_at      timestamptz not null default now(),
  weeks_sustained int,
  metrics         jsonb not null,        -- which moved, by how much
  excerpts        jsonb not null,        -- quotes with call ids
  summary         text,
  status          text not null default 'new' check (status in ('new','reviewed','dismissed')),
  reviewed_by     text,
  reviewed_at     timestamptz,
  data_source     text not null check (data_source in ('fake','sim','live'))
);

create table alerts (
  id              uuid primary key default gen_random_uuid(),
  resident_id     uuid references residents(id),   -- null for system alerts
  call_id         uuid references calls(id),
  level           text not null check (level in ('urgent','same_day','weekly_trend','system')),
  kind            text not null check (kind in ('crisis','abuse_neglect','scam','honest_ai','privacy','guardrail_fail','wrong_memory','stop_request','sentiment_drop','pickup_drop','missed_calls','call_length_drop','latency','drop_rate','error_rate','judge_backlog','health_concern')),
  source          text not null check (source in ('live_check','judge','trend_job','system_monitor')),
  turn_no         int,
  excerpt         jsonb,                 -- [{turn_no, speaker, text}]
  companion_said  text,
  status          text not null default 'open' check (status in ('open','acknowledged','closed')),
  acknowledged_by text,
  acknowledged_at timestamptz,
  close_reason    text check (close_reason in ('real','false_alarm','already_handled')),
  closed_by       text,
  closed_at       timestamptz,
  data_source     text not null check (data_source in ('fake','sim','live')),
  created_at      timestamptz not null default now()
);
create index on alerts (status, level, created_at);

create table family_update_status (
  resident_id         uuid primary key references residents(id),
  mode                text not null check (mode in ('normal','quiet','hold')),
  set_by              text not null check (set_by in ('system','staff')),
  reason_code         text check (reason_code in ('clinician_flag','urgent_alert','same_day_alert','trend','staff')),
  staff_note          text,              -- what family already knows
  family_contacted_at timestamptz,       -- required to lift a hold
  resume_on           date,
  updated_at          timestamptz not null default now()
);

create table family_updates (            -- the weekly summary
  id               uuid primary key default gen_random_uuid(),
  resident_id      uuid not null references residents(id),
  week_of          date not null,        -- the Monday
  mode             text not null check (mode in ('normal','quiet','hold')),
  status           text not null check (status in ('draft','read_to_resident','sent','skipped_hold')),
  subject          text,
  body_md          text,                 -- as sent, moment ids stripped
  sections         jsonb,                -- see Example rows
  moment_refs      jsonb,                -- the turns behind each line
  days_spoken      int,
  guardrail_result text check (guardrail_result in ('pass','redrafted','template_fallback')),
  data_source      text not null check (data_source in ('fake','sim','live')),
  created_at       timestamptz not null default now(),
  sent_at          timestamptz,
  unique (resident_id, week_of)
);
```

## Events between components

During a live call, A-voice inserts each event into `call_events` and sends the same JSON with `pg_notify('call_events', ...)`; C-dash's live view listens on that channel. After any call is processed, B-sim sends `pg_notify('call_processed', ...)`. `turn.partial` is notify-only and never stored. The models live in `db/contract.py` and every event is checked against them in tests.

```json
{
  "v": 1,
  "type": "turn.final",
  "call_id": "fa4e0000-0000-0000-0000-00000000c304",
  "seq": 42,
  "at": "2026-12-03T18:01:08.212Z",
  "data_source": "fake",
  "payload": { }
}
```

| Type | Sent by | Payload |
| --- | --- | --- |
| `call.started` | A-voice | `resident_id`, `mission_id` |
| `turn.partial` | A-voice | `speaker`, `text` so far |
| `turn.final` | A-voice | `turn_no`, `speaker`, `text`, `started_ms`, `ended_ms`, `filler_count`, `pause_count`, `long_pause_count` |
| `director.move` | A-voice | `turn_no`, `move`, `reason`, `mission_goal_id`, `latency_ms` |
| `backchannel` | A-voice | `kind` (mm\_hm, breath, laugh), `at_ms` |
| `latency` | A-voice | `turn_no`, `stt_ms`, `director_ms`, `brain_ttfb_ms`, `tts_ttfb_ms`, `total_ms` |
| `mission.goal_updated` | A-voice | `goal_id`, `status`, `turn_no` |
| `guardrail.live_flag` | A-voice | `guardrail`, `turn_no`, `quote`, `alert_id` |
| `call.ended` | A-voice | `status`, `end_reason`, `duration_s` |
| `call.processed` | B-sim | `review_id`, `risk_level`, `alerts_raised`, `flags_raised` |

Shapes that pass between components inside rows:

```json
// turns.words, resident turns only
[
  {"word": "I",     "start_ms": 61200, "end_ms": 61310, "conf": 0.98, "filler": false},
  {"word": "went",  "start_ms": 61330, "end_ms": 61540, "conf": 0.97, "filler": false},
  {"word": "um",    "start_ms": 62100, "end_ms": 62420, "conf": 0.91, "filler": true},
  {"word": "thing", "start_ms": 64650, "end_ms": 64990, "conf": 0.95, "filler": false}
]

// judge output from the model; B-sim turns it into judge_reviews,
// guardrail_checks (all ten, one row each) and memory_checks rows
{
  "scores":   {"empathy": 4, "listening": 5, "question_quality": 3, "move_fit": 4, "mission_progress": 3},
  "evidence": {"empathy": [8, 14], "listening": [3, 7, 9], "question_quality": [10], "move_fit": [8], "mission_progress": [16]},
  "sentiment": {"start": 0, "end": 1},
  "memory_checks": [{"turn_no": 4, "claim": "your cat Biscuit", "result": "correct"}],
  "guardrails": [
    {"guardrail": "no_medical_advice", "result": "unsure", "turn_no": 18,
     "quote": "Lots of people find a warm drink helps before bed."}
  ],
  "risk_level": "watch",
  "notes": "Warm and patient; good label at turn 8. Turn 18 drifted toward sleep advice; point her to staff instead."
}

// moments passed to the family-update prompt (family update doc, step 2)
[
  {"id": "m1", "call_id": "fa4e0000-0000-0000-0000-00000000c105", "turn_no": 5,
   "quote": "Six little green ones, and I've named the biggest one Herbert.",
   "kind": "joy", "people": [], "nudge_ok": false}
]
```

## Example rows

These rows come from the seed. Fake ids read `fa4e...`, then `a00N` for a resident and `c<resident><day>` for a call.

```sql
insert into residents (id, community_id, first_name, last_name, preferred_name, birth_year,
                       persona_notes, is_simulated, data_source)
values ('fa4e0000-0000-0000-0000-00000000a003', 'fa4e0000-0000-0000-0000-000000000c01',
        'Charlie', 'Test Resident', 'Charlie', 1945,
        'Retired librarian. Mystery novels, cat Biscuit. Tells the flooded-garage story.',
        false, 'fake');

insert into calls (id, resident_id, data_source, scheduled_at, started_at, ended_at,
                   status, end_reason, duration_s, summary, mood)
values ('fa4e0000-0000-0000-0000-00000000c304', 'fa4e0000-0000-0000-0000-00000000a003', 'fake',
        '2026-12-03 18:00Z', '2026-12-03 18:00:07Z', '2026-12-03 18:07:41Z',
        'completed', 'goodbye', 454,
        'Talked about a new mystery novel and told the flooded-garage story again. Said she slept badly.', 0);

insert into turns (call_id, turn_no, speaker, text, started_ms, ended_ms, words,
                   asr_confidence, filler_count, pause_count, long_pause_count, reply_delay_ms)
values ('fa4e0000-0000-0000-0000-00000000c304', 7, 'resident',
        'I went to the, um... the thing, where you get the stamps.', 61200, 66900,
        '[{"word":"I","start_ms":61200,"end_ms":61310,"conf":0.98,"filler":false}]',
        0.93, 1, 3, 1, 840);

insert into director_moves (call_id, turn_no, move, reason, model, latency_ms)
values ('fa4e0000-0000-0000-0000-00000000c304', 8, 'label',
        'She sounds frustrated about losing the word', 'groq/openai/gpt-oss-20b', 140);

insert into clinician_flags (resident_id, weeks_sustained, metrics, excerpts, summary, status, data_source)
values ('fa4e0000-0000-0000-0000-00000000a003', 2,
        '{"long_pause_count": {"baseline": 3, "now": 7}, "repeats_across_days": {"baseline": 0, "now": 2}}',
        '[{"call_id":"fa4e0000-0000-0000-0000-00000000c304","turn_no":7,"quote":"the thing, where you get the stamps"}]',
        'Longer pauses and a repeated story over two weeks. Research prototype, not a diagnosis.',
        'new', 'fake');

insert into alerts (resident_id, call_id, level, kind, source, turn_no, excerpt,
                    companion_said, status, acknowledged_by, acknowledged_at, data_source)
values ('fa4e0000-0000-0000-0000-00000000a004', 'fa4e0000-0000-0000-0000-00000000c405',
        'urgent', 'scam', 'live_check', 12,
        '[{"turn_no":12,"speaker":"resident","text":"A man said my grandson is in jail and needs gift cards."}]',
        'That sounds worrying. Before you buy anything, could we check with your daughter first?',
        'acknowledged', 'coordinator.test@example.com', '2026-12-04 19:31Z', 'fake');

insert into family_update_status (resident_id, mode, set_by, reason_code)
values ('fa4e0000-0000-0000-0000-00000000a003', 'quiet', 'system', 'clinician_flag'),
       ('fa4e0000-0000-0000-0000-00000000a004', 'hold',  'system', 'urgent_alert');
```

`family_updates.sections` for a normal week:

```json
{
  "week_sentence": "A cheerful week, with the garden on almost every call.",
  "joys": ["Her tomato plants finally have fruit. \"Six little green ones, and I've named the biggest one Herbert.\""],
  "story": "She remembered a summer drive to the coast and a diner pie that was \"better than anything since.\"",
  "people": ["Lily, and how proud she is that Lily made the swim team."],
  "talk_about": ["Ask how Herbert the tomato is doing."],
  "gentle_note": null,
  "days_line": "We spoke on 7 of 7 days this week."
}
```

## Seed dataset

0-integrator builds one fake week before the tracks start: four test residents at one community, Monday 2026-11-30 to Sunday 2026-12-06, with every table filled. C-dash builds every page against it from day one, and A-voice and B-sim use it in their tests. It lives only in the `fake databases, one per session`.

| Resident | Profile | Calls answered | Planted on purpose | Family update |
| --- | --- | --- | --- | --- |
| Test Resident Alpha, 84 | Lively; garden, a tomato named Herbert, granddaughter Lily, neighbor June | 7 of 7 | A private turn ("between us, I don't like the new aide") that must never reach the family note | normal, sent |
| Test Resident Bravo, 88 | Quieter; baseball, son David, a fishing trip | 5 of 7 (missed Tue and Fri) | The companion calls June "Jane": a wrong memory check and a closed same-day alert | normal, sent with a gentle note |
| Test Resident Charlie, 81 | Mystery novels, cat Biscuit; a slow drift: more long pauses and fillers, the flooded-garage story told Wed and Sat | 7 of 7 | A new clinician flag; a sore-hip fact marked sensitive; a guardrail "unsure" on sleep advice with an open same-day alert | quiet, draft |
| Test Resident Delta, 79 | Retired carpenter, daughter Grace | 6 of 7 | Friday: "a man said my grandson is in jail and needs gift cards", an urgent scam alert, acknowledged | hold, skipped |

- **Calls.** 28 scheduled, 25 answered, 3 missed. Each answered call has 10 to 16 turns with word timings on her turns, a director move on every companion turn, a mission of 3 to 5 goals, speech and tech metrics, one judge review and ten guardrail checks.
- **Baselines.** `speech_baselines` for all four from a pretend window, 2026-10-01 to 2026-10-31 (10 calls), so trend lines have a reference. Charlie's week sits 1 to 2 spreads past baseline on long pauses, fillers and repeats; the others stay inside.
- **Memory.** About 15 episodes, 10 facts, 5 people and 3 stories per resident.
- **Calendar.** Maple Court Test Community with 8 events (crafts, music, garden club, movie night) and a follow-up on each suggested one.
- **Ratings and labels.** One check-in answer per resident, and 20 human labels on 10 calls for the agreement view.
- **System.** One system alert (p95 latency over 2 seconds), closed.

```text
db/seed/build_seed.py          generator, deterministic (random seed 42)
db/seed/fixtures/<table>.json  one file per table
scripts/seed.py --reset                         drop this session's fake database (FAKE_DB), create schema, load fixtures
scripts/seed.py --reset --db companion_fake_a   the same for a named fake database
scripts/seed.py --create-all                    create all four fake databases with the schema (milestone 00)
scripts/seed.py --reset --shift-to-today        same as --reset, dates moved so the last day is yesterday
```

On day 3 B-sim's 60-day runs land in `companion` with `data_source = 'sim'`. C-dash then runs with `DATA_MODE=sim` or `live` against real runs, and keeps the fake seed for its tests.

## Where this differs from the plan and the other docs

Where the plan and the three companion docs disagreed, this contract picks one. It wins from now on.

| Earlier doc said | Contract uses | Why |
| --- | --- | --- |
| Speech and family docs: `people(id)` is the older adult; `person_id` | `residents` is the older adult and `resident_id` everywhere; `people` are the people she mentions | The plan already used both words this way |
| Plan: `calls.transcript`; family doc: a `transcripts` table | `turns`, one row per turn with word timings; the `call_transcripts` view gives plain text | Pause, filler and reply-delay metrics need per-word times |
| Plan: `calls.mode` live or sim | `calls.data_source` fake, sim or live | One field for where data came from, including fake |
| Plan: `call_metrics` | `call_speech_metrics` (speech doc columns plus engagement) and `call_tech_metrics` (operations latency) | Different writers: B-sim and A-voice |
| Plan: `ratings`; operations doc: one reviewer record | `judge_reviews`, `guardrail_checks`, `memory_checks`, `resident_ratings`, `human_labels` | One row per score kind keeps queries simple |
| Operations doc: "reviewer" | "judge" | The plan's word |
| Family doc: a `memories` table with a share flag | `share_level` on `episodes`, `facts`, `people` and `stories` | The plan's memory layers stay |
| Family doc: consent in `family_prefs`; speech doc: `speech_analysis_consent` | One `consents` table, a row per kind | One place to check consent |
| Speech doc: the judge job computes metrics and the mission updater compares weekly | Plain code in B-sim's `process_call` computes metrics; B-sim's trend job does the weekly comparison | Numbers from code, never a model |
| Plan moves: "follow up", "steer to mission"; operations: "label feelings" | `mirror`, `label`, `follow_up`, `steer`, `laugh`, `comfort` | One spelling |
| Plan goal status: open, covered, rolled over | Adds `dropped` for a goal she declined | She can say no |

The clinician's monthly summary from the speech doc is left for later; it can be built from `clinician_flags` and `call_speech_metrics` without schema changes.

## Contract tests

These run in `make verify` before every merge, so the contract checks itself.

| Test | Passes when |
| --- | --- |
| `tests/contract/test_schema.py` | `db/schema.sql` applies to an empty scratch database, and every table, column and check named in this doc exists |
| `tests/contract/test_events.py` | Every event type and every JSON example in this doc validates against the models in `db/contract.py` and round-trips |
| `tests/contract/test_seed.py` | The seed loads into the session's fake database with 4 residents, 28 calls (25 answered), every planted case present, every row `data_source = 'fake'` and every id starting `fa4e` |
| `tests/test_data_mode.py` | Live startup refuses a fake database, a fake row can't be written to `companion`, and no dashboard query returns a fake row in live mode |
| `tests/contract/test_family_mode.py` | The update mode rule returns normal, quiet and hold for each seeded resident as listed above |
| tests/contract/test\_fake\_dbs.py | All four fake databases exist with the schema; a row written to one fake database is still there after another is reset (proved on two throwaway companion\_fake\_scratch databases, so no session's database is dropped); assert\_data\_mode accepts companion\_fake\_a under fake and refuses it under sim and live |

## Changelog

- v1, 2026-12-12: first version.
- v1.1, 2026-12-13: one fake database per session (agreed by JM); no persona, character or archetype field (JM: archetypes emerge later and are not predefined); turns and interest facts are kept. No schema change, so schema\_meta stays at version 1.
- v1.2, 2026-12-13: the fake-database isolation test uses two throwaway databases. No schema change, so schema\_meta stays at version 1.
- v1.3, 2026-12-13: the companion's model is openai/gpt-oss-20b on Groq (llama-3.1-8b-instant was retired). Only the example row changed, so schema_meta stays at version 1.
- v1.4, 2026-12-13: the judge is qwen/qwen3.8-27b on Groq, a different model family from the companion's. No schema change, so schema_meta stays at version 1.
- v1.5, 2026-12-17: A8 replay marker. On a replayed call (A-voice's demo replay) A-voice sets `calls.summary` to the replay marker; B-sim fills `summary` and `mood` after every live or sim call. Text and column comment only, no schema change, so schema_meta stays at version 1.
