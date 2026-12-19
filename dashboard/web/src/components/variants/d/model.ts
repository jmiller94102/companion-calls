import type { AttentionCounts, AttentionItem, TodayBlock, TodayCall, TodayNotReached } from "@/lib/types";

/** API call status → display tone. Anything not finished and not missed is still to come. */
export type Tone = "done" | "pending" | "missed";

export function toneOf(status: string): Tone {
  if (status === "completed") return "done";
  if (status === "missed" || status === "dropped" || status === "error") return "missed";
  return "pending";
}

export const TONE_WORD: Record<Tone, string> = {
  done: "Completed",
  pending: "Still to come",
  missed: "Not reached",
};

// ---------- Floor grouping ----------

export interface FloorResident {
  resident_id: string;
  name: string;
  room: string;
  floor: number;
  floorLabel: string;
  status: string;
  tone: Tone;
  attempts: number | null;
}

export interface FloorGroup {
  floor: number;
  label: string;
  residents: FloorResident[];
  done: number;
  pending: number;
  missed: number;
}

/** Floor from the API field, else the leading digit of the room number (M-311 → 3), else null. */
function floorOf(call: TodayCall, index: number): number {
  if (typeof call.floor === "number" && Number.isFinite(call.floor) && call.floor > 0) return call.floor;
  const m = /(\d)/.exec(call.room ?? "");
  if (m) return Math.max(1, Number(m[1]));
  return Math.floor(index / 10) + 1;
}

/**
 * Group today's calls by floor (ascending), residents alphabetically inside a floor.
 * Floor labels come from the API (`floor_label`) when present, else "Floor N".
 */
export function groupByFloor(today: TodayBlock): FloorGroup[] {
  const calls = today.calls ?? [];
  const attempts = new Map<string, number>();
  for (const n of today.not_reached ?? []) attempts.set(n.resident_id, n.attempts);

  const byFloor = new Map<number, { label: string; residents: FloorResident[] }>();
  calls.forEach((call, i) => {
    const floor = floorOf(call, i);
    const label = call.floor_label?.trim() || `Floor ${floor}`;
    if (!byFloor.has(floor)) byFloor.set(floor, { label, residents: [] });
    const tone = toneOf(call.status);
    byFloor.get(floor)!.residents.push({
      resident_id: call.resident_id,
      name: call.name,
      room: call.room,
      floor,
      floorLabel: label,
      status: call.status,
      tone,
      attempts: tone === "missed" ? (attempts.get(call.resident_id) ?? null) : null,
    });
  });

  return [...byFloor.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([floor, { label, residents }]) => {
      residents.sort((a, b) => a.name.localeCompare(b.name) || a.resident_id.localeCompare(b.resident_id));
      return {
        floor,
        label,
        residents,
        done: residents.filter((r) => r.tone === "done").length,
        pending: residents.filter((r) => r.tone === "pending").length,
        missed: residents.filter((r) => r.tone === "missed").length,
      };
    });
}

// ---------- Timeline (hour buckets for the morning round) ----------

export interface TimelineTick {
  key: string;
  tone: Tone;
  /** Position inside the hour bucket, 0–1. */
  pos: number;
  order: number;
  name: string;
  room: string;
}

export interface HourBucket {
  hour: number;
  label: string;
  ticks: TimelineTick[];
  done: number;
  missed: number;
  pending: number;
}

export interface Timeline {
  startHour: number;
  endHour: number;
  buckets: HourBucket[];
  done: number;
  missed: number;
  pending: number;
}

/** 8 → "8 AM", 12 → "12 PM". */
export function hourLabel(hour: number): string {
  const h = ((hour % 24) + 24) % 24;
  if (h === 0) return "12 AM";
  if (h === 12) return "12 PM";
  return h < 12 ? `${h} AM` : `${h - 12} PM`;
}

interface ParsedTime {
  hour: number;
  minute: number;
  second: number;
}

function parseLocalTime(iso: string | null | undefined): ParsedTime | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(iso);
  if (!m) return null;
  return { hour: Number(m[1]), minute: Number(m[2]), second: Number(m[3] ?? 0) };
}

/** "8:00 AM–12:00 PM" for the morning round. */
export function roundLabel(startHour: number, endHour: number): string {
  const fmt = (h: number) => {
    const m = ((h % 24) + 24) % 24;
    if (m === 0) return "12:00 AM";
    if (m === 12) return "12:00 PM";
    return `${m < 12 ? m : m - 12}:00 ${m < 12 ? "AM" : "PM"}`;
  };
  return `${fmt(startHour)}–${fmt(endHour)}`;
}

/**
 * One bucket per hour of the morning round (8:00–12:00 by default, widened if the schedule
 * runs past it). Each call is one tick placed by its scheduled time inside its hour; ticks
 * that would collide are nudged apart so every scheduled call stays visible.
 */
export function buildTimeline(calls: TodayCall[]): Timeline {
  const parsed = calls.map((c) => ({ call: c, time: parseLocalTime(c.scheduled_at) }));
  const hours = parsed.map((p) => p.time?.hour).filter((h): h is number => h != null);
  const startHour = Math.min(8, ...(hours.length ? hours : [8]));
  const endHour = Math.max(12, ...(hours.length ? hours.map((h) => h + 1) : [12]));
  const count = Math.max(1, endHour - startHour);

  const buckets: HourBucket[] = Array.from({ length: count }, (_, i) => {
    const hour = startHour + i;
    return { hour, label: hourLabel(hour), ticks: [], done: 0, missed: 0, pending: 0 };
  });

  for (const { call, time } of parsed) {
    if (!time) continue;
    const idx = Math.min(count - 1, Math.max(0, time.hour - startHour));
    const bucket = buckets[idx]!;
    const tone = toneOf(call.status);
    const frac = (time.minute * 60 + time.second) / 3600;
    bucket.ticks.push({
      key: `${call.resident_id}-${call.scheduled_at}`,
      tone,
      pos: frac,
      order: 0,
      name: call.name,
      room: call.room,
    });
    if (tone === "done") bucket.done += 1;
    else if (tone === "missed") bucket.missed += 1;
    else bucket.pending += 1;
  }

  let order = 0;
  for (const bucket of buckets) {
    bucket.ticks.sort((a, b) => a.pos - b.pos || a.name.localeCompare(b.name));
    const n = bucket.ticks.length;
    if (n > 1) {
      const gap = Math.min(0.04, 0.94 / (n - 1));
      for (let i = 1; i < n; i++) {
        const prev = bucket.ticks[i - 1]!.pos;
        const cur = bucket.ticks[i]!.pos;
        if (cur - prev < gap) bucket.ticks[i]!.pos = prev + gap;
      }
      const last = bucket.ticks[n - 1]!.pos;
      if (last > 0.985) {
        const shift = last - 0.985;
        for (const t of bucket.ticks) t.pos = Math.max(0, t.pos - shift);
      }
    }
    for (const t of bucket.ticks) t.order = order++;
  }

  return {
    startHour,
    endHour,
    buckets,
    done: buckets.reduce((s, b) => s + b.done, 0),
    missed: buckets.reduce((s, b) => s + b.missed, 0),
    pending: buckets.reduce((s, b) => s + b.pending, 0),
  };
}

/** "9 AM — 24 done · 3 not reached · 1 to come" */
export function bucketReadout(b: HourBucket): string {
  return `${b.label} — ${b.done} done · ${b.missed} not reached · ${b.pending} to come`;
}

// ---------- Attention ("Who needs us today") ----------

export const PILL_LABEL: Record<string, string> = {
  not_reached: "Not reached",
  not_feeling_well: "Not feeling well",
  feeling_down: "Feeling down",
  memory_slip: "Memory slip",
  off_routine: "Off routine",
  doing_fine: "Doing fine",
};

const PILL_ORDER = ["not_reached", "not_feeling_well", "feeling_down", "memory_slip", "off_routine"] as const;

export function pillLabel(item: Pick<AttentionItem, "pill" | "pill_label">): string {
  return item.pill_label?.trim() || PILL_LABEL[item.pill] || item.pill;
}

export function isUrgentItem(item: Pick<AttentionItem, "pill" | "urgent">): boolean {
  return item.urgent || item.pill === "not_reached";
}

export type ActionKind = "call_again" | "check_in" | "care_team";

/** Which action a row offers. Not-reached always drives "Call again". */
export function actionKind(item: Pick<AttentionItem, "pill" | "suggested_action">): ActionKind {
  const raw = (item.suggested_action ?? "").toLowerCase();
  if (item.pill === "not_reached" || raw === "call_again" || raw === "call") return "call_again";
  if (raw.includes("care") || raw.includes("flag") || raw.includes("team")) return "care_team";
  if (raw.includes("check")) return "check_in";
  if (item.pill === "not_feeling_well" || item.pill === "feeling_down") return "check_in";
  return "care_team";
}

export const ACTION_LABEL: Record<ActionKind, string> = {
  call_again: "Call again",
  check_in: "Check in",
  care_team: "Tell care team",
};

/**
 * Quiet inline confirmation for the calm action buttons ("Check in", "Tell care team") —
 * local only, nothing is sent. "Call again" no longer confirms inline: it starts the demo
 * call (POST /api/v2/demo/call) and opens the CallToast.
 */
export function confirmationFor(kind: ActionKind): string {
  if (kind === "call_again") return "";
  return "Flagged for the care team";
}

/** Pill counts to show in the section header, from attention_counts (non-zero only). */
export function pillCounts(counts: AttentionCounts | null | undefined): { pill: string; label: string; count: number }[] {
  if (!counts) return [];
  const out: { pill: string; label: string; count: number }[] = [];
  for (const pill of PILL_ORDER) {
    const count = counts[pill];
    if (typeof count === "number" && count > 0) out.push({ pill, label: PILL_LABEL[pill] ?? pill, count });
  }
  return out;
}

/** Directory-style helpers for the rail rows. */
export function placeLabel(r: { room: string; floor?: number | null; floor_label?: string | null }): string {
  const floor = r.floor_label?.trim() || (typeof r.floor === "number" ? `Floor ${r.floor}` : "");
  return [r.room, floor].filter(Boolean).join(" · ");
}

export type RailFilter = "completed" | "pending" | "not_reached";

export interface RailRow {
  resident_id: string;
  name: string;
  room: string;
  floor?: number | null;
  floor_label?: string | null;
  attempts: number | null;
  tone: Tone;
}

/** The rows shown in the right rail for the selected filter, derived from today.calls. */
export function railRows(today: TodayBlock, filter: RailFilter): RailRow[] {
  const calls = today.calls ?? [];
  const notReached: TodayNotReached[] = today.not_reached ?? [];
  const attempts = new Map(notReached.map((n) => [n.resident_id, n.attempts]));
  const rows: RailRow[] = [];
  const wanted: Tone = filter === "completed" ? "done" : filter === "pending" ? "pending" : "missed";
  for (const c of calls) {
    const tone = toneOf(c.status);
    if (tone !== wanted) continue;
    rows.push({
      resident_id: c.resident_id,
      name: c.name,
      room: c.room,
      floor: c.floor ?? null,
      floor_label: c.floor_label ?? null,
      attempts: tone === "missed" ? (attempts.get(c.resident_id) ?? null) : null,
      tone,
    });
  }
  if (filter === "not_reached") {
    rows.sort((a, b) => (b.attempts ?? 0) - (a.attempts ?? 0) || a.name.localeCompare(b.name));
  } else {
    rows.sort((a, b) => a.name.localeCompare(b.name) || a.resident_id.localeCompare(b.resident_id));
  }
  return rows;
}
