import { useState } from "react";
import { Link } from "react-router-dom";
import { usePrefersReducedMotion } from "@/lib/motion";
import type { TodayNotReached } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Tiles shown before the expander: enough to start the round, never a wall of rows. */
const VISIBLE_CAP = 6;

function attemptsLabel(n: number): string {
  return `${n} ${n === 1 ? "attempt" : "attempts"}`;
}

/**
 * Variant B's "who needs us today": the residents not reached as compact two-column tiles
 * (serif room badge, name, attempts), capped at six with a "Show all" expander, beside a short
 * editorial side note. Tiles rise in gently with a 40 ms stagger (max 6); instant when reduced.
 */
export function NotReachedTilesB({
  residents,
  count,
}: {
  residents: TodayNotReached[];
  count: number;
}) {
  const reduced = usePrefersReducedMotion();
  const [expanded, setExpanded] = useState(false);
  const list = residents ?? [];
  const visible = expanded ? list : list.slice(0, VISIBLE_CAP);

  // Side note is computed from the API's own rows: how many needed the most attempts.
  const maxAttempts = list.reduce((m, r) => Math.max(m, r.attempts ?? 0), 0);
  const withMost = maxAttempts >= 2 ? list.filter((r) => r.attempts === maxAttempts).length : 0;

  return (
    <section className="vb-not-reached" aria-labelledby="vb-nr-title">
      <div className="vb-nr-head">
        <div>
          <span className="vb-eyebrow vb-eyebrow--not">Not reached</span>
          <div className="vb-nr-title">
            <h2 id="vb-nr-title" className="vb-h2">
              Who needs us today
            </h2>
            <span data-testid="vb-not-reached-count" className="vb-nr-count vb-num">
              {count} not reached
            </span>
          </div>
        </div>
        <p data-testid="vb-side-note" className="vb-note">
          <strong className="vb-num">{count}</strong> not reached
          {withMost > 0 ? (
            <>
              {" · "}
              <strong className="vb-num">{withMost}</strong> with {maxAttempts} attempts
            </>
          ) : null}
        </p>
      </div>

      {count === 0 ? (
        <p data-testid="vb-nr-empty" className="vb-nr-empty">
          Everyone was reached today.
        </p>
      ) : list.length === 0 ? (
        <p className="vb-nr-empty">The list of residents not reached is not available yet.</p>
      ) : (
        <>
          <ul className="vb-tiles" aria-label="Residents not reached today">
            {visible.map((r, i) => (
              <li key={r.resident_id}>
                <Link
                  to={`/everyone/${r.resident_id}`}
                  data-testid="vb-tile"
                  className={cn("vb-tile", !reduced && "vb-rise")}
                  style={reduced ? undefined : { animationDelay: `${Math.min(i, VISIBLE_CAP - 1) * 40}ms` }}
                >
                  <span className="vb-room">{r.room}</span>
                  <span className="vb-tile-body">
                    <span className="vb-tile-name">{r.name}</span>
                    <span className="vb-tile-meta">
                      <span aria-hidden="true" className="vb-dot vb-dot--not" />
                      {attemptsLabel(r.attempts)}
                      {r.wing ? <span> · {r.wing}</span> : null}
                    </span>
                  </span>
                  <span aria-hidden="true" className="vb-tile-arrow">
                    →
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          {list.length > VISIBLE_CAP ? (
            <button
              type="button"
              className="vb-expander"
              aria-expanded={expanded}
              onClick={() => setExpanded((v) => !v)}
            >
              {expanded ? "Show fewer" : "Show all"}
              <span className="vb-expander-count vb-num">{expanded ? VISIBLE_CAP : list.length}</span>
            </button>
          ) : null}
        </>
      )}
    </section>
  );
}
