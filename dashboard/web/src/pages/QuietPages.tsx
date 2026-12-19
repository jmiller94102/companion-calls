import { Plus } from "lucide-react";
import { useCallback, useState, type ReactNode } from "react";
import { AlertsD } from "@/components/variants/d/AlertsD";
import { CallSurface } from "@/components/variants/d/CallSurface";
import { LiveAlertsPanelD } from "@/components/variants/d/LiveAlertsD";
import { DriftingD } from "@/components/variants/d/DriftingD";
import { FamilyD } from "@/components/variants/d/FamilyD";
import { MissionsD } from "@/components/variants/d/MissionsD";
import { NoiD } from "@/components/variants/d/NoiD";
import { EmptyLineD } from "@/components/variants/d/PanelCardD";
import { PulseD } from "@/components/variants/d/PulseD";
import { LedgerSection, QuietErrorD, QuietLoadingD, QuietPageD } from "@/components/variants/d/QuietPageD";
import { ValueStripD } from "@/components/variants/d/ValueStripD";
import { useApi } from "@/lib/api";
import { AlertsLogBody } from "@/pages/AlertsPage";
import { useDemoCall } from "@/lib/demoCall";
import { usePrefersReducedMotion } from "@/lib/motion";
import { fmtDate } from "@/lib/format";
import type {
  AlertsBoardResponse,
  AlertsResponse,
  DriftingBoardResponse,
  FamilyBoardResponse,
  MissionBoardResponse,
  PortfolioResponse,
  PulseBoardResponse,
} from "@/lib/types";
import "@/theme.variantD.css";

interface QuietPageMeta {
  eyebrow: string;
  title: string;
  subtitle: string;
  testId: string;
  loadingLabel: string;
  errorTitle: string;
}

/**
 * Shared body for the Quiet Ledger deeper pages: one fetch of /api/v2/portfolio, honest
 * loading and error states (with retry), and the page body rendered once ready. A null
 * block is handled inside the panel itself with its quiet empty line.
 */
function QuietPortfolioPage({
  meta,
  children,
}: {
  meta: QuietPageMeta;
  children: (data: PortfolioResponse, reload: () => void) => ReactNode;
}) {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  return (
    <QuietPageD eyebrow={meta.eyebrow} title={meta.title} subtitle={meta.subtitle} testId={meta.testId} hero>
      {state.status === "loading" ? <QuietLoadingD label={meta.loadingLabel} /> : null}
      {state.status === "error" ? (
        <QuietErrorD title={meta.errorTitle} message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body vd-panels" data-testid={`${meta.testId}-body`}>
          {children(state.data, reload)}
        </div>
      ) : null}
    </QuietPageD>
  );
}

function useReduced() {
  return usePrefersReducedMotion();
}

/**
 * /alerts live body (live/sim mode, where the cohort alerts board is null). Keeps the
 * existing live experience: read the portfolio's live alerts block, else GET /api/v2/alerts,
 * and render the live rows with "Call again" (the same POST /api/v2/demo/call flow as Today
 * opens the RealCallOverlay for a real call or the CallToast for a simulated one).
 */
function QuietAlertsLiveBody({ reduced, reload }: { reduced: boolean; reload: () => void }) {
  const portfolio = useApi<PortfolioResponse>("/api/v2/portfolio");
  const needsLive = portfolio.state.status === "ready" && portfolio.state.data.alerts == null;
  const live = useApi<AlertsResponse>(needsLive ? "/api/v2/alerts" : null);
  const demo = useDemoCall(reload);
  const onCallAgain = useCallback(
    (residentId: string) => {
      demo.start(residentId);
    },
    [demo.start],
  );
  const rows = live.state.status === "ready" ? (live.state.data.alerts ?? []) : null;
  return (
    <>
      {portfolio.state.status === "loading" ? <QuietLoadingD label="Loading alerts…" /> : null}
      {portfolio.state.status === "error" ? (
        <QuietErrorD title="Could not load alerts" message={portfolio.state.error} onRetry={portfolio.reload} />
      ) : null}
      {needsLive && live.state.status === "loading" ? <QuietLoadingD label="Loading alerts…" /> : null}
      {rows != null ? (
        <LiveAlertsPanelD
          alerts={rows}
          index={0}
          reduced={reduced}
          bare
          call={{
            onCallAgain,
            callingId: demo.startingId,
            callActive: demo.active,
            callError: demo.error,
          }}
        />
      ) : null}
      {needsLive && live.state.status === "error" ? (
        <EmptyLineD testId="vd-alerts-empty">No alerts are available from the API yet.</EmptyLineD>
      ) : null}
      <CallSurface demo={demo} />
    </>
  );
}

/**
 * The second half of /alerts: the full log merged from the old "Alerts & flags" page —
 * alerts newest first within urgency with the moment behind each one, then clinician flags
 * with their call evidence. In fake mode it is the pilot household's log (the desk above is
 * the 100-resident community); in live mode the alerts already sit in the panel above, so
 * the section keeps only the clinician flags and their evidence links.
 */
function AlertsLogSection({ live }: { live: boolean }) {
  return (
    <LedgerSection
      id="alerts-log"
      label={live ? "Clinician flags · live calls" : "Pilot household · 4 residents · 60 days"}
      title={live ? "Clinician flags" : "Alerts & flags — full log"}
      lede={
        live
          ? "The alerts above already carry their moment. Clinician flags, with the call evidence behind them, live here. Acknowledge, close and dismiss stay in the existing app."
          : "The pilot household's alerts and clinician flags with the call evidence behind them — the desk above is the 100-resident community. Research prototype, not a diagnosis."
      }
      aside={
        <a href="/needs-a-person" className="vd-inline-link">
          Acknowledge / close in the existing app ↗
        </a>
      }
    >
      <AlertsLogBody flagsOnly={live} />
    </LedgerSection>
  );
}

/**
 * /alerts — the Alerts desk: one alert per cohort exception from GET /api/v2/alerts-board,
 * with the suggested opener and "What happened next" (Acknowledge, Close with a note, Reopen)
 * in place. In live/sim mode the board is null and the live alerts panel is kept instead.
 * Below the desk (or the live panel) sits the full log with the clinician flags — one page,
 * one journey.
 */
export function QuietAlertsPage() {
  const reduced = useReduced();
  const { state, reload } = useApi<AlertsBoardResponse>("/api/v2/alerts-board");
  const board = state.status === "ready" ? state.data.alerts_board : null;
  const liveMode = state.status === "ready" && board == null && state.data.data_mode !== "fake";
  return (
    <QuietPageD
      eyebrow="Raised by the companion · today"
      title="Alerts"
      subtitle="Urgent alerts page a person first; soft concerns wait for a human to look. Record what happened next, here."
      testId="quiet-alerts-page"
      hero
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading alerts…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load alerts" message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" && liveMode ? (
        <div className="vd-qpage-body vd-panels" data-testid="quiet-alerts-page-body">
          <QuietAlertsLiveBody reduced={reduced} reload={reload} />
        </div>
      ) : null}
      {state.status === "ready" && !liveMode ? (
        <div className="vd-qpage-body" data-testid="quiet-alerts-page-body">
          <AlertsD board={board} />
        </div>
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body" data-testid="quiet-alerts-log">
          <AlertsLogSection live={liveMode} />
        </div>
      ) : null}
    </QuietPageD>
  );
}

/**
 * /drifting — the Drifting desk: residents whose talk time moved away from their own usual
 * week, from GET /api/v2/drifting-board, with "What we did about it" (Watching, Checked in,
 * Nothing to worry about, Reopen) in place.
 */
export function QuietDriftingPage() {
  const { state, reload } = useApi<DriftingBoardResponse>("/api/v2/drifting-board");
  const board = state.status === "ready" ? state.data.drifting_board : null;
  return (
    <QuietPageD
      eyebrow="Talk time, gently · this week"
      title="Drifting from their usual"
      subtitle="Residents whose talk time moved away from their own usual week — and what the community did about it."
      testId="quiet-drifting-page"
      hero
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading drifting residents…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load drifting residents" message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body" data-testid="quiet-drifting-page-body">
          <DriftingD board={board} />
        </div>
      ) : null}
    </QuietPageD>
  );
}

/**
 * /missions — the Mission desk: one object per mission from GET /api/v2/mission-board, with
 * the "+ New mission" primary in the page header (it opens the in-page composer).
 */
export function QuietMissionsPage() {
  const { state, reload } = useApi<MissionBoardResponse>("/api/v2/mission-board");
  const [newTick, setNewTick] = useState(0);
  const board = state.status === "ready" ? state.data.mission_board : null;
  const canCreate = state.status === "ready" && board != null;
  return (
    <QuietPageD
      eyebrow="Community follow-ups · this week"
      title="Missions"
      subtitle="Goals the community gives the companion — who each one is for, what came back, and what to do next."
      testId="quiet-missions-page"
      hero
      aside={
        <button
          type="button"
          className="vd-mb-btn vd-mb-btn--primary vd-mb-new"
          data-testid="vd-mb-new"
          onClick={() => setNewTick((t) => t + 1)}
          disabled={!canCreate}
        >
          <Plus aria-hidden="true" size={15} strokeWidth={2.25} /> New mission
        </button>
      }
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading missions…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load missions" message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body" data-testid="quiet-missions-page-body">
          <MissionsD board={state.data.mission_board} newMissionTick={newTick} />
        </div>
      ) : null}
    </QuietPageD>
  );
}

function weekEyebrow(start: string | null | undefined): string {
  return start ? `week of ${fmtDate(start)}` : "this week";
}

/**
 * /pulse — the Pulse desk: one object per feedback topic from GET /api/v2/pulse-board.
 * The workspace holds "What we did about it": write the note, Mark addressed, Reopen.
 */
export function QuietPulsePage() {
  const { state, reload } = useApi<PulseBoardResponse>("/api/v2/pulse-board");
  const board = state.status === "ready" ? state.data.pulse_board : null;
  return (
    <QuietPageD
      eyebrow={`Resident feedback · ${weekEyebrow(board?.week?.start)}`}
      title="Community pulse"
      subtitle="What residents told their companion about events and meals — and what the community did about it."
      testId="quiet-pulse-page"
      hero
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading community pulse…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load community pulse" message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body" data-testid="quiet-pulse-page-body">
          <PulseD board={state.data.pulse_board} />
        </div>
      ) : null}
    </QuietPageD>
  );
}

/**
 * /family — the Family desk: every resident's weekly note from GET /api/v2/family-board.
 * The workspace shows the note as the family will read it with Send / Hold / Restore in place;
 * a held row never renders a note.
 */
export function QuietFamilyPage() {
  const { state, reload } = useApi<FamilyBoardResponse>("/api/v2/family-board");
  const board = state.status === "ready" ? state.data.family_board : null;
  return (
    <QuietPageD
      eyebrow={`Moments, never findings · ${weekEyebrow(board?.week?.start)}`}
      title="Family updates"
      subtitle="The one moment each family will read this week — quiet drafts wait for a person, held notes are not sent."
      testId="quiet-family-page"
      hero
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading family updates…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load family updates" message={state.error} onRetry={reload} />
      ) : null}
      {state.status === "ready" ? (
        <div className="vd-qpage-body" data-testid="quiet-family-page-body">
          <FamilyD board={state.data.family_board} />
        </div>
      ) : null}
    </QuietPageD>
  );
}

/** /value — the full case for keeping the companion: the value strip and the NOI summary. */
export function QuietValuePage() {
  const reduced = useReduced();
  return (
    <QuietPortfolioPage
      meta={{
        eyebrow: "Community · 100 residents · this week",
        title: "Value this week",
        subtitle:
          "What the community gets back this week — minutes in conversation, check-ins, staff time and residents kept.",
        testId: "quiet-value-page",
        loadingLabel: "Loading the value summary…",
        errorTitle: "Could not load the value summary",
      }}
    >
      {(data) => (
        <>
          <ValueStripD value={data.value} />
          <NoiD noi={data.noi} index={1} reduced={reduced} />
        </>
      )}
    </QuietPortfolioPage>
  );
}
