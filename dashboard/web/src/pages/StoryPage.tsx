import {
  Activity,
  ArrowRight,
  CheckCircle2,
  CircleDollarSign,
  Flag,
  ListChecks,
  Mail,
  PhoneCall,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
  Users,
} from "lucide-react";
import { Link } from "react-router-dom";
import { StoryTrendChart } from "@/components/charts/StoryTrendChart";
import { TrendBars } from "@/components/charts/Sparkline";
import { EmptyState, ErrorState } from "@/components/states";
import { ActionBanner } from "@/components/ui/action-banner";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, Label } from "@/components/ui/card";
import { CountUpText, GrowBar } from "@/components/motion/Motion";
import { Kpi } from "@/components/ui/kpi";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Separator, Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { LiveAlertRowD } from "@/components/variants/d/LiveAlertsD";
import { sortAlertsByLevel, type LiveAlert } from "@/lib/alerts";
import { useApi } from "@/lib/api";
import {
  alertKindLabel,
  alertStatusLabel,
  DASH,
  familyModeLabel,
  fmtDate,
  fmtDateTime,
  fmtInt,
  fmtNum,
  fmtPct,
  fmtSigned,
  levelLabel,
  metricChange,
  metricShort,
  metricValue,
  shortName,
  updateStatusLabel,
} from "@/lib/format";
import { useCountUp } from "@/lib/motion";
import type { FlagSummary, NeedsAlertItem, StoryResponse } from "@/lib/types";
import { cn } from "@/lib/utils";

function StorySkeleton() {
  return (
    <div className="variant-d vd-page vd-qpage vd-ledger" data-testid="ledger-story-page">
      <div className="vd-wrap" role="status" aria-live="polite">
      <span className="sr-only">Loading the story…</span>
      <div className="vd-lgrid mt-5 lg:grid-cols-12">
        <Card className="p-6 lg:col-span-7">
          <Skeleton className="h-4 w-44" />
          <Skeleton className="mt-5 h-24 w-64" />
          <Skeleton className="mt-5 h-4 w-72" />
          <div className="mt-6 flex flex-col gap-3">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-5 w-full" />
            ))}
          </div>
        </Card>
        <div className="vd-lgrid sm:grid-cols-2 lg:col-span-5">
          {[0, 1, 2, 3].map((i) => (
            <Card key={i} className="p-5">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="mt-4 h-10 w-28" />
              <Skeleton className="mt-3 h-4 w-full" />
            </Card>
          ))}
        </div>
      </div>
      <div className="mt-4 grid gap-4 md:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <Card key={i} className="p-5">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="mt-4 h-10 w-24" />
            <Skeleton className="mt-3 h-4 w-full" />
          </Card>
        ))}
      </div>
      </div>
    </div>
  );
}

type Tone = "good" | "drift" | "neutral";

const TONE_DOT: Record<Tone, string> = {
  good: "bg-good",
  drift: "bg-drift",
  neutral: "bg-faint",
};

const TONE_CHIP: Record<Tone, string> = {
  good: "bg-good-soft text-good",
  drift: "bg-drift-soft text-drift",
  neutral: "bg-wash text-ink2",
};

/**
 * One engagement metric with meaning: status dot + verdict word, the number (counts up when
 * it has a value, "None yet" / "—" when it does not) and a plain line saying what it means.
 */
function MeaningStat({
  label,
  value,
  unit,
  status,
  statusLabel,
  meaning,
  testId,
}: {
  label: string;
  value: string;
  unit?: string;
  status: Tone;
  statusLabel: string;
  meaning: string;
  testId: string;
}) {
  const empty = value === DASH || value === "None yet";
  return (
    <li className="flex min-w-0 flex-col gap-1.5" data-testid={testId}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            aria-hidden="true"
            data-testid="meaning-dot"
            data-status={status}
            className={cn("size-2 shrink-0 rounded-full", TONE_DOT[status])}
          />
          <span className="text-[11px] font-semibold uppercase leading-4 tracking-[0.09em] text-muted">{label}</span>
        </div>
        <span
          data-testid="meaning-verdict"
          data-status={status}
          className={cn(
            "inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold leading-4",
            TONE_CHIP[status],
          )}
        >
          {statusLabel}
        </span>
      </div>
      <p className="flex flex-wrap items-baseline gap-x-1.5">
        <span
          data-testid={`${testId}-value`}
          className={cn(
            "font-display font-semibold leading-none tracking-[-0.02em] tabular",
            empty ? "text-[24px] text-ink2" : "text-[30px] text-ink",
          )}
        >
          <CountUpText value={value} />
        </span>
        {unit && !empty ? <span className="text-[13px] text-ink2">{unit}</span> : null}
      </p>
      <p className="text-[13px] leading-snug text-ink2" data-testid={`${testId}-meaning`}>
        {meaning}
      </p>
    </li>
  );
}

/** The open alerts shown inline on the Story home: top 3, urgent first, full quote on hover. */
function StoryAlertsInline({ items }: { items: NeedsAlertItem[] }) {
  const live = items.filter((a) => a.status !== "closed");
  if (live.length === 0) {
    return (
      <p
        className="flex items-center gap-2 rounded-[12px] bg-wash px-4 py-3 text-[13.5px] text-ink2"
        data-testid="story-alerts-none"
      >
        <ShieldCheck aria-hidden="true" className="size-4 shrink-0 text-good" />
        Nobody needs you right now.
      </p>
    );
  }
  const sorted = sortAlertsByLevel(live as LiveAlert[]);
  const top = sorted.slice(0, 3);
  return (
    <div data-testid="story-alerts-inline">
      <div className="vd-well vd-live-well">
        <ul className="vd-alert-list" aria-label="Open alerts">
          {top.map((a, i) => (
            <LiveAlertRowD key={a.alert_id} alert={a} index={i} testId="story-alert-row" />
          ))}
        </ul>
      </div>
      {sorted.length > 3 ? (
        <Link
          to="/alerts"
          className="mt-3 inline-flex items-center gap-1 text-[13.5px] font-medium text-ink underline-offset-4 hover:underline"
          data-testid="story-alerts-view-all"
        >
          View all {sorted.length}
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </Link>
      ) : null}
    </div>
  );
}

function CollapsibleSection({
  icon,
  title,
  meta,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  meta: string;
  children: React.ReactNode;
}) {
  return (
    <Collapsible>
      <CollapsibleTrigger icon={icon} meta={meta}>
        {title}
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <div className="px-4 py-4 sm:px-5 sm:py-5">{children}</div>
      </CollapsiblePanel>
    </Collapsible>
  );
}

export function StoryPage() {
  const { state, reload } = useApi<StoryResponse>("/api/v2/story");

  if (state.status === "loading") return <StorySkeleton />;
  if (state.status === "error") {
    return (
      <div className="variant-d vd-page vd-qpage vd-ledger" data-testid="ledger-story-page">
        <div className="vd-wrap mt-5">
          <ErrorState
            title="Could not load the story"
            message={state.error}
            onRetry={reload}
          />
        </div>
      </div>
    );
  }

  const data = state.data;
  const { hero, calls } = data;

  if (!hero || !calls) {
    return (
      <div className="variant-d vd-page vd-qpage vd-ledger" data-testid="ledger-story-page">
        <div className="vd-wrap mt-5">
        <EmptyState
          title="No calls in this data mode yet"
          body={
            <>
              <p>
                {data.reason ?? "There are no calls in this data mode."} The landing story fills in as
                soon as calls exist here.
              </p>
              <p className="mt-2 text-[14px] text-muted">
                For the seeded demo week, run <code className="rounded bg-wash px-1">scripts/seed.py --reset</code>{" "}
                and <code className="rounded bg-wash px-1">scripts/seed_story.py</code> with DATA_MODE=fake.
              </p>
            </>
          }
          action={
            <div className="flex flex-wrap gap-2">
              <Link to="/sim" className={buttonVariants({ variant: "secondary", size: "sm" })}>
                Sim &amp; dev
              </Link>
              <a href="/" className={buttonVariants({ variant: "secondary", size: "sm" })}>
                Existing app
              </a>
            </div>
          }
        />
        </div>
      </div>
    );
  }

  return <StoryBody data={data} />;
}

function StoryBody({ data }: { data: StoryResponse }) {
  const { hero, calls, engagement, needs_a_person: needs, proof, story_card: storyCard, collapsed } = data;
  const h = hero!;
  const c = calls!;
  const animated = useCountUp(h.minutes_in_conversation);
  const week = h.this_week;
  const lastWeek = h.last_week;
  const maxResidentMinutes = Math.max(1, ...h.per_resident.map((r) => r.this_week_minutes ?? 0));

  // Plain-code verdicts for the story metrics. Goals come from docs/operations.md:
  // pickup rate 80%+, check-in yes 85%+, listening ratio 60%+, memory recall 98%+.
  const remaining = Math.max(0, c.scheduled - c.answered - c.missed - (c.other_failed ?? 0));
  const pickupOnGoal = c.pickup_rate != null && c.pickup_rate >= 0.8;
  const checkinTotal = engagement?.total ?? 0;
  const checkinOnGoal = engagement?.yes_rate != null && engagement.yes_rate >= 0.85;
  const laughs = engagement?.laughs_total ?? null;
  const topics = engagement?.self_raised_topics_total ?? null;
  const share = engagement?.talk_share_avg ?? null;
  const shareOnGoal = share != null && share >= 0.6;
  const sharePct = share != null ? Math.round(share * 100) : null;
  const companionPct = sharePct != null ? Math.max(0, 100 - sharePct) : null;
  const avgMin = engagement?.avg_call_minutes ?? null;
  const lastAvgMin = lastWeek && lastWeek.calls_completed > 0 ? lastWeek.minutes / lastWeek.calls_completed : null;
  const avgStatus: Tone = avgMin == null || lastAvgMin == null ? "neutral" : avgMin >= lastAvgMin ? "good" : "drift";

  const flag: FlagSummary | undefined = needs.flags[0];
  const flagMetricKey = flag?.metrics ? Object.keys(flag.metrics)[0] : undefined;
  const flagMetric = flagMetricKey && flag?.metrics ? flag.metrics[flagMetricKey] : undefined;

  const memory = proof.memory_recall;
  const judge = proof.judge_score;
  const agreement = proof.judge_human_agreement;
  const wrong = memory.wrong_examples?.[0];
  const memoryHasData = memory.total != null && memory.total > 0 && memory.accuracy != null;
  const memoryStatus: Tone = !memoryHasData
    ? "neutral"
    : (memory.wrong ?? 0) > 0 || (memory.accuracy ?? 1) < 0.98
      ? "drift"
      : (memory.total ?? 0) < 3
        ? "neutral"
        : "good";
  const memoryVerdict = !memoryHasData
    ? "Not enough data yet"
    : (memory.wrong ?? 0) > 0 || (memory.accuracy ?? 1) < 0.98
      ? "Below goal"
      : (memory.total ?? 0) < 3
        ? "Too few checks yet"
        : "Meets goal";

  const cardMetric =
    storyCard?.metrics.find((m) => m.key === "long_pause_count") ?? storyCard?.metrics[0] ?? null;
  const declining = storyCard?.declining ?? null;
  const healthy = storyCard?.healthy ?? null;
  const flagWeek =
    declining?.weekly.find((w) => w.week_start === declining.flag_moment?.week_start) ??
    declining?.weekly[declining.weekly.length - 1] ??
    null;
  const flagWeekDetail = cardMetric && flagWeek?.moved_detail ? flagWeek.moved_detail[cardMetric.key] : undefined;

  return (
    <QuietPageD
      eyebrow="The proof · pilot household · 60 days"
      title="A daily phone call she actually looks forward to."
      subtitle="Engagement is the product — minutes in conversation, a companion that remembers her, and voice insights about how she is doing. When something changed, the phone noticed first."
      testId="ledger-story-page"
      backTo={null}
      hero
      aside={
        <div className="flex shrink-0 flex-wrap gap-2">
          <Link to="/residents" className={buttonVariants({ variant: "secondary", size: "sm" })}>
            <Users aria-hidden="true" />
            Meet the pilot household
          </Link>
          <Link to="/analytics" className={buttonVariants({ variant: "secondary", size: "sm" })}>
            Analytics deep dive
            <ArrowRight aria-hidden="true" />
          </Link>
        </div>
      }
    >
      {/* ---------------- Hero ---------------- */}
      <section aria-label="This week">
        <div className="vd-lgrid mt-5 lg:grid-cols-12">
          {/* Hero number */}
          <Card className="flex flex-col p-6 sm:p-7 lg:col-span-5" data-testid="story-hero-card">
            <div className="flex items-center gap-2">
              <PhoneCall aria-hidden="true" className="size-4 text-muted" />
              <Label>Minutes in conversation</Label>
            </div>
            <div className="mt-4 flex flex-wrap items-end gap-x-4 gap-y-2">
              <span
                data-testid="hero-minutes"
                className="font-display text-[84px] font-semibold leading-[0.82] tracking-[-0.045em] text-ink tabular sm:text-[112px]"
              >
                {animated === null ? DASH : animated.toFixed(1)}
              </span>
              <span className="pb-1 font-display text-[24px] font-medium text-ink2 sm:pb-2 sm:text-[28px]">
                min
              </span>
              <span className="ml-auto pb-1 sm:pb-2">
                {h.delta_minutes !== null && lastWeek && lastWeek.calls_completed > 0 ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-wash px-3 py-1 text-[13px] font-medium text-ink">
                    {h.delta_minutes >= 0 ? (
                      <TrendingUp aria-hidden="true" className="size-3.5" />
                    ) : (
                      <TrendingDown aria-hidden="true" className="size-3.5" />
                    )}
                    {fmtSigned(h.delta_minutes, 1)} min vs last week
                  </span>
                ) : (
                  <span className="text-[13px] text-muted">No calls last week to compare</span>
                )}
              </span>
            </div>
            <p className="mt-4 text-[14px] text-ink2">
              {fmtInt(week?.calls_completed)} completed calls
              {engagement?.avg_call_minutes != null ? <> · {fmtNum(engagement.avg_call_minutes, 1)} min average</> : null}
              {lastWeek && lastWeek.calls_completed > 0 ? (
                <>
                  {" "}
                  · last week {fmtNum(lastWeek.minutes, 1)} min across {fmtInt(lastWeek.calls_completed)} calls
                </>
              ) : (
                <> · no calls last week</>
              )}
            </p>

            <Separator className="my-6" />

            <div>
              <Label>Who&apos;s talking this week</Label>
              <ul className="mt-3 flex flex-col gap-2.5">
                {h.per_resident.map((r, residentIndex) => {
                  const pct = r.this_week_minutes != null ? Math.max(3, (r.this_week_minutes / maxResidentMinutes) * 100) : 0;
                  return (
                    <li key={r.resident_id} className="grid grid-cols-[88px_1fr_auto] items-center gap-3 sm:grid-cols-[104px_1fr_auto]">
                      <Link
                        to={`/residents/${r.resident_id}`}
                        className="truncate rounded text-[14px] font-medium text-ink underline-offset-4 hover:underline"
                      >
                        {shortName(r.resident)}
                      </Link>
                      <div className="h-2 overflow-hidden rounded-full bg-wash" aria-hidden="true">
                        {r.this_week_minutes != null ? (
                          <GrowBar index={residentIndex} pct={pct} className="h-full rounded-full bg-signal" />
                        ) : null}
                      </div>
                      <span className="text-right text-[13px] text-ink2 tabular">
                        {r.this_week_minutes != null ? (
                          <>
                            <span className="font-semibold text-ink">{fmtNum(r.this_week_minutes, 1)} min</span>
                            {r.delta_minutes !== null ? (
                              <span className="ml-2 text-muted">{fmtSigned(r.delta_minutes, 1)}</span>
                            ) : (
                              <span className="ml-2 text-muted">no calls last week</span>
                            )}
                          </>
                        ) : (
                          <span className="text-muted">no calls this week</span>
                        )}
                      </span>
                    </li>
                  );
                })}
              </ul>
              <p className="mt-3 text-[12.5px] leading-snug text-muted">
                Bar length is minutes in conversation this week, scaled to the resident with the most time.
                {h.per_resident.length === 1 ? " With one resident, the whole bar is hers." : ""}
              </p>
            </div>
          </Card>

          {/* Right column: the open alerts inline, then the three KPI tiles */}
          <div className="vd-lgrid sm:grid-cols-2 lg:col-span-7 lg:grid-cols-6" data-testid="story-right-col">
          {/* Needs a person — the alert itself, inline: kind, resident, time, quote, Open */}
          <Card className="flex flex-col p-0 sm:col-span-2 lg:col-span-6" data-testid="story-needs-card">
            <div className="flex flex-1 flex-col gap-4 p-5 sm:flex-row sm:items-start sm:gap-6">
              <div className="min-w-0 shrink-0 sm:w-[176px]">
                <Kpi
                  label="Needs a person"
                  value={fmtInt(needs.total)}
                  unit="open"
                  status={needs.total === 0 ? "good" : "drift"}
                  statusLabel={
                    needs.total === 0 ? "All clear" : needs.by_level.urgent > 0 ? "Urgent" : "Needs a look"
                  }
                  sub={
                    needs.total === 0
                      ? "Nothing is waiting on a person right now."
                      : [
                          needs.by_level.urgent ? `${needs.by_level.urgent} urgent` : null,
                          needs.by_level.same_day ? `${needs.by_level.same_day} same-day` : null,
                          needs.by_level.weekly_trend ? `${needs.by_level.weekly_trend} weekly trend` : null,
                          needs.by_level.system ? `${needs.by_level.system} system` : null,
                        ]
                          .filter(Boolean)
                          .join(" · ") + " — the words that raised each one are beside this."
                  }
                  info="Alerts not closed (open or acknowledged) across all residents in this data mode. Each is a change in conversation for a person to review, never a diagnosis."
                />
                {needs.by_level.urgent > 0 ? (
                  <Badge variant="accent" className="mt-2">
                    <Flag aria-hidden="true" />
                    {needs.by_level.urgent} urgent
                  </Badge>
                ) : null}
              </div>
              <div className="min-w-0 flex-1">
                <StoryAlertsInline items={needs.items} />
              </div>
            </div>
            <ActionBanner to="/alerts">See all alerts</ActionBanner>
          </Card>

          {/* Three KPI tiles — each with a status dot, a verdict word and a caption saying what the number means */}
          <Card className="flex flex-col p-0 lg:col-span-2" data-testid="story-kpi-answered">
            <div className="flex-1 p-5">
              <Kpi
                label="Calls answered"
                value={fmtInt(c.answered)}
                unit={`of ${fmtInt(c.scheduled)}`}
                status={c.pickup_rate == null ? "neutral" : pickupOnGoal ? "good" : "drift"}
                statusLabel={c.pickup_rate == null ? "No calls yet" : pickupOnGoal ? "On goal" : "Below goal"}
                sub={
                  <>
                    Pickup {fmtPct(c.pickup_rate)} · goal 80%+ — {pickupOnGoal ? "on goal" : "below goal"}
                    {remaining > 0 ? ` · ${fmtInt(remaining)} still to come` : ""}
                    {c.missed ? ` · ${fmtInt(c.missed)} missed` : ""}
                    {c.other_failed ? ` · ${fmtInt(c.other_failed)} failed` : ""}
                  </>
                }
                info="Answered calls ÷ scheduled calls, Monday-to-Sunday UTC week containing as_of (the latest scheduled call, not the wall clock). Starting target from docs/operations.md: pickup rate 80% or more."
              />
            </div>
            <ActionBanner to="/residents">See who answered and who missed</ActionBanner>
          </Card>

          <Card className="flex flex-col p-0 lg:col-span-2" data-testid="story-kpi-checkin">
            <div className="flex-1 p-5">
              <Kpi
                label="Check-in &ldquo;yes&rdquo;"
                value={checkinTotal > 0 ? fmtPct(engagement!.yes_rate) : DASH}
                unit={checkinTotal > 0 ? `${fmtInt(engagement!.yes)} of ${fmtInt(checkinTotal)}` : undefined}
                status={checkinTotal === 0 ? "neutral" : checkinOnGoal ? "good" : "drift"}
                statusLabel={checkinTotal === 0 ? "Not answered yet" : checkinOnGoal ? "On goal" : "Below goal"}
                sub={
                  checkinTotal > 0 ? (
                    <>
                      &ldquo;Another call?&rdquo; · goal 85%+ — {checkinOnGoal ? "on goal" : "below goal"} ·{" "}
                      {fmtInt(engagement!.unsure)} unsure · felt heard {fmtNum(engagement!.avg_felt_heard, 1)}/
                      {engagement!.scale_max}
                    </>
                  ) : (
                    <>
                      Goal: 85%+ — not answered yet. No check-in answer in this data mode yet.
                    </>
                  )
                }
                info="Newest check-in answer per resident; yes ÷ all answers. Starting target from docs/operations.md: yes on 85% or more."
              />
            </div>
            <ActionBanner to="/residents">Meet the pilot household</ActionBanner>
          </Card>

          <Card className={cn("flex flex-col p-0 sm:col-span-2 lg:col-span-2", needs.open_clinician_flags > 0 ? "bg-urgent-soft" : "")} data-testid="story-kpi-flag">
            <div className="flex-1 p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <Kpi
                  label="Clinician flag"
                  value={fmtInt(needs.open_clinician_flags)}
                  unit="open"
                  status={needs.open_clinician_flags > 0 ? "drift" : "good"}
                  statusLabel={needs.open_clinician_flags > 0 ? "For review" : "Nothing raised this week"}
                  sub={
                    flag ? (
                      <>
                        {shortName(flag.resident)} · {fmtInt(flag.weeks_sustained)} weeks
                        {flagMetricKey && flagMetric
                          ? ` · ${metricShort(flagMetricKey).toLowerCase()} ${metricValue(flagMetricKey, flagMetric.now)} vs ${metricValue(flagMetricKey, flagMetric.baseline)}`
                          : ""}
                      </>
                    ) : (
                      "Nothing raised this week. A flag needs two or more speech metrics past her own baseline for two weeks running."
                    )
                  }
                  info="Raised by plain code when at least 2 speech metrics move past the resident's own baseline band for 2 weeks in a row. Research prototype, not a diagnosis."
                />
                <span className="shrink-0 pt-0.5 text-[11px] text-muted">the byproduct</span>
              </div>
            </div>
            {flag ? (
              <ActionBanner to={`/flags/${flag.flag_id}`} tone="accent">
                See how it was caught
              </ActionBanner>
            ) : (
              <ActionBanner to="/alerts">Open Alerts</ActionBanner>
            )}
          </Card>
          </div>
        </div>

        {/* Engagement — each metric says what it means and whether it is healthy */}
        {engagement ? (
          <section aria-labelledby="engaged-heading" data-testid="engagement-meaning" className="mt-4">
            <Card className="p-5 sm:p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <h2
                  id="engaged-heading"
                  className="font-display text-[20px] font-semibold tracking-[-0.01em] text-ink"
                >
                  How engaged she is
                </h2>
                <p className="text-[12.5px] text-muted">
                  This week&apos;s calls. Where the project has a documented goal it is named; where it does not, the
                  line says what the number means.
                </p>
              </div>
              <ul className="mt-4 grid gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
                <MeaningStat
                  testId="meaning-laughs"
                  label="Laughs on calls"
                  value={laughs == null ? DASH : laughs === 0 ? "None yet" : fmtInt(laughs)}
                  unit="laughs"
                  status="neutral"
                  statusLabel="No set goal"
                  meaning={
                    laughs == null
                      ? "Not measured in this data mode yet."
                      : laughs === 0
                        ? "No laughs detected in this week's calls yet — it counts moments she laughed out loud, and shows up once a call has one."
                        : "Moments she laughed out loud across this week's calls. There is no documented target — it is context, not a score."
                  }
                />
                <MeaningStat
                  testId="meaning-topics"
                  label="Topics she raised herself"
                  value={topics == null ? DASH : topics === 0 ? "None yet" : fmtInt(topics)}
                  unit="times"
                  status="neutral"
                  statusLabel="No set goal"
                  meaning={
                    topics == null
                      ? "Not measured in this data mode yet."
                      : topics === 0
                        ? "She hasn't led a topic yet — this grows as she gets comfortable with the calls."
                        : "Times she steered the conversation to something she wanted to talk about. There is no documented target — it is context, not a score."
                  }
                />
                <MeaningStat
                  testId="meaning-talk-share"
                  label="Her share of the talking"
                  value={share == null ? DASH : fmtPct(share)}
                  status={share == null ? "neutral" : shareOnGoal ? "good" : "drift"}
                  statusLabel={share == null ? "No calls yet" : shareOnGoal ? "On goal" : "Below goal"}
                  meaning={
                    share == null
                      ? "No completed calls this week yet."
                      : `${shareOnGoal ? "She does most of the talking" : "She's listening more than talking"} — the companion spoke ${companionPct}% of the call. Goal: 60%+ of the talking is hers (the project's listening-ratio target).`
                  }
                />
                <MeaningStat
                  testId="meaning-avg-call"
                  label="Average call"
                  value={avgMin == null ? DASH : `${fmtNum(avgMin, 1)} min`}
                  status={avgStatus}
                  statusLabel={
                    avgMin == null
                      ? "No calls yet"
                      : lastAvgMin == null
                        ? "No comparison yet"
                        : avgStatus === "good"
                          ? "Steady or rising"
                          : "Shorter than last week"
                  }
                  meaning={
                    avgMin == null
                      ? "No completed calls this week yet."
                      : `A typical call lasts ${fmtNum(avgMin, 1)} minutes${avgMin < 5 ? " — shorter than the 5–10 minute chat the project is designed for" : avgMin > 10 ? " — longer than the 5–10 minute chat the project is designed for" : " — inside the 5–10 minute chat the project is designed for"}. Goal: stable or rising week to week${lastAvgMin == null ? "; no calls last week to compare yet" : `; last week averaged ${fmtNum(lastAvgMin, 1)} min`}.`
                  }
                />
              </ul>
            </Card>
          </section>
        ) : null}
      </section>

      {/* ---------------- Proof row ---------------- */}
      <LedgerSection
        id="proof-heading"
        label="The proof"
        title="It remembers her, it is judged fairly, and the judge agrees with people."
        lede="Three trust claims, one number each. Where a number is missing we say so rather than fill the gap."
      >
        <div className="vd-lgrid md:grid-cols-3">
          <Card className="flex flex-col p-0">
            <div className="flex-1 p-5 sm:p-6">
              <Kpi
                label="Memory recall"
                value={memoryHasData ? fmtPct(memory.accuracy) : DASH}
                unit={
                  memoryHasData
                    ? `${fmtInt(memory.correct)} of ${fmtInt(memory.total)} checks`
                    : "no checks yet"
                }
                status={memoryStatus}
                statusLabel={memoryVerdict}
                sub={
                  !memoryHasData
                    ? "Not enough data yet — the first 10 good calls set the baseline. Memory checks ask whether the companion recalled the right person, pet or story."
                    : memory.total != null && memory.total < 3
                      ? `Goal: 98%+ (starting target). Only ${fmtInt(memory.total)} check${memory.total === 1 ? "" : "s"} so far — the first 10 good calls set the baseline.`
                      : "Goal: 98%+ (starting target). Memory checks ask whether the companion recalled the right person, pet or story."
                }
                info={`${memory.basis || "memory_checks on visible calls: correct ÷ all checks."} Starting target from docs/operations.md: 98% or more; any wrong name or death is a red flag.`}
              />
              {wrong ? (
                <p className="mt-3 rounded-lg bg-wash px-3 py-2 text-[13px] text-ink2">
                  <span className="font-medium text-ink">The one miss, shown:</span> {shortName(wrong.resident)}&apos;s call
                  on {fmtDate(wrong.date)} — the companion said &ldquo;{wrong.claim}&rdquo; and it was wrong.
                </p>
              ) : null}
            </div>
            <ActionBanner to="/residents">See memory checks on each resident</ActionBanner>
          </Card>

          <Card className="flex flex-col p-0">
            <div className="flex-1 p-5 sm:p-6">
              <Kpi
                label="Average judge score"
                value={fmtNum(judge.avg, 2)}
                unit={judge.avg == null ? "no reviews yet" : `/ ${judge.scale_max} · ${fmtInt(judge.n_reviews)} reviews`}
                status="neutral"
                statusLabel={judge.avg == null ? "Not enough data yet" : "No set goal"}
                sub={
                  judge.avg == null
                    ? "Not enough data yet — no judged calls in this data mode yet."
                    : `Mean of the five scores an independent judge from a different model family${judge.model ? ` (${judge.model.split("/").pop()})` : ""} gives each call: empathy, listening, questions, move fit and mission progress. No target for the mean — the starting target is 4+ on empathy alone.`
                }
                info={`${judge.basis || "Mean of the five judge scores per review, then mean across reviews."} Starting target from docs/operations.md: empathy score average 4 or above (that dimension alone).`}
              />
              {judge.trend ? (
                <div className="mt-4">
                  <TrendBars prior={judge.trend.prior_avg} recent={judge.trend.recent_avg} scaleMax={judge.scale_max} />
                  <p className="mt-1.5 text-[12.5px] text-muted">
                    {fmtSigned(judge.trend.delta, 2)} recent half vs earlier half ({judge.trend.recent_n} vs {judge.trend.prior_n} reviews)
                  </p>
                </div>
              ) : null}
            </div>
            <ActionBanner to="/analytics#judge">See the judge distribution</ActionBanner>
          </Card>

          <Card className="flex flex-col p-0">
            <div className="flex-1 p-5 sm:p-6">
              <Kpi
                label="Judge–human agreement"
                value={fmtNum(agreement.kappa, 2)}
                unit={`κ${agreement.target != null ? ` · goal ${fmtNum(agreement.target, 2)}+` : ""}`}
                status={agreement.kappa == null ? "neutral" : agreement.meets_target === true ? "good" : "drift"}
                statusLabel={
                  agreement.kappa == null
                    ? "Not enough data yet"
                    : agreement.meets_target === true
                      ? "Meets target"
                      : "Below target"
                }
                sub={
                  agreement.kappa == null
                    ? `Not enough data yet — ${agreement.reason || "agreement not yet computed"}. The goal is κ 0.60+ once two people label the same calls.`
                    : `Goal: κ ${agreement.target != null ? fmtNum(agreement.target, 2) : "0.60"}+. Two people labelled ${fmtInt(agreement.calls)} calls; ${fmtInt(agreement.same)} of ${fmtInt(agreement.n_pairs)} scores matched the judge exactly.`
                }
                info="Quadratic-weighted Cohen's κ between the judge and two human labelers over the same calls. 0 is chance, 1 is perfect. Target 0.60 or more from docs/operations.md."
              />
            </div>
            <ActionBanner to="/analytics#agreement">Agreement table &amp; one honest disagreement</ActionBanner>
          </Card>
        </div>
      </LedgerSection>

      {/* ---------------- Story card ---------------- */}
      <LedgerSection
        id="story-card-heading"
        label={storyCard ? `The ${storyCard.window.days}-day story` : "The story"}
        title={
          storyCard && storyCard.window.days < 60
            ? "One week of calls — and the phone noticed first."
            : "Sixty days of calls — and the phone noticed first."
        }
        lede="One resident drifts, one stays steady, same metric, same window. The flag is what the companion noticed on the side; the relationship is the point."
      >
        {storyCard && cardMetric && declining ? (
          <Card className="animate-reveal overflow-hidden">
            <div className="grid gap-0 md:grid-cols-2">
              <div className="vd-lpane-attn p-5 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="font-display text-[22px] font-semibold tracking-[-0.01em] text-ink">
                      {shortName(declining.resident)}
                    </h3>
                    <Badge variant="accent">
                      <Flag aria-hidden="true" />
                      Clinician flag · {fmtInt(declining.flag_moment?.weeks_sustained)} weeks
                    </Badge>
                  </div>
                  <span className="text-[12.5px] text-muted">{cardMetric.label}</span>
                </div>
                <div className="mt-4">
                  <StoryTrendChart
                    series={declining.series}
                    metric={cardMetric}
                    baseline={declining.baselines[cardMetric.key] ?? null}
                    flagDate={declining.flag_moment?.week_start ?? null}
                  />
                </div>
                <p className="mt-3 text-[13.5px] leading-relaxed text-ink2">
                  Baseline {metricValue(cardMetric.key, declining.baselines[cardMetric.key]?.median)} · her band{" "}
                  {fmtNum(declining.baselines[cardMetric.key]?.band.low, 1)}–
                  {fmtNum(declining.baselines[cardMetric.key]?.band.high, 1)}. The accent line marks the week of{" "}
                  {fmtDate(declining.flag_moment?.week_start)}:{" "}
                  {flagWeekDetail ? (
                    <>
                      her weekly median reached{" "}
                      <span className="font-semibold text-ink">
                        {metricValue(cardMetric.key, flagWeekDetail.weekly_median)}
                      </span>{" "}
                      ({metricChange(cardMetric.key, flagWeekDetail.change)} vs baseline) and stayed past the band two
                      weeks running.
                    </>
                  ) : (
                    "the flag was raised the next day, on the week that had just closed."
                  )}
                </p>
              </div>
              <div className="vd-lpane-plain p-5 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="font-display text-[22px] font-semibold tracking-[-0.01em] text-ink">
                      {healthy ? shortName(healthy.resident) : "Healthy contrast"}
                    </h3>
                    <Badge variant="neutral">
                      <CheckCircle2 aria-hidden="true" />
                      Nothing moved
                    </Badge>
                  </div>
                  <span className="text-[12.5px] text-muted">{cardMetric.label}</span>
                </div>
                {healthy ? (
                  <>
                    <div className="mt-4">
                      <StoryTrendChart
                        series={healthy.series}
                        metric={cardMetric}
                        baseline={healthy.baselines[cardMetric.key] ?? null}
                      />
                    </div>
                    <p className="mt-3 text-[13.5px] leading-relaxed text-ink2">
                      Same metric, same {storyCard.window.days} days: every weekly median stayed inside her band.
                      Nothing was raised — a flag only fires when two or more metrics move for two weeks running.
                    </p>
                  </>
                ) : (
                  <p className="mt-4 text-[14px] text-muted">No healthy contrast resident in this data mode.</p>
                )}
              </div>
            </div>
            <div className="vd-lpane-foot flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
              <p className="max-w-[64ch] text-[13px] text-muted">
                Weekly medians against each resident&apos;s own first {10} calls. A metric has moved when it is past
                the band by more than max(2×MAD, floor), strictly, for two weeks in a row. Research prototype, not a
                diagnosis.
              </p>
              {declining.flag_moment ? (
                <Link
                  to={`/flags/${declining.flag_moment.flag_id}`}
                  className={buttonVariants({ size: "default", className: "shrink-0" })}
                >
                  See how it was caught
                  <ArrowRight aria-hidden="true" />
                </Link>
              ) : null}
            </div>
          </Card>
        ) : (
          <EmptyState
            title={storyCard && storyCard.window.days < 60 ? "No decline story yet" : "No decline story in this data mode"}
            body={
              data.story_card_reason ||
              (storyCard && storyCard.window.days < 60
                ? `Nothing has been raised. A clinician flag needs two or more speech metrics to move past her own baseline for two weeks running, and this window has only ${storyCard.window.days} day${storyCard.window.days === 1 ? "" : "s"} of calls — the first 10 good calls set the baseline.`
                : "No open flag and no moved metrics in the last complete week.")
            }
          />
        )}
      </LedgerSection>

      {/* ---------------- Collapsed below the fold ---------------- */}
      {collapsed ? (
        <LedgerSection
          id="below-heading"
          label="Below the fold"
          title="The rest of the week, one click deep."
          lede="Family updates, mission coverage, alert lifecycle and cost sit here, collapsed — available, never the first thing a judge sees."
        >
          <div className="flex flex-col gap-3">
            <CollapsibleSection
              icon={<Mail aria-hidden="true" />}
              title="Family updates"
              meta={`${collapsed.family_updates.sent ? `${collapsed.family_updates.sent} sent` : "none sent"} · ${collapsed.family_updates.draft ? `${collapsed.family_updates.draft} quiet draft` : "no quiet drafts"} · ${collapsed.family_updates.skipped_hold ? `${collapsed.family_updates.skipped_hold} on hold` : "nothing on hold"}`}
            >
              <Table>
                <thead>
                  <tr>
                    <Th>Resident</Th>
                    <Th>Week of</Th>
                    <Th>Mode</Th>
                    <Th>Status</Th>
                    <Th className="text-right">Days spoken</Th>
                  </tr>
                </thead>
                <tbody>
                  {collapsed.family_updates.updates.map((u) => (
                    <tr key={`${u.resident_id}-${u.week_of}`}>
                      <Td className="font-medium text-ink">{shortName(u.resident)}</Td>
                      <Td>{fmtDate(u.week_of)}</Td>
                      <Td>{familyModeLabel(u.mode)}</Td>
                      <Td>{updateStatusLabel(u.status)}</Td>
                      <Td className="text-right tabular">{fmtInt(u.days_spoken)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <p className="mt-3 text-[13px] text-muted">
                Family emails carry moments, not findings: no scores, flags or health words. Quiet weeks hold
                the draft when a clinician flag is open; hold weeks wait for a person.
              </p>
            </CollapsibleSection>

            <CollapsibleSection
              icon={<ListChecks aria-hidden="true" />}
              title="Mission coverage"
              meta={`${collapsed.mission_goals.covered} covered · ${collapsed.mission_goals.rolled_over ? `${collapsed.mission_goals.rolled_over} rolled over` : "none rolled over"} · ${collapsed.mission_goals.dropped ? `${collapsed.mission_goals.dropped} dropped` : "none dropped"}`}
            >
              <MissionCoverage goals={collapsed.mission_goals} />
            </CollapsibleSection>

            <CollapsibleSection
              icon={<Activity aria-hidden="true" />}
              title="Alert lifecycle"
              meta={`${needs.total ? `${needs.total} open` : "none open"} · ${needs.items.filter((i) => i.status === "acknowledged").length ? `${needs.items.filter((i) => i.status === "acknowledged").length} acknowledged` : "none acknowledged"}`}
            >
              {needs.items.length === 0 ? (
                <p className="text-[14px] text-ink2">No open or acknowledged alerts in this data mode.</p>
              ) : (
                <ul className="flex flex-col gap-3">
                  {needs.items.map((a) => (
                    <li key={a.alert_id} className="flex flex-col gap-1 rounded-[12px] bg-wash px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium text-ink">{a.resident}</span>
                          <Badge variant={a.level === "urgent" ? "accent" : "neutral"}>{levelLabel(a.level)}</Badge>
                          <span className="text-[13px] text-ink2">{alertKindLabel(a.kind)}</span>
                        </div>
                        <p className="mt-1 truncate text-[13px] text-muted">
                          {a.companion_said || a.excerpt?.[0]?.text || "No excerpt was saved for this alert."}
                        </p>
                      </div>
                      <span className="shrink-0 text-[13px] text-ink2">
                        {alertStatusLabel(a.status)} · raised {fmtDateTime(a.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <Link
                to="/alerts"
                className="mt-4 inline-flex items-center gap-1 text-[13.5px] font-medium text-ink underline-offset-4 hover:underline"
              >
                Open Alerts
                <ArrowRight aria-hidden="true" className="size-3.5" />
              </Link>
            </CollapsibleSection>

            <CollapsibleSection
              icon={<CircleDollarSign aria-hidden="true" />}
              title="Cost & quota"
              meta="Deferred — not built"
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-[12px] bg-wash px-4 py-3">
                  <Label>Cost per call</Label>
                  <p className="mt-1 font-display text-[22px] font-semibold text-muted">— not yet computed</p>
                </div>
                <div className="rounded-[12px] bg-wash px-4 py-3">
                  <Label>Quota &amp; credit burn</Label>
                  <p className="mt-1 font-display text-[22px] font-semibold text-muted">— not yet computed</p>
                </div>
              </div>
              <p className="mt-3 max-w-[64ch] text-[13px] text-muted">{collapsed.cost_quota.reason}</p>
            </CollapsibleSection>
          </div>
        </LedgerSection>
      ) : null}
    </QuietPageD>
  );
}

function MissionCoverage({ goals }: { goals: { covered: number; rolled_over: number; dropped: number; open: number; total: number } }) {
  const total = Math.max(1, goals.total);
  const seg = [
    { key: "covered", label: "Covered", n: goals.covered, cls: "bg-signal" },
    { key: "rolled_over", label: "Rolled over", n: goals.rolled_over, cls: "bg-chart-2" },
    { key: "dropped", label: "Dropped (she declined)", n: goals.dropped, cls: "bg-sunken" },
  ];
  return (
    <div>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-wash" role="img" aria-label={`Mission goals: ${goals.covered} covered, ${goals.rolled_over} rolled over, ${goals.dropped} dropped of ${goals.total}`}>
        {seg.map((s) => (
          <div key={s.key} className={s.cls} style={{ width: `${(s.n / total) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-2">
        {seg.map((s) => (
          <li key={s.key} className="flex items-center gap-2 text-[13.5px] text-ink2">
            <span aria-hidden="true" className={cn("inline-block size-2.5 rounded-sm", s.cls)} />
            <span className="font-semibold text-ink tabular">{s.n}</span> {s.label}
          </li>
        ))}
        <li className="text-[13.5px] text-muted">
          {fmtPct(goals.covered / total)} of {goals.total} mission goals covered
        </li>
      </ul>
    </div>
  );
}
