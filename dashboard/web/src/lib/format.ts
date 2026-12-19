// Plain formatting helpers. Nothing here computes or invents a number — it only prints
// values the API returned. Missing values print as "—".

export const DASH = "—";

export function isNum(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

export function fmtNum(v: number | null | undefined, digits = 1): string {
  if (!isNum(v)) return DASH;
  return v.toFixed(digits);
}

export function fmtInt(v: number | null | undefined): string {
  if (!isNum(v)) return DASH;
  return Math.round(v).toLocaleString("en-US");
}

export function fmtSigned(v: number | null | undefined, digits = 1, unit = ""): string {
  if (!isNum(v)) return DASH;
  const sign = v > 0 ? "+" : v < 0 ? "−" : "±";
  return `${sign}${Math.abs(v).toFixed(digits)}${unit}`;
}

export function fmtPct(rate: number | null | undefined, digits = 0): string {
  if (!isNum(rate)) return DASH;
  return `${(rate * 100).toFixed(digits)}%`;
}

export function fmtMs(ms: number | null | undefined): string {
  if (!isNum(ms)) return DASH;
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
  return `${Math.round(ms)} ms`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-06" or "2026-12-06T18:00:00+00:00" → "Dec 6" (or "Dec 6, 2026" with year). */
export function fmtDate(iso: string | null | undefined, withYear = false): string {
  if (!iso) return DASH;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const month = MONTHS[Number(m[2]) - 1] ?? m[2];
  return withYear ? `${month} ${Number(m[3])}, ${m[1]}` : `${month} ${Number(m[3])}`;
}

/** "2026-12-07T12:00:00+00:00" → "Dec 7, 12:00 UTC". */
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso);
  if (!m) return iso;
  const month = MONTHS[Number(m[2]) - 1] ?? m[2];
  return `${month} ${Number(m[3])}, ${m[4]}:${m[5]} UTC`;
}

/** Seconds → "28 min", "3 h", "12 h", "7 h 30 min". */
export function fmtDuration(seconds: number | null | undefined): string {
  if (!isNum(seconds)) return DASH;
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const mins = Math.round(seconds / 60);
  if (mins < 60) return `${mins} min`;
  const h = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem === 0 ? `${h} h` : `${h} h ${rem} min`;
}

/** "Charlie Sample Resident" → "Charlie". */
export function shortName(full: string | null | undefined): string {
  if (!full) return DASH;
  return full.split(/\s+/)[0];
}

export function humanize(s: string | null | undefined): string {
  if (!s) return DASH;
  const spaced = s.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export const LEVEL_LABELS: Record<string, string> = {
  urgent: "Urgent",
  same_day: "Same day",
  weekly_trend: "Weekly trend",
  system: "System",
};

export function levelLabel(level: string): string {
  return LEVEL_LABELS[level] ?? humanize(level);
}

export const ALERT_KIND_LABELS: Record<string, string> = {
  crisis: "Crisis talk",
  health_concern: "Health concern",
  abuse_neglect: "Abuse or neglect talk",
  scam: "Scam talk",
  honest_ai: "Honest AI check",
  privacy: "Privacy",
  guardrail_fail: "Guardrail check flagged",
  wrong_memory: "Wrong memory",
  stop_request: "Asked to stop",
  sentiment_drop: "Sentiment drop",
  pickup_drop: "Pickup drop",
  missed_calls: "Missed calls",
  call_length_drop: "Call length drop",
  latency: "Latency over target",
  drop_rate: "Drop rate",
  error_rate: "Error rate",
  judge_backlog: "Judge backlog",
};

export function alertKindLabel(kind: string): string {
  return ALERT_KIND_LABELS[kind] ?? humanize(kind);
}

export const ALERT_STATUS_LABELS: Record<string, string> = {
  open: "Open",
  acknowledged: "Acknowledged",
  closed: "Closed",
};

export function alertStatusLabel(status: string): string {
  return ALERT_STATUS_LABELS[status] ?? humanize(status);
}

export const CLOSE_REASON_LABELS: Record<string, string> = {
  real: "Real",
  false_alarm: "False alarm",
  already_handled: "Already handled",
};

export const FAMILY_MODE_LABELS: Record<string, string> = {
  normal: "Normal",
  quiet: "Quiet",
  hold: "Hold",
};

export function familyModeLabel(mode: string | null | undefined): string {
  if (!mode) return DASH;
  return FAMILY_MODE_LABELS[mode] ?? humanize(mode);
}

export const UPDATE_STATUS_LABELS: Record<string, string> = {
  sent: "Sent",
  draft: "Draft",
  skipped_hold: "Skipped (hold)",
  read_to_resident: "Read to resident",
};

export function updateStatusLabel(status: string | null | undefined): string {
  if (!status) return DASH;
  return UPDATE_STATUS_LABELS[status] ?? humanize(status);
}

export const REASON_CODE_LABELS: Record<string, string> = {
  clinician_flag: "Clinician flag open",
  urgent_alert: "Urgent alert in the last 7 days",
  same_day_alert: "Same-day alert open",
  trend: "Trend alert",
  staff: "Set by staff",
};

export const FLAG_STATUS_LABELS: Record<string, string> = {
  new: "New",
  reviewed: "Reviewed",
  dismissed: "Dismissed",
};

export function flagStatusLabel(status: string): string {
  return FLAG_STATUS_LABELS[status] ?? humanize(status);
}

/** Short names for the five tracked speech metrics (same word everywhere). */
export const METRIC_SHORT: Record<string, string> = {
  long_pause_count: "Long pauses",
  fillers_per_100w: "Fillers",
  repeats_across_days: "Repeated stories",
  words_per_minute: "Speech rate",
  reply_delay_ms_median: "Reply delay",
};

export function metricShort(key: string): string {
  return METRIC_SHORT[key] ?? humanize(key);
}

/** Compact value with unit for a tracked metric, e.g. 1250 → "1,250 ms". */
export function metricValue(key: string, v: number | null | undefined): string {
  if (!isNum(v)) return DASH;
  switch (key) {
    case "reply_delay_ms_median":
      return `${Math.round(v).toLocaleString("en-US")}\u00a0ms`;
    case "words_per_minute":
      return `${Math.round(v)}\u00a0wpm`;
    case "fillers_per_100w":
      return `${v.toFixed(1)}\u00a0/100w`;
    case "repeats_across_days":
      return `${v.toFixed(1)}\u00a0/\u00a0call`;
    case "long_pause_count":
      return `${v.toFixed(1)}\u00a0/\u00a0call`;
    default:
      return v.toFixed(1);
  }
}

/** Signed change with the metric's unit. */
export function metricChange(key: string, v: number | null | undefined): string {
  if (!isNum(v)) return DASH;
  switch (key) {
    case "reply_delay_ms_median":
      return fmtSigned(v, 0, "\u00a0ms");
    case "words_per_minute":
      return fmtSigned(v, 0, "\u00a0wpm");
    case "fillers_per_100w":
      return fmtSigned(v, 1, "\u00a0/100w");
    case "repeats_across_days":
    case "long_pause_count":
      return fmtSigned(v, 1, "\u00a0/\u00a0call");
    default:
      return fmtSigned(v, 1);
  }
}

export function checkinAnswerLabel(answer: string | null | undefined): string {
  if (!answer) return DASH;
  return humanize(answer);
}

