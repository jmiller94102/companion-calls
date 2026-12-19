import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Flag,
  ShieldCheck,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { EvidenceChart } from "@/components/charts/EvidenceChart";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { CountUpText, Rise } from "@/components/motion/Motion";
import { Card, Label } from "@/components/ui/card";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Message, MessageAvatar, MessageContent, MessageGroup, MessageHeader, MessageMeta } from "@/components/ui/message";
import { Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import {
  DASH,
  flagStatusLabel,
  fmtDate,
  fmtDateTime,
  fmtInt,
  fmtNum,
  metricChange,
  metricValue,
  shortName,
} from "@/lib/format";
import type { EvidenceMetric, EvidenceResponse } from "@/lib/types";
import { cn } from "@/lib/utils";

function ChartLegend() {
  return (
    <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-ink2">
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block h-[2px] w-4 bg-muted" /> Daily call
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block size-2.5 rounded-full bg-signal" /> Weekly median
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block size-2.5 rounded-full bg-urgent" /> Weekly median past the band
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block h-3 w-4 rounded-sm bg-sunken" /> 2×MAD band
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block w-4 border-t-[1.5px] border-dashed border-muted" /> Threshold
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className="inline-block w-4 border-t-[1.5px] border-faint" /> Baseline median
      </li>
    </ul>
  );
}

function EvidenceCard({ metric, index }: { metric: EvidenceMetric; index: number }) {
  const crosses = metric.now.crosses;
  return (
    <Rise as={Card} index={index} className={cn("flex flex-col p-5 sm:p-6", crosses ? "bg-urgent-soft" : "")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-display text-[21px] font-semibold leading-tight tracking-[-0.01em] text-ink">
            {metric.label}
          </h3>
          <p className="mt-0.5 text-[12.5px] text-muted">
            {metric.unit} · concerning direction: {metric.direction} · floor {fmtNum(metric.floor, 1)}
          </p>
        </div>
        {crosses ? (
          <Badge variant="accent">
            <Flag aria-hidden="true" />
            Past the band · {metric.now.weeks_past_band_in_a_row} weeks in a row
          </Badge>
        ) : (
          <Badge variant="neutral">
            <Check aria-hidden="true" />
            Within band
          </Badge>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <span className="font-display text-[32px] font-semibold leading-none tracking-[-0.02em] text-ink tabular">
          <CountUpText value={metricValue(metric.metric, metric.now.weekly_median)} delay={120} />
        </span>
        <span className={cn("text-[13.5px] font-medium tabular", crosses ? "text-accent" : "text-ink2")}>
          {metricChange(metric.metric, metric.now.change)} vs baseline
        </span>
        <span className="text-[13px] text-ink2">
          baseline {metricValue(metric.metric, metric.baseline.median)} · band {fmtNum(metric.band.low, 1)}–
          {fmtNum(metric.band.high, 1)} · threshold {metricValue(metric.metric, metric.threshold)}
        </span>
      </div>

      <div className="mt-2">
        <EvidenceChart metric={metric} />
      </div>
      <ChartLegend />

      <p className="mt-3 text-[12.5px] text-muted">
        Baseline: {fmtInt(metric.baseline.n_calls)} calls, {fmtDate(metric.baseline.window_start_on)}–
        {fmtDate(metric.baseline.window_end_on)} · median {metricValue(metric.metric, metric.baseline.median)}, spread (MAD){" "}
        {fmtNum(metric.baseline.spread, 1)}. Threshold = max(2 × MAD, floor).{" "}
        {metric.recorded_on_flag
          ? `Recorded on the flag: now ${metricValue(metric.metric, metric.recorded_on_flag.now)}, baseline ${metricValue(metric.metric, metric.recorded_on_flag.baseline)}, threshold ${metricValue(metric.metric, metric.recorded_on_flag.threshold)}.`
          : "Not one of the metrics recorded on the flag row."}
      </p>

      <Collapsible className="mt-3">
        <CollapsibleTrigger className="px-3.5 py-2 text-[13px]">
          Weekly medians — the numbers the rule reads
          <span className="ml-2 font-normal text-muted">{metric.weekly.length} weeks</span>
        </CollapsibleTrigger>
        <CollapsiblePanel>
          <div className="p-4">
            <Table>
              <thead>
                <tr>
                  <Th>Week</Th>
                  <Th className="text-right">Calls</Th>
                  <Th className="text-right">Weekly median</Th>
                  <Th className="text-right">Change vs baseline</Th>
                  <Th>Verdict</Th>
                </tr>
              </thead>
              <tbody>
                {metric.weekly.map((w) => (
                  <tr key={w.week_start}>
                    <Td className="whitespace-nowrap">
                      {fmtDate(w.week_start)} – {fmtDate(w.week_end)}
                    </Td>
                    <Td className="text-right tabular">{w.calls}</Td>
                    <Td className="text-right font-medium text-ink tabular">{metricValue(metric.metric, w.weekly_median)}</Td>
                    <Td className="text-right tabular">{metricChange(metric.metric, w.change)}</Td>
                    <Td>
                      {w.crosses ? (
                        <Badge variant="accent">
                          <Flag aria-hidden="true" />
                          Past the band
                        </Badge>
                      ) : (
                        <Badge variant="neutral">
                          <Check aria-hidden="true" />
                          Inside the band
                        </Badge>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        </CollapsiblePanel>
      </Collapsible>
    </Rise>
  );
}

export function FlagEvidencePage() {
  const { flagId } = useParams();
  const { state, reload } = useApi<EvidenceResponse>(flagId ? `/api/v2/flags/${flagId}/evidence` : null);

  if (state.status === "loading") {
    return (
      <QuietPageD
      eyebrow="Clinician flag · pilot household"
      title="How it was caught."
      subtitle="The rule, recomputed metric by metric against her own baseline."
      testId="ledger-flag-page"
      backTo="/alerts"
      backLabel="Alerts"
    >
      <div className="mt-5 grid gap-4 lg:grid-cols-2" role="status" aria-live="polite">
        <span className="sr-only">Loading the evidence…</span>
        {[0, 1, 2, 3].map((i) => (
          <Card key={i} className="p-6">
            <Skeleton className="h-5 w-48" />
            <Skeleton className="mt-4 h-8 w-40" />
            <Skeleton className="mt-4 h-[220px] w-full" />
          </Card>
        ))}
      </div>
    </QuietPageD>
    );
  }
  if (state.status === "error") {
    return (
      <QuietPageD
        eyebrow="Clinician flag · pilot household"
        title="How it was caught."
        subtitle="The rule, recomputed metric by metric against her own baseline."
        testId="ledger-flag-page"
        backTo="/alerts"
        backLabel="Alerts"
      >
        <div className="mt-5">
          <ErrorState
            title={state.httpStatus === 404 ? "Flag not found" : "Could not load the evidence"}
            message={state.error}
            onRetry={reload}
          />
        </div>
      </QuietPageD>
    );
  }

  const d = state.data;
  const f = d.flag;
  const rec = d.recomputed;
  const name = shortName(f.resident);
  const crossed = d.evidence.filter((e) => e.now.crosses).length;
  const consistent = rec.rule_would_raise && rec.matches_flag_record;

  return (
    <QuietPageD
      eyebrow={`Clinician flag · ${name} · pilot household`}
      title="How it was caught."
      subtitle={
        <>
          {f.summary}{" "}
          <Link to={`/residents/${f.resident_id}`}>Open {name}&apos;s page</Link>
        </>
      }
      testId="ledger-flag-page"
      backTo="/alerts"
      backLabel="Alerts"
      hero
      aside={
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="accent">
            <Flag aria-hidden="true" />
            Clinician flag · {flagStatusLabel(f.status)}
          </Badge>
          <a href="/needs-a-person" className={buttonVariants({ variant: "secondary", size: "sm" })}>
            Review in the existing app
            <ArrowUpRight aria-hidden="true" />
          </a>
        </div>
      }
    >
      {/* Verdict: does the rule reproduce the flag? */}
      <Card className={cn("mt-5 p-5 sm:p-6", consistent ? "" : "bg-urgent-soft")}>
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <span
              className={cn(
                "mt-0.5 flex size-10 shrink-0 items-center justify-center rounded-full",
                consistent ? "bg-ink text-paper" : "bg-accent text-surface",
              )}
            >
              {consistent ? <ShieldCheck aria-hidden="true" className="size-5" /> : <AlertTriangle aria-hidden="true" className="size-5" />}
            </span>
            <div>
              <Label>Recomputed from the same calls, as of the end of {fmtDate(f.created_at)}</Label>
              <p className="mt-1 font-display text-[24px] font-semibold leading-tight tracking-[-0.01em] text-ink">
                {rec.rule_would_raise
                  ? "The rule raises this flag again."
                  : "The rule does not raise this flag from the stored calls."}
              </p>
              <p className="mt-1 text-[14px] text-ink2">
                {crossed} of {d.evidence.length} tracked metrics are past the band in the last complete week (week of{" "}
                {fmtDate(rec.last_complete_week_start)}). Weeks sustained:{" "}
                <span className="font-semibold text-ink">{fmtInt(rec.weeks_sustained)}</span>
                {rec.first_sustained_week_start ? ` since the week of ${fmtDate(rec.first_sustained_week_start)}` : ""}.{" "}
                {rec.matches_flag_record
                  ? "This matches what the flag recorded when it was raised."
                  : "The flag recorded its own numbers when it was raised; on the calls stored here the rule does not raise it again. Shown honestly rather than hidden."}
              </p>
            </div>
          </div>
          <dl className="grid shrink-0 grid-cols-3 gap-4 rounded-[12px] bg-wash px-4 py-3 text-center">
            <div>
              <dt className="text-[11px] uppercase tracking-[0.11em] text-muted">Metrics past band</dt>
              <dd className="mt-1 font-display text-[26px] font-semibold text-ink tabular">
                {crossed}/{d.evidence.length}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] uppercase tracking-[0.11em] text-muted">Weeks in a row</dt>
              <dd className="mt-1 font-display text-[26px] font-semibold text-ink tabular">{fmtInt(rec.weeks_sustained)}</dd>
            </div>
            <div>
              <dt className="text-[11px] uppercase tracking-[0.11em] text-muted">Flag raised</dt>
              <dd className="mt-1 font-display text-[26px] font-semibold text-ink">{fmtDate(f.created_at)}</dd>
            </div>
          </dl>
        </div>
      </Card>

      {/* Rule */}
      <Card className="mt-4 p-5 sm:p-6">
        <Label>The rule, in plain code</Label>
        <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <p className="text-[14.5px] font-medium text-ink">Baseline: first {d.rule.baseline_calls} calls</p>
            <p className="mt-1 text-[13px] text-ink2">Each resident is compared with her own first calls — never with anyone else.</p>
          </div>
          <div>
            <p className="text-[14.5px] font-medium text-ink">
              Window: {d.rule.window_days} days, at least {d.rule.window_min_calls} calls
            </p>
            <p className="mt-1 text-[13px] text-ink2">A week with fewer than {d.rule.window_min_calls} good calls is not judged.</p>
          </div>
          <div>
            <p className="text-[14.5px] font-medium text-ink">Moved: past the band by more than max(2×MAD, floor)</p>
            <p className="mt-1 text-[13px] text-ink2">The band is {fmtNum(d.rule.spread_multiple, 1)} spreads (MAD) around the baseline, strictly.</p>
          </div>
          <div>
            <p className="text-[14.5px] font-medium text-ink">
              Flag: at least {d.rule.weekly_min_metrics} metrics moved for {d.rule.weeks_sustained_required} weeks in a row
            </p>
            <p className="mt-1 text-[13px] text-ink2">
              One strange week is noise; two weeks of two metrics is a conversation for a clinician.
            </p>
          </div>
        </div>
        <p className="mt-4 text-[12.5px] text-muted">
          The weekly clinician-flag rule{d.evidence[0]?.threshold_rule ? `: ${d.evidence[0].threshold_rule}` : "."}
        </p>
      </Card>

      {/* Evidence charts */}
      <LedgerSection
        id="evidence-heading"
        label="Each metric, against its own baseline"
        title={`Five metrics. ${crossed} crossed. ${d.evidence.length - crossed} did not.`}
      >
        {d.evidence.length === 0 ? (
          <EmptyState title="No evidence rows" body="This flag has no tracked metrics in this data mode." />
        ) : (
          <div className="vd-lgrid lg:grid-cols-2">
            {d.evidence.map((m, i) => (
              <EvidenceCard key={m.metric} metric={m} index={i} />
            ))}
          </div>
        )}
      </LedgerSection>

      {/* Excerpts + consent */}
      <section className="vd-lgrid mt-10 lg:grid-cols-3">
        <Card className="p-5 sm:p-6 lg:col-span-2">
          <Label>What it sounded like</Label>
          <h2 className="mt-1 font-display text-[24px] font-semibold tracking-[-0.01em] text-ink">
            Her words, not a label.
          </h2>
          {f.excerpts.length === 0 ? (
            <p className="mt-3 text-[14px] text-ink2">No excerpts were recorded on this flag.</p>
          ) : (
            <div className="mt-4">
              <MessageGroup>
                {f.excerpts.map((ex, i) => (
                  <Message key={`${ex.call_id}-${ex.turn_no}-${i}`} align="start">
                    <MessageAvatar>{name.charAt(0)}</MessageAvatar>
                    <MessageContent align="start">
                      <MessageHeader>
                        {name} <MessageMeta>turn {ex.turn_no} · call {ex.call_id.slice(-4)}</MessageMeta>
                      </MessageHeader>
                      &ldquo;{ex.quote}&rdquo;
                    </MessageContent>
                  </Message>
                ))}
              </MessageGroup>
            </div>
          )}
          <p className="mt-4 text-[12.5px] text-muted">
            Excerpts are quotes from the call transcripts. They are context for a clinician, not a diagnosis.
          </p>
        </Card>

        <Card className="flex flex-col p-5 sm:p-6">
          <Label>Consent &amp; status</Label>
          <ul className="mt-3 flex flex-col gap-3 text-[14px] text-ink2">
            <li className="flex items-start gap-2">
              <CheckCircle2 aria-hidden="true" className={cn("mt-0.5 size-4 shrink-0", d.consent.speech_analysis_with_clinician ? "text-ink" : "text-accent")} />
              <span>
                Speech measures shared with a clinician:{" "}
                <span className="font-medium text-ink">
                  {d.consent.speech_analysis_with_clinician ? "yes, consent on file" : "no consent on file"}
                </span>
              </span>
            </li>
            <li>
              Flag raised {fmtDateTime(f.created_at)} · {fmtInt(f.weeks_sustained)} weeks sustained · status{" "}
              <span className="font-medium text-ink">{flagStatusLabel(f.status)}</span>
            </li>
            <li>
              {d.evidence.filter((e) => e.recorded_on_flag).length} of {d.evidence.length} metrics were recorded with the
              flag; the rest are recomputed here from the same calls.
            </li>
          </ul>
          <p className="mt-auto pt-4 text-[13px] text-muted">
            Research prototype, not a diagnosis. Changes in conversation are for a clinician to review — never
            told to the resident, never sent to family.
          </p>
          <Link to="/alerts" className={buttonVariants({ variant: "secondary", size: "sm", className: "mt-4 self-start" })}>
            Back to Alerts
            <ArrowRight aria-hidden="true" />
          </Link>
        </Card>
      </section>

      <p className="vd-lfoot">
        Numbers shown: {DASH} means not yet computed. Every value on this page is recomputed from the same calls with
        the same rule the weekly check runs.
      </p>
    </QuietPageD>
  );
}
