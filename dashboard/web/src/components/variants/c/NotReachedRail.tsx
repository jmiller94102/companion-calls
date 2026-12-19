import { Link } from "react-router-dom";
import type { TodayNotReached } from "@/lib/types";
import { cn } from "@/lib/utils";

function attemptsLabel(n: number): string {
  return `${n} ${n === 1 ? "attempt" : "attempts"}`;
}

/**
 * Right-hand "Not reached" rail: a condensed, scrollable list (its own scroll, soft fade at
 * the bottom) so the check-in panel stays one screen tall. Each row links to the resident.
 */
export function NotReachedRail({
  residents,
  count,
}: {
  residents: TodayNotReached[];
  count: number;
}) {
  return (
    <div>
      <div className="vc-rail-head">
        <h3 className="vc-eyebrow">Not reached</h3>
        <span className="vc-rail-count" data-testid="vc-not-reached-count">
          {count} not reached
        </span>
      </div>

      {count === 0 ? (
        <p className="vc-rail-empty" data-testid="vc-not-reached-empty">
          Everyone was reached today.
        </p>
      ) : residents.length === 0 ? (
        <p className="vc-rail-empty">The list of residents not reached is not available yet.</p>
      ) : (
        <ul
          className={cn("vc-rail-list", residents.length > 6 && "vc-rail-list--faded")}
          aria-label="Residents not reached today"
        >
          {residents.map((r) => (
            <li key={r.resident_id}>
              <Link to={`/everyone/${r.resident_id}`} className="vc-rail-row">
                <span className="vc-rail-name">{r.name}</span>
                <span className="vc-rail-attempts">{attemptsLabel(r.attempts)}</span>
                <span className="vc-room-chip">{r.room}</span>
                <span aria-hidden="true" className="vc-rail-status" />
                <span className="sr-only">Not reached</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
