import { ArrowRight, BellRing, Loader, PhoneCall, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Rise } from "@/components/motion/Motion";
import {
  alertIdOf,
  firstQuote,
  plainKindLabel,
  relativeTime,
  sortAlertsByLevel,
  truncateQuote,
  urgencyLabel,
  type LiveAlert,
} from "@/lib/alerts";
import { alertStatusLabel, fmtDateTime, fmtInt } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { LiveTodayNotReached } from "@/lib/types";
import type { CallPropsD } from "./MorningCheckinD";
import { EmptyLineD, PanelCardD } from "./PanelCardD";

const LEVEL_CHIP: Record<string, string> = {
  urgent: "vd-status-chip--urgent",
  same_day: "vd-status-chip--drift",
  weekly_trend: "vd-status-chip--neutral",
  system: "vd-status-chip--neutral",
};

/**
 * One live alert row, shared by the Story home, the Alerts page and the Today fallback:
 * urgency chip, plain kind title, resident · relative time, the quoted excerpt (truncated,
 * full text on hover) and an "Open" link to the alert in the full log.
 */
export function LiveAlertRowD({
  alert,
  index,
  testId = "vd-live-alert-row",
  quoteMax = 160,
  call,
}: {
  alert: LiveAlert;
  index: number;
  testId?: string;
  quoteMax?: number;
  /** When given, an open alert for a known resident offers "Call again" (the same demo-call flow as Today). */
  call?: Pick<CallPropsD, "onCallAgain" | "callingId" | "callActive">;
}) {
  const id = alertIdOf(alert);
  const closed = alert.status === "closed";
  const urgent = alert.level === "urgent" && !closed;
  const quote = firstQuote(alert.excerpt);
  const shown = quote ? truncateQuote(quote, quoteMax) : null;
  const who = alert.resident?.trim() || "Resident";
  const rel = relativeTime(alert.created_at);
  return (
    <Rise
      as="li"
      id={id}
      index={index}
      className={cn("vd-alert vd-live-alert", urgent && "vd-live-alert--urgent")}
      data-testid={testId}
      data-level={alert.level}
      data-alert-id={id}
    >
      <div className="vd-alert-top">
        <span
          className={cn("vd-status-chip", LEVEL_CHIP[alert.level] ?? "vd-status-chip--neutral")}
          data-testid="vd-live-alert-level"
        >
          {urgent ? <BellRing aria-hidden="true" size={11} strokeWidth={2.25} /> : null}
          {urgencyLabel(alert.level)}
        </span>
        <span className="vd-alert-title" data-testid="vd-live-alert-kind">
          {plainKindLabel(alert.kind)}
        </span>
        <span className="vd-alert-who">
          {alert.resident_id ? (
            <Link to={`/residents/${alert.resident_id}`} className="vd-alert-who-link">
              {who}
            </Link>
          ) : (
            who
          )}
          {rel ? (
            <>
              {" · "}
              <time dateTime={alert.created_at ?? undefined} title={fmtDateTime(alert.created_at)}>
                {rel}
              </time>
            </>
          ) : null}
        </span>
        {alert.status && alert.status !== "open" ? (
          <span className="vd-alert-owner" data-testid="vd-live-alert-status">
            {alertStatusLabel(alert.status)}
          </span>
        ) : null}
        <div className="vd-live-actions">
          {alert.resident_id && !closed && call?.onCallAgain ? (
            <CallAgainButton
              residentId={alert.resident_id}
              call={call}
              testId="vd-live-call-again"
              ariaLabel={`Call ${who} again`}
            />
          ) : null}
          {id ? (
            <Link
              to={`/alerts#${encodeURIComponent(id)}`}
              className="vd-live-open"
              data-testid="vd-live-alert-open"
              aria-label={`Open ${plainKindLabel(alert.kind)} alert for ${who}`}
            >
              Open
              <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
            </Link>
          ) : null}
        </div>
      </div>
      {shown ? (
        <p className="vd-live-quote" data-testid="vd-live-alert-quote" title={quote ?? undefined}>
          &ldquo;{shown}&rdquo;
        </p>
      ) : null}
    </Rise>
  );
}

/** "Call again" on a live alert / not-reached row: POST /api/v2/demo/call through the page's shared call flow. */
function CallAgainButton({
  residentId,
  call,
  testId,
  ariaLabel,
}: {
  residentId: string;
  call: Pick<CallPropsD, "onCallAgain" | "callingId" | "callActive">;
  testId: string;
  ariaLabel: string;
}) {
  const calling = call.callingId === residentId;
  const busy = calling || call.callActive;
  return (
    <button
      type="button"
      className="vd-action vd-action--primary vd-live-call-again"
      data-testid={testId}
      data-calling={calling ? "true" : undefined}
      aria-busy={calling || undefined}
      aria-label={ariaLabel}
      disabled={busy}
      onClick={() => call.onCallAgain(residentId)}
    >
      {calling ? (
        <Loader aria-hidden="true" className="vd-action-spin" size={12} strokeWidth={2.5} />
      ) : (
        <PhoneCall aria-hidden="true" size={12} strokeWidth={2.5} />
      )}
      {calling ? "Calling…" : "Call again"}
    </button>
  );
}

function LevelWell({
  title,
  alerts,
  urgent = false,
  testId,
  startIndex = 0,
  call,
}: {
  title: string;
  alerts: LiveAlert[];
  urgent?: boolean;
  testId: string;
  startIndex?: number;
  call?: Pick<CallPropsD, "onCallAgain" | "callingId" | "callActive">;
}) {
  if (alerts.length === 0) return null;
  return (
    <div className={cn("vd-well", urgent && "vd-well--urgent")} data-testid={testId}>
      <div className="vd-well-head">
        <h3 className={cn("vd-well-title", urgent && "vd-well-title--urgent")}>{title}</h3>
        <span className="vd-well-count">
          {alerts.length} {alerts.length === 1 ? "alert" : "alerts"}
        </span>
      </div>
      <ul className="vd-alert-list">
        {alerts.map((a, i) => (
          <LiveAlertRowD key={alertIdOf(a) || `${a.kind}-${i}`} alert={a} index={startIndex + i} call={call} />
        ))}
      </ul>
    </div>
  );
}

/** Counts chips shared by the live Alerts panel and the Today fallback. */
export function LiveAlertCounts({ alerts }: { alerts: LiveAlert[] }) {
  const urgent = alerts.filter((a) => a.level === "urgent" && a.status !== "closed").length;
  const sameDay = alerts.filter((a) => a.level === "same_day" && a.status !== "closed").length;
  return (
    <span className="vd-counts" data-testid="vd-alerts-counts">
      <span className={cn("vd-count-chip", urgent > 0 && "vd-count-chip--urgent")}>
        <b>{urgent}</b> urgent
      </span>
      <span className="vd-count-chip">
        <b>{sameDay}</b> same day
      </span>
    </span>
  );
}

/**
 * The live Alerts panel (Quiet Ledger style, same anatomy as the cohort Alerts panel):
 * urgent first in a vermilion-tinted well, then same-day, then trends & system.
 */
export function LiveAlertsPanelD({
  alerts,
  index,
  reduced,
  bare = false,
  call,
}: {
  alerts: LiveAlert[];
  index: number;
  reduced: boolean;
  bare?: boolean;
  /** Call-again wiring (POST /api/v2/demo/call) for the live rows. */
  call?: CallPropsD;
}) {
  const sorted = sortAlertsByLevel(alerts);
  const urgent = sorted.filter((a) => a.level === "urgent");
  const sameDay = sorted.filter((a) => a.level === "same_day");
  const other = sorted.filter((a) => a.level !== "urgent" && a.level !== "same_day");
  return (
    <PanelCardD
      id="vd-alerts"
      eyebrow="Raised by the companion"
      title="Alerts"
      note="Urgent alerts page a person first; same-day concerns wait for a person to look."
      index={index}
      reduced={reduced}
      bare={bare}
      aside={<LiveAlertCounts alerts={alerts} />}
    >
      {call?.callError ? (
        <p className="vd-call-error vd-att-error" role="alert" data-testid="vd-live-call-error">
          {call.callError}
        </p>
      ) : null}
      {sorted.length === 0 ? (
        <EmptyLineD testId="vd-alerts-empty">
          <ShieldCheck aria-hidden="true" size={15} strokeWidth={2} className="vd-empty-icon" />
          Nobody needs you right now.
        </EmptyLineD>
      ) : (
        <div className="vd-alerts-stack">
          <LevelWell title="Urgent" alerts={urgent} urgent testId="vd-alerts-urgent" call={call} />
          <LevelWell title="Same day" alerts={sameDay} testId="vd-alerts-sameday" startIndex={urgent.length} call={call} />
          <LevelWell
            title="Trends & system"
            alerts={other}
            testId="vd-alerts-other"
            startIndex={urgent.length + sameDay.length}
            call={call}
          />
        </div>
      )}
    </PanelCardD>
  );
}

/**
 * "Needs attention today" fallback for the live Today page (where there is no call schedule):
 * the same live alert rows, in the same row anatomy as the Alerts page.
 */
export function LiveNeedsPanelD({
  alerts,
  notReached = [],
  call,
}: {
  alerts: LiveAlert[];
  /** Residents today's call did not reach (from live_today.not_reached). */
  notReached?: LiveTodayNotReached[];
  /** Call-again wiring (POST /api/v2/demo/call) for the live alert and not-reached rows. */
  call?: CallPropsD;
}) {
  const sorted = sortAlertsByLevel(alerts);
  const none = sorted.length === 0 && notReached.length === 0;
  return (
    <section className="vd-panel vd-live-needs" aria-labelledby="vd-live-needs-title" data-testid="vd-live-needs">
      <header className="vd-head">
        <div className="vd-title-block">
          <h2 id="vd-live-needs-title" className="vd-panel-title">
            Needs attention today
          </h2>
          <p className="vd-panel-sub">Open alerts raised by the companion and anyone today&apos;s call did not reach.</p>
        </div>
        <span className="vd-counts">
          <LiveAlertCounts alerts={alerts} />
          {notReached.length > 0 ? (
            <span className="vd-count-chip vd-count-chip--urgent" data-testid="vd-live-not-reached-count">
              <b>{notReached.length}</b> not reached
            </span>
          ) : null}
        </span>
      </header>
      {call?.callError ? (
        <p className="vd-call-error vd-att-error" role="alert" data-testid="vd-live-call-error">
          {call.callError}
        </p>
      ) : null}
      {none ? (
        <p className="vd-card-empty" data-testid="vd-live-needs-empty">
          <ShieldCheck aria-hidden="true" size={15} strokeWidth={2} className="vd-empty-icon" />
          Nobody needs you right now.
        </p>
      ) : (
        <div className="vd-alerts-stack">
          {sorted.length > 0 ? (
            <div className="vd-well vd-live-well">
              <ul className="vd-alert-list" aria-label="Alerts that need a person today">
                {sorted.map((a, i) => (
                  <LiveAlertRowD key={alertIdOf(a) || `${a.kind}-${i}`} alert={a} index={i} call={call} />
                ))}
              </ul>
            </div>
          ) : null}
          {notReached.length > 0 ? (
            <div className="vd-well vd-well--urgent" data-testid="vd-live-not-reached">
              <div className="vd-well-head">
                <h3 className="vd-well-title vd-well-title--urgent">Not reached today</h3>
                <span className="vd-well-count">
                  {notReached.length} {notReached.length === 1 ? "resident" : "residents"}
                </span>
              </div>
              <ul className="vd-alert-list">
                {notReached.map((r) => (
                  <li key={r.resident_id} className="vd-alert vd-live-alert" data-testid="vd-live-not-reached-row">
                    <div className="vd-alert-top">
                      <span className="vd-alert-title">{r.name}</span>
                      <span className="vd-alert-who">
                        {r.room ? `Room ${r.room} · ` : ""}
                        {r.attempts != null ? `${fmtInt(r.attempts)} attempt${r.attempts === 1 ? "" : "s"}, no answer` : "no answer"}
                      </span>
                      <div className="vd-live-actions">
                        {r.resident_id && call?.onCallAgain ? (
                          <CallAgainButton
                            residentId={r.resident_id}
                            call={call}
                            testId="vd-live-not-reached-call"
                            ariaLabel={`Call ${r.name} again`}
                          />
                        ) : null}
                        <Link
                          to={`/residents/${r.resident_id}`}
                          className="vd-live-open"
                          data-testid="vd-live-not-reached-open"
                          aria-label={`Open ${r.name}`}
                        >
                          Open
                          <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
                        </Link>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      )}
    </section>
  );
}
