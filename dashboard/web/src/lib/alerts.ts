// Live-alert helpers shared by the Story home, the Alerts page and the Today fallback.
// The live /api/v2/alerts payload carries the excerpt as a list of turns, but older or
// serialized rows can hand it over as a JSON-ish string, so parsing never throws.

import { alertKindLabel, levelLabel } from "./format";

/** An alert row from GET /api/v2/alerts or the story's needs_a_person.items. */
export interface LiveAlert {
  alert_id?: string;
  id?: string;
  resident_id?: string | null;
  resident?: string | null;
  level: string;
  kind: string;
  status?: string | null;
  created_at?: string | null;
  excerpt?: unknown;
  companion_said?: string | null;
}

export function alertIdOf(a: LiveAlert): string {
  return a.alert_id ?? a.id ?? "";
}

const LEVEL_RANK: Record<string, number> = { urgent: 0, same_day: 1, weekly_trend: 2, system: 3 };

/** Stable sort: urgent first, then same day, weekly trend, system; API order kept inside a level. */
export function sortAlertsByLevel<T extends LiveAlert>(alerts: T[]): T[] {
  return alerts
    .map((a, i) => ({ a, i }))
    .sort((x, y) => (LEVEL_RANK[x.a.level] ?? 9) - (LEVEL_RANK[y.a.level] ?? 9) || x.i - y.i)
    .map((x) => x.a);
}

/** Plain words for an alert kind; known kinds are mapped, anything else is humanised. */
export function plainKindLabel(kind: string | null | undefined): string {
  return alertKindLabel(kind ?? "");
}

function pushTexts(out: string[], item: unknown, depth = 0): void {
  if (item == null || depth > 3) return;
  if (typeof item === "string") {
    const s = item.trim();
    if (!s) return;
    // A nested JSON-ish string (e.g. the whole excerpt serialized again).
    if ((s.startsWith("[") || s.startsWith("{")) && depth < 3) {
      const parsed = tryParse(s);
      if (parsed !== undefined) {
        pushTexts(out, parsed, depth + 1);
        return;
      }
    }
    out.push(s);
    return;
  }
  if (Array.isArray(item)) {
    for (const x of item) pushTexts(out, x, depth + 1);
    return;
  }
  if (typeof item === "object") {
    const o = item as Record<string, unknown>;
    if (typeof o.text === "string") pushTexts(out, o.text, depth + 1);
    else if (typeof o.quote === "string") pushTexts(out, o.quote, depth + 1);
  }
}

function tryParse(s: string): unknown {
  try {
    return JSON.parse(s);
  } catch {
    return undefined;
  }
}

/** Pull the quoted turn texts out of an excerpt in any of the shapes the API may send. */
export function excerptTexts(raw: unknown): string[] {
  const out: string[] = [];
  if (typeof raw === "string") {
    const s = raw.trim();
    if (!s) return out;
    const parsed = tryParse(s);
    if (parsed !== undefined) {
      pushTexts(out, parsed);
      return out;
    }
    // A malformed JSON-ish list: rescue the "text": "..." values, else treat as plain text.
    const rescued: string[] = [];
    const re = /"text"\s*:\s*"((?:[^"\\]|\\.)*)"/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(s))) {
      try {
        rescued.push(JSON.parse(`"${m[1]}"`));
      } catch {
        rescued.push(m[1] ?? "");
      }
    }
    if (rescued.length > 0) return rescued.filter(Boolean);
    if (s.startsWith("[") || s.startsWith("{")) return out;
    out.push(s);
    return out;
  }
  pushTexts(out, raw);
  return out;
}

/** The first quoted turn (preferring the resident's own words), or null. */
export function firstQuote(raw: unknown): string | null {
  if (Array.isArray(raw)) {
    const residentLine = raw.find(
      (x) => x && typeof x === "object" && (x as { speaker?: unknown }).speaker === "resident" && typeof (x as { text?: unknown }).text === "string",
    ) as { text: string } | undefined;
    if (residentLine) return residentLine.text.trim() || null;
  }
  const texts = excerptTexts(raw);
  return texts[0] ?? null;
}

/** Cut at a word boundary near `max`; the caller keeps the full text in a title tooltip. */
export function truncateQuote(text: string, max = 160): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max);
  const space = cut.lastIndexOf(" ");
  return `${(space > max * 0.6 ? cut.slice(0, space) : cut).replace(/[,.;:\s]+$/, "")}…`;
}

/** "just now", "12m ago", "3h ago", "2d ago", or the date when older than a week. */
export function relativeTime(iso: string | null | undefined, now: number = Date.now()): string | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  if (d < 7) return `${d}d ago`;
  return null;
}

/** Urgency word for a level: urgent / same day / weekly trend / system. */
export function urgencyLabel(level: string): string {
  return levelLabel(level);
}
