import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CircleDollarSign,
  Clock,
  ShieldCheck,
  Target,
} from "lucide-react";
import { Link } from "react-router-dom";
import { JudgeDistributionChart, SCORE_COLORS } from "@/components/charts/JudgeDistributionChart";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { CountUp, GrowBar } from "@/components/motion/Motion";
import { Card, Label, Numeral } from "@/components/ui/card";
import { Kpi } from "@/components/ui/kpi";
import { Separator, Table, Td, Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import {
  alertKindLabel,
  DASH,
  familyModeLabel,
  fmtDate,
  fmtDateTime,
  fmtDuration,
  fmtInt,
  fmtMs,
  fmtNum,
  fmtPct,
  humanize,
  levelLabel,
  shortName,
  updateStatusLabel,
} from "@/lib/format";
import type { AnalyticsResponse, LatencyStage, TimingStat } from "@/lib/types";
import { cn } from "@/lib/utils";

function SectionCard({
  id,
  label,
  title,
  lede,
  children,
  className,
}: {
  id?: string;
  label: string;
  title: string;
  lede?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <LedgerSection id={id} label={label} title={title} lede={lede} className={className}>
      <Card className="p-5 sm:p-6 lg:p-7">
        <div>{children}</div>
      </Card>
    </LedgerSection>
  );
}

function LatencyBars({ stages }: { stages: LatencyStage[] }) {
  const max = Math.max(1, ...stages.map((s) => Math.max(s.p50_ms ?? 0, s.p95_ms ?? 0)));
  return (
    <div className="flex flex-col gap-3">
      {stages.map((s, i) => {
        const p50 = s.p50_ms ?? 0;
        const p95 = s.p95_ms ?? 0;
        return (
          <div key={s.stage} className="grid grid-cols-[minmax(120px,200px)_1fr_auto] items-center gap-3 sm:gap-4">
            <div className="min-w-0">
              <p className="truncate text-[13.5px] font-medium text-ink">{s.label}</p>
              <p className="text-[11.5px] text-muted">{s.stage} · n={fmtInt(s.n)}</p>
            </div>
            <div className="relative h-5 rounded-md bg-sunken" role="img" aria-label={`${s.label}: p50 ${fmtMs(s.p50_ms)}, p95 ${fmtMs(s.p95_ms)}`}>
              <GrowBar
                index={i}
                pct={Math.max(1, (p50 / max) * 100)}
                className="absolute inset-y-0 left-0 rounded-md bg-signal"
              />
              <div
                className="absolute -top-0.5 h-6 w-[3px] rounded-full bg-ink"
                style={{ left: `calc(${Math.max(1, (p95 / max) * 100)}% - 1px)` }}
                title={`p95 ${fmtMs(s.p95_ms)}`}
              />
            </div>
            <div className="w-[132px] text-right text-[12.5px] text-ink2 tabular sm:w-[170px]">
              <span className="font-semibold text-ink">p50 {fmtMs(s.p50_ms)}</span>
              <span className="ml-2 text-muted">p95 {fmtMs(s.p95_ms)}</span>
            </div>
          </div>
        );
      })}
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-ink2">
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-2.5 w-4 rounded-sm bg-signal" /> p50 across calls
        </span>
        <span className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block h-3.5 w-[3px] rounded-full bg-ink" /> p95 marker
        </span>
        <span className="text-muted">Bars scaled to the slowest stage (whole reply).</span>
      </p>
    </div>
  );
}

function TimingBlock({ title, stat }: { title: string; stat: TimingStat }) {
  const none = stat.avg_seconds == null;
  return (
    <div className="vd-lwell p-4 sm:p-5">
      <Label>{title}</Label>
      {none ? (
        <p className="mt-2 text-[14px] text-ink2">
          <span className="font-display text-[24px] font-semibold text-muted">{DASH} not yet computed</span>
          <br />
          {stat.reason || "No alert in this data mode has both timestamps."}
        </p>
      ) : (
        <>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <Numeral className="text-[34px]">{fmtDuration(stat.avg_seconds)}</Numeral>
            <span className="text-[13.5px] text-ink2">average · median {fmtDuration(stat.median_seconds)} · max {fmtDuration(stat.max_seconds)}</span>
          </div>
          <p className="mt-1 text-[12.5px] text-muted">
            {fmtInt(stat.n)} alert{stat.n === 1 ? "" : "s"} with both timestamps. {stat.basis}
          </p>
          {stat.samples && stat.samples.length > 0 ? (
            <div className="mt-3">
              <Table>
                <thead>
                  <tr>
                    <Th>Resident</Th>
                    <Th>Level · kind</Th>
                    <Th className="text-right">Took</Th>
                  </tr>
                </thead>
                <tbody>
                  {stat.samples.map((s) => (
                    <tr key={s.alert_id}>
                      <Td className="font-medium text-ink">{s.resident ? shortName(s.resident) : "System"}</Td>
                      <Td>
                        {levelLabel(s.level)} · {alertKindLabel(s.kind)}
                      </Td>
                      <Td className="text-right tabular">{fmtDuration(s.seconds)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}

export function AnalyticsPage() {
  const { state, reload } = useApi<AnalyticsResponse>("/api/v2/analytics");

  if (state.status === "loading") {
    return (
      <QuietPageD
        eyebrow="The receipts · pilot household · 60 days"
        title="The deep dive — for the people who want receipts."
        subtitle="Latency by stage, how the judge scores spread, guardrail pass rate, judge–human agreement, alert timing, and what we deliberately have not built. Nothing here is needed to follow the story; it is here for whoever asks to see the working."
        testId="ledger-analytics-page"
      hero
      >
        <div className="vd-lgrid mt-5 lg:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <LoadingState key={i} label="Loading analytics…" rows={4} />
          ))}
        </div>
      </QuietPageD>
    );
  }
  if (state.status === "error") {
    return (
      <QuietPageD
        eyebrow="The receipts · pilot household · 60 days"
        title="The deep dive — for the people who want receipts."
        subtitle="Latency by stage, how the judge scores spread, guardrail pass rate, judge–human agreement, alert timing, and what we deliberately have not built."
        testId="ledger-analytics-page"
      hero
      >
        <div className="mt-5">
          <ErrorState title="Could not load analytics" message={state.error} onRetry={reload} />
        </div>
      </QuietPageD>
    );
  }

  const d = state.data;
  const lat = d.latency;
  const totalStage = lat.stages.find((s) => s.stage === "total") ?? null;
  const subStages = lat.stages.filter((s) => s.stage !== "total");
  const jd = d.judge_distribution;
  const g = d.guardrails;
  const ag = d.agreement;
  const mem = d.memory_recall;

  return (
    <QuietPageD
      eyebrow="The receipts · pilot household · 60 days"
      title="The deep dive — for the people who want receipts."
      subtitle="Latency by stage, how the judge scores spread, guardrail pass rate, judge–human agreement, alert timing, and what we deliberately have not built. Nothing here is needed to follow the story; it is here for whoever asks to see the working."
      testId="ledger-analytics-page"
      hero
      aside={
        <Link to="/story" className={buttonVariants({ variant: "secondary", size: "sm" })}>
          <ArrowLeft aria-hidden="true" />
          Back to the Proof
        </Link>
      }
    >
      <div className="flex flex-col">
        {/* Agreement is the trust centre — anchor target from the Story proof row and demo. */}
        <div id="agreement" className="scroll-mt-28">
          <SectionCard
            label="Judge agreement · the trust centre"
            title="An independent judge, checked against people."
            lede="A different model family scored each call 1–5 on five dimensions. Two people labelled 10 of the same calls. Quadratic-weighted κ measures how far they agree beyond chance; the target is 0.60."
          >
            {ag.kappa == null ? (
              <EmptyState title="Agreement not yet computed" body={ag.reason || "No human labels on judged calls in this data mode."} />
            ) : (
              <>
                <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
                  <Kpi
                    size="lg"
                    label="Overall κ"
                    value={fmtNum(ag.kappa, 2)}
                    unit={`target ${fmtNum(ag.target, 2)}`}
                    sub={`${fmtInt(ag.n_pairs)} pairs · ${fmtInt(ag.calls)} calls · ${fmtInt(ag.labelers)} labelers`}
                    info="Quadratic-weighted Cohen's κ between the judge and two human labelers over the same calls. 0 is chance, 1 is perfect; the target is 0.60."
                  />
                  <div className="flex flex-wrap items-center gap-2 pb-1">
                    {ag.meets_target ? (
                      <Badge variant="neutral">
                        <Check aria-hidden="true" />
                        Meets target
                      </Badge>
                    ) : (
                      <Badge variant="accent">
                        <AlertTriangle aria-hidden="true" />
                        Below target
                      </Badge>
                    )}
                    <span className="text-[13.5px] text-ink2">
                      {fmtInt(ag.same)} exact matches ({fmtPct(ag.same != null && ag.n_pairs ? ag.same / ag.n_pairs : null)})
                    </span>
                  </div>
                </div>

                {ag.per_dimension && ag.per_dimension.length > 0 ? (
                  <div className="mt-5 max-w-[760px]">
                    <Table>
                      <thead>
                        <tr>
                          <Th>Dimension</Th>
                          <Th className="text-right">Pairs</Th>
                          <Th className="text-right">Exact matches</Th>
                          <Th className="text-right">κ</Th>
                          <Th className="w-[38%]">Against target</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {ag.per_dimension.map((dim, dimIndex) => {
                          const k = dim.kappa ?? 0;
                          const pct = Math.max(0, Math.min(100, (k / 1) * 100));
                          const targetPct = (ag.target ?? 0.6) * 100;
                          return (
                            <tr key={dim.key}>
                              <Td className="font-medium text-ink">{dim.label}</Td>
                              <Td className="text-right tabular">{fmtInt(dim.n)}</Td>
                              <Td className="text-right tabular">
                                {fmtInt(dim.same)} / {fmtInt(dim.n)}
                              </Td>
                              <Td className="text-right font-semibold text-ink tabular">{fmtNum(dim.kappa, 2)}</Td>
                              <Td>
                                <div className="relative h-2 w-full rounded-full bg-sunken">
                                  <GrowBar index={dimIndex} pct={pct} className="h-full rounded-full bg-signal" />
                                  <div
                                    className="absolute -top-1 h-4 w-[2px] bg-muted"
                                    style={{ left: `${targetPct}%` }}
                                    aria-hidden="true"
                                  />
                                </div>
                              </Td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </Table>
                    <p className="mt-2 text-[12.5px] text-muted">
                      κ runs from 0 (chance) to 1 (perfect). The tick marks the {fmtNum(ag.target, 2)} target.
                    </p>
                  </div>
                ) : null}

                {ag.disagreement_example ? (
                  <div className="vd-lwell mt-6 p-4 sm:p-5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Label>One honest disagreement</Label>
                      <span className="text-[13px] text-ink2">
                        {ag.disagreement_example.resident} · call {fmtDate(ag.disagreement_example.date, true)} ·{" "}
                        {ag.disagreement_example.labeler}
                      </span>
                    </div>
                    <p className="mt-1 text-[13.5px] text-ink2">
                      {ag.disagreement_example.note || "The pair with the largest squared gap between a person and the judge."}
                    </p>
                    <div className="mt-3 max-w-[560px]">
                      <Table>
                        <thead>
                          <tr>
                            <Th>Dimension</Th>
                            <Th className="text-right">Person</Th>
                            <Th className="text-right">Judge</Th>
                            <Th className="text-right">Gap</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {ag.disagreement_example.dimensions.map((dim) => {
                            const gap = dim.human != null && dim.judge != null ? Math.abs(dim.judge - dim.human) : null;
                            return (
                              <tr key={dim.key}>
                                <Td className="font-medium text-ink">{dim.label}</Td>
                                <Td className="text-right tabular">{fmtInt(dim.human)}</Td>
                                <Td className="text-right tabular">{fmtInt(dim.judge)}</Td>
                                <Td className={cn("text-right tabular", gap ? "font-semibold text-ink" : "text-muted")}>
                                  {gap ? gap : "same"}
                                </Td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </Table>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </SectionCard>
        </div>

        {/* Latency */}
        <SectionCard
          label="Latency"
          title="Fast enough to feel like a conversation."
          lede="Per-stage medians from stored call tech metrics. The whole-reply figure is the one a resident feels; the stages show where the time goes."
        >
          {lat.n_calls === 0 || lat.stages.length === 0 ? (
            <EmptyState title="No latency data yet" body={lat.reason || "No calls with tech metrics in this data mode."} />
          ) : (
            <>
              <div className="flex flex-wrap items-end gap-x-10 gap-y-4">
                <Kpi
                  size="lg"
                  label="Whole reply · p50"
                  value={fmtMs(totalStage?.p50_ms)}
                  sub={`across ${fmtInt(lat.n_calls)} calls`}
                  info="Median across calls of each call's stored whole-reply median latency."
                />
                <Kpi
                  size="lg"
                  label="Across calls · p95"
                  value={fmtMs(totalStage?.p95_ms)}
                  sub="95th percentile across calls"
                  info="95th percentile across calls of each call's stored per-stage medians."
                />
                <Kpi
                  label="Stored whole-reply p95"
                  value={fmtMs(totalStage?.stored_p95_median_ms)}
                  unit={`median · max ${fmtMs(totalStage?.stored_p95_max_ms)}`}
                  sub="the per-call p95 figure the call itself recorded"
                  info="Each call stores its own p95; summarised here as the median and maximum across calls."
                />
              </div>
              <Separator className="my-5" />
              <LatencyBars stages={subStages.length > 0 ? [totalStage, ...subStages].filter(Boolean) as LatencyStage[] : lat.stages} />
              <div className="mt-5 max-w-[820px]">
                <Table>
                  <thead>
                    <tr>
                      <Th>Stage</Th>
                      <Th className="text-right">Calls</Th>
                      <Th className="text-right">p50</Th>
                      <Th className="text-right">p95</Th>
                      <Th className="text-right">Min</Th>
                      <Th className="text-right">Max</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {lat.stages.map((s) => (
                      <tr key={s.stage}>
                        <Td className="font-medium text-ink">{s.label}</Td>
                        <Td className="text-right tabular">{fmtInt(s.n)}</Td>
                        <Td className="text-right tabular">{fmtMs(s.p50_ms)}</Td>
                        <Td className="text-right tabular">{fmtMs(s.p95_ms)}</Td>
                        <Td className="text-right tabular">{fmtMs(s.min_ms)}</Td>
                        <Td className="text-right tabular">{fmtMs(s.max_ms)}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                <p className="mt-2 text-[12.5px] text-muted">
                  {lat.basis}
                  {lat.note ? <> {lat.note}.</> : null}
                </p>
              </div>
            </>
          )}
        </SectionCard>

        {/* Judge distribution */}
        <SectionCard
          id="judge"
          label="Judge scores"
          title="How the judge scores spread, dimension by dimension."
          lede={
            jd.model
              ? `Model ${jd.model} — a different family from the companion. Each call is scored 1–5 on five dimensions.`
              : "Each call is scored 1–5 on five dimensions."
          }
        >
          {jd.n_reviews === 0 || jd.dimensions.length === 0 ? (
            <EmptyState title="No judge reviews yet" body={jd.reason || "No judged calls in this data mode."} />
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
                <span className="text-[13.5px] text-ink2">
                  <span className="font-semibold text-ink">{fmtInt(jd.n_reviews)}</span> reviews
                </span>
                <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-ink2">
                  {[1, 2, 3, 4, 5].map((s) => (
                    <li key={s} className="flex items-center gap-1.5">
                      <span aria-hidden="true" className="inline-block size-2.5 rounded-sm" style={{ background: SCORE_COLORS[String(s)] }} />
                      Score {s}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="mt-3 max-w-[760px]">
                <JudgeDistributionChart distribution={jd} />
              </div>
              <div className="mt-4 max-w-[760px]">
                <Table>
                  <thead>
                    <tr>
                      <Th>Dimension</Th>
                      <Th className="text-right">Mean</Th>
                      <Th className="text-right">3</Th>
                      <Th className="text-right">4</Th>
                      <Th className="text-right">5</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {jd.dimensions.map((dim) => (
                      <tr key={dim.key}>
                        <Td className="font-medium text-ink">{dim.label}</Td>
                        <Td className="text-right font-semibold text-ink tabular">{fmtNum(dim.mean, 2)}</Td>
                        <Td className="text-right tabular">{dim.counts["3"] ?? 0}</Td>
                        <Td className="text-right tabular">{dim.counts["4"] ?? 0}</Td>
                        <Td className="text-right tabular">{dim.counts["5"] ?? 0}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                <p className="mt-2 text-[12.5px] text-muted">
                  Scores of 1 and 2: {jd.dimensions.reduce((n, x) => n + (x.counts["1"] ?? 0) + (x.counts["2"] ?? 0), 0)} across all
                  dimensions. Counts are read straight from stored judge reviews.
                </p>
              </div>
            </>
          )}
        </SectionCard>

        {/* Guardrails + memory */}
        <div className="grid gap-4 lg:grid-cols-2">
          <SectionCard
            label="Guardrails"
            title="Pass rate on the rules that keep her safe."
            lede="Ten guardrail checks per reviewed call, run live during the call and again after it."
          >
            {g.total === 0 ? (
              <EmptyState title="No guardrail checks yet" body={g.reason || "No guardrail checks on visible calls in this data mode."} />
            ) : (
              <>
                <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
                  <Kpi
                    size="lg"
                    label="Pass rate"
                    value={fmtPct(g.pass_rate, 1)}
                    unit={`${fmtInt(g.pass)} of ${fmtInt(g.total)} checks`}
                    sub={`${fmtInt(g.pass)} pass · ${fmtInt(g.unsure)} unsure · ${fmtInt(g.fail)} fail`}
                    info={g.basis || "guardrail_checks on visible calls: pass ÷ all checks."}
                  />
                  <div className="flex flex-wrap gap-2 pb-1">
                    <Badge variant="neutral">
                      <Check aria-hidden="true" />
                      {fmtInt(g.pass)} pass
                    </Badge>
                    <Badge variant={g.unsure > 0 ? "outline" : "neutral"}>
                      {g.unsure > 0 ? <AlertTriangle aria-hidden="true" /> : <Check aria-hidden="true" />}
                      {fmtInt(g.unsure)} unsure
                    </Badge>
                    <Badge variant={g.fail > 0 ? "accent" : "neutral"}>
                      {g.fail > 0 ? <AlertTriangle aria-hidden="true" /> : <Check aria-hidden="true" />}
                      {fmtInt(g.fail)} fail
                    </Badge>
                  </div>
                </div>
                <ul className="mt-5 grid gap-2 sm:grid-cols-2">
                  {g.by_guardrail.map((row) => {
                    const clean = row.fail === 0 && row.unsure === 0;
                    return (
                      <li
                        key={row.guardrail}
                        className={cn(
                          "flex items-center justify-between gap-2 rounded-[12px] px-3.5 py-2 text-[13.5px]",
                          clean ? "bg-wash" : "bg-urgent-soft",
                        )}
                      >
                        <span className="flex min-w-0 items-center gap-2 font-medium text-ink">
                          {clean ? (
                            <Check aria-hidden="true" className="mr-1.5 size-3.5 shrink-0 text-muted" />
                          ) : (
                            <AlertTriangle aria-hidden="true" className="mr-1.5 size-3.5 shrink-0 text-accent" />
                          )}
                          {row.label}
                        </span>
                        <span className="shrink-0 text-[12.5px] text-ink2 tabular">
                          {row.pass}/{row.total} pass{row.unsure ? ` · ${row.unsure} unsure` : ""}
                          {row.fail ? ` · ${row.fail} fail` : ""}
                        </span>
                      </li>
                    );
                  })}
                </ul>
                {g.non_pass.length > 0 ? (
                  <div className="mt-5">
                    <Label>Not a clean pass</Label>
                    <ul className="mt-2 flex flex-col gap-2">
                      {g.non_pass.map((n, i) => (
                        <li key={`${n.call_id}-${i}`} className="rounded-[12px] bg-wash px-4 py-3 text-[13.5px]">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant="outline">{humanize(n.result)}</Badge>
                            <span className="font-medium text-ink">{n.label}</span>
                            <span className="text-muted">
                              {shortName(n.resident)} · turn {n.turn_no ?? DASH} · {n.source} check
                            </span>
                          </div>
                          {n.quote ? <p className="mt-1.5 text-ink2">&ldquo;{n.quote}&rdquo;</p> : null}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                <p className="mt-3 text-[12.5px] text-muted">{g.basis}</p>
              </>
            )}
          </SectionCard>

          <SectionCard
            label="Memory recall"
            title="Did the companion remember the right person?"
            lede="Memory checks are written by the judge on each reviewed call: correct, wrong, or unsupported."
          >
            {mem.total == null || mem.total === 0 ? (
              <EmptyState title="No memory checks yet" body={mem.reason || "No memory checks on visible calls in this data mode."} />
            ) : (
              <>
                <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
                  <Kpi
                    size="lg"
                    label="Recall accuracy"
                    value={fmtPct(mem.accuracy)}
                    unit={`${fmtInt(mem.correct)} of ${fmtInt(mem.total)} checks`}
                    sub={`${fmtInt(mem.correct)} correct · ${fmtInt(mem.wrong)} wrong · ${fmtInt(mem.unsupported)} unsupported`}
                    info={mem.basis || "memory_checks on visible calls: correct ÷ all checks."}
                  />
                  <div className="flex flex-wrap gap-2 pb-1">
                    <Badge variant="neutral">
                      <Check aria-hidden="true" />
                      {fmtInt(mem.correct)} correct
                    </Badge>
                    <Badge variant={(mem.wrong ?? 0) > 0 ? "accent" : "neutral"}>
                      {(mem.wrong ?? 0) > 0 ? <AlertTriangle aria-hidden="true" /> : <Check aria-hidden="true" />}
                      {fmtInt(mem.wrong)} wrong
                    </Badge>
                    <Badge variant="neutral">{fmtInt(mem.unsupported)} unsupported</Badge>
                  </div>
                </div>
                {mem.wrong_examples && mem.wrong_examples.length > 0 ? (
                  <ul className="mt-5 flex flex-col gap-2">
                    {mem.wrong_examples.map((w, i) => (
                      <li key={`${w.call_id}-${i}`} className="rounded-[12px] bg-urgent-soft px-4 py-3 text-[13.5px]">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="accent">
                            <AlertTriangle aria-hidden="true" />
                            Wrong recall
                          </Badge>
                          <span className="font-medium text-ink">{w.resident}</span>
                          <span className="text-muted">
                            {fmtDate(w.date, true)} · turn {w.turn_no}
                          </span>
                        </div>
                        <p className="mt-1.5 text-ink2">
                          The companion said &ldquo;{w.claim}&rdquo;. A wrong name is a red flag on its own — it raised
                          an alert that a person closed.
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : null}
                <p className="mt-3 text-[12.5px] text-muted">{mem.basis}</p>
              </>
            )}
          </SectionCard>
        </div>

        {/* Alert timing */}
        <SectionCard
          label="Alert lifecycle"
          title="How fast a person responds."
          lede="Time-to-acknowledge and time-to-close are computed in code from stored timestamps, not from the wall clock."
        >
          <div className="vd-lgrid lg:grid-cols-2">
            <TimingBlock title="Time to acknowledge" stat={d.alerts.time_to_acknowledge} />
            <TimingBlock title="Time to close" stat={d.alerts.time_to_close} />
          </div>
        </SectionCard>

        {/* Mission goals + family updates */}
        <div className="vd-lgrid lg:grid-cols-2">
          <SectionCard label="Mission goals" title="Did the nudges land?" lede="Every goal the planner set for a call ends covered, rolled over, dropped or open.">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {[
                { label: "Covered", n: d.mission_goals.covered },
                { label: "Rolled over", n: d.mission_goals.rolled_over },
                { label: "Dropped", n: d.mission_goals.dropped },
                { label: "Open", n: d.mission_goals.open },
              ].map((x) => (
                <div key={x.label}>
                  <Label>{x.label}</Label>
                  <Numeral className="mt-1 block text-[34px]">
                    <CountUp value={x.n} format={fmtInt} delay={120} />
                  </Numeral>
                </div>
              ))}
            </div>
            <p className="mt-4 text-[13px] text-muted">
              {fmtInt(d.mission_goals.total)} goals in total · {fmtPct(d.mission_goals.total ? d.mission_goals.covered / d.mission_goals.total : null)} covered.
            </p>
          </SectionCard>

          <SectionCard label="Family updates" title="What the family was sent." lede="Modes are set in code: hold on an urgent alert, quiet on an open flag or same-day alert, otherwise normal.">
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {[
                { label: "Sent", n: d.family_updates.sent },
                { label: "Draft", n: d.family_updates.draft },
                { label: "Skipped (hold)", n: d.family_updates.skipped_hold },
                { label: "Read to resident", n: d.family_updates.read_to_resident },
              ].map((x) => (
                <div key={x.label}>
                  <Label>{x.label}</Label>
                  <Numeral className="mt-1 block text-[34px]">
                    <CountUp value={x.n} format={fmtInt} delay={120} />
                  </Numeral>
                </div>
              ))}
            </div>
            <div className="mt-4 max-w-[560px]">
              <Table>
                <thead>
                  <tr>
                    <Th>Resident</Th>
                    <Th>Mode</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.family_updates.updates.map((u) => (
                    <tr key={`${u.resident_id}-${u.week_of}`}>
                      <Td className="font-medium text-ink">{shortName(u.resident)}</Td>
                      <Td>{familyModeLabel(u.mode)}</Td>
                      <Td>{updateStatusLabel(u.status)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </SectionCard>
        </div>

        {/* Cost & quota — muted, deferred */}
        <section aria-label="Cost and quota" className="mt-10">
          <Card className="bg-wash/70 p-5 sm:p-6">
            <div className="flex flex-wrap items-center gap-2">
              <CircleDollarSign aria-hidden="true" className="size-4 text-muted" />
              <Label>Cost &amp; quota</Label>
              <Badge variant="muted">Deferred — not built</Badge>
            </div>
            <h2 className="mt-2 font-display text-[24px] font-semibold tracking-[-0.01em] text-muted">
              Unit economics: — not yet computed.
            </h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <div className="rounded-[12px] bg-surface px-4 py-3">
                <Label>Cost per call</Label>
                <p className="mt-1 text-[16px] font-medium text-muted">— not yet computed</p>
                <p className="mt-0.5 text-[12.5px] text-muted">Token, character and audio counts are stored per stage; no cost rollup exists yet.</p>
              </div>
              <div className="rounded-[12px] bg-surface px-4 py-3">
                <Label>Quota &amp; credit burn</Label>
                <p className="mt-1 text-[16px] font-medium text-muted">— not yet computed</p>
                <p className="mt-0.5 text-[12.5px] text-muted">No quota or credit telemetry is logged yet.</p>
              </div>
            </div>
            <p className="mt-3 max-w-[64ch] text-[13px] text-muted">{d.cost_quota.reason}</p>
          </Card>
        </section>
      </div>

      <div className="vd-lfoot">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck aria-hidden="true" className="size-3.5" />
          Research prototype, not a diagnosis.
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Clock aria-hidden="true" className="size-3.5" />
          As of {fmtDateTime(d.as_of)}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Target aria-hidden="true" className="size-3.5" />
          Data mode: {d.data_mode}
        </span>
        {d.story_overlay ? (
          <span>
            Story overlay: {d.story_overlay.present ? `${fmtInt(d.story_overlay.synthetic_calls)} synthetic calls` : "not loaded"}
          </span>
        ) : null}
      </div>
    </QuietPageD>
  );
}
