import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import type { ApiState } from "@/lib/api";
import { usePrefersReducedMotion } from "@/lib/motion";
import type { PortfolioResponse, TodayBlock } from "@/lib/types";
import { CheckinProgress } from "./CheckinProgress";
import { DotMatrix } from "./DotMatrix";
import { NotReachedRail } from "./NotReachedRail";

function CheckinPanelC({ today, reduced }: { today: TodayBlock; reduced: boolean }) {
  const notReached = today.not_reached ?? [];
  const notReachedCount = today.not_reached_count ?? notReached.length;
  const calls = today.calls ?? [];

  return (
    <section className="vc-card" aria-labelledby="vc-checkin-title">
      <header className="vc-card-head">
        <div>
          <p className="vc-eyebrow">Morning check-in</p>
          <h2 id="vc-checkin-title" className="vc-title">
            The community at a glance
          </h2>
        </div>
        <p className="vc-card-meta">1 dot = 1 resident · {calls.length} scheduled today</p>
      </header>

      <div className="vc-grid">
        <div className="vc-col vc-col-matrix">
          <div className="vc-col-label">
            <p className="vc-eyebrow">All residents</p>
            <span className="vc-card-meta">{calls.length} dots</span>
          </div>
          <DotMatrix calls={calls} reduced={reduced} />
        </div>

        <div className="vc-col vc-col-progress">
          <CheckinProgress
            completed={today.completed}
            scheduled={today.scheduled}
            pending={today.pending}
            notReachedCount={notReachedCount}
            reduced={reduced}
          />
        </div>

        <div className="vc-col vc-col-rail">
          <NotReachedRail residents={notReached} count={notReachedCount} />
        </div>
      </div>
    </section>
  );
}

function LoadingCardC() {
  return (
    <section className="vc-card vc-state" role="status" aria-live="polite">
      <span className="sr-only">Loading today's check-in…</span>
      <div className="vc-skel-grid" style={{ width: "100%" }} aria-hidden="true">
        <div className="vc-skel" style={{ height: 228 }} />
        <div className="flex flex-col gap-3">
          <div className="vc-skel" style={{ height: 12, width: 90 }} />
          <div className="vc-skel" style={{ height: 58, width: 180 }} />
          <div className="vc-skel" style={{ height: 10, width: "100%" }} />
          <div className="vc-skel" style={{ height: 12, width: "72%" }} />
        </div>
        <div className="flex flex-col gap-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="vc-skel" style={{ height: 30 }} />
          ))}
        </div>
      </div>
    </section>
  );
}

/**
 * Variant C morning check-in: the 100-dot matrix, the slim cobalt progress bar and the
 * scrollable "Not reached" rail. Numbers come from the API's `today` block only.
 */
export function MorningCheckinC({
  state,
  reload,
}: {
  state: ApiState<PortfolioResponse>;
  reload: () => void;
}) {
  const reduced = usePrefersReducedMotion();

  if (state.status === "loading") return <LoadingCardC />;

  if (state.status === "error") {
    return (
      <section className="vc-card vc-state" role="alert">
        <span className="vc-state-icon vc-state-icon--error">
          <AlertCircle aria-hidden="true" size={18} />
        </span>
        <h2 className="vc-state-title">Could not load today's check-in</h2>
        <p className="vc-state-body">{state.error}</p>
        <button type="button" className="vc-btn" onClick={reload}>
          <RefreshCw aria-hidden="true" size={14} />
          Try again
        </button>
      </section>
    );
  }

  const today = state.data.today ?? null;
  if (!today) {
    return (
      <section className="vc-card vc-state" data-testid="vc-empty">
        <span className="vc-state-icon">
          <Inbox aria-hidden="true" size={18} />
        </span>
        <h2 className="vc-state-title">No check-in data for today yet</h2>
        <p className="vc-state-body">
          Today's call schedule has not been recorded in this data mode. Once the morning round is scheduled, the
          community matrix, completed calls and anyone not reached will appear here.
        </p>
      </section>
    );
  }

  return <CheckinPanelC today={today} reduced={reduced} />;
}
