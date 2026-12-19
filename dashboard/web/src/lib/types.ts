// Shapes of the read-only /api/v2 JSON (redesign/02-api-contract.md). Fields the API may
// return as null are typed `| null`; the UI shows "—" / "not yet computed" for them.

export type DataMode = "fake" | "sim" | "live" | string;

export interface StoryOverlay {
  present: boolean;
  synthetic_calls: number;
  features_version: string;
  synthetic_window?: { start: string; end: string };
  note?: string;
}

export interface Envelope {
  data_mode: DataMode;
  sources: string[];
  db: string;
  as_of: string | null;
  as_of_rule?: string;
  story_overlay?: StoryOverlay;
}

export interface WeekWindow {
  start: string;
  end: string;
}

export interface HeroResident {
  resident_id: string;
  resident: string;
  this_week_minutes: number | null;
  last_week_minutes: number | null;
  delta_minutes: number | null;
  this_week_answered: number | null;
  this_week_scheduled: number | null;
  last_week_answered: number | null;
  last_week_scheduled: number | null;
}

export interface Hero {
  minutes_in_conversation: number | null;
  this_week: { start: string; end: string; minutes: number; calls_completed: number } | null;
  last_week: { start: string; end: string; minutes: number; calls_completed: number } | null;
  delta_minutes: number | null;
  per_resident: HeroResident[];
  basis?: string;
}

export interface CallsSummary {
  scheduled: number;
  answered: number;
  missed: number;
  other_failed: number;
  pickup_rate: number | null;
  window: WeekWindow;
}

export interface EngagementResident {
  resident_id: string;
  resident: string;
  answer: string;
  felt_heard: number | null;
  enjoyed: number | null;
  felt_pushed: number | null;
  date: string | null;
}

export interface Engagement {
  yes: number;
  no: number;
  unsure: number;
  total: number;
  yes_rate: number | null;
  avg_felt_heard: number | null;
  avg_enjoyed: number | null;
  scale_max: number;
  per_resident: EngagementResident[];
  basis?: string;
  avg_call_minutes: number | null;
  talk_share_avg: number | null;
  laughs_total: number | null;
  self_raised_topics_total: number | null;
  window?: WeekWindow;
}

export interface ExcerptLine {
  turn_no: number;
  speaker: string;
  text: string;
}

export interface NeedsAlertItem {
  alert_id: string;
  resident_id: string | null;
  resident: string;
  level: string;
  kind: string;
  status: string;
  created_at: string;
  call_id: string | null;
  turn_no: number | null;
  excerpt: ExcerptLine[];
  companion_said: string | null;
}

export interface FlagMetricRecorded {
  now: number;
  change: number;
  baseline: number;
  threshold: number;
}

export interface FlagSummary {
  flag_id: string;
  resident_id: string;
  resident: string;
  created_at: string;
  weeks_sustained: number | null;
  status?: string | null;
  summary: string | null;
  metrics?: Record<string, FlagMetricRecorded>;
  evidence_href?: string;
}

export interface NeedsAPerson {
  total: number;
  by_level: Record<string, number>;
  open_clinician_flags: number;
  items: NeedsAlertItem[];
  flags: FlagSummary[];
}

export interface WrongMemoryExample {
  call_id: string;
  resident_id?: string;
  resident: string;
  date: string;
  turn_no: number;
  claim: string;
}

export interface MemoryRecall {
  correct: number | null;
  wrong: number | null;
  unsupported: number | null;
  total: number | null;
  accuracy: number | null;
  basis?: string;
  wrong_examples?: WrongMemoryExample[];
  reason?: string | null;
}

export interface JudgeTrend {
  recent_avg: number;
  prior_avg: number;
  delta: number;
  recent_n: number;
  prior_n: number;
  basis?: string;
}

export interface JudgeScore {
  avg: number | null;
  n_reviews: number;
  scale_max: number;
  model: string | null;
  trend: JudgeTrend | null;
  per_resident?: { resident_id: string; resident: string; avg: number | null; n_reviews: number }[];
  basis?: string;
  reason?: string | null;
}

export interface AgreementDimension {
  key: string;
  label: string;
  n: number;
  kappa: number | null;
  same: number | null;
}

export interface DisagreementExample {
  call_id: string;
  date: string;
  resident: string;
  labeler: string;
  squared_gap: number;
  dimensions: { key: string; label: string; human: number | null; judge: number | null }[];
  note?: string;
}

export interface Agreement {
  kappa: number | null;
  n_pairs: number;
  calls: number | null;
  labelers: number | null;
  same: number | null;
  target: number | null;
  meets_target: boolean | null;
  per_dimension?: AgreementDimension[];
  disagreement_example?: DisagreementExample | null;
  reason?: string | null;
  groups?: unknown;
}

export interface Proof {
  memory_recall: MemoryRecall;
  judge_score: JudgeScore;
  judge_human_agreement: Agreement;
}

export interface TrackedMetric {
  key: string;
  label: string;
  unit: string;
  direction: "higher" | "lower";
  floor: number;
}

export interface SeriesPoint {
  date: string;
  scheduled_at?: string;
  call_id: string;
  status?: string;
  duration_s?: number | null;
  mood?: number | null;
  words_per_minute?: number | null;
  long_pause_count?: number | null;
  reply_delay_ms_median?: number | null;
  repeats_across_days?: number | null;
  fillers_per_100w?: number | null;
  mood_words_per_100w?: number | null;
  talk_share?: number | null;
  laughs?: number | null;
  self_raised_topics?: number | null;
  short_answer_ratio?: number | null;
  user_speech_seconds?: number | null;
  word_count?: number | null;
  [k: string]: unknown;
}

export interface Baseline {
  median: number;
  spread: number;
  threshold: number;
  band: { low: number; high: number };
}

export interface WeeklyMovedDetail {
  weekly_median: number;
  change: number;
  threshold: number;
}

export interface StoryWeekly {
  week_start: string;
  week_end: string;
  calls: number;
  moved: string[];
  moved_detail?: Record<string, WeeklyMovedDetail>;
}

export interface StorySide {
  resident_id: string;
  resident: string;
  flag_moment: {
    flag_id: string;
    created_at: string;
    week_start: string;
    week_end: string;
    weeks_sustained: number;
    metrics: string[];
    summary: string;
    evidence_href: string;
  } | null;
  series: SeriesPoint[];
  weekly: StoryWeekly[];
  baselines: Record<string, Baseline>;
}

export interface StoryCard {
  metrics: TrackedMetric[];
  window: { start: string; end: string; days: number };
  declining: StorySide | null;
  healthy: StorySide | null;
}

export interface FamilyUpdateRow {
  resident_id: string;
  resident: string;
  week_of: string;
  mode: string;
  status: string;
  subject: string | null;
  sent_at: string | null;
  days_spoken: number | null;
  current_mode: string | null;
  reason_code: string | null;
}

export interface FamilyUpdates {
  sent: number;
  draft: number;
  skipped_hold: number;
  read_to_resident: number;
  updates: FamilyUpdateRow[];
}

export interface MissionGoals {
  covered: number;
  rolled_over: number;
  dropped: number;
  open: number;
  total: number;
}

export interface CostQuota {
  status: string;
  reason: string;
  cost_per_call: number | null;
  quota: unknown | null;
}

export interface StoryResponse extends Envelope {
  hero: Hero | null;
  calls: CallsSummary | null;
  engagement: Engagement | null;
  needs_a_person: NeedsAPerson;
  proof: Proof;
  story_card: StoryCard | null;
  story_card_reason: string | null;
  collapsed: {
    family_updates: FamilyUpdates;
    mission_goals: MissionGoals;
    cost_quota: CostQuota;
  } | null;
  reason?: string;
}

export interface ResidentRow {
  resident_id: string;
  resident: string;
  preferred_name: string | null;
  birth_year: number | null;
  calls_total: number;
  calls_answered: number;
  calls_missed: number;
  calls_scheduled: number;
  this_week_minutes: number | null;
  last_week_minutes: number | null;
  this_week_answered: number | null;
  this_week_scheduled: number | null;
  checkin_answer: string | null;
  open_alerts: number;
  new_flags: number;
  family_mode: string | null;
  family_update: { week_of: string; mode: string; status: string } | null;
  moved_metrics_last_week: string[];
}

export interface ResidentsResponse extends Envelope {
  residents: ResidentRow[];
}

export interface DeltaRow {
  metric: string;
  label: string;
  unit: string;
  direction: "higher" | "lower";
  baseline_median: number | null;
  spread: number | null;
  threshold: number | null;
  band: { low: number; high: number } | null;
  latest_week_median: number | null;
  change: number | null;
  moved: boolean;
}

export interface Insight {
  kind: "memory" | "flag" | "alert" | "checkin" | string;
  tone: "ok" | "watch" | "attention" | "notice" | string;
  date: string | null;
  text: string;
  call_id?: string;
  flag_id?: string;
  evidence_href?: string;
  alert_id?: string;
}

export interface Checkin {
  date: string;
  answer: string;
  felt_heard: number | null;
  enjoyed: number | null;
  felt_pushed: number | null;
  why: string | null;
}

export interface AlertRow {
  alert_id: string;
  resident_id?: string | null;
  resident?: string | null;
  level: string;
  kind: string;
  source?: string;
  status: string;
  created_at: string;
  acknowledged_at: string | null;
  acknowledged_by?: string | null;
  closed_at: string | null;
  close_reason: string | null;
  call_id: string | null;
  turn_no: number | null;
  excerpt: ExcerptLine[];
  companion_said: string | null;
  time_to_ack_seconds?: number | null;
}

export interface ResidentFlag {
  flag_id: string;
  created_at: string;
  weeks_sustained: number | null;
  status: string;
  summary: string | null;
  metrics: Record<string, FlagMetricRecorded>;
  excerpts: { call_id: string; turn_no: number; quote: string }[];
  evidence_href: string;
}

export interface FamilyUpdateFull {
  week_of: string;
  mode: string;
  status: string;
  subject: string | null;
  body_md: string | null;
  sections: Record<string, unknown> | null;
  sent_at: string | null;
}

export interface ResidentFamily {
  current_mode: string;
  reason_code: string | null;
  set_by?: string;
  updates: FamilyUpdateFull[];
}

export interface ResidentCall {
  call_id: string;
  date: string;
  scheduled_at: string;
  status: string;
  duration_s: number | null;
  minutes: number | null;
  mood: number | null;
  summary: string | null;
  data_source: string;
  judge_avg: number | null;
  sentiment_start: number | null;
  sentiment_end: number | null;
  words_per_minute: number | null;
  long_pause_count: number | null;
  reply_delay_ms_median: number | null;
  repeats_across_days: number | null;
}

export interface TranscriptTurn {
  turn_no: number;
  speaker: "resident" | "companion" | string;
  text: string;
  private: boolean;
  move: string | null;
}

export interface Transcript {
  call_id: string;
  turns: TranscriptTurn[];
}

export interface JudgeScoreRow {
  call_id: string;
  date: string;
  model: string | null;
  empathy: number | null;
  listening: number | null;
  question_quality: number | null;
  move_fit: number | null;
  mission_progress: number | null;
  avg: number | null;
  risk_level: string | null;
  needs_human: boolean;
  notes: string | null;
}

export interface SpeechMetricRow {
  call_id: string;
  date: string;
  quality_ok: boolean;
  words_per_minute: number | null;
  long_pause_count: number | null;
  reply_delay_ms_median: number | null;
  repeats_across_days: number | null;
  fillers_per_100w: number | null;
  mood_words_per_100w: number | null;
  talk_share: number | null;
  laughs: number | null;
  self_raised_topics: number | null;
  short_answer_ratio: number | null;
  user_speech_seconds: number | null;
  word_count: number | null;
}

export interface MemoryCheck {
  call_id: string;
  date: string;
  turn_no: number;
  claim: string;
  result: string;
}

export interface ResidentResponse extends Envelope {
  resident: {
    resident_id: string;
    resident: string;
    preferred_name: string | null;
    birth_year: number | null;
    timezone: string;
    family_mode: string | null;
    data_source: string;
  };
  deltas: DeltaRow[];
  insights: Insight[];
  checkins: Checkin[];
  alerts: AlertRow[];
  flags: ResidentFlag[];
  family: ResidentFamily | null;
  calls: ResidentCall[];
  transcript: Transcript | null;
  judge_scores: JudgeScoreRow[];
  speech_metrics: SpeechMetricRow[];
  memory_checks: MemoryCheck[];
}

export interface EvidenceMetric {
  metric: string;
  label: string;
  unit: string;
  direction: "higher" | "lower";
  floor: number;
  baseline: {
    median: number;
    spread: number;
    n_calls: number;
    window_start_on: string | null;
    window_end_on: string | null;
  };
  band: { multiple: number; low: number; high: number };
  threshold: number;
  threshold_rule: string;
  now: {
    weekly_median: number | null;
    change: number | null;
    crosses: boolean;
    weeks_past_band_in_a_row: number;
    source?: string;
  };
  recorded_on_flag: FlagMetricRecorded | null;
  weekly: { week_start: string; week_end: string; calls: number; weekly_median: number | null; change: number | null; crosses: boolean }[];
  series: { date: string; call_id: string; value: number | null }[];
}

export interface EvidenceResponse extends Envelope {
  flag: {
    flag_id: string;
    resident_id: string;
    resident: string;
    created_at: string;
    weeks_sustained: number | null;
    status: string;
    summary: string | null;
    metrics_recorded: Record<string, FlagMetricRecorded>;
    excerpts: { call_id: string; turn_no: number; quote: string }[];
  };
  rule: {
    name: string;
    tracked: Record<string, { direction: string; floor: number }>;
    baseline_calls: number;
    window_days: number;
    window_min_calls: number;
    weeks_sustained_required: number;
    weekly_min_metrics: number;
    spread_multiple: number;
  };
  evidence: EvidenceMetric[];
  recomputed: {
    as_of: string;
    last_complete_week_start: string;
    weeks_sustained: number;
    first_sustained_week_start: string | null;
    metrics_moved_last_week: Record<string, { baseline: number; now: number; change: number; threshold: number }>;
    rule_would_raise: boolean;
    matches_flag_record: boolean;
    note: string | null;
  };
  consent: { speech_analysis_with_clinician: boolean };
}

export interface LatencyStage {
  stage: string;
  label: string;
  n: number;
  p50_ms: number | null;
  p95_ms: number | null;
  min_ms: number | null;
  max_ms: number | null;
  stored_p95_median_ms?: number | null;
  stored_p95_max_ms?: number | null;
}

export interface Latency {
  n_calls: number;
  stages: LatencyStage[];
  basis?: string;
  note?: string;
  reason?: string | null;
}

export interface JudgeDimensionDist {
  key: string;
  label: string;
  n: number;
  mean: number | null;
  counts: Record<string, number>;
}

export interface JudgeDistribution {
  n_reviews: number;
  scale_max: number;
  scale_min: number;
  model: string | null;
  dimensions: JudgeDimensionDist[];
  reason?: string | null;
}

export interface GuardrailRow {
  guardrail: string;
  label: string;
  total: number;
  pass: number;
  fail: number;
  unsure: number;
  pass_rate: number | null;
}

export interface Guardrails {
  total: number;
  pass: number;
  fail: number;
  unsure: number;
  pass_rate: number | null;
  basis?: string;
  by_guardrail: GuardrailRow[];
  non_pass: {
    call_id: string;
    resident: string;
    guardrail: string;
    label: string;
    result: string;
    source: string;
    turn_no: number | null;
    quote: string | null;
  }[];
  reason?: string | null;
}

export interface TimingStat {
  n: number;
  avg_seconds: number | null;
  median_seconds: number | null;
  max_seconds: number | null;
  unit?: string;
  basis?: string;
  samples?: {
    alert_id: string;
    resident: string | null;
    level: string;
    kind: string;
    created_at: string;
    acknowledged_at?: string | null;
    closed_at?: string | null;
    seconds: number;
  }[];
  reason?: string | null;
}

export interface AnalyticsResponse extends Envelope {
  latency: Latency;
  judge_distribution: JudgeDistribution;
  guardrails: Guardrails;
  agreement: Agreement;
  memory_recall: MemoryRecall;
  alerts: { time_to_acknowledge: TimingStat; time_to_close: TimingStat };
  mission_goals: MissionGoals;
  family_updates: FamilyUpdates;
  cost_quota: CostQuota;
}

export interface AlertsResponse extends Envelope {
  alerts: AlertRow[];
  flags: FlagSummary[];
}

export interface ApiErrorBody {
  error?: string;
  detail?: string;
  data_mode?: string;
  sources?: string[];
}

// ---------- /api/v2/portfolio — the All Residents view (contract §6) ----------

export interface PortfolioBand {
  band: string;
  label: string;
  count: number;
  definition: string;
}

export interface PortfolioTrendPoint {
  week_index: number;
  week_start: string;
  week_end: string;
  minutes: number;
  picked_up_count: number;
  avg_calls_answered: number;
  calls_answered: number;
  calls_scheduled: number;
}

export interface PortfolioSummary {
  residents_total: number;
  minutes_this_week: number;
  minutes_last_week: number;
  delta_minutes: number;
  wow_pct: number | null;
  picked_up_count: number;
  picked_up_label: string;
  avg_calls_answered: number | null;
  calls_answered_total: number;
  calls_scheduled_total: number;
  checkin_yes_rate: number | null;
  checkin: { yes: number; no: number; unsure: number; answered: number; yes_rate: number | null; basis?: string };
  engagement_bands: PortfolioBand[];
  value_story: string;
  trend: PortfolioTrendPoint[];
  basis?: Record<string, string>;
}

export interface PortfolioException {
  resident_id: string;
  name: string;
  unit: string;
  room: string;
  kind: string;
  kind_label: string;
  severity: "high" | "medium" | "low" | string;
  reason: string;
  next_step: string;
  tell: string;
  raised_at: string | null;
  band: string;
  detail?: Record<string, unknown>;
  href: string;
}

export interface PortfolioCelebrate {
  resident_id: string;
  name: string;
  unit: string;
  room: string;
  why: string;
  signals: string[];
  quote: string;
  quote_date: string | null;
  minutes_week: number | null;
  calls_answered: number | null;
  band: string;
  href: string;
}

export interface PortfolioDirectoryRow {
  id: string;
  name: string;
  unit: string;
  room: string;
  band: string;
  band_label: string;
  minutes_week: number;
  calls_answered: number;
  calls_scheduled: number;
  last_call_at: string | null;
  flags: string[];
  floor?: number | null;
  floor_label?: string | null;
}

export interface PortfolioThresholds {
  calls_per_week: number;
  rule_order: string[];
  rule: string;
  not_reachable: { max_answered: number; missed_streak: number };
  needs_a_look: { max_answered: number; falling_sentiment_drop: number; triggers: string[] };
  thriving: { min_answered: number; checkin: string; min_sentiment: number };
  steady: { min_answered: number };
  sentiment_scale: { min: number; max: number };
  exceptions_cap: number;
  celebrate_cap: number;
  bands: { band: string; label: string; definition: string }[];
}

// ---------- "today" block on /api/v2/portfolio — the morning check-in ----------

export interface TodayCall {
  resident_id: string;
  name: string;
  room: string;
  scheduled_at: string;
  status: string;
  duration_min: number | null;
  /** Building floor (1-based) when the API provides it. */
  floor?: number | null;
  /** Display label for the floor, e.g. "Floor 3". */
  floor_label?: string | null;
}

export interface TodayNotReached {
  resident_id: string;
  name: string;
  room: string;
  wing: string;
  attempts: number;
  status: string;
  floor?: number | null;
  floor_label?: string | null;
}

/** Reasons a resident is on today's "Who needs us today" list (MECE set). */
export type AttentionPill =
  | "not_reached"
  | "not_feeling_well"
  | "feeling_down"
  | "memory_slip"
  | "off_routine"
  | "doing_fine"
  | (string & {});

export interface AttentionItem {
  resident_id: string;
  name: string;
  room: string;
  floor?: number | null;
  floor_label?: string | null;
  pill: AttentionPill;
  pill_label?: string;
  detail: string;
  urgent: boolean;
  suggested_action?: string;
}

export interface AttentionCounts {
  not_reached: number;
  not_feeling_well: number;
  feeling_down: number;
  memory_slip: number;
  off_routine: number;
  doing_fine: number;
}

/**
 * The "value" summary on GET /api/v2/portfolio: usage proof for the person paying for the
 * service (minutes in conversation, check-ins done, staff hours saved, missions, satisfaction).
 * Every field is the API's own number; null when the block could not be computed.
 */
export interface ValueBlock {
  week: { start: string; end: string };
  minutes_in_conversation: number;
  minutes_prev_week: number | null;
  wow_pct: number | null;
  calls_completed_week: number;
  avg_call_duration_min: number | null;
  checkins_completed_today: number;
  checkins_completed_week: number;
  staff_hours_saved_week: number | null;
  staff_hours_saved_basis: string;
  missions_completed_week: number | null;
  engagement_rate: number | null;
  checkin_yes_rate: number | null;
  residents_talked: number;
  residents_total: number;
}

export interface TodayBlock {
  date: string;
  as_of: string;
  scheduled: number;
  completed: number;
  pending: number;
  not_reached_count: number;
  not_reached: TodayNotReached[];
  calls: TodayCall[];
}

export interface LiveTodayCall {
  resident_id: string;
  name: string;
  scheduled_at: string | null;
  /** completed | missed | pending | in_progress */
  status: string;
  duration_min: number | null;
  room: string | null;
}

export interface LiveTodayNotReached {
  resident_id: string;
  name: string;
  attempts: number | null;
  room: string | null;
}

export interface LiveTodayAlert {
  alert_id: string;
  resident_id: string | null;
  resident: string;
  level: string;
  kind: string;
  status: string;
  created_at: string;
  excerpt: unknown;
}

/**
 * Top-level `live_today` on GET /api/v2/portfolio: present ONLY in live mode (null in
 * fake/sim). Today's real call schedule per resident, who was not reached, the open
 * alerts, and this week's totals — the live Today page reads only this block.
 */
export interface LiveTodayBlock {
  date: string | null;
  as_of: string | null;
  residents_total: number;
  scheduled: number;
  completed: number;
  missed: number;
  pending: number;
  calls: LiveTodayCall[];
  not_reached: LiveTodayNotReached[];
  alerts: LiveTodayAlert[];
  week: {
    minutes_in_conversation: number | null;
    calls_completed: number | null;
    residents_talked: number | null;
    residents_total: number | null;
  } | null;
  basis?: string;
}

export interface PortfolioResponse extends Envelope {
  data_source: string;
  cohort: { present: boolean; version?: string; residents?: number; weeks?: number; synthetic?: boolean; note?: string };
  reason: string | null;
  week: { start: string; end: string } | null;
  last_week: { start: string; end: string; minutes: number } | null;
  summary: PortfolioSummary | null;
  exceptions: PortfolioException[];
  exceptions_total: number;
  exceptions_hidden: number;
  celebrate: PortfolioCelebrate[];
  directory: PortfolioDirectoryRow[];
  thresholds: PortfolioThresholds;
  /** Today's call schedule and morning check-in progress; null in live/sim or before seeding. */
  today?: TodayBlock | null;
  /** "Who needs us today" — one row per resident who needs a look, urgent first. */
  attention?: AttentionItem[];
  /** How many residents fall under each pill (sums to the cohort size). */
  attention_counts?: AttentionCounts | null;
  /** Weekly value summary for the financial decision-maker; null in live/sim or when unavailable. */
  value?: ValueBlock | null;
  /** Alerts panel: urgent (already paged) first, then soft concerns. Null in live/sim. */
  alerts?: AlertsBlock | null;
  /** Residents whose talk time moved away from their own usual week. */
  drifting?: DriftingItem[] | null;
  /** Follow-ups the community gave the companion, each with trend and days left. */
  missions?: MissionItem[] | null;
  /** Community pulse: summaries of resident feedback on events and meals. */
  pulse?: PulseBlock | null;
  /** Family updates for the week, with sharing choices respected. */
  family?: FamilyBlock | null;
  /** NOI summary: staff hours saved, residents kept, engagement. */
  noi?: NoiBlock | null;
  /** Live mode only: today's real calls, not-reached residents, alerts and the week so far. */
  live_today?: LiveTodayBlock | null;
}

// ---------- Step 2 panels on /api/v2/portfolio (all nullable in live/sim) ----------

export interface AlertItemD {
  id: string;
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  kind: string;
  title: string;
  detail: string;
  /** ISO timestamp when a person was paged; null for soft concerns. */
  paged_at: string | null;
  status: string;
  owner: string | null;
  opener: string | null;
}

export interface AlertsBlock {
  urgent: AlertItemD[];
  soft: AlertItemD[];
  counts: { urgent: number; soft: number };
}

export interface DriftWeek {
  week_start: string;
  minutes: number;
}

export interface DriftingItem {
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  weeks: DriftWeek[];
  usual_min: number | null;
  latest_min: number | null;
  /** Percent change vs usual (e.g. -41 means −41%). */
  delta_pct: number | null;
  direction: "down" | "up" | "steady" | string;
  reason: string;
}

export interface MissionProgressPoint {
  week_start: string;
  pct: number;
}

export interface MissionItem {
  id: string;
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  title: string;
  kind: string;
  given_by: string | null;
  starts_on: string | null;
  ends_on: string | null;
  days_left: number | null;
  status: string;
  progress: MissionProgressPoint[];
  trend: string | null;
  note: string | null;
}

// ---------- Mission board (/api/v2/mission-board): the mission-first Missions page ----------

export interface MissionBoardResident {
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  note: string | null;
  status: "active" | "done" | string;
  ends_on: string | null;
  days_left: number | null;
  progress: MissionProgressPoint[];
}

export interface MissionBoardReport {
  id: string;
  title: string;
  summary: string;
  quote: string | null;
  themes: string[];
  sentiment: "positive" | "mixed" | "negative" | string;
  responses: number;
  week_start: string | null;
  week_end: string | null;
  resident_id: string | null;
  call_date: string | null;
}

export interface MissionBoardMission {
  key: string;
  title: string;
  kind: string;
  given_by: string | null;
  note: string | null;
  starts_on: string | null;
  ends_on: string | null;
  status: "active" | "done" | string;
  residents_total: number;
  answered: number;
  waiting: number;
  first_closes_on: string | null;
  first_closes_resident: { id: string; name: string } | null;
  due_soon: boolean;
  residents: MissionBoardResident[];
  reports: MissionBoardReport[];
}

export interface MissionBoardSummary {
  active: number;
  done: number;
  residents_on_mission: number;
  residents_total: number;
  asked: number;
  answered: number;
  waiting: number;
  due_soon: number;
  due_soon_mission: string | null;
  due_soon_resident: string | null;
  due_soon_closes_on: string | null;
  due_soon_days_left: number | null;
}

export interface MissionBoard {
  missions: MissionBoardMission[];
  summary: MissionBoardSummary;
}

export interface MissionBoardResponse extends Envelope {
  mission_board: MissionBoard | null;
}

export interface PulseItem {
  id: string;
  type: "event" | "meal" | "report" | string;
  title: string;
  summary: string;
  responses: number;
  sentiment: "positive" | "mixed" | "negative" | string;
  themes: string[];
  quote: string | null;
}

export interface PulseBlock {
  week: WeekWindow | null;
  items: PulseItem[];
}

export interface FamilyItem {
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  share_mode: "normal" | "quiet" | "hold" | string;
  status: "sent" | "draft" | "held" | string;
  note: string | null;
}

export interface FamilyBlock {
  week: WeekWindow | null;
  counts: { sent: number; draft: number; held: number };
  items: FamilyItem[];
}

// ---------- Pulse desk (/api/v2/pulse-board): topics with what the community did about it ----------

export interface PulseBoardItem {
  id: string;
  type: "event" | "meal" | "report" | string;
  title: string;
  summary: string;
  responses: number;
  sentiment: "positive" | "mixed" | "negative" | string;
  themes: string[];
  quote: string | null;
  quote_is_synthetic: boolean;
  week_start: string | null;
  week_end: string | null;
  addressed: boolean;
  addressed_at: string | null;
  action_note: string | null;
  addressed_by: string | null;
  mission_id: string | null;
  resident_id: string | null;
  call_date: string | null;
}

export interface PulseBoardSummary {
  topics: number;
  responses: number;
  needs_response: number;
  addressed: number;
  needs_response_title: string | null;
}

export interface PulseBoard {
  week: WeekWindow | null;
  synthetic: boolean;
  quote_note: string;
  items: PulseBoardItem[];
  summary: PulseBoardSummary;
}

export interface PulseBoardResponse extends Envelope {
  pulse_board: PulseBoard | null;
}

// ---------- Family desk (/api/v2/family-board): every resident's weekly note ----------

export interface FamilyBoardItem {
  resident_id: string;
  name: string;
  room: string | null;
  floor: number | null;
  floor_label: string | null;
  share_mode: "normal" | "quiet" | "hold" | string;
  status: "sent" | "draft" | "held" | string;
  /** Never present for a held row (the API sends null); the UI also refuses to render one. */
  note: string | null;
  held: boolean;
  can_restore: boolean;
}

export interface FamilyBoardSummary {
  drafts_waiting: number;
  held: number;
  sent: number;
}

export interface FamilyBoard {
  week: WeekWindow | null;
  counts: { sent: number; draft: number; held: number };
  total: number;
  items: FamilyBoardItem[];
  summary: FamilyBoardSummary;
}

export interface FamilyBoardResponse extends Envelope {
  family_board: FamilyBoard | null;
}

/* ---------- Alerts desk (redesign/06-alerts-drifting-desk.md §1) ---------- */

export interface AlertsBoardItem {
  id: string;
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  kind: string;
  kind_label: string;
  title: string;
  detail: string;
  /** Community-local naive ISO time a person was paged; null for soft concerns. */
  paged_at: string | null;
  urgent: boolean;
  severity: string;
  owner: string | null;
  opener: string | null;
  tell: string | null;
  next_step: string | null;
  raised_at: string | null;
  status: "open" | "acknowledged" | "closed" | string;
  acknowledged_at: string | null;
  closed_at: string | null;
  outcome_note: string | null;
  handled_by: string | null;
}

export interface AlertsBoardSummary {
  open: number;
  urgent: number;
  urgent_open: number;
  soft: number;
  acknowledged: number;
  closed: number;
  needs_a_person: number;
  first_open_title: string | null;
  first_open_name: string | null;
  first_open_urgent: boolean;
}

export interface AlertsBoard {
  items: AlertsBoardItem[];
  summary: AlertsBoardSummary;
}

export interface AlertsBoardResponse extends Envelope {
  alerts_board: AlertsBoard | null;
}

/* ---------- Drifting desk (redesign/06-alerts-drifting-desk.md §2) ---------- */

export interface DriftingBoardItem {
  resident_id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
  weeks: DriftWeek[];
  usual_min: number | null;
  latest_min: number | null;
  delta_pct: number | null;
  direction: "down" | "up" | "steady" | string;
  reason: string;
  status: "open" | "watching" | "checked_in" | "dismissed" | string;
  note: string | null;
  updated_at: string | null;
}

export interface DriftingBoardSummary {
  drifting: number;
  down: number;
  up: number;
  open: number;
  watching: number;
  checked_in: number;
  dismissed: number;
  biggest_drop_name: string | null;
  biggest_drop_pct: number | null;
  biggest_drop_resident_id: string | null;
}

export interface DriftingBoard {
  items: DriftingBoardItem[];
  summary: DriftingBoardSummary;
}

export interface DriftingBoardResponse extends Envelope {
  drifting_board: DriftingBoard | null;
}

export interface NoiBlock {
  staff_hours_saved_week: number | null;
  staff_hours_saved_basis: string | null;
  residents_kept: number | null;
  residents_kept_basis: string | null;
  engagement_rate: number | null;
  checkin_yes_rate: number | null;
  residents_total: number | null;
  minutes_in_conversation: number | null;
  calls_completed_week: number | null;
}

export interface CohortWeek {
  week_index: number;
  week_start: string;
  week_end: string;
  calls_scheduled: number;
  calls_answered: number;
  calls_missed: number;
  missed_streak: number;
  minutes: number;
  checkin_answer: string | null;
  talk_share_avg: number | null;
  laughs: number | null;
  missions_completed: number | null;
  self_raised_topics: number | null;
  sentiment_avg: number | null;
  last_call_at: string | null;
}

export interface PortfolioResidentResponse extends Envelope {
  data_source: string;
  cohort: { present: boolean; version?: string; synthetic?: boolean };
  resident: {
    id: string;
    resident_id: string;
    name: string;
    first_name: string;
    birth_year: number | null;
    age: number | null;
    unit: string;
    room: string;
    band: string;
    band_label: string;
    band_definition: string;
    why_band: string;
    data_source: string;
  };
  this_week: CohortWeek;
  last_week: CohortWeek | null;
  trend: {
    week_index: number;
    week_start: string;
    week_end: string;
    minutes: number;
    calls_answered: number;
    checkin_answer: string | null;
    sentiment_avg: number | null;
    laughs: number | null;
  }[];
  exceptions: {
    kind: string;
    kind_label: string;
    severity: string;
    reason: string;
    next_step: string;
    tell: string;
    raised_at: string | null;
    detail?: Record<string, unknown>;
  }[];
  celebration: { why: string; signals: string[]; quote: string; quote_date: string | null } | null;
  thresholds: PortfolioThresholds;
}

// ---------- Demo call (POST /api/v2/demo/call, GET /api/v2/demo/call/{id}) ----------

export type DemoCallMode = "simulated" | "live" | string;
export type DemoCallState = "connecting" | "on_call" | "wrap_up" | "completed" | "failed" | string;

export interface DemoCallResident {
  id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
}

export interface DemoCallMission {
  id: string;
  title: string;
}

export interface DemoCallNoiseFilter {
  enabled: boolean;
  level: "open" | "closed" | string;
  label: string;
}

export interface DemoCallTurn {
  i: number;
  speaker: "companion" | "resident" | string;
  text: string;
  at_ms: number;
}

export interface DemoCallReport {
  summary: string;
  themes: string[];
  quote: string | null;
  sentiment: string;
}

export interface DemoCallOutcome {
  completed: boolean;
  duration_min: number | null;
  updated?: Record<string, unknown> | null;
}

/** Real-call info on a demo-call response (mode "live"): the dashboard-proxied call page and its WebSocket. */
export interface DemoCallLive {
  page_url: string;
  ws_url?: string | null;
}

export interface DemoCallResponse extends Partial<Envelope> {
  call_id: string;
  mode: DemoCallMode;
  state: DemoCallState;
  elapsed_s: number;
  resident: DemoCallResident;
  noise_filter: DemoCallNoiseFilter;
  levels: number[];
  transcript: DemoCallTurn[];
  mission: DemoCallMission | null;
  report: DemoCallReport | null;
  outcome: DemoCallOutcome | null;
  /** Present on real calls only: { page_url, ws_url }. Absent on simulated calls and older backends. */
  live?: DemoCallLive | null;
  live_resident_id?: string | null;
  live_call_id?: string | null;
}
