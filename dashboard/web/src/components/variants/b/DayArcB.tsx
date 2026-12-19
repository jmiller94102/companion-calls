import { useEffect, useMemo, useState } from "react";
import { useCountUp, usePrefersReducedMotion } from "@/lib/motion";
import type { TodayBlock } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Minutes since midnight from a naive ISO time ("2026-12-06T10:30:00"), or null. */
function minutesOf(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  if (!m) return null;
  return Number(m[1]) * 60 + Number(m[2]);
}

function hourLabel(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const mm = minutes % 60;
  return `${h}:${String(mm).padStart(2, "0")}`;
}

interface Domain {
  start: number; // minutes since midnight
  end: number;
  hours: number[];
}

/**
 * The morning's time domain, derived only from the API's own times: floor the earliest
 * scheduled call to the hour, ceil the latest scheduled call (or as-of) to the hour, and
 * keep at least a three-hour window so the arc always reads as a morning.
 */
function buildDomain(today: TodayBlock): Domain {
  const times = (today.calls ?? [])
    .map((c) => minutesOf(c.scheduled_at))
    .filter((t): t is number => t != null);
  const asOf = minutesOf(today.as_of);
  if (asOf != null) times.push(asOf);
  if (times.length === 0) {
    return { start: 8 * 60, end: 12 * 60, hours: [480, 540, 600, 660, 720] };
  }
  const start = Math.floor(Math.min(...times) / 60) * 60;
  let end = Math.ceil(Math.max(...times) / 60) * 60;
  if (end - start < 180) end = start + 180;
  const hours: number[] = [];
  for (let h = start; h <= end; h += 60) hours.push(h);
  return { start, end, hours };
}

function LegendChip({
  tone,
  label,
  count,
  testId,
}: {
  tone: "good" | "pending" | "not";
  label: string;
  count: number;
  testId: string;
}) {
  return (
    <li data-testid={testId} className="vb-chip">
      <span aria-hidden="true" className={cn("vb-dot", `vb-dot--${tone}`)} />
      {label} <strong className="vb-num">{count}</strong>
    </li>
  );
}

/**
 * Variant B's morning check-in: a full-width "day arc" across the morning. The thick rounded
 * track fills in terracotta as calls complete (sweeping once on load), tick marks above it show
 * where completed calls fell, a hairline notch marks the as-of time, and a large serif
 * "76 of 100" numeral ticks up above the arc. Numbers come from the API's `today` block only.
 */
export function DayArcB({ today }: { today: TodayBlock }) {
  const reduced = usePrefersReducedMotion();
  const { start, end, hours } = useMemo(() => buildDomain(today), [today]);
  const span = Math.max(1, end - start);

  const scheduled = today.scheduled;
  const completed = today.completed;
  const pending = today.pending;
  const notReached = today.not_reached_count ?? (today.not_reached ?? []).length;
  const ratio = scheduled > 0 ? Math.min(1, Math.max(0, completed / scheduled)) : 0;

  // Counter ticks up to the API's completed count (instant under reduced motion).
  const ticked = useCountUp(completed, 900, 0);
  const shown = ticked == null ? completed : Math.round(ticked);

  // Arc sweeps once from empty to completed/scheduled; instant under reduced motion.
  const [fill, setFill] = useState(reduced ? ratio : 0);
  useEffect(() => {
    if (reduced) {
      setFill(ratio);
      return;
    }
    const id = requestAnimationFrame(() => setFill(ratio));
    return () => cancelAnimationFrame(id);
  }, [ratio, reduced]);

  const completedTicks = (today.calls ?? [])
    .filter((c) => c.status === "completed")
    .map((c) => minutesOf(c.scheduled_at))
    .filter((t): t is number => t != null)
    .map((t) => Math.min(100, Math.max(0, ((t - start) / span) * 100)));

  return (
    <section className="vb-checkin" aria-labelledby="vb-checkin-title">
      <div className="vb-section-head">
        <span id="vb-checkin-title" className="vb-eyebrow">
          Morning check-in
        </span>
        <ul className="vb-legend" aria-label="Today's call outcomes">
          <LegendChip tone="good" label="Completed" count={completed} testId="vb-legend-completed" />
          <LegendChip tone="pending" label="Still to come" count={pending} testId="vb-legend-pending" />
          <LegendChip tone="not" label="Not reached" count={notReached} testId="vb-legend-not-reached" />
        </ul>
      </div>

      <div className="vb-counter-row">
        <p
          data-testid="vb-counter"
          className="vb-counter"
          role="img"
          aria-label={`${completed} of ${scheduled} calls completed today`}
        >
          <span data-testid="vb-count" className="vb-hero-num">
            {shown}
          </span>
          <span className="vb-hero-of">{" "}of {scheduled}</span>
        </p>
        <span className="vb-counter-caption">calls completed so far this morning</span>
      </div>

      <div className="vb-arc-region">
        <div className="vb-ticks" aria-hidden="true">
          {completedTicks.map((pct, i) => (
            <span key={i} data-testid="vb-tick" className="vb-tick" style={{ left: `${pct}%` }} />
          ))}
        </div>
        <div
          data-testid="vb-arc"
          className="vb-arc"
          role="img"
          aria-label={`Day arc: ${completed} of ${scheduled} calls completed between ${hourLabel(start)} and ${hourLabel(end)}`}
        >
          <div
            data-testid="vb-arc-fill"
            className={cn("vb-arc-fill", !reduced && "vb-sweep")}
            style={{ width: `${(reduced ? ratio : fill) * 100}%` }}
          />
        </div>
        <div className="vb-hours" aria-hidden="true">
          {hours.map((h) => (
            <span key={h}>{hourLabel(h)}</span>
          ))}
        </div>
      </div>

      <div className="vb-arc-foot">
        <span>Each mark above the arc is a completed call.</span>
        <span data-testid="vb-pending-note" className="vb-arc-pending">
          <span aria-hidden="true" className="vb-dot vb-dot--pending" />
          <strong>{pending}</strong> still to come
        </span>
      </div>
    </section>
  );
}
