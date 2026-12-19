import { ArrowRight, Clock, PhoneCall } from "lucide-react";
import { Link } from "react-router-dom";
import { CountUpText, GrowBar } from "@/components/motion/Motion";
import { fmtDate, fmtInt, fmtNum } from "@/lib/format";
import { useCountUp } from "@/lib/motion";
import type { LiveTodayBlock, LiveTodayCall } from "@/lib/types";
import { cn } from "@/lib/utils";

/** "2026-12-18T14:00:00+00:00" → "14:00" (the wall time as written). */
function clock(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]}` : null;
}

const STATUS_LABEL: Record<string, string> = {
  completed: "Completed",
  pending: "Still to come",
  missed: "Not reached",
  in_progress: "In progress",
};

const STATUS_CHIP: Record<string, string> = {
  completed: "vd-status-chip--good",
  pending: "vd-status-chip--neutral",
  missed: "vd-status-chip--urgent",
  in_progress: "vd-status-chip--drift",
};

export function callStatusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status.replace(/_/g, " ");
}

/**
 * Live value band: this week's real numbers from live_today.week — minutes in conversation
 * (counts up), calls completed, residents talked, open alerts. Replaces the cohort value
 * band in live mode, where the cohort `value` block is null.
 */
export function LiveWeekBandD({ week, openAlerts }: { week: NonNullable<LiveTodayBlock["week"]>; openAlerts: number }) {
  const minutes = week.minutes_in_conversation;
  const ticked = useCountUp(minutes, 700, 0);
  const shownMinutes = minutes == null ? "—" : (ticked ?? minutes).toFixed(1);
  return (
    <section className="vd-vband" aria-label="This week" data-testid="vd-live-week-band">
      <p className="vd-vband-label">This week</p>
      <p className="vd-vband-line" data-testid="vd-live-week-line">
        <span className="vd-vband-item">
          <span className="vd-vband-num" data-testid="vd-live-week-minutes">
            {shownMinutes}
          </span>{" "}
          min in conversation
        </span>
        <span aria-hidden="true" className="vd-vband-sep">
          ·
        </span>
        <span className="vd-vband-item" data-testid="vd-live-week-calls">
          <span className="vd-vband-num">
            <CountUpText value={fmtInt(week.calls_completed)} />
          </span>{" "}
          calls completed
        </span>
        <span aria-hidden="true" className="vd-vband-sep">
          ·
        </span>
        <span className="vd-vband-item" data-testid="vd-live-week-reach">
          {fmtInt(week.residents_talked)} of {fmtInt(week.residents_total)} residents talked
        </span>
        <span aria-hidden="true" className="vd-vband-sep">
          ·
        </span>
        <span className="vd-vband-item" data-testid="vd-live-week-alerts">
          <span className="vd-vband-num">{fmtInt(openAlerts)}</span> open alert{openAlerts === 1 ? "" : "s"}
        </span>
      </p>
    </section>
  );
}

function CallRowD({ call }: { call: LiveTodayCall }) {
  const time = clock(call.scheduled_at);
  const status = call.status;
  return (
    <li className="vd-live-call" data-testid="vd-live-call-row" data-status={status}>
      <span className="vd-live-call-name">
        {call.resident_id ? (
          <Link to={`/residents/${call.resident_id}`} className="vd-alert-who-link">
            {call.name}
          </Link>
        ) : (
          call.name
        )}
        {call.room ? <span className="vd-live-call-room"> · Room {call.room}</span> : null}
      </span>
      <span className="vd-live-call-meta">
        {time ? (
          <span className="vd-live-call-time">
            <Clock aria-hidden="true" size={12} strokeWidth={2.25} />
            {time}
          </span>
        ) : null}
        {status === "completed" && call.duration_min != null ? (
          <span className="vd-live-call-dur">{fmtNum(call.duration_min, 1)} min</span>
        ) : null}
        <span className={cn("vd-status-chip", STATUS_CHIP[status] ?? "vd-status-chip--neutral")} data-testid="vd-live-call-status">
          {callStatusLabel(status)}
        </span>
      </span>
    </li>
  );
}

/**
 * Live "Today's calls" panel: the count-up completed / scheduled, a plain progress bar and
 * today's real calls per resident (name, time, status chip, duration, room). No cohort
 * tick timeline, no floor matrix — those come from the demo dataset.
 */
export function LiveTodayCallsD({ liveToday }: { liveToday: LiveTodayBlock }) {
  const ticked = useCountUp(liveToday.completed, 700, 0);
  const shown = ticked == null ? liveToday.completed : Math.round(ticked);
  const scheduled = Math.max(1, liveToday.scheduled);
  const pct = Math.max(0, Math.min(100, Math.round((liveToday.completed / scheduled) * 100)));
  const calls = liveToday.calls ?? [];
  const residents = liveToday.residents_total;

  return (
    <section className="vd-panel vd-panel--live" aria-labelledby="vd-live-today-title" data-testid="vd-live-today">
      <header className="vd-head">
        <div className="vd-title-block">
          <h2 id="vd-live-today-title" className="vd-panel-title">
            Today&apos;s calls
          </h2>
          <p className="vd-panel-sub">
            {liveToday.date ? `${fmtDate(liveToday.date)} · ` : ""}
            {fmtInt(residents)} resident{residents === 1 ? "" : "s"} in this data mode
          </p>
        </div>
        <p
          className="vd-hero"
          data-testid="vd-live-hero"
          aria-label={`${liveToday.completed} of ${liveToday.scheduled} calls completed today`}
        >
          <span className="vd-hero-num" data-testid="vd-live-hero-num">
            {shown}
          </span>
          <span className="vd-hero-den" data-testid="vd-live-hero-den">
            /{liveToday.scheduled}
          </span>
          <span className="vd-hero-cap" aria-hidden="true">
            calls completed
          </span>
        </p>
        <span className="vd-live-today-meta" data-testid="vd-live-today-meta">
          {liveToday.missed > 0 ? <span>{fmtInt(liveToday.missed)} not reached</span> : null}
          {liveToday.pending > 0 ? <span>{fmtInt(liveToday.pending)} still to come</span> : null}
          {liveToday.missed === 0 && liveToday.pending === 0 ? <span>Nothing left today</span> : null}
        </span>
      </header>

      <div
        className="vd-live-progress"
        role="img"
        aria-label={`${liveToday.completed} of ${liveToday.scheduled} calls completed today (${pct}%)`}
        data-testid="vd-live-progress"
      >
        <GrowBar pct={pct} className="vd-live-progress-fill" />
      </div>

      {calls.length === 0 ? (
        <p className="vd-card-empty" data-testid="vd-live-calls-empty">
          <PhoneCall aria-hidden="true" size={15} strokeWidth={2} className="vd-empty-icon" />
          No calls are scheduled today in this data mode.
        </p>
      ) : (
        <ul className="vd-live-calls" aria-label="Today's calls" data-testid="vd-live-calls">
          {calls.map((c, i) => (
            <CallRowD key={`${c.resident_id}-${c.scheduled_at ?? i}`} call={c} />
          ))}
        </ul>
      )}

      <p className="vd-live-today-foot">
        <Link to="/residents" className="vd-inline-link">
          Residents
          <ArrowRight aria-hidden="true" size={13} strokeWidth={2.25} />
        </Link>
      </p>
    </section>
  );
}

/**
 * One quiet line replacing the community cohort panels (floors, missions, community pulse,
 * family updates, value, NOI) on the live Today page.
 */
export function CohortNoteD() {
  return (
    <p className="vd-live-note" data-testid="vd-live-cohort-note">
      Community cohort panels (floors, missions, community pulse, family updates, value) appear with the community
      dataset.
    </p>
  );
}
