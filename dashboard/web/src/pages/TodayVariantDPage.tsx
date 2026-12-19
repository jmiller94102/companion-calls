import { useCallback } from "react";
import { CallSurface } from "@/components/variants/d/CallSurface";
import { ElsewhereD } from "@/components/variants/d/ElsewhereD";
import { CohortNoteD, LiveWeekBandD } from "@/components/variants/d/LiveTodayD";
import { MorningCheckinD } from "@/components/variants/d/MorningCheckinD";
import { TopStripD } from "@/components/variants/d/TopStripD";
import { ValueBandD } from "@/components/variants/d/ValueBandD";
import { useApi } from "@/lib/api";
import { useDemoCall } from "@/lib/demoCall";
import type { AlertsResponse, MissionBoardResponse, PortfolioResponse, TodayBlock } from "@/lib/types";
import type { LiveAlert } from "@/lib/alerts";
import "@/theme.variantD.css";

/**
 * "Quiet Ledger" — the community dashboard home (/today, also reachable as /today-d).
 * A two-minute overview on the neutral Quiet Signal palette: the top strip (greeting, date,
 * live chip, "76 of 100 calls completed today"), a slim one-line value band linking to the
 * Value page, the morning check-in panel (hero 76/100, filter buttons, timeline, By floor,
 * Who needs us today, Not reached rail) and an "Elsewhere this week" strip of five tiles
 * linking to the deeper pages (Alerts, Drifting, Missions, Family updates, Community pulse).
 * Every number comes from the real API; a null block shows a quiet honest empty line.
 *
 * "Call again" on a not-reached resident or a live alert starts the call (POST
 * /api/v2/demo/call). A real call (mode "live" with live.page_url) opens the centered
 * RealCallOverlay hosting the live call page; a simulated call opens the CallToast. When it
 * completes the portfolio reloads so the whole dashboard (hero, counts, floor dots, timeline
 * ticks, Elsewhere tiles) shows the new numbers.
 */
export function TodayVariantDPage() {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  const data = state.status === "ready" ? state.data : null;
  const today = data?.today ?? null;
  // Live mode: the cohort `today` block is null and the portfolio carries `live_today`
  // (today's real calls, not-reached residents, alerts, the week so far). The cohort
  // panels (tick timeline, floor matrix, value band, Elsewhere tiles) stay demo-only.
  const liveToday = data?.live_today ?? null;
  // data_mode says live/sim; the fake-mode fixture can also have today null, and that keeps
  // the honest "not recorded yet" empty state exactly as before.
  const liveMode = data != null && data.today == null && data.data_mode !== "fake";
  // If the payload has no live_today yet, "Who needs us today" still reads GET /api/v2/alerts.
  const needsLiveAlerts = liveMode && !liveToday;
  const liveAlerts = useApi<AlertsResponse>(needsLiveAlerts ? "/api/v2/alerts" : null);
  // The Missions tile reads the same mission-board summary as the Missions desk (active and
  // due-soon counts), not the 16 flat portfolio rows; in live mode the board is null and the
  // tile is not shown anyway.
  const missionBoard = useApi<MissionBoardResponse>(data && !liveMode ? "/api/v2/mission-board" : null);
  const missionSummary =
    missionBoard.state.status === "ready" ? (missionBoard.state.data.mission_board?.summary ?? null) : null;
  const liveAlertRows: LiveAlert[] | null = liveToday
    ? (liveToday.alerts ?? [])
    : needsLiveAlerts && liveAlerts.state.status === "ready"
      ? liveAlerts.state.data.alerts
      : null;
  // The top strip reads a TodayBlock; in live mode it is derived from live_today.
  const liveStripToday: TodayBlock | null = liveToday
    ? {
        date: liveToday.date ?? "",
        as_of: liveToday.as_of ?? "",
        scheduled: liveToday.scheduled,
        completed: liveToday.completed,
        pending: liveToday.pending,
        not_reached_count: liveToday.not_reached?.length ?? 0,
        not_reached: [],
        calls: [],
      }
    : null;
  const openAlertCount = liveAlertRows
    ? liveAlertRows.filter((a) => (a.status ?? "open") !== "closed").length
    : 0;
  const demo = useDemoCall(reload);

  const onCallAgain = useCallback(
    (residentId: string) => {
      demo.start(residentId);
    },
    [demo.start],
  );

  return (
    <div className="variant-d vd-page" data-testid="variant-d">
      <TopStripD
        today={today ?? liveStripToday}
        status={state.status}
        eyebrow={liveMode ? "Live calls · Today" : undefined}
        emptyText={liveMode ? "Today's calls are not in this payload yet." : undefined}
      />
      <div className="vd-wrap">
        {data && liveToday?.week ? (
          <LiveWeekBandD week={liveToday.week} openAlerts={openAlertCount} />
        ) : data && !liveMode ? (
          <ValueBandD value={data.value} />
        ) : null}
        <MorningCheckinD
          state={state}
          reload={reload}
          liveAlerts={liveAlertRows}
          liveToday={liveToday}
          call={{
            onCallAgain,
            callingId: demo.startingId,
            callActive: demo.active,
            callError: demo.error,
          }}
        />
        {data ? (
          liveMode ? (
            <CohortNoteD />
          ) : (
            <ElsewhereD
              alerts={data.alerts}
              drifting={data.drifting}
              missions={data.missions}
              missionSummary={missionSummary}
              family={data.family}
              pulse={data.pulse}
            />
          )
        ) : null}
      </div>
      <CallSurface demo={demo} />
    </div>
  );
}
