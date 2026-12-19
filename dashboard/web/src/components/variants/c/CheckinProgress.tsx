import { useEffect, useState } from "react";
import { useCountUp } from "@/lib/motion";
import { cn } from "@/lib/utils";

/**
 * Middle column of the check-in panel: a slim cobalt progress bar (not a ring), the big
 * mono percentage counting up to completed/scheduled, compact mono stats and a legend.
 * Under reduced motion the bar renders at its final width with no transition and the
 * counter jumps to its final value.
 */
export function CheckinProgress({
  completed,
  scheduled,
  pending,
  notReachedCount,
  reduced,
}: {
  completed: number;
  scheduled: number;
  pending: number;
  notReachedCount: number;
  reduced: boolean;
}) {
  const ratio = scheduled > 0 ? Math.min(1, Math.max(0, completed / scheduled)) : 0;
  const ticked = useCountUp(completed, 700, 0);
  const shown = ticked == null ? completed : Math.round(ticked);
  const pct = scheduled > 0 ? Math.round((Math.min(scheduled, Math.max(0, shown)) / scheduled) * 100) : 0;

  // Start at zero and fill after mount (width transition, ease-out). Reduced motion → final.
  const [fill, setFill] = useState(reduced ? ratio : 0);
  useEffect(() => {
    if (reduced) {
      setFill(ratio);
      return;
    }
    const id = requestAnimationFrame(() => setFill(ratio));
    return () => cancelAnimationFrame(id);
  }, [ratio, reduced]);

  return (
    <div>
      <div className="vc-col-label">
        <p className="vc-eyebrow">Completion</p>
        <span className="vc-card-meta">completed / scheduled</span>
      </div>

      <div className="vc-pct" data-testid="vc-pct" aria-label={`${pct}% of today's calls completed`}>
        <span className="vc-pct-num">{pct}</span>
        <span className="vc-pct-sign">%</span>
      </div>

      <div
        className="vc-bar"
        role="progressbar"
        aria-label="Morning check-in progress"
        aria-valuemin={0}
        aria-valuemax={scheduled}
        aria-valuenow={completed}
      >
        <div
          data-testid="vc-bar-fill"
          className={cn("vc-bar-fill", !reduced && "vc-bar-fill--anim")}
          style={{ width: `${fill * 100}%` }}
        />
      </div>

      <p className="vc-stats" data-testid="vc-stats">
        <b>{completed}</b> of {scheduled} calls completed today{" "}
        <span className="vc-sep">·</span>{" "}
        <span className="vc-stat--slate">{pending} still to come</span>{" "}
        <span className="vc-sep">·</span>{" "}
        <span className="vc-stat--rose">{notReachedCount} not reached</span>
      </p>

      <ul className="vc-legend" aria-label="Today's call outcomes">
        <li className="vc-legend-item" data-testid="vc-legend-done">
          <span aria-hidden="true" className="vc-swatch vc-swatch--done" />
          Completed <b>{completed}</b>
        </li>
        <li className="vc-legend-item" data-testid="vc-legend-pending">
          <span aria-hidden="true" className="vc-swatch vc-swatch--pending" />
          Still to come <b>{pending}</b>
        </li>
        <li className="vc-legend-item" data-testid="vc-legend-missed">
          <span aria-hidden="true" className="vc-swatch vc-swatch--missed" />
          Not reached <b>{notReachedCount}</b>
        </li>
      </ul>
    </div>
  );
}
