import { GrowBar } from "@/components/motion/Motion";
import { fmtDate, fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

// Conversation rhythm (01-personas §10.1): one row per day, newest on top, over a fixed
// time-of-day axis. Each call is a rounded bar whose length is its duration, coloured by state:
// Answered (ink), Short (muted grey), Missed (wash outline), Flagged (vermilion — the one accent).

export const SHORT_CALL_SECONDS = 240; // under 4 minutes counts as a short call
export const FLAG_NOTE = "raised an alert or was marked for a person by the judge";

export type RhythmState = "answered" | "short" | "missed" | "flagged";

export interface RhythmCall {
  call_id: string;
  scheduled_at: string;
  status: string;
  duration_s: number | null;
  minutes: number | null;
}

export function callState(call: { status: string; duration_s: number | null }, flagged: boolean): RhythmState {
  if (call.status !== "completed") return "missed";
  if (flagged) return "flagged";
  if (call.duration_s != null && call.duration_s < SHORT_CALL_SECONDS) return "short";
  return "answered";
}

export const STATE_LABEL: Record<RhythmState, string> = {
  answered: "Answered",
  short: "Short",
  missed: "Missed",
  flagged: "Flagged",
};

const STATE_SWATCH: Record<RhythmState, string> = {
  answered: "bg-signal",
  short: "bg-chart-2",
  missed: "bg-sunken",
  flagged: "bg-urgent",
};

const STATE_BAR: Record<RhythmState, string> = {
  answered: "bg-signal",
  short: "bg-chart-2",
  missed: "bg-sunken",
  flagged: "bg-urgent",
};

const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function dayOf(iso: string): string {
  return iso.slice(0, 10);
}

function addDays(day: string, delta: number): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + delta)).toISOString().slice(0, 10);
}

function weekday(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return DAY_NAMES[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
}

function minutesOfDay(iso: string): number {
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? Number(m[1]) * 60 + Number(m[2]) : 0;
}

function hourLabel(min: number): string {
  const h = Math.floor(min / 60) % 24;
  const mm = Math.round(min % 60);
  return `${String(h).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
}

export function flaggedCallIds(detail: {
  alerts?: { call_id: string | null }[];
  judge_scores?: { call_id: string; risk_level: string | null; needs_human: boolean }[];
}): Set<string> {
  const ids = new Set<string>();
  for (const a of detail.alerts ?? []) if (a.call_id) ids.add(a.call_id);
  for (const j of detail.judge_scores ?? []) {
    if (j.needs_human || (j.risk_level && j.risk_level !== "none")) ids.add(j.call_id);
  }
  return ids;
}

function windowEnd(calls: RhythmCall[], asOf: string | null | undefined): string {
  const list = calls ?? [];
  const dates = list.map((c) => dayOf(c.scheduled_at)).sort();
  const latest = dates[dates.length - 1];
  const fromAsOf = asOf ? dayOf(asOf) : null;
  return fromAsOf ?? latest ?? new Date().toISOString().slice(0, 10);
}

interface DayRow {
  day: string;
  calls: { call: RhythmCall; state: RhythmState }[];
}

function buildRows(calls: RhythmCall[], flagged: Set<string>, end: string, days: number): DayRow[] {
  const byDay = new Map<string, { call: RhythmCall; state: RhythmState }[]>();
  for (const c of calls) {
    const key = dayOf(c.scheduled_at);
    const state = callState(c, flagged.has(c.call_id));
    const list = byDay.get(key) ?? [];
    list.push({ call: c, state });
    byDay.set(key, list);
  }
  const rows: DayRow[] = [];
  for (let i = 0; i < days; i++) {
    const day = addDays(end, -i); // newest on top
    const list = (byDay.get(day) ?? []).sort((a, b) => a.call.scheduled_at.localeCompare(b.call.scheduled_at));
    rows.push({ day, calls: list });
  }
  return rows;
}

function rowSummary(list: { call: RhythmCall; state: RhythmState }[]): string {
  return list
    .map(({ call, state }) =>
      state === "missed" ? "missed" : state === "flagged" ? `flagged · ${fmtNum(call.minutes, 1)} min` : `${fmtNum(call.minutes, 1)} min`,
    )
    .join(" · ");
}

function barTitle(row: DayRow, item: { call: RhythmCall; state: RhythmState }): string {
  const t = hourLabel(minutesOfDay(item.call.scheduled_at));
  if (item.state === "missed") return `${fmtDate(row.day, true)} ${t} UTC · Missed (no answered call)`;
  const mins = fmtNum(item.call.minutes, 1);
  const note = item.state === "flagged" ? ` · Flagged: ${FLAG_NOTE}` : item.state === "short" ? " · Short (under 4 min)" : "";
  return `${fmtDate(row.day, true)} ${t} UTC · ${STATE_LABEL[item.state]} · ${mins} min${note}`;
}

/** The 14-day panel on the Resident view. */
export function RhythmTimeline({
  calls,
  flagged,
  asOf,
  days = 14,
}: {
  calls: RhythmCall[];
  flagged: Set<string>;
  asOf?: string | null;
  days?: number;
}) {
  const end = windowEnd(calls, asOf);
  const rows = buildRows(calls, flagged, end, days);
  const shown = rows.flatMap((r) => r.calls);

  const mins = shown.map((x) => minutesOfDay(x.call.scheduled_at));
  const ends = shown.map(
    (x) => minutesOfDay(x.call.scheduled_at) + (x.call.duration_s != null ? Math.ceil(x.call.duration_s / 60) : 5),
  );
  const asOfMin = asOf ? minutesOfDay(asOf) : null;
  let startMin = Math.floor(Math.min(...mins, asOfMin ?? 24 * 60) / 60) * 60;
  let endMin = Math.ceil(Math.max(...ends, asOfMin ?? 0) / 60) * 60;
  if (!Number.isFinite(startMin) || !Number.isFinite(endMin)) {
    startMin = 17 * 60;
    endMin = 20 * 60;
  }
  if (endMin - startMin < 120) endMin = startMin + 120;
  const span = endMin - startMin;
  const pct = (m: number) => Math.max(0, Math.min(100, ((m - startMin) / span) * 100));

  const tickStep = span <= 240 ? 60 : 120;
  const ticks: number[] = [];
  for (let t = startMin; t <= endMin; t += tickStep) ticks.push(t);

  const counts: Record<RhythmState, number> = { answered: 0, short: 0, missed: 0, flagged: 0 };
  for (const x of shown) counts[x.state] += 1;

  return (
    <div>
      <div className="grid grid-cols-[86px_1fr_92px] gap-x-3 sm:grid-cols-[104px_1fr_108px]">
        {/* header: hour ticks */}
        <span aria-hidden="true" />
        <div className="relative h-5" aria-hidden="true">
          {ticks.map((t) => (
            <span
              key={t}
              className={cn(
                "absolute top-0 text-[11px] text-muted tabular",
                t === endMin ? "-translate-x-full" : t === startMin ? "" : "-translate-x-1/2",
              )}
              style={{ left: `${pct(t)}%` }}
            >
              {hourLabel(t)}
            </span>
          ))}
        </div>
        <span className="text-right text-[11px] text-muted" aria-hidden="true">
          UTC
        </span>

        {rows.map((row, rowIndex) => (
          <div key={row.day} className="contents">
            <span className="flex items-center py-1 text-[12.5px] text-ink2">
              <span className="w-8 shrink-0 text-muted">{weekday(row.day)}</span>
              <span className="tabular">{fmtDate(row.day)}</span>
            </span>
            <div className="relative flex h-7 items-center">
              <div className="absolute inset-x-0 h-3 rounded-full bg-wash/70" aria-hidden="true" />
              {asOfMin != null && asOfMin >= startMin && asOfMin <= endMin ? (
                <div
                  aria-hidden="true"
                  className="absolute top-0 h-7 w-px bg-ink/45"
                  style={{ left: `${pct(asOfMin)}%` }}
                />
              ) : null}
              {row.calls.map(({ call, state }, callIndex) => {
                const start = minutesOfDay(call.scheduled_at);
                const durMin = state === "missed" ? 0 : (call.duration_s ?? 0) / 60;
                const width = state === "missed" ? Math.max(2.2, (8 / span) * 100) : Math.max(1.6, (durMin / span) * 100);
                return (
                  <GrowBar
                    key={call.call_id}
                    role="img"
                    aria-label={barTitle(row, { call, state })}
                    title={barTitle(row, { call, state })}
                    className={cn("absolute h-3.5 rounded-full", STATE_BAR[state])}
                    style={{ left: `${pct(start)}%` }}
                    pct={width}
                    index={rowIndex + callIndex}
                  />
                );
              })}
            </div>
            <span className="truncate text-right text-[11.5px] text-muted tabular">
              {row.calls.length > 0 ? rowSummary(row.calls) : "no call"}
            </span>
          </div>
        ))}
      </div>

      <ul className="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-[12.5px] text-ink2">
        {(
          [
            ["answered", "Answered — completed, 4 minutes or more"],
            ["short", "Short — completed, under 4 minutes"],
            ["missed", "Missed — no answered call"],
            ["flagged", `Flagged — ${FLAG_NOTE}`],
          ] as [RhythmState, string][]
        ).map(([state, text]) => (
          <li key={state} className="flex items-center gap-1.5">
            <span aria-hidden="true" className={cn("inline-block h-3 w-4 shrink-0 rounded-full", STATE_SWATCH[state])} />
            <span>
              {text} <span className="font-semibold text-ink tabular">{counts[state]}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[12px] text-muted">
        Bar length is the call duration on a fixed time-of-day axis. The vertical line marks the latest scheduled
        call{asOf ? ` (as of ${fmtDate(asOf, true)}, ${hourLabel(minutesOfDay(asOf))} UTC)` : ""} — not the wall
        clock.
      </p>
    </div>
  );
}

/** The tiny 7-day strip on resident cards. */
export function MiniRhythm({
  calls,
  flagged,
  asOf,
  days = 7,
}: {
  calls: RhythmCall[];
  flagged: Set<string>;
  asOf?: string | null;
  days?: number;
}) {
  const end = windowEnd(calls, asOf);
  const rows = buildRows(calls, flagged, end, days).reverse(); // oldest → newest, left to right
  const priority: RhythmState[] = ["flagged", "missed", "short", "answered"];
  const summary = rows
    .map((r) => {
      const states = r.calls.map((c) => c.state);
      const top = priority.find((p) => states.includes(p));
      return top ? STATE_LABEL[top] : "no call";
    })
    .join(", ");
  return (
    <span
      role="img"
      aria-label={`Last ${days} days: ${summary}`}
      title={`Last ${days} days: ${summary}`}
      className="inline-flex items-center gap-[3px]"
    >
      {rows.map((r) => {
        const states = r.calls.map((c) => c.state);
        const top = priority.find((p) => states.includes(p));
        return (
          <span
            key={r.day}
            aria-hidden="true"
            className={cn("block h-4 w-2 rounded-[3px]", top ? STATE_SWATCH[top] : "bg-sunken/70")}
          />
        );
      })}
    </span>
  );
}
