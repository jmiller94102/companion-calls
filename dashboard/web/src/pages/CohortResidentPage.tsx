import { Check, Flag, MessageCircle } from "lucide-react";
import { useParams } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { ErrorState, LoadingState } from "@/components/states";
import { ActionBanner } from "@/components/ui/action-banner";
import { Badge } from "@/components/ui/badge";
import { Card, Label } from "@/components/ui/card";
import { Rise } from "@/components/motion/Motion";
import { Kpi } from "@/components/ui/kpi";
import { Message, MessageAvatar, MessageContent, MessageGroup, MessageHeader, MessageMeta } from "@/components/ui/message";
import { Skeleton, Table, Td, Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import {
  ExistingAppLink,
  ResidentPageFrame,
  ResidentStatusCard,
  residentEyebrow,
} from "@/components/variants/d/ResidentFrameD";
import { BandBadge } from "@/pages/EveryonePage";
import { useApi } from "@/lib/api";
import { checkinAnswerLabel, DASH, fmtDate, fmtDateTime, fmtInt, fmtNum, fmtPct, fmtSigned, shortName } from "@/lib/format";
import { chartMotion, usePrefersReducedMotion } from "@/lib/motion";
import { line, muted, signal, wash } from "@/lib/theme";
import type { CohortWeek, PortfolioResidentResponse } from "@/lib/types";

function deltaOrDash(now: number | null, before: number | null, digits = 1, unit = ""): string {
  if (now == null || before == null) return DASH;
  return fmtSigned(now - before, digits, unit);
}

function WeekKpis({ w, last }: { w: CohortWeek; last: CohortWeek | null }) {
  return (
    <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
      <Kpi
        label="Minutes in conversation"
        value={fmtNum(w.minutes, 1)}
        unit="min"
        sub={last ? `${deltaOrDash(w.minutes, last.minutes, 1)} vs last week (${fmtNum(last.minutes, 1)})` : "no last-week data"}
        info="Sum of answered-call minutes in this cohort week (Monday to Sunday UTC)."
      />
      <Kpi
        label="Calls answered"
        value={`${fmtInt(w.calls_answered)} of ${fmtInt(w.calls_scheduled)}`}
        sub={
          last
            ? `${fmtInt(w.calls_missed)} missed · streak ${fmtInt(w.missed_streak)} · last week ${fmtInt(last.calls_answered)} of ${fmtInt(last.calls_scheduled)}`
            : `${fmtInt(w.calls_missed)} missed · streak ${fmtInt(w.missed_streak)}`
        }
        info="Answered calls out of scheduled calls this week; missed streak counts consecutive unanswered calls at the end of the week."
      />
      <Kpi
        label="Check-in answer"
        value={checkinAnswerLabel(w.checkin_answer)}
        sub={last ? `last week: ${checkinAnswerLabel(last.checkin_answer)}` : "no last-week data"}
        info="The newest check-in answer: “Would you like another call?”"
      />
      <Kpi
        label="Weekly sentiment"
        value={w.sentiment_avg != null ? fmtSigned(w.sentiment_avg, 1) : DASH}
        sub={
          last
            ? `last week ${last.sentiment_avg != null ? fmtSigned(last.sentiment_avg, 1) : DASH} · scale −2 to +2`
            : "scale −2 to +2"
        }
        info="Weekly average of stored call sentiment, on a −2 to +2 scale. A drop of 1.0 point or more from last week counts as falling sentiment."
      />
      <Kpi
        size="sm"
        label="Talk share"
        value={fmtPct(w.talk_share_avg)}
        sub="her share of the speaking time"
        info="Average share of speaking time that was the resident's, across the week's calls."
      />
      <Kpi size="sm" label="Laughs" value={fmtInt(w.laughs)} sub="on calls this week" info="Total laughs detected on calls this week." />
      <Kpi
        size="sm"
        label="Missions completed"
        value={fmtInt(w.missions_completed)}
        sub="goals covered this week"
        info="Mission goals covered during the week's calls."
      />
      <Kpi
        size="sm"
        label="Topics she raised"
        value={fmtInt(w.self_raised_topics)}
        sub="started by her, not the companion"
        info="Topics the resident raised herself across the week's calls."
      />
    </div>
  );
}

export function CohortResidentPage() {
  const reduced = usePrefersReducedMotion();
  const { residentId } = useParams();
  const { state, reload } = useApi<PortfolioResidentResponse>(residentId ? `/api/v2/portfolio/${residentId}` : null);

  if (state.status === "loading") {
    return (
      <QuietPageD
        eyebrow="Resident · community · 100 residents"
        title="Resident week"
        subtitle="Loading the resident's week and the last four weeks against it…"
        testId="ledger-cohort-resident-page"
        backTo="/everyone"
        backLabel="Everyone"
      >
        <Skeleton className="mt-4 h-10 w-64" />
        <div className="vd-lgrid mt-5 lg:grid-cols-2">
          <LoadingState label="Loading resident…" rows={3} />
          <LoadingState label="Loading this week…" rows={3} />
        </div>
      </QuietPageD>
    );
  }
  if (state.status === "error") {
    return (
      <QuietPageD
        eyebrow="Resident · community · 100 residents"
        title={state.httpStatus === 404 ? "Resident not found in the cohort" : "Could not load this resident"}
        subtitle="The cohort detail could not be loaded from the API."
        testId="ledger-cohort-resident-page"
        backTo="/everyone"
        backLabel="Everyone"
      >
        <div className="mt-5">
          <ErrorState
            title={state.httpStatus === 404 ? "Resident not found in the cohort" : "Could not load this resident"}
            message={state.error}
            onRetry={reload}
          />
        </div>
      </QuietPageD>
    );
  }

  const d = state.data;
  const r = d.resident;
  const trend = d.trend.map((t) => ({
    week: fmtDate(t.week_start),
    minutes: Math.round(t.minutes),
    answered: t.calls_answered,
    checkin: t.checkin_answer ?? DASH,
    sentiment: t.sentiment_avg,
    laughs: t.laughs,
  }));

  return (
    <ResidentPageFrame
      eyebrow={residentEyebrow(`${r.unit} · Room ${r.room}`)}
      title={r.name}
      subtitle={
        <span>
          Community, 100 residents · {r.age ? `${r.age} years old · ` : ""}
          {r.birth_year ? `born ${r.birth_year} · ` : ""}
          {r.unit}, room {r.room}. {r.band_label} this week.
        </span>
      }
      testId="ledger-cohort-resident-page"
      backTo="/everyone"
      backLabel="Everyone"
      todayTestId="cohort-resident-today-link"
      nextLinks={[
        { to: "/alerts", label: "Alerts", testId: "resident-next-alerts" },
        { to: "/residents", label: "The pilot household" },
      ]}
      nextTrailing={
        <ExistingAppLink href="/needs-a-person" testId="resident-edit-existing">
          Edit actions (acknowledge, close, fix a memory note) live in the existing app
        </ExistingAppLink>
      }
      aside={
        <div className="flex flex-wrap items-center gap-2">
          <BandBadge band={r.band} label={r.band_label} />
          <Badge variant="outline">Synthetic cohort · fake data</Badge>
          <a href="/needs-a-person" className="inline-flex h-8 items-center gap-1 rounded-full bg-wash px-3 text-[13px] font-medium text-ink hover:bg-sunken">
            Existing app: edit actions
          </a>
        </div>
      }
    >
      {/* 1 — Status first: why this band, and the definition behind it */}
      <LedgerSection id="why-heading" label="Status" title="Why this band.">
        <ResidentStatusCard
          label={r.band_label}
          sentence={r.why_band}
          definition={
            <>
              <span className="font-medium text-ink">{r.band_label}:</span> {r.band_definition}
            </>
          }
          attention={r.band === "needs_a_look"}
        />
      </LedgerSection>

      {/* 2 — This week vs last week */}
      <LedgerSection
        id="week-heading"
        label={`This week · ${fmtDate(d.this_week.week_start)} – ${fmtDate(d.this_week.week_end)}`}
        title="This week, against last week."
      >
        <Rise as={Card} index={1} className="p-5 sm:p-6">
          <WeekKpis w={d.this_week} last={d.last_week} />
          <p className="mt-4 text-[12.5px] text-muted">
            Last call answered: {d.this_week.last_call_at ? fmtDateTime(d.this_week.last_call_at) : "no call answered this week"}.
            Numbers are stored weekly cohort rows; no model is called.
          </p>
        </Rise>
      </LedgerSection>

      {/* Exceptions */}
      {d.exceptions.length > 0 ? (
        <LedgerSection id="exc-heading" label="Look here first" title="What needs a person.">
          <div className="flex flex-col gap-4">
            {d.exceptions.map((ex, i) => (
              <Rise as={Card} index={i} key={`${ex.kind}-${i}`} className="flex flex-col p-0">
                <div className="flex flex-1 flex-col gap-3 p-5 sm:flex-row sm:items-start sm:justify-between sm:p-6">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={ex.severity === "high" ? "accent" : "outline"}>
                        {ex.severity === "high" ? <Flag aria-hidden="true" /> : null}
                        {ex.severity.charAt(0).toUpperCase() + ex.severity.slice(1)} · {ex.kind_label}
                      </Badge>
                      {ex.raised_at ? (
                        <span className="text-[12.5px] text-muted">Raised {fmtDate(ex.raised_at, true)}</span>
                      ) : null}
                    </div>
                    <p className="mt-2 text-[15px] leading-relaxed text-ink">{ex.reason}</p>
                    <p className="mt-2 inline-flex items-center gap-1.5 text-[13px] text-ink2">
                      <MessageCircle aria-hidden="true" className="size-3.5 text-muted" />
                      Tell: <span className="font-medium text-ink">{ex.tell}</span>
                    </p>
                  </div>
                </div>
                <ActionBanner href="/needs-a-person" tone={ex.severity === "high" ? "accent" : "default"}>
                  {ex.next_step}
                </ActionBanner>
              </Rise>
            ))}
          </div>
          <p className="vd-lnote">
            <ExistingAppLink href="/needs-a-person" note>
              Edit actions (acknowledge, close, fix a memory note) live in the existing app
            </ExistingAppLink>
          </p>
        </LedgerSection>
      ) : (
        <section className="mt-10">
          <Card className="flex items-center gap-3 p-5 sm:p-6">
            <span className="flex size-9 items-center justify-center rounded-full bg-signal-soft text-signal-strong">
              <Check aria-hidden="true" className="size-4" />
            </span>
            <p className="text-[15px] text-ink">Nothing needs a person for {shortName(r.name)} this week.</p>
          </Card>
        </section>
      )}

      {/* Celebration */}
      {d.celebration ? (
        <LedgerSection id="celeb-heading" label="Worth celebrating" title="A moment worth sharing.">
          <Rise as={Card} className="vd-lwell--sand p-5 sm:p-6">
            <p className="text-[14px] text-ink2">{d.celebration.why}</p>
            <div className="mt-4 max-w-[760px]">
              <MessageGroup>
                <Message align="start">
                  <MessageAvatar className="bg-surface">{shortName(r.name).charAt(0)}</MessageAvatar>
                  <MessageContent align="start" className="bg-surface">
                    <MessageHeader>
                      {shortName(r.name)}{" "}
                      <MessageMeta>{d.celebration.quote_date ? fmtDate(d.celebration.quote_date, true) : "this week"}</MessageMeta>
                    </MessageHeader>
                    &ldquo;{d.celebration.quote}&rdquo;
                  </MessageContent>
                </Message>
              </MessageGroup>
            </div>
            <ul className="mt-4 flex flex-wrap gap-1.5">
              {d.celebration.signals.map((sig) => (
                <li key={sig} className="rounded-full bg-surface px-2.5 py-0.5 text-[12px] text-ink2">
                  {sig}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[12.5px] text-muted">A moment, never a finding — family-safe by design.</p>
          </Rise>
        </LedgerSection>
      ) : null}

      {/* 4-week trend */}
      <LedgerSection id="trend-heading" label="Four weeks" title="The last four weeks, week by week.">
        <Card className="p-5 sm:p-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <div>
              <Label>Minutes in conversation</Label>
              <div className="mt-2 h-[150px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={trend} margin={{ top: 8, right: 4, bottom: 0, left: 4 }} barCategoryGap="30%">
                    <XAxis
                      dataKey="week"
                      tick={{ fontSize: 11, fill: muted }}
                      tickLine={false}
                      axisLine={{ stroke: line }}
                      tickMargin={6}
                    />
                    <Tooltip
                      cursor={{ fill: wash }}
                      content={({ active, payload }) => {
                        if (!active || !payload || !payload.length) return null;
                        const p = payload[0]?.payload as { week: string; minutes: number; answered: number } | undefined;
                        if (!p) return null;
                        return (
                          <div className="rounded-lg bg-surface px-2.5 py-1.5 text-[12px] shadow-card">
                            <div className="text-muted">Week of {p.week}</div>
                            <div className="font-medium text-ink tabular">{p.minutes} min</div>
                            <div className="text-ink2 tabular">{p.answered} of 7 calls answered</div>
                          </div>
                        );
                      }}
                    />
                    <Bar dataKey="minutes" fill={signal} radius={[4, 4, 0, 0]} {...chartMotion(reduced, 140)} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div>
              <Table>
                <thead>
                  <tr>
                    <Th>Week</Th>
                    <Th className="text-right">Minutes</Th>
                    <Th className="text-right">Calls</Th>
                    <Th>Check-in</Th>
                    <Th className="text-right">Sentiment</Th>
                    <Th className="text-right">Laughs</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.trend.map((t) => (
                    <tr key={t.week_index}>
                      <Td className="whitespace-nowrap">{fmtDate(t.week_start)} – {fmtDate(t.week_end)}</Td>
                      <Td className="text-right tabular">{fmtNum(t.minutes, 1)}</Td>
                      <Td className="text-right tabular">{t.calls_answered}/7</Td>
                      <Td>{checkinAnswerLabel(t.checkin_answer)}</Td>
                      <Td className="text-right tabular">{t.sentiment_avg != null ? fmtSigned(t.sentiment_avg, 1) : DASH}</Td>
                      <Td className="text-right tabular">{fmtInt(t.laughs)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <p className="mt-2 text-[12.5px] text-muted">
                Weekly stored rows. Sentiment is on a −2 to +2 scale; a drop of 1.0 point or more counts as falling.
              </p>
            </div>
          </div>
        </Card>
      </LedgerSection>
    </ResidentPageFrame>
  );
}
