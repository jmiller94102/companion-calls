import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import type { ApiState } from "@/lib/api";
import { useCountUp, usePrefersReducedMotion } from "@/lib/motion";
import type { AttentionItem, LiveTodayBlock, PortfolioResponse, TodayBlock } from "@/lib/types";
import type { LiveAlert } from "@/lib/alerts";
import { cn } from "@/lib/utils";
import { AttentionD } from "./AttentionD";
import { LiveNeedsPanelD } from "./LiveAlertsD";
import { LiveTodayCallsD } from "./LiveTodayD";
import { FilterRailD } from "./FilterRailD";
import { FloorGridD } from "./FloorGridD";
import { buildTimeline, railRows, roundLabel, type RailFilter } from "./model";
import { TimelineD } from "./TimelineD";

const FILTERS: { key: RailFilter; label: string }[] = [
  { key: "completed", label: "Completed" },
  { key: "pending", label: "Still to come" },
  { key: "not_reached", label: "Not reached" },
];

export interface CallPropsD {
  /** Start the call for this resident (POST /api/v2/demo/call); the page opens the overlay or toast. */
  onCallAgain: (residentId: string) => void;
  callingId: string | null;
  callActive: boolean;
  callError: string | null;
}

function CheckinPanelD({ data, reduced, call }: { data: PortfolioResponse; reduced: boolean; call?: CallPropsD }) {
  const today: TodayBlock = data.today!;
  const [filter, setFilter] = useState<RailFilter>("not_reached");
  const ticked = useCountUp(today.completed, 700, 0);
  const shownCompleted = ticked == null ? today.completed : Math.round(ticked);

  const notReachedCount = today.not_reached_count ?? (today.not_reached ?? []).length;
  const counts: Record<RailFilter, number> = {
    completed: today.completed,
    pending: today.pending,
    not_reached: notReachedCount,
  };

  const rows = useMemo(() => railRows(today, filter), [today, filter]);
  const timeline = useMemo(() => buildTimeline(today.calls ?? []), [today.calls]);

  return (
    <section className="vd-panel" aria-labelledby="vd-panel-title" data-testid="vd-panel">
      <header className="vd-head">
        <div className="vd-title-block">
          <h2 id="vd-panel-title" className="vd-panel-title">
            Morning check-in
          </h2>
          <p className="vd-panel-sub">Morning round {roundLabel(timeline.startHour, timeline.endHour)}</p>
        </div>

        <p className="vd-hero" data-testid="vd-hero" aria-label={`${today.completed} of ${today.scheduled} calls completed today`}>
          <span className="vd-hero-num" data-testid="vd-hero-num">
            {shownCompleted}
          </span>
          <span className="vd-hero-den" data-testid="vd-hero-den">
            /{today.scheduled}
          </span>
          <span className="vd-hero-cap" aria-hidden="true">
            calls completed
          </span>
        </p>

        <div className="vd-filters" role="group" aria-label="Show residents by call status">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              data-testid={`vd-filter-${f.key}`}
              aria-pressed={filter === f.key}
              className={cn("vd-filter", `vd-filter--${f.key}`, filter === f.key && "is-active")}
              onClick={() => setFilter(f.key)}
            >
              <span aria-hidden="true" className={cn("vd-filter-dot", `vd-filter-dot--${f.key}`)} />
              <span>{f.label}</span>{" "}
              <span className="vd-filter-count">{counts[f.key]}</span>
            </button>
          ))}
        </div>
      </header>

      <TimelineD today={today} reduced={reduced} />

      <div className="vd-body">
        <div className="vd-left">
          <FloorGridD today={today} />
        </div>
        <aside className="vd-rail" aria-label="Who needs attention and today's call lists">
          <AttentionD
            items={data.attention}
            counts={data.attention_counts}
            onCallAgain={call ? (item: AttentionItem) => call.onCallAgain(item.resident_id) : undefined}
            callingId={call?.callingId}
            callActive={call?.callActive}
            callError={call?.callError}
          />
          <FilterRailD filter={filter} rows={rows} count={counts[filter]} />
        </aside>
      </div>
    </section>
  );
}

function LoadingPanelD() {
  return (
    <section className="vd-panel vd-state" role="status" aria-live="polite">
      <span className="sr-only">Loading today's check-in…</span>
      <div className="vd-skel-rows" aria-hidden="true">
        <div className="vd-skel" style={{ height: 54, width: "38%" }} />
        <div className="vd-skel" style={{ height: 84, width: "100%" }} />
        {Array.from({ length: 8 }).map((_, i) => (
          <div key={i} className="vd-skel" style={{ height: 30, width: "100%" }} />
        ))}
      </div>
    </section>
  );
}

/**
 * Variant D "Quiet Ledger" morning check-in: the hero 76/100 with three filter buttons,
 * the tick timeline, the floor grid and the rail ("Who needs us today" + the filter list).
 * Every number comes from the API's `today` / `attention` blocks.
 */
export function MorningCheckinD({
  state,
  reload,
  call,
  liveAlerts = null,
  liveToday = null,
}: {
  state: ApiState<PortfolioResponse>;
  reload: () => void;
  call?: CallPropsD;
  /** Live-mode fallback for "Who needs us today" when the portfolio has no call schedule. */
  liveAlerts?: LiveAlert[] | null;
  /** Live mode only: today's real calls from portfolio.live_today. */
  liveToday?: LiveTodayBlock | null;
}) {
  const reduced = usePrefersReducedMotion();

  if (state.status === "loading") return <LoadingPanelD />;

  if (state.status === "error") {
    return (
      <section className="vd-panel vd-state" role="alert">
        <span className="vd-state-icon">
          <AlertCircle aria-hidden="true" size={18} />
        </span>
        <h2 className="vd-state-title">Could not load today's check-in</h2>
        <p className="vd-state-body">{state.error}</p>
        <button type="button" className="vd-retry" onClick={reload}>
          <RefreshCw aria-hidden="true" size={14} />
          Try again
        </button>
      </section>
    );
  }

  if (!state.data.today) {
    if (liveToday) {
      // Live mode: "Who needs us today" (open alerts + not reached) then today's real calls.
      // The cohort check-in (tick timeline, floor matrix, filter rail) is demo-dataset only.
      const alerts = liveAlerts ?? liveToday.alerts ?? [];
      return (
        <>
          <LiveNeedsPanelD alerts={alerts} notReached={liveToday.not_reached ?? []} call={call} />
          <LiveTodayCallsD liveToday={liveToday} />
        </>
      );
    }
    return (
      <>
        {liveAlerts ? <LiveNeedsPanelD alerts={liveAlerts} call={call} /> : null}
        <section className="vd-panel vd-state" data-testid="vd-empty">
          <span className="vd-state-icon">
            <Inbox aria-hidden="true" size={18} />
          </span>
          <h2 className="vd-state-title">No check-in data for today yet</h2>
          <p className="vd-state-body">
            Today's call schedule has not been recorded in this data mode. Once the morning round is scheduled, the
            completion count, the hour-by-hour timeline, the floor-by-floor view and anyone not reached will appear here.
          </p>
        </section>
      </>
    );
  }

  return <CheckinPanelD data={state.data} reduced={reduced} call={call} />;
}
