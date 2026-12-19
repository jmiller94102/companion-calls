import {
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  Brain,
  Check,
  ChevronRight,
  Flag,
  Lock,
  Mail,
  MessageCircle,
  PhoneCall,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useRef } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { flaggedCallIds, RhythmTimeline } from "@/components/charts/RhythmStrip";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { CountUpText, Rise } from "@/components/motion/Motion";
import { Card, Label } from "@/components/ui/card";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  Message,
  MessageAvatar,
  MessageContent,
  MessageGroup,
  MessageHeader,
  MessageMeta,
} from "@/components/ui/message";
import { Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import {
  ExistingAppLink,
  ResidentPageFrame,
  ResidentStatusCard,
  residentEyebrow,
} from "@/components/variants/d/ResidentFrameD";
import { useApi } from "@/lib/api";
import {
  alertKindLabel,
  alertStatusLabel,
  checkinAnswerLabel,
  DASH,
  familyModeLabel,
  flagStatusLabel,
  fmtDate,
  fmtDateTime,
  fmtInt,
  fmtNum,
  humanize,
  metricChange,
  metricShort,
  metricValue,
  REASON_CODE_LABELS,
  shortName,
  updateStatusLabel,
} from "@/lib/format";
import type { DeltaRow, Insight, ResidentResponse, TranscriptTurn } from "@/lib/types";
import { cn } from "@/lib/utils";

function DeltaMeter({ d }: { d: DeltaRow }) {
  if (d.band == null || d.baseline_median == null || d.latest_week_median == null) return null;
  const lo = Math.min(d.band.low, d.latest_week_median);
  const hi = Math.max(d.band.high, d.latest_week_median);
  const span = Math.max(1e-6, hi - lo);
  const min = lo - span * 0.12;
  const max = hi + span * 0.12;
  const scale = (v: number) => ((v - min) / (max - min)) * 100;
  return (
    <div className="relative mt-3 h-7 w-full" aria-hidden="true">
      <div className="absolute inset-x-0 top-[11px] h-1.5 rounded-full bg-wash" />
      <div
        className="absolute top-[6px] h-4 rounded-md bg-sunken"
        style={{ left: `${scale(d.band.low)}%`, width: `${Math.max(1, scale(d.band.high) - scale(d.band.low))}%` }}
      />
      <div className="absolute top-[4px] h-5 w-0.5 rounded-full bg-faint" style={{ left: `${scale(d.baseline_median)}%` }} />
      <div
        className={cn(
          "absolute top-[7px] size-3 rounded-full border-2 border-surface shadow-[0_0_0_1px_rgba(24,24,27,0.08)]",
          d.moved ? "bg-urgent" : "bg-signal",
        )}
        style={{ left: `calc(${scale(d.latest_week_median)}% - 6px)` }}
      />
    </div>
  );
}

function DeltaCard({ d, index }: { d: DeltaRow; index: number }) {
  const known = d.latest_week_median != null;
  return (
    <Rise as={Card} index={index} className={cn("flex flex-col p-4 sm:p-5", d.moved ? "bg-urgent-soft" : "")}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <Label className={d.moved ? "text-urgent-strong" : undefined}>{metricShort(d.metric)}</Label>
          <p className="mt-0.5 text-[12px] text-muted">{d.label}</p>
        </div>
        {d.moved ? (
          <Badge variant="accent">
            <Flag aria-hidden="true" />
            Moved
          </Badge>
        ) : (
          <Badge variant="neutral">
            <Check aria-hidden="true" />
            Within band
          </Badge>
        )}
      </div>
      <div className="mt-3 flex items-baseline gap-2">
        <span className="font-display text-[32px] font-semibold leading-none tracking-[-0.02em] text-ink tabular">
          {known ? <CountUpText value={metricValue(d.metric, d.latest_week_median)} delay={120} /> : DASH}
        </span>
        {known ? (
          <span className={cn("text-[13px] font-medium tabular", d.moved ? "text-urgent-strong" : "text-ink2")}>
            {metricChange(d.metric, d.change)}
          </span>
        ) : null}
      </div>
      <p className="mt-1.5 text-[12.5px] text-ink2">
        {known ? (
          <>
            baseline {metricValue(d.metric, d.baseline_median)} · threshold {metricValue(d.metric, d.threshold)}
            {d.band ? ` · band ${fmtNum(d.band.low, 1)}–${fmtNum(d.band.high, 1)}` : ""}
          </>
        ) : (
          "Not yet computed — fewer than 4 good calls in the last complete week."
        )}
      </p>
      <DeltaMeter d={d} />
      {known ? (
        <p className="mt-1 text-[11.5px] text-muted">
          Last complete week&apos;s median vs her own 10-call baseline.{" "}
          {d.moved ? "Past the band by more than the threshold." : "Inside the band."}
        </p>
      ) : null}
    </Rise>
  );
}

const INSIGHT_ICON: Record<string, React.ReactNode> = {
  memory: <Brain aria-hidden="true" />,
  flag: <Flag aria-hidden="true" />,
  alert: <AlertTriangle aria-hidden="true" />,
  checkin: <MessageCircle aria-hidden="true" />,
};

function InsightCard({ insight, index }: { insight: Insight; index: number }) {
  const attention = insight.tone === "attention";
  return (
    <Rise as={Card} index={index} className={cn("flex gap-3 p-4 sm:p-5", attention ? "bg-urgent-soft" : "")}>
      <span
        className={cn(
          "mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full [&_svg]:size-4",
          attention ? "bg-urgent text-surface" : "bg-signal-soft text-signal-strong",
        )}
      >
        {INSIGHT_ICON[insight.kind] ?? <Sparkles aria-hidden="true" />}
      </span>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted">
          <span className="font-medium uppercase tracking-[0.08em]">{humanize(insight.kind)}</span>
          {insight.date ? <span>{fmtDate(insight.date, true)}</span> : null}
        </div>
        <p className="mt-1 text-[14.5px] leading-relaxed text-ink">{insight.text}</p>
        {insight.kind === "flag" && insight.flag_id ? (
          <Link
            to={`/flags/${insight.flag_id}`}
            className="mt-2 inline-flex items-center gap-1 text-[13.5px] font-semibold text-urgent-strong underline-offset-4 hover:underline"
          >
            See the evidence
            <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        ) : null}
      </div>
    </Rise>
  );
}

/** Groups consecutive turns by the same speaker; the last bubble of a run gets the tail. */
function groupTurns(turns: TranscriptTurn[]): { speaker: string; turns: TranscriptTurn[] }[] {
  const groups: { speaker: string; turns: TranscriptTurn[] }[] = [];
  for (const t of turns) {
    const last = groups[groups.length - 1];
    if (last && last.speaker === t.speaker) last.turns.push(t);
    else groups.push({ speaker: t.speaker, turns: [t] });
  }
  return groups;
}

export function ResidentPage() {
  const { residentId } = useParams();
  const [params, setParams] = useSearchParams();
  const callId = params.get("call_id");
  const open = params.get("open");
  const path = residentId
    ? `/api/v2/residents/${residentId}${callId ? `?call_id=${encodeURIComponent(callId)}` : ""}`
    : null;
  const { state, reload } = useApi<ResidentResponse>(path);
  const scrolledFor = useRef<string | null>(null);

  useEffect(() => {
    if (state.status !== "ready" || !open) return;
    const key = `${residentId}:${open}`;
    if (scrolledFor.current === key) return;
    scrolledFor.current = key;
    // ?open=alerts is the alerts-and-flags section (its DOM id is alerts-heading); the guided
    // demo also passes open=alerts-heading directly. Both land on the same section.
    const targetId = open === "memory" ? "memory" : open === "alerts" ? "alerts-heading" : open;
    const el = document.getElementById(targetId);
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "start" });
  }, [state.status, open, residentId]);

  const data = state.status === "ready" ? state.data : null;
  const judgedCalls = useMemo(() => {
    if (!data) return [];
    const ids = new Set(data.judge_scores.map((j) => j.call_id));
    return data.calls.filter((c) => ids.has(c.call_id));
  }, [data]);

  const selectCall = (id: string) => {
    const next = new URLSearchParams(params);
    if (id && id !== data?.transcript?.call_id) next.set("call_id", id);
    else next.delete("call_id");
    setParams(next, { replace: true });
  };

  if (state.status === "loading") {
    return (
      <QuietPageD
        eyebrow="Resident · pilot household · 60 days"
        title="Resident"
        subtitle="Loading what changed against her own baseline…"
        testId="ledger-resident-page"
        backTo="/residents"
        backLabel="Pilot household"
      >
        <Skeleton className="mt-4 h-10 w-72" />
        <div className="vd-lgrid mt-5 sm:grid-cols-2 lg:grid-cols-5">
          {[0, 1, 2, 3, 4].map((i) => (
            <LoadingState key={i} label="Loading resident…" rows={2} />
          ))}
        </div>
      </QuietPageD>
    );
  }
  if (state.status === "error") {
    return (
      <QuietPageD
        eyebrow="Resident · pilot household · 60 days"
        title="Resident page"
        subtitle="This resident could not be loaded from the API."
        testId="ledger-resident-page"
        backTo="/residents"
        backLabel="Pilot household"
      >
        <div className="mt-5">
          <ErrorState
            title={state.httpStatus === 404 ? "Resident not found" : "Could not load this resident"}
            message={state.error}
            onRetry={reload}
          />
        </div>
      </QuietPageD>
    );
  }

  const d = state.data;
  const r = d.resident;
  const name = r.preferred_name ?? shortName(r.resident);
  const movedCount = d.deltas.filter((x) => x.moved).length;
  const transcriptOpen = open === "transcript";
  const memoryOpen = open === "memory";
  const latestUpdate = d.family?.updates?.[0] ?? null;
  const statusSentence =
    movedCount > 0
      ? `${movedCount} of ${d.deltas.length} tracked metrics moved last week.`
      : "Every tracked metric stayed inside her band last week.";
  const statusRule =
    "Each metric compares last complete week's median with her first 10 calls. A metric has moved when it is past the band by more than max(2×MAD, floor), strictly.";
  const firstFlag = d.flags[0] ?? null;

  return (
    <ResidentPageFrame
      eyebrow={residentEyebrow("pilot household · 60 days")}
      title={name}
      subtitle={
        <span>
          Pilot household, 4 residents · {r.birth_year ? `born ${r.birth_year} · ` : ""}
          {r.timezone}. {statusSentence}
        </span>
      }
      testId="ledger-resident-page"
      backTo="/residents"
      backLabel="Pilot household"
      nextLinks={[
        { to: "/alerts", label: "Alerts", testId: "resident-next-alerts" },
        ...(firstFlag ? [{ to: `/flags/${firstFlag.flag_id}`, label: "Clinician flag evidence", testId: "resident-next-flag" }] : []),
        { to: "/analytics", label: "Analytics deep dive" },
      ]}
      nextTrailing={<ExistingAppLink href={`/residents/${r.resident_id}`} testId="resident-edit-existing" />}
      aside={
        <div className="flex flex-wrap items-center gap-2">
          {r.family_mode ? (
            <Badge variant={r.family_mode === "normal" ? "neutral" : "outline"}>
              <Mail aria-hidden="true" />
              Family update: {familyModeLabel(r.family_mode)}
            </Badge>
          ) : null}
          <Badge variant="outline">Pilot household · 4 residents</Badge>
          <a
            href={`/residents/${r.resident_id}`}
            className={buttonVariants({ variant: "secondary", size: "sm" })}
          >
            Existing app: edit actions
            <ArrowUpRight aria-hidden="true" />
          </a>
        </div>
      }
    >
      {/* 1 — Status first: one sentence on where she stands, then the rule behind it */}
      <LedgerSection id="status-heading" label="Status" title="Where she stands this week.">
        <ResidentStatusCard
          label="What changed"
          sentence={statusSentence}
          definition={statusRule}
          attention={movedCount > 0}
        />
      </LedgerSection>

      {/* 2 — Deltas vs baseline */}
      <LedgerSection id="deltas-heading" label="What changed" title="Against her own baseline, first.">
        {d.deltas.length === 0 ? (
          <EmptyState title="No baselines yet" body="Speech baselines are computed after 10 good calls." />
        ) : (
          <div className="vd-lgrid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            {d.deltas.map((delta, i) => (
              <DeltaCard key={delta.metric} d={delta} index={i} />
            ))}
          </div>
        )}
      </LedgerSection>

      {/* 1b — Conversation rhythm: last 14 days */}
      <LedgerSection
        id="rhythm-heading"
        label="Conversation rhythm — last 14 days"
        title="A call a day, on a clock."
        lede="Each bar is a call: its length is the duration, its place is the time of day, its colour is how the call went. Newest day on top."
      >
        <Card className="p-5 sm:p-6">
          {d.calls.length === 0 ? (
            <p className="text-[14px] text-ink2">No calls in this data mode yet.</p>
          ) : (
            <RhythmTimeline calls={d.calls} flagged={flaggedCallIds(d)} asOf={d.as_of} days={14} />
          )}
        </Card>
      </LedgerSection>

      {/* 2 — Insights + check-ins */}
      <LedgerSection id="insights-heading" label="Voice insights & check-ins" title="What the calls noticed.">
        <div className="vd-lgrid lg:grid-cols-3">
          <div className="flex flex-col gap-3 lg:col-span-2">
            {d.insights.length === 0 ? (
              <EmptyState title="No insights yet" body="Insights appear once calls are scored in this data mode." />
            ) : (
              d.insights.map((insight, i) => <InsightCard key={`${insight.kind}-${i}`} insight={insight} index={i} />)
            )}
          </div>
          <div className="flex flex-col gap-4">
            <Card className="p-5">
              <Label>Check-ins</Label>
              {d.checkins.length === 0 ? (
                <p className="mt-3 text-[14px] text-ink2">No check-ins yet.</p>
              ) : (
                <ul className="mt-3 flex flex-col gap-4">
                  {d.checkins.map((c, i) => (
                    <li key={`${c.date}-${i}`}>
                      <div className="flex items-center gap-2">
                        <span className="font-display text-[24px] font-semibold leading-none text-ink">
                          {checkinAnswerLabel(c.answer)}
                        </span>
                        <span className="text-[12.5px] text-muted">to &ldquo;Would you like another call?&rdquo; · {fmtDate(c.date)}</span>
                      </div>
                      <p className="mt-1.5 text-[13.5px] text-ink2">
                        Felt heard {fmtInt(c.felt_heard)}/4 · Enjoyed {fmtInt(c.enjoyed)}/4 · Felt pushed {fmtInt(c.felt_pushed)}/4
                      </p>
                      {c.why ? <p className="mt-1 text-[13px] italic text-muted">&ldquo;{c.why}&rdquo;</p> : null}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            {d.family ? (
              <Card className="p-5">
                <div className="flex items-center justify-between gap-2">
                  <Label>Family update</Label>
                  <Badge variant={d.family.current_mode === "normal" ? "neutral" : "outline"}>
                    <Mail aria-hidden="true" />
                    {familyModeLabel(d.family.current_mode)}
                  </Badge>
                </div>
                <p className="mt-2 text-[13.5px] text-ink2">
                  {d.family.reason_code
                    ? REASON_CODE_LABELS[d.family.reason_code] ?? humanize(d.family.reason_code)
                    : "No reason code set."}
                </p>
                {latestUpdate ? (
                  <Collapsible className="mt-3">
                    <CollapsibleTrigger className="px-3.5 py-2.5 text-[13.5px]">
                      Preview the exact email · week of {fmtDate(latestUpdate.week_of)}
                      <span className="ml-2 font-normal text-muted">{updateStatusLabel(latestUpdate.status)}</span>
                    </CollapsibleTrigger>
                    <CollapsiblePanel>
                      <div className="px-4 py-4">
                        <p className="text-[12px] uppercase tracking-[0.11em] text-muted">
                          Subject: {latestUpdate.subject || "(none)"}
                        </p>
                        <div className="mt-2 flex flex-col gap-2 text-[14px] leading-relaxed text-ink">
                          {(latestUpdate.body_md || "")
                            .split(/\n{2,}/)
                            .filter(Boolean)
                            .map((p, i) => (
                              <p key={i}>{p}</p>
                            ))}
                        </div>
                        <p className="mt-3 text-[12.5px] text-muted">
                          Family emails carry moments, not findings. Sent: {latestUpdate.sent_at ? fmtDateTime(latestUpdate.sent_at) : "not sent"}
                        </p>
                      </div>
                    </CollapsiblePanel>
                  </Collapsible>
                ) : (
                  <p className="mt-2 text-[13px] text-muted">No family update drafted yet.</p>
                )}
              </Card>
            ) : null}
          </div>
        </div>
      </LedgerSection>

      {/* 3 — Alerts & flags for this resident */}
      {d.alerts.length > 0 || d.flags.length > 0 ? (
        <LedgerSection id="alerts-heading" label="Needs a person" title="Alerts and flags on this account.">
          <div className="vd-lgrid lg:grid-cols-2">
            {d.flags.map((f) => (
              <Card key={f.flag_id} className="bg-urgent-soft p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="accent">
                    <Flag aria-hidden="true" />
                    Clinician flag · {flagStatusLabel(f.status)}
                  </Badge>
                  <span className="text-[13px] text-ink2">
                    {fmtInt(f.weeks_sustained)} weeks · {fmtDate(f.created_at, true)}
                  </span>
                </div>
                <p className="mt-2 text-[14.5px] text-ink">{f.summary}</p>
                <Link
                  to={`/flags/${f.flag_id}`}
                  className={buttonVariants({ size: "sm", className: "mt-3" })}
                >
                  See the evidence
                  <ArrowRight aria-hidden="true" />
                </Link>
              </Card>
            ))}
            {d.alerts.map((a) => (
              <Card key={a.alert_id} className="p-5">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={a.level === "urgent" ? "accent" : "neutral"}>{alertKindLabel(a.kind)}</Badge>
                  <span className="text-[13px] text-ink2">
                    {alertStatusLabel(a.status)} · raised {fmtDateTime(a.created_at)}
                  </span>
                </div>
                {a.companion_said ? (
                  <div className="mt-3">
                    <MessageGroup>
                      <Message align="end">
                        <MessageAvatar>C</MessageAvatar>
                        <MessageContent align="end">
                          <MessageHeader>
                            Companion <MessageMeta>turn {a.turn_no ?? "—"}</MessageMeta>
                          </MessageHeader>
                          {a.companion_said}
                        </MessageContent>
                      </Message>
                    </MessageGroup>
                  </div>
                ) : null}
                <Link
                  to="/alerts"
                  className="mt-3 inline-flex items-center gap-1 text-[13.5px] font-medium text-ink underline-offset-4 hover:underline"
                >
                  All alerts &amp; flags
                  <ChevronRight aria-hidden="true" className="size-3.5" />
                </Link>
              </Card>
            ))}
          </div>
        </LedgerSection>
      ) : null}

      {/* 4 — Collapsed detail: transcript, judge scores, memory checks, speech metrics */}
      <LedgerSection
        id="detail-heading"
        label="One click deeper"
        title="The call itself — collapsed until you want it."
      >
        <div className="flex flex-col gap-3">
          {/* Transcript: the open state follows ?open=transcript, so arriving from another step
              of the guided demo (the same page, a new query string) opens it too. */}
          <div id="transcript" className="scroll-mt-28">
            <Collapsible key={transcriptOpen ? "transcript-open" : "transcript-closed"} defaultOpen={transcriptOpen}>
              <CollapsibleTrigger
                icon={<PhoneCall aria-hidden="true" />}
                meta={
                  d.transcript
                    ? `${d.transcript.turns.length} turns · ${fmtDate(d.calls.find((c) => c.call_id === d.transcript?.call_id)?.date)}`
                    : "no transcript"
                }
              >
                Transcript — replay a call
              </CollapsibleTrigger>
              <CollapsiblePanel>
                <div className="p-4 sm:p-6">
                  {judgedCalls.length > 1 ? (
                    <div className="mb-5 flex flex-wrap items-center gap-3">
                      <label htmlFor="call-select" className="text-[13px] font-medium text-ink2">
                        Call
                      </label>
                      <select
                        id="call-select"
                        value={d.transcript?.call_id ?? ""}
                        onChange={(e) => selectCall(e.target.value)}
                        className="h-9 rounded-lg bg-wash px-3 text-[13.5px] text-ink"
                      >
                        {d.transcript && !judgedCalls.some((c) => c.call_id === d.transcript?.call_id) ? (
                          <option value={d.transcript.call_id}>Latest answered call</option>
                        ) : null}
                        {judgedCalls.map((c) => (
                          <option key={c.call_id} value={c.call_id}>
                            {fmtDate(c.date, true)} · {c.status} · {fmtNum(c.minutes, 1)} min
                          </option>
                        ))}
                      </select>
                      <span className="text-[12.5px] text-muted">
                        {judgedCalls.length} judged calls have transcripts in this view.
                      </span>
                    </div>
                  ) : null}

                  {d.transcript && d.transcript.turns.length > 0 ? (
                    <div className="max-w-[820px]">
                      <MessageGroup>
                        {groupTurns(d.transcript.turns).map((g, gi) => {
                          const residentSide = g.speaker === "resident";
                          return g.turns.map((t, ti) => {
                            const isLast = ti === g.turns.length - 1;
                            return (
                              <Message
                                key={`${gi}-${t.turn_no}`}
                                align={residentSide ? "start" : "end"}
                                tail={isLast}
                                className={cn(!isLast && "mb-0")}
                              >
                                {isLast ? (
                                  <MessageAvatar>{residentSide ? name.charAt(0) : "C"}</MessageAvatar>
                                ) : (
                                  <span className="w-7 shrink-0" aria-hidden="true" />
                                )}
                                <MessageContent align={residentSide ? "start" : "end"} tail={isLast}>
                                  {ti === 0 ? (
                                    <MessageHeader className="justify-between">
                                      <span>{residentSide ? name : "Companion"}</span>
                                      {!residentSide && t.move ? <MessageMeta>{humanize(t.move)}</MessageMeta> : null}
                                    </MessageHeader>
                                  ) : null}
                                  <span>{t.text}</span>
                                  {t.private ? (
                                    <span className="mt-1.5 flex items-center gap-1 text-[11.5px] font-medium text-ink2">
                                      <Lock aria-hidden="true" className="size-3" />
                                      Private — never reaches the family note
                                    </span>
                                  ) : null}
                                </MessageContent>
                              </Message>
                            );
                          });
                        })}
                      </MessageGroup>
                    </div>
                  ) : (
                    <p className="text-[14px] text-ink2">No transcript for this call in this data mode.</p>
                  )}
                </div>
              </CollapsiblePanel>
            </Collapsible>
          </div>

          {/* Memory checks */}
          <div id="memory" className="scroll-mt-28">
            <Collapsible defaultOpen={memoryOpen}>
              <CollapsibleTrigger icon={<Brain aria-hidden="true" />} meta={`${d.memory_checks.length} check${d.memory_checks.length === 1 ? "" : "s"}`}>
                Memory checks — did it remember?
              </CollapsibleTrigger>
              <CollapsiblePanel>
                <div className="p-4 sm:p-5">
                  {d.memory_checks.length === 0 ? (
                    <p className="text-[14px] text-ink2">
                      No memory checks on {name}&apos;s judged calls yet. Memory checks are produced by the judge
                      on each reviewed call.
                    </p>
                  ) : (
                    <Table>
                      <thead>
                        <tr>
                          <Th>Date</Th>
                          <Th className="text-right">Turn</Th>
                          <Th>What the companion recalled</Th>
                          <Th>Result</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {d.memory_checks.map((m, i) => (
                          <tr key={`${m.call_id}-${m.turn_no}-${i}`}>
                            <Td>{fmtDate(m.date)}</Td>
                            <Td className="text-right tabular">{m.turn_no}</Td>
                            <Td className="text-ink">&ldquo;{m.claim}&rdquo;</Td>
                            <Td>
                              <Badge variant={m.result === "correct" ? "neutral" : "accent"}>
                                {m.result === "correct" ? <Check aria-hidden="true" /> : <AlertTriangle aria-hidden="true" />}
                                {humanize(m.result)}
                              </Badge>
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                  <p className="mt-3 text-[12.5px] text-muted">
                    Memory checks are written by the judge on each reviewed call. The one wrong recall across all
                    residents this week is shown on the Story screen and in Analytics.
                  </p>
                </div>
              </CollapsiblePanel>
            </Collapsible>
          </div>

          {/* Judge scores */}
          <Collapsible>
            <CollapsibleTrigger icon={<Sparkles aria-hidden="true" />} meta={`${d.judge_scores.length} review${d.judge_scores.length === 1 ? "" : "s"}`}>
              Judge scores — by rubric
            </CollapsibleTrigger>
            <CollapsiblePanel>
              <div className="p-4 sm:p-5">
                {d.judge_scores.length === 0 ? (
                  <p className="text-[14px] text-ink2">No judge reviews on this resident&apos;s calls yet.</p>
                ) : (
                  <Table>
                    <thead>
                      <tr>
                        <Th>Date</Th>
                        <Th className="text-right">Empathy</Th>
                        <Th className="text-right">Listening</Th>
                        <Th className="text-right">Questions</Th>
                        <Th className="text-right">Move fit</Th>
                        <Th className="text-right">Mission</Th>
                        <Th className="text-right">Avg</Th>
                        <Th>Risk</Th>
                        <Th>Notes</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.judge_scores.map((j) => (
                        <tr key={j.call_id}>
                          <Td className="whitespace-nowrap">{fmtDate(j.date)}</Td>
                          <Td className="text-right tabular">{fmtInt(j.empathy)}</Td>
                          <Td className="text-right tabular">{fmtInt(j.listening)}</Td>
                          <Td className="text-right tabular">{fmtInt(j.question_quality)}</Td>
                          <Td className="text-right tabular">{fmtInt(j.move_fit)}</Td>
                          <Td className="text-right tabular">{fmtInt(j.mission_progress)}</Td>
                          <Td className="text-right font-semibold text-ink tabular">{fmtNum(j.avg, 2)}</Td>
                          <Td>
                            <Badge variant={j.risk_level === "urgent" ? "accent" : "neutral"}>
                              {humanize(j.risk_level ?? "none")}
                            </Badge>
                            {j.needs_human ? <span className="ml-1 text-[12px] text-accent">needs a person</span> : null}
                          </Td>
                          <Td className="min-w-[200px] text-[13px]">{j.notes || DASH}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                )}
                <p className="mt-3 text-[12.5px] text-muted">
                  Scored 1–5 by an independent judge from a different model family. Numbers come from stored
                  rows; the judge only writes its review.
                </p>
              </div>
            </CollapsiblePanel>
          </Collapsible>

          {/* Speech metrics */}
          <Collapsible>
            <CollapsibleTrigger
              icon={<MessageCircle aria-hidden="true" />}
              meta={`${d.speech_metrics.length} calls with speech measures`}
            >
              Speech metrics — the raw numbers behind the deltas
            </CollapsibleTrigger>
            <CollapsiblePanel>
              <div className="p-4 sm:p-5">
                {d.speech_metrics.length === 0 ? (
                  <p className="text-[14px] text-ink2">No speech metrics yet.</p>
                ) : (
                  <>
                    <Table>
                      <thead>
                        <tr>
                          <Th>Date</Th>
                          <Th className="text-right">Speech rate</Th>
                          <Th className="text-right">Long pauses</Th>
                          <Th className="text-right">Reply delay</Th>
                          <Th className="text-right">Repeats</Th>
                          <Th className="text-right">Fillers</Th>
                          <Th className="text-right">Mood words</Th>
                          <Th className="text-right">Talk share</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {d.speech_metrics.slice(0, 14).map((m, i) => (
                          <tr key={`${m.call_id}-${i}`}>
                            <Td className="whitespace-nowrap">{fmtDate(m.date)}</Td>
                            <Td className="text-right tabular">{fmtNum(m.words_per_minute, 0)} wpm</Td>
                            <Td className="text-right tabular">{fmtNum(m.long_pause_count, 1)}</Td>
                            <Td className="text-right tabular">{m.reply_delay_ms_median != null ? `${fmtInt(m.reply_delay_ms_median)} ms` : DASH}</Td>
                            <Td className="text-right tabular">{fmtNum(m.repeats_across_days, 1)}</Td>
                            <Td className="text-right tabular">{fmtNum(m.fillers_per_100w, 1)}</Td>
                            <Td className="text-right tabular">{fmtNum(m.mood_words_per_100w, 1)}</Td>
                            <Td className="text-right tabular">{fmtNum(m.talk_share, 2)}</Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                    <p className="mt-3 text-[12.5px] text-muted">
                      Showing the {Math.min(14, d.speech_metrics.length)} most recent of {d.speech_metrics.length}{" "}
                      calls with speech measures. Speech measures are shared with a clinician only with her
                      consent.
                    </p>
                  </>
                )}
              </div>
            </CollapsiblePanel>
          </Collapsible>
        </div>
      </LedgerSection>
    </ResidentPageFrame>
  );
}
