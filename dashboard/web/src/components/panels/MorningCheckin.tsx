import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Card } from "@/components/ui/card";
import type { ApiState } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { usePrefersReducedMotion } from "@/lib/motion";
import type { PortfolioResponse, TodayBlock, TodayNotReached } from "@/lib/types";
import { cn } from "@/lib/utils";

const RING_RADIUS = 84;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS;

/** Ring gauge: signal stroke on a wash track, rounded caps; fills to completed/scheduled. */
function CheckinRing({ completed, scheduled }: { completed: number; scheduled: number }) {
  const reduced = usePrefersReducedMotion();
  const ratio = scheduled > 0 ? Math.min(1, Math.max(0, completed / scheduled)) : 0;
  const pct = Math.round(ratio * 100);
  // Start empty and fill after mount (stroke-dashoffset transition, ease-card 700 ms).
  // Under reduced motion the ring renders at its final value with no transition.
  const [fill, setFill] = useState(reduced ? ratio : 0);
  useEffect(() => {
    if (reduced) {
      setFill(ratio);
      return;
    }
    const id = requestAnimationFrame(() => setFill(ratio));
    return () => cancelAnimationFrame(id);
  }, [ratio, reduced]);

  const offset = RING_CIRCUMFERENCE * (1 - fill);

  return (
    <div className="relative size-[200px] shrink-0 sm:size-[216px]">
      <svg
        viewBox="0 0 200 200"
        role="img"
        aria-label={`${completed} of ${scheduled} calls completed today — ${pct}%`}
        data-testid="checkin-ring"
        className="size-full -rotate-90"
      >
        <circle cx="100" cy="100" r={RING_RADIUS} fill="none" strokeWidth={12} className="stroke-wash" />
        <circle
          cx="100"
          cy="100"
          r={RING_RADIUS}
          fill="none"
          strokeWidth={12}
          strokeLinecap="round"
          data-testid="checkin-ring-fill"
          className={cn("stroke-signal", !reduced && "transition-[stroke-dashoffset] duration-count ease-card")}
          style={{ strokeDasharray: RING_CIRCUMFERENCE, strokeDashoffset: offset }}
        />
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center px-6 text-center">
        <span data-testid="ring-count" className="font-display text-[38px] font-semibold leading-none tracking-[-0.02em] tabular text-ink">
          {completed}/{scheduled}
        </span>
        <span className="mt-1.5 max-w-[120px] text-[12px] font-medium leading-snug text-muted">calls completed today</span>
        <span data-testid="ring-pct" className="mt-1 text-[12px] font-semibold tabular text-signal">
          {pct}%
        </span>
      </div>
    </div>
  );
}

function LegendChip({
  tone,
  label,
  count,
  testId,
}: {
  tone: "good" | "neutral" | "urgent";
  label: string;
  count: number;
  testId: string;
}) {
  return (
    <li
      data-testid={testId}
      className="inline-flex items-center gap-1.5 rounded-full border border-line bg-wash px-3 py-1 text-[12.5px] text-ink2"
    >
      <span
        aria-hidden="true"
        className={cn(
          "size-2 rounded-full",
          tone === "good" && "bg-good",
          tone === "neutral" && "bg-neutral-status",
          tone === "urgent" && "bg-urgent",
        )}
      />
      {label} <span className="font-semibold tabular text-ink">{count}</span>
    </li>
  );
}

function attemptsLabel(n: number): string {
  return `${n} ${n === 1 ? "attempt" : "attempts"}`;
}

function NotReachedRow({ resident }: { resident: TodayNotReached }) {
  const place = [resident.room, resident.wing].filter(Boolean).join(" · ");
  return (
    <li>
      <Link
        to={`/everyone/${resident.resident_id}`}
        className="group flex items-center gap-3 rounded-tile px-2.5 py-2.5 transition-colors duration-micro ease-ui hover:bg-wash focus-visible:bg-wash"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[14.5px] font-medium text-ink">{resident.name}</span>
          <span className="mt-0.5 block text-[12.5px] leading-snug text-muted tabular">
            {place} · {attemptsLabel(resident.attempts)}
          </span>
        </span>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-urgent-line bg-urgent-soft px-2.5 py-0.5 text-[12px] font-medium leading-5 text-urgent">
          <span aria-hidden="true" className="size-1.5 rounded-full bg-urgent" />
          Not reached
        </span>
      </Link>
    </li>
  );
}

function CheckinPanel({ today }: { today: TodayBlock }) {
  const notReached = today.not_reached ?? [];
  const notReachedCount = today.not_reached_count ?? notReached.length;

  return (
    <Card className="animate-card-in p-5 shadow-card sm:p-6 lg:p-7">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 className="font-display text-[22px] font-semibold leading-tight tracking-[-0.01em] text-ink">
          Morning check-in
        </h2>
        <span className="text-[12.5px] text-muted">{fmtDate(today.date, true)}</span>
      </div>

      <div className="mt-5 grid gap-8 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)] lg:gap-10">
        {/* Left — the ring and its legend */}
        <div className="flex flex-col items-center lg:border-r lg:border-line lg:pr-10">
          <CheckinRing completed={today.completed} scheduled={today.scheduled} />
          <ul className="mt-6 flex flex-wrap items-center justify-center gap-2" aria-label="Today's call outcomes">
            <LegendChip tone="good" label="Completed" count={today.completed} testId="legend-completed" />
            <LegendChip tone="neutral" label="Still to come" count={today.pending} testId="legend-pending" />
            <LegendChip tone="urgent" label="Not reached" count={notReachedCount} testId="legend-not-reached" />
          </ul>
        </div>

        {/* Right — the residents who need a person today */}
        <div className="min-w-0">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h3 className="font-display text-[22px] font-semibold leading-tight tracking-[-0.01em] text-ink">
              Not reached
            </h3>
            <span data-testid="not-reached-count" className="text-[13px] text-muted tabular">
              {notReachedCount} not reached
            </span>
          </div>

          {notReachedCount === 0 ? (
            <p data-testid="not-reached-empty" className="mt-4 text-[15px] text-ink2">
              Everyone was reached today.
            </p>
          ) : notReached.length === 0 ? (
            <p className="mt-4 text-[15px] text-ink2">The list of residents not reached is not available yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-line" aria-label="Residents not reached today">
              {notReached.map((r) => (
                <NotReachedRow key={r.resident_id} resident={r} />
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}

/**
 * Morning check-in panel (redesign/03-visual-direction.md §3 step 1): the ring that fills as
 * calls complete beside the residents not reached, each linking to their resident page.
 * Numbers come from the API's `today` block only — never invented.
 */
export function MorningCheckin({ state, reload }: { state: ApiState<PortfolioResponse>; reload: () => void }) {
  if (state.status === "loading") {
    return <LoadingState label="Loading today's check-in…" rows={4} />;
  }
  if (state.status === "error") {
    return <ErrorState title="Could not load today's check-in" message={state.error} onRetry={reload} />;
  }
  const today = state.data.today ?? null;
  if (!today) {
    return (
      <EmptyState
        title="No check-in data for today yet"
        body="Today's call schedule has not been recorded in this data mode. Once the morning round is scheduled, completed calls and anyone not reached will appear here."
      />
    );
  }
  return <CheckinPanel today={today} />;
}
