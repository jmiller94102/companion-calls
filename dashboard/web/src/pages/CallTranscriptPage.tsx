import { ArrowLeft, MessageSquareQuote } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { Fade, Rise } from "@/components/motion/Motion";
import { MessageBubble } from "@/components/variants/d/MessageBubble";
import { QuietErrorD, QuietLoadingD, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import { firstName, fmtClock } from "@/lib/demoCall";
import type { DemoCallReport, DemoCallResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import "@/theme.variantD.css";

function place(resident: DemoCallResponse["resident"]): string {
  const floor = resident.floor_label?.trim() || (typeof resident.floor === "number" ? `Floor ${resident.floor}` : "");
  return [resident.room, floor].filter(Boolean).join(" · ");
}

function sentimentTone(sentiment: string): "positive" | "mixed" | "negative" {
  const s = sentiment.toLowerCase();
  return s === "positive" ? "positive" : s === "mixed" ? "mixed" : "negative";
}

const SENTIMENT_WORD: Record<string, string> = { positive: "Positive", mixed: "Mixed", negative: "Negative" };

/** The mission report attached to the call (summary, themes, quote, sentiment) — only real fields. */
function ReportCardD({ report, title }: { report: DemoCallReport; title: string | null }) {
  const tone = sentimentTone(report.sentiment ?? "");
  const themes = report.themes ?? [];
  return (
    <Rise as="section" index={1} className="vd-card vd-transcript-report" data-testid="vd-transcript-report">
      <div className="vd-card-head">
        <div className="vd-card-titles">
          <p className="vd-eyebrow vd-card-eyebrow">Mission report</p>
          <h2 className="vd-card-title">{title ?? "What was learned"}</h2>
        </div>
        <div className="vd-card-aside">
          <Fade as="span" delay={120} className={cn("vd-status-chip", `vd-status-chip--${tone}`)} data-testid="vd-report-sentiment">
            {SENTIMENT_WORD[tone]}
          </Fade>
        </div>
      </div>
      {report.summary ? (
        <p className="vd-transcript-report-summary" data-testid="vd-report-summary">
          {report.summary}
        </p>
      ) : null}
      {report.quote ? (
        <p className="vd-pulse-quote" data-testid="vd-report-quote">
          <span className="vd-pulse-quote-text">“{report.quote}”</span>{" "}
          <span className="vd-pulse-quote-src">— a resident said</span>
        </p>
      ) : null}
      {themes.length > 0 ? (
        <span className="vd-pulse-themes" data-testid="vd-report-themes">
          {themes.map((t) => (
            <span key={t} className="vd-theme-tag">
              {t}
            </span>
          ))}
        </span>
      ) : null}
      <p className="vd-transcript-report-note" data-testid="vd-report-note">
        <MessageSquareQuote aria-hidden="true" size={13} strokeWidth={2} />
        Added to{" "}
        <Link to="/pulse" className="font-semibold text-signal-strong underline underline-offset-2" data-testid="vd-report-pulse-link">
          Community pulse
        </Link>
        .
      </p>
    </Rise>
  );
}

/**
 * /calls/:callId — the messages-style transcript of one call, read from
 * GET /api/v2/demo/call/{call_id}: every turn as a bubble (companion left, resident right,
 * speaker label and m:ss timestamp from at_ms), the mission report card when the call
 * produced one, and a "Back to Today" link.
 */
export function CallTranscriptPage() {
  const { callId } = useParams<{ callId: string }>();
  const { state, reload } = useApi<DemoCallResponse>(callId ? `/api/v2/demo/call/${encodeURIComponent(callId)}` : null);
  const call = state.status === "ready" ? state.data : null;
  const title = call ? `Call transcript · ${call.resident.name}` : "Call transcript";

  return (
    <QuietPageD
      eyebrow="Call transcript"
      title={title}
      subtitle={
        call
          ? `${place(call.resident)} · ${fmtClock(call.elapsed_s)} · ${call.transcript?.length ?? 0} ${
              (call.transcript?.length ?? 0) === 1 ? "message" : "messages"
            }`
          : "The companion and resident messages from this call."
      }
      testId="call-transcript-page"
      backTo="/today"
    >
      {state.status === "loading" ? <QuietLoadingD label="Loading the call transcript…" /> : null}
      {state.status === "error" ? (
        <QuietErrorD title="Could not load the call transcript" message={state.error} onRetry={reload} />
      ) : null}
      {call ? (
        <div className="vd-qpage-body vd-transcript" data-testid="call-transcript-body">
          <section className="vd-card vd-transcript-card" aria-labelledby="vd-transcript-title">
            <div className="vd-card-head">
              <div className="vd-card-titles">
                <p className="vd-eyebrow vd-card-eyebrow">Messages</p>
                <h2 id="vd-transcript-title" className="vd-card-title">
                  {call.resident.name} and the companion
                </h2>
              </div>
              <div className="vd-card-aside">
                <span className="vd-counts">
                  <span className="vd-count-chip" data-testid="vd-transcript-count">
                    <b>{call.transcript?.length ?? 0}</b> {(call.transcript?.length ?? 0) === 1 ? "message" : "messages"}
                  </span>
                </span>
              </div>
            </div>
            {call.transcript?.length ? (
              <ol className="vd-msg-list vd-transcript-thread" data-testid="vd-transcript-thread">
                {call.transcript.map((t, i) => (
                  <MessageBubble
                    key={`${t.i}-${t.speaker}-${i}`}
                    index={i}
                    speaker={t.speaker}
                    label={t.speaker === "resident" ? firstName(call.resident.name) || "Resident" : "Companion"}
                    text={t.text}
                    time={fmtClock((t.at_ms ?? 0) / 1000)}
                    testId="vd-transcript-bubble"
                  />
                ))}
              </ol>
            ) : (
              <p className="vd-card-empty" data-testid="vd-transcript-empty">
                No messages were recorded for this call.
              </p>
            )}
          </section>

          {call.report ? <ReportCardD report={call.report} title={call.mission?.title ?? null} /> : null}

          <nav className="flex flex-wrap items-center gap-x-3.5 gap-y-2 text-[13px]" aria-label="Where to go next" data-testid="vd-transcript-next">
            <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">Next</span>
            <Link
              to={`/everyone/${encodeURIComponent(call.resident.id)}`}
              className="rounded-md py-0.5 font-semibold text-ink2 no-underline hover:text-ink focus-visible:outline-2 focus-visible:outline-ink"
              data-testid="vd-transcript-resident-link"
            >
              {call.resident.name}’s page →
            </Link>
            {call.mission ? (
              <Link to="/missions" className="rounded-md py-0.5 font-semibold text-ink2 no-underline hover:text-ink focus-visible:outline-2 focus-visible:outline-ink" data-testid="vd-transcript-mission-link">
                Missions →
              </Link>
            ) : null}
            {call.report ? (
              <Link to="/pulse" className="rounded-md py-0.5 font-semibold text-ink2 no-underline hover:text-ink focus-visible:outline-2 focus-visible:outline-ink" data-testid="vd-transcript-pulse-link">
                Community pulse →
              </Link>
            ) : null}
          </nav>

          <p className="vd-transcript-back-row">
            <Link to="/today" className="vd-back" data-testid="vd-transcript-back-today">
              <ArrowLeft aria-hidden="true" size={14} strokeWidth={2.25} />
              Back to Today
            </Link>
          </p>
        </div>
      ) : null}
    </QuietPageD>
  );
}
