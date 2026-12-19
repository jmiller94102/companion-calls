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
