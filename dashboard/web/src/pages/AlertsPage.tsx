import { ArrowRight, ArrowUpRight, CheckCircle2, Clock, Flag, Inbox } from "lucide-react";
import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { Link } from "react-router-dom";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Rise } from "@/components/motion/Motion";
import { Card } from "@/components/ui/card";
import { Message, MessageAvatar, MessageContent, MessageGroup, MessageHeader, MessageMeta } from "@/components/ui/message";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import {
  alertKindLabel,
  alertStatusLabel,
  CLOSE_REASON_LABELS,
  fmtDateTime,
  fmtDuration,
  flagStatusLabel,
  fmtInt,
  humanize,
  levelLabel,
  metricShort,
  metricValue,
  shortName,
} from "@/lib/format";
import type { AlertRow, AlertsResponse, FlagSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

function AlertCard({ a, index }: { a: AlertRow; index: number }) {
  const residentName = a.resident ? shortName(a.resident) : "System";
  // Live alerts without a saved excerpt arrive with excerpt: null — render what exists.
  const excerpt = a.excerpt ?? [];
  return (
    <Rise
      as={Card}
      id={a.alert_id}
      index={index}
      className={cn("p-5 sm:p-6", a.level === "urgent" && a.status !== "closed" ? "bg-urgent-soft" : "")}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant={a.level === "urgent" ? "accent" : "neutral"}>
          {a.level === "urgent" ? <Flag aria-hidden="true" /> : null}
          {levelLabel(a.level)}
        </Badge>
        <span className="font-display text-[20px] font-semibold tracking-[-0.01em] text-ink">
          {alertKindLabel(a.kind)}
        </span>
        <Badge variant={a.status === "open" ? "dark" : "outline"}>{alertStatusLabel(a.status)}</Badge>
        <span className="ml-auto text-[13px] text-muted">Raised {fmtDateTime(a.created_at)}</span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13.5px] text-ink2">
        {a.resident_id ? (
          <Link to={`/residents/${a.resident_id}`} className="font-medium text-ink underline-offset-4 hover:underline">
            {a.resident}
          </Link>
        ) : (
          <span className="font-medium text-ink">{residentName}</span>
        )}
        {a.source ? <span className="text-muted">source: {humanize(a.source)}</span> : null}
        {a.time_to_ack_seconds != null ? (
          <span className="inline-flex items-center gap-1">
            <Clock aria-hidden="true" className="size-3.5 text-muted" />
            Acknowledged in {fmtDuration(a.time_to_ack_seconds)}
            {a.acknowledged_by ? ` by ${a.acknowledged_by}` : ""}
          </span>
        ) : a.status === "open" ? (
          <span className="inline-flex items-center gap-1 text-muted">
            <Clock aria-hidden="true" className="size-3.5" />
            Not yet acknowledged
          </span>
        ) : null}
        {a.status === "closed" ? (
          <span className="inline-flex items-center gap-1">
            <CheckCircle2 aria-hidden="true" className="size-3.5 text-muted" />
            Closed {a.closed_at ? fmtDateTime(a.closed_at) : ""}
            {a.close_reason ? ` · ${CLOSE_REASON_LABELS[a.close_reason] ?? humanize(a.close_reason)}` : ""}
          </span>
        ) : null}
      </div>

      {excerpt.length > 0 || a.companion_said ? (
        <div className="mt-4 max-w-[760px]">
          <MessageGroup>
            {excerpt.map((line, i) => {
              const residentSide = line.speaker === "resident";
              return (
                <Message key={i} align={residentSide ? "start" : "end"}>
                  <MessageAvatar>{residentSide ? residentName.charAt(0) : "C"}</MessageAvatar>
                  <MessageContent align={residentSide ? "start" : "end"}>
                    <MessageHeader>
                      {residentSide ? residentName : "Companion"} <MessageMeta>turn {line.turn_no}</MessageMeta>
                    </MessageHeader>
                    {line.text}
                  </MessageContent>
                </Message>
              );
            })}
            {a.companion_said && !excerpt.some((e) => e.speaker === "companion" && e.text === a.companion_said) ? (
              <Message align="end">
                <MessageAvatar>C</MessageAvatar>
                <MessageContent align="end">
                  <MessageHeader>
                    Companion <MessageMeta>turn {a.turn_no ?? "—"}</MessageMeta>
                  </MessageHeader>
                  {a.companion_said}
                </MessageContent>
              </Message>
            ) : null}
          </MessageGroup>
        </div>
      ) : null}
    </Rise>
  );
}

function FlagCard({ f, index }: { f: FlagSummary; index: number }) {
  const metrics = Object.entries(f.metrics ?? {});
  return (
    <Rise as={Card} index={index} className="bg-urgent-soft p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="accent">
          <Flag aria-hidden="true" />
          Clinician flag{f.status ? ` · ${flagStatusLabel(f.status)}` : ""}
        </Badge>
        <span className="font-display text-[20px] font-semibold tracking-[-0.01em] text-ink">
          {shortName(f.resident)}
        </span>
        <span className="text-[13px] text-ink2">
          {fmtInt(f.weeks_sustained)} weeks sustained · raised {fmtDateTime(f.created_at)}
        </span>
        <Link
          to={`/residents/${f.resident_id}`}
          className="ml-auto text-[13px] font-medium text-ink underline-offset-4 hover:underline"
        >
          Open {shortName(f.resident)}
        </Link>
      </div>
      <p className="mt-2 max-w-[64ch] text-[14.5px] leading-relaxed text-ink">{f.summary}</p>
      {metrics.length > 0 ? (
        <ul className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {metrics.map(([key, m]) => (
            <li key={key} className="rounded-[12px] bg-surface px-3.5 py-2.5">
              <span className="text-[11px] font-medium uppercase tracking-[0.11em] text-muted">{metricShort(key)}</span>
              <p className="mt-0.5 text-[15px] font-semibold text-ink tabular">
                {metricValue(key, m.now)}{" "}
                <span className="font-normal text-ink2">vs {metricValue(key, m.baseline)}</span>
              </p>
              <p className="text-[12px] text-muted">threshold {metricValue(key, m.threshold)}</p>
            </li>
          ))}
        </ul>
      ) : null}
      <Link to={`/flags/${f.flag_id}`} className={buttonVariants({ size: "sm", className: "mt-4" })}>
        See how it was caught
        <ArrowRight aria-hidden="true" />
      </Link>
    </Rise>
  );
}

/**
 * The full log body (alerts newest first within urgency, then clinician flags, then the
 * read-only note). Rendered inside the /alerts page below the desk (fake) or the live panel
 * (live), and kept as the whole body of the old AlertsPage export. Every card keeps its
 * `id={alert_id}` anchor so `/alerts#<alert_id>` (and old `/alerts-legacy#<alert_id>` links)
 * scroll to the alert once it has loaded.
 */
export function AlertsLogBody({ flagsOnly = false }: { flagsOnly?: boolean } = {}) {
  const { state, reload } = useApi<AlertsResponse>("/api/v2/alerts");
  const { hash } = useLocation();

  // Links from the Story home and the live Alerts rows land on /alerts#<alert_id>.
  // The cards render after the fetch resolves, so scroll once they exist.
  useEffect(() => {
    if (state.status !== "ready" || !hash) return;
    const id = decodeURIComponent(hash.slice(1));
    if (!id) return;
    const el = document.getElementById(id);
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "start" });
  }, [state.status, hash]);

  const alerts = state.status === "ready" ? (state.data.alerts ?? []) : [];
  const flags = state.status === "ready" ? (state.data.flags ?? []) : [];
  const openCount = alerts.filter((a) => a.status === "open").length;
  const ackCount = alerts.filter((a) => a.status === "acknowledged").length;

  return (
    <div className="flex flex-col gap-10" data-testid="alerts-log-body" data-flags-only={flagsOnly ? "true" : undefined}>
      {state.status === "ready" && !flagsOnly ? (
        <div className="vd-lband" data-testid="ledger-alerts-counts">
          <span>
            <b>{openCount}</b> open
          </span>
          <span>
            <b>{ackCount}</b> acknowledged
          </span>
          <span>
            <b>{alerts.length - openCount - ackCount}</b> closed
          </span>
          <span>
            <b>{flags.length}</b> clinician flag{flags.length === 1 ? "" : "s"}
          </span>
        </div>
      ) : null}

      {!flagsOnly ? (
        <LedgerSection id="alerts-heading" label="Alerts" title="Alerts, newest first within urgency.">
          <div className="flex flex-col gap-4">
            {state.status === "loading" ? <LoadingState label="Loading alerts…" rows={3} /> : null}
            {state.status === "error" ? (
              <ErrorState title="Could not load alerts" message={state.error} onRetry={reload} />
            ) : null}
            {state.status === "ready" && alerts.length === 0 ? (
              <EmptyState
                title="No alerts in this data mode"
                body="When a live check, the judge or the trend job raises an alert, it lands here with the moment behind it."
              />
            ) : null}
            {alerts.map((a, i) => (
              <AlertCard key={a.alert_id} a={a} index={i} />
            ))}
          </div>
        </LedgerSection>
      ) : null}

      {flagsOnly && state.status === "loading" ? <LoadingState label="Loading clinician flags…" rows={1} /> : null}
      {flagsOnly && state.status === "error" ? (
        <ErrorState title="Could not load clinician flags" message={state.error} onRetry={reload} />
      ) : null}

      <LedgerSection
        id="flags-heading"
        label="Clinician flags"
        title="Changes in conversation, for a clinician to review."
        lede="A flag is raised by plain code when two or more speech metrics move past her own baseline for two weeks running. Research prototype, not a diagnosis."
      >
        <div className="flex flex-col gap-4">
          {state.status === "ready" && flags.length === 0 ? (
            <EmptyState
              title="No clinician flags"
              body="Nothing has moved past a resident's own band for two weeks running in this data mode."
            />
          ) : null}
          {flags.map((f, i) => (
            <FlagCard key={f.flag_id} f={f} index={i} />
          ))}
        </div>
      </LedgerSection>

      <p className="vd-lfoot items-center" data-testid="alerts-log-foot">
        <Inbox aria-hidden="true" className="size-3.5" />
        Read-only view. Edit actions (acknowledge, close, dismiss) live in the existing app.
      </p>
    </div>
  );
}

/** The old standalone page (now reached through /alerts; /alerts-legacy redirects there). */
export function AlertsPage() {
  return (
    <QuietPageD
      eyebrow="Pilot household · 4 residents · 60-day story"
      title="Alerts & flags — full log."
      subtitle="Alerts ordered by urgency, then newest first — each with the moment that raised it. Clinician flags sit below as the byproduct of the calls. Acknowledging, closing and dismissing stay in the existing app."
      testId="ledger-alerts-page"
      hero
      aside={
        <a href="/needs-a-person" className={buttonVariants({ variant: "secondary", size: "sm" })}>
          Acknowledge / close in the existing app
          <ArrowUpRight aria-hidden="true" />
        </a>
      }
    >
      <div className="mt-5">
        <AlertsLogBody />
      </div>
    </QuietPageD>
  );
}
