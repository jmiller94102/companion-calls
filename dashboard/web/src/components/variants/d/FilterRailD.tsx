import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";
import { placeLabel, type RailFilter, type RailRow } from "./model";
import { ScrollWellD } from "./ScrollWellD";

const TITLES: Record<RailFilter, string> = {
  completed: "Completed",
  pending: "Still to come",
  not_reached: "Not reached",
};

const EMPTY: Record<RailFilter, string> = {
  completed: "No calls have been completed yet today.",
  pending: "Nothing left to call today.",
  not_reached: "Everyone was reached today.",
};

function attemptsLabel(n: number): string {
  return `${n} ${n === 1 ? "attempt" : "attempts"}`;
}

/**
 * The right-rail list for the selected filter button: Completed / Still to come / Not
 * reached. It is its own shaded well (distinct from "Who needs us today" above it): rows
 * scroll inside with a thin scrollbar, and a fade appears at the bottom edge when there is
 * more below and at the top edge when there is more above. Switching filters cross-fades
 * the list.
 */
export function FilterRailD({
  filter,
  rows,
  count,
}: {
  filter: RailFilter;
  rows: RailRow[];
  count: number;
}) {
  return (
    <section className="vd-filterlist" aria-labelledby="vd-fl-title" data-testid="vd-filterlist" data-filter={filter}>
      <div className="vd-fl-head">
        <h3 id="vd-fl-title" className="vd-fl-title">
          <span aria-hidden="true" className={cn("vd-fl-dot", `vd-fl-dot--${filter}`)} />
          {TITLES[filter]}
        </h3>
        <span className="vd-fl-count" data-testid="vd-fl-count">
          {count} {count === 1 ? "resident" : "residents"}
        </span>
      </div>

      {count === 0 ? (
        <p className="vd-rail-empty" data-testid="vd-fl-empty">
          {EMPTY[filter]}
        </p>
      ) : rows.length === 0 ? (
        <p className="vd-rail-empty">The list for this filter is not available yet.</p>
      ) : (
        <ScrollWellD
          className="vd-fl-scroll"
          bodyClassName="vd-fl-scroll-body"
          bodyTestId="vd-fl-scroll"
          fadePrefix="vd-fl-fade"
          resetKey={`${filter}:${rows.length}`}
        >
          <ul key={filter} className="vd-fl-list vd-fl-list--in" aria-label={`${TITLES[filter]} residents today`} data-testid="vd-fl-list">
            {rows.map((r) => (
              <li key={r.resident_id}>
                <Link to={`/everyone/${r.resident_id}`} className="vd-fl-row" data-testid="vd-fl-row" data-status={r.tone}>
                  <span aria-hidden="true" className={cn("vd-fl-status", `vd-fl-status--${r.tone}`)} />
                  <span className="vd-fl-name">{r.name}</span>
                  <span className="vd-fl-meta">{placeLabel(r)}</span>
                  {r.tone === "missed" && r.attempts != null ? (
                    <span className="vd-fl-attempts">{attemptsLabel(r.attempts)}</span>
                  ) : null}
                  <span className="sr-only">, {TITLES[filter]}</span>
                </Link>
              </li>
            ))}
          </ul>
        </ScrollWellD>
      )}
    </section>
  );
}
