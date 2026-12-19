import { ArrowRight, Check, Flag, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import { flaggedCallIds, MiniRhythm } from "@/components/charts/RhythmStrip";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { CountUp, Rise } from "@/components/motion/Motion";
import { Card, Label } from "@/components/ui/card";
import { QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import {
  checkinAnswerLabel,
  DASH,
  familyModeLabel,
  fmtInt,
  fmtNum,
  fmtPct,
  fmtSigned,
  metricShort,
  shortName,
  updateStatusLabel,
} from "@/lib/format";
import type { ResidentResponse, ResidentRow, ResidentsResponse } from "@/lib/types";

function ResidentMiniRhythm({ residentId }: { residentId: string }) {
  const { state } = useApi<ResidentResponse>(`/api/v2/residents/${residentId}`);
  if (state.status === "ready") {
    return (
      <div className="mt-2.5 flex items-center gap-2">
        <MiniRhythm calls={state.data.calls} flagged={flaggedCallIds(state.data)} asOf={state.data.as_of} days={7} />
        <span className="text-[11.5px] text-muted">Last 7 days · call rhythm</span>
      </div>
    );
  }
  return (
    <div className="mt-2.5 flex items-center gap-2">
      <span className="inline-flex gap-[3px]" aria-hidden="true">
        {Array.from({ length: 7 }).map((_, i) => (
          <span key={i} className="block h-4 w-2 rounded-[3px] bg-wash" />
        ))}
      </span>
      <span className="text-[11.5px] text-muted">Last 7 days · call rhythm</span>
    </div>
  );
}

function ResidentCard({ r, index }: { r: ResidentRow; index: number }) {
  const moved = r.moved_metrics_last_week;
  const delta =
    r.this_week_minutes != null && r.last_week_minutes != null ? r.this_week_minutes - r.last_week_minutes : null;
  return (
    <Rise index={index}>
    <Link
      to={`/residents/${r.resident_id}`}
      className="group block rounded-card focus-visible:outline-2"
      aria-label={`Open ${r.resident}`}
    >
      <Card className="p-5 transition-colors duration-100 group-hover:bg-wash sm:p-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex min-w-0 items-center gap-4">
            <span
              aria-hidden="true"
              className="flex size-12 shrink-0 items-center justify-center rounded-full bg-wash font-display text-[20px] font-semibold text-ink"
            >
              {shortName(r.resident).charAt(0)}
            </span>
            <div className="min-w-0">
              <h2 className="font-display text-[24px] font-semibold leading-tight tracking-[-0.01em] text-ink">
                {r.preferred_name ?? shortName(r.resident)}
                <span className="ml-2 font-sans text-[13px] font-normal text-muted">{r.resident}</span>
              </h2>
              <p className="mt-1 text-[13.5px] text-ink2">
                {r.birth_year ? `Born ${r.birth_year} · ` : ""}
                {fmtInt(r.calls_answered)} of {fmtInt(r.calls_scheduled)} calls answered
                {r.calls_missed ? ` · ${fmtInt(r.calls_missed)} missed` : ""}
              </p>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {r.open_alerts > 0 ? (
                  <Badge variant={r.open_alerts > 0 ? "accent" : "neutral"}>
                    <Flag aria-hidden="true" />
                    Needs a person · {fmtInt(r.open_alerts)} open alert{r.open_alerts === 1 ? "" : "s"}
                  </Badge>
                ) : null}
                {r.new_flags > 0 ? (
                  <Badge variant="accent">
                    <Flag aria-hidden="true" />
                    Clinician flag · {fmtInt(r.new_flags)} new
                  </Badge>
                ) : null}
                {moved.length > 0 ? (
                  <Badge variant="accent">Moved last week: {moved.map(metricShort).join(", ")}</Badge>
                ) : (
                  <Badge variant="neutral">
                    <Check aria-hidden="true" />
                    Nothing moved last week
                  </Badge>
                )}
              </div>
              <ResidentMiniRhythm residentId={r.resident_id} />
            </div>
          </div>

          <div className="grid shrink-0 grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4 lg:w-[560px]">
            <div>
              <Label>This week</Label>
              <p className="mt-1 font-display text-[24px] font-semibold leading-none text-ink tabular">
                {r.this_week_minutes != null ? (
                  <>
                    <CountUp value={r.this_week_minutes} format={(n) => fmtNum(n, 1)} delay={120} /> min
                  </>
                ) : (
                  DASH
                )}
              </p>
              <p className="mt-1 text-[12.5px] text-muted">
                {r.this_week_minutes == null
                  ? "no calls this week"
                  : delta != null
                    ? `${fmtSigned(delta, 1)} vs last week`
                    : "no calls last week"}
              </p>
            </div>
            <div>
              <Label>Calls</Label>
              <p className="mt-1 font-display text-[24px] font-semibold leading-none text-ink tabular">
                {r.this_week_answered != null && r.this_week_scheduled != null ? (
                  <>
                    <CountUp value={r.this_week_answered} format={fmtInt} delay={160} />/
                    {fmtInt(r.this_week_scheduled)}
                  </>
                ) : (
                  DASH
                )}
              </p>
              <p className="mt-1 text-[12.5px] text-muted">
                {r.this_week_answered != null && r.this_week_scheduled
                  ? `${fmtPct(r.this_week_answered / r.this_week_scheduled)} pickup`
                  : "answered / scheduled"}
              </p>
            </div>
            <div>
              <Label>Check-in</Label>
              <p className="mt-1 font-display text-[24px] font-semibold leading-none text-ink">
                {checkinAnswerLabel(r.checkin_answer)}
              </p>
              <p className="mt-1 text-[12.5px] text-muted">&ldquo;Another call?&rdquo;</p>
            </div>
            <div>
              <Label>Family</Label>
              <p className="mt-1 font-display text-[24px] font-semibold leading-none text-ink">
                {familyModeLabel(r.family_mode)}
              </p>
              <p className="mt-1 text-[12.5px] text-muted">
                {r.family_update
                  ? `${updateStatusLabel(r.family_update.status)} · week of ${r.family_update.week_of.slice(5).replace("-", "/")}`
                  : "no update yet"}
              </p>
            </div>
          </div>

          <ArrowRight
            aria-hidden="true"
            className="hidden size-5 shrink-0 text-muted group-hover:text-ink lg:block"
          />
        </div>
      </Card>
    </Link>
    </Rise>
  );
}

export function ResidentsPage() {
  const { state, reload } = useApi<ResidentsResponse>("/api/v2/residents");

  return (
    <QuietPageD
      eyebrow="Pilot household · 4 residents · 60-day story"
      title="The pilot household: four residents, sixty days."
      subtitle="The 60-day story used for the evidence — clinician flags, memory checks and the independent judge. Who is talking, who is enjoying it, and who needs a person. Open anyone to see what changed against her own baseline first; the transcript and scores stay collapsed below."
      testId="ledger-residents-page"
      hero
      aside={
        state.status === "ready" ? (
          <Badge variant="outline" className="h-8 px-3 text-[13px]">
            <UserRound aria-hidden="true" className="size-3.5" />
            {state.data.residents.length} residents
          </Badge>
        ) : null
      }
    >
      <div className="mt-5 flex flex-col gap-4">
        {state.status === "loading" ? <LoadingState label="Loading residents…" rows={4} /> : null}
        {state.status === "error" ? (
          <ErrorState title="Could not load residents" message={state.error} onRetry={reload} />
        ) : null}
        {state.status === "ready" && state.data.residents.length === 0 ? (
          <EmptyState
            title="No residents in this data mode yet"
            body="Residents appear here once the seed or a simulation has loaded rows for this data mode."
          />
        ) : null}
        {state.status === "ready"
          ? state.data.residents.map((r, i) => <ResidentCard key={r.resident_id} r={r} index={i} />)
          : null}
      </div>
    </QuietPageD>
  );
}
