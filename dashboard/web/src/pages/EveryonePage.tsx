import { Check, ChevronDown, ChevronUp, Flag, MessageCircle, Search, Users } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { DonutSplit, type DonutSlice } from "@/components/charts/DonutSplit";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { ActionBanner } from "@/components/ui/action-banner";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, Label } from "@/components/ui/card";
import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from "@/components/ui/collapsible";
import { CrossFade, Rise } from "@/components/motion/Motion";
import { Kpi } from "@/components/ui/kpi";
import { Message, MessageAvatar, MessageContent, MessageGroup, MessageHeader, MessageMeta } from "@/components/ui/message";
import { Th } from "@/components/ui/misc";
import { LedgerSection, QuietPageD } from "@/components/variants/d/QuietPageD";
import { useApi } from "@/lib/api";
import { DASH, fmtDate, fmtDateTime, fmtInt, fmtNum, fmtPct, fmtSigned, shortName } from "@/lib/format";
import { chartMotion, usePrefersReducedMotion } from "@/lib/motion";
import { chart4, faint, line, muted, signal, sunken, urgent, wash } from "@/lib/theme";
import type { PortfolioDirectoryRow, PortfolioResponse, PortfolioSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

// Quiet Ledger band palette: signal sage-teal for thriving, cool slate for steady, vermilion
// only on "Needs a look", and a pale sunken swatch for not reachable.
export const BAND_COLORS: Record<string, { color: string; light?: boolean }> = {
  thriving: { color: signal },
  steady: { color: chart4 },
  needs_a_look: { color: urgent },
  not_reachable: { color: sunken, light: true },
};

const WELLBEING_COLORS: Record<string, { color: string; light?: boolean }> = {
  yes: { color: signal },
  unsure: { color: chart4 },
  no: { color: sunken, light: true },
  none: { color: wash, light: true },
};

export function BandBadge({ band, label }: { band: string; label: string }) {
  if (band === "needs_a_look") {
    return (
      <Badge variant="accent">
        <Flag aria-hidden="true" />
        {label}
      </Badge>
    );
  }
  return <Badge variant={band === "not_reachable" ? "outline" : "neutral"}>{label}</Badge>;
}

function SeverityChip({ severity }: { severity: string }) {
  if (severity === "high") {
    return (
      <Badge variant="accent">
        <Flag aria-hidden="true" />
        High
      </Badge>
    );
  }
  if (severity === "medium") return <Badge variant="outline">Medium</Badge>;
  return <Badge variant="neutral">Low</Badge>;
}

const ROW_HEIGHT = 46;
const VIEWPORT = 440;

type SortKey = "name" | "unit" | "band" | "minutes_week" | "calls_answered" | "last_call_at";

function Directory({
  rows,
  bandOrder,
  bandLabels,
  bandCounts,
  bandFilter,
  setBandFilter,
  search,
  setSearch,
  open,
  setOpen,
}: {
  rows: PortfolioDirectoryRow[];
  bandOrder: string[];
  bandLabels: Record<string, string>;
  bandCounts: Record<string, number>;
  bandFilter: string | null;
  setBandFilter: (b: string | null) => void;
  search: string;
  setSearch: (s: string) => void;
  open: boolean;
  setOpen: (o: boolean) => void;
}) {
  const [sortKey, setSortKey] = useState<SortKey>("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [scrollTop, setScrollTop] = useState(0);
  const bodyRef = useRef<HTMLDivElement | null>(null);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const out = rows.filter((r) => {
      if (bandFilter && r.band !== bandFilter) return false;
      if (!q) return true;
      return r.name.toLowerCase().includes(q) || r.room.toLowerCase().includes(q) || r.unit.toLowerCase().includes(q);
    });
    const rank = (b: string) => {
      const i = bandOrder.indexOf(b);
      return i === -1 ? 99 : i;
    };
    const dir = sortDir === "asc" ? 1 : -1;
    return out.sort((a, b) => {
      switch (sortKey) {
        case "name":
          return a.name.localeCompare(b.name) * dir;
        case "unit":
          return (a.unit + a.room).localeCompare(b.unit + b.room) * dir;
        case "band":
          return (rank(a.band) - rank(b.band) || a.name.localeCompare(b.name)) * dir;
        case "minutes_week":
          return (a.minutes_week - b.minutes_week) * dir;
        case "calls_answered":
          return (a.calls_answered - b.calls_answered) * dir;
        case "last_call_at":
          return ((a.last_call_at ?? "").localeCompare(b.last_call_at ?? "")) * dir;
        default:
          return 0;
      }
    });
  }, [rows, search, bandFilter, sortKey, sortDir, bandOrder]);

  const toggleSort = (k: SortKey) => {
    if (sortKey === k) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(k);
      setSortDir(k === "name" || k === "unit" || k === "band" ? "asc" : "desc");
    }
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
    setScrollTop(0);
  };

  const start = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - 4);
  const end = Math.min(filtered.length, start + Math.ceil(VIEWPORT / ROW_HEIGHT) + 8);
  const visible = filtered.slice(start, end);
  const padTop = start * ROW_HEIGHT;
  const padBottom = Math.max(0, (filtered.length - end) * ROW_HEIGHT);

  const SortHead = ({ k, children, className }: { k: SortKey; children: React.ReactNode; className?: string }) => {
    const active = sortKey === k;
    return (
      <Th className={className} aria-sort={active ? (sortDir === "asc" ? "ascending" : "descending") : "none"}>
        <button
          type="button"
          onClick={() => toggleSort(k)}
          className="inline-flex items-center gap-1 rounded text-[11px] font-medium uppercase tracking-[0.11em] text-muted hover:text-ink"
        >
          {children}
          {active ? (
            sortDir === "asc" ? (
              <ChevronUp aria-hidden="true" className="size-3 text-ink" />
            ) : (
              <ChevronDown aria-hidden="true" className="size-3 text-ink" />
            )
          ) : null}
        </button>
      </Th>
    );
  };

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <Card className="p-0">
        <div className="flex flex-col gap-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <p className="vd-eyebrow">Directory · one click away</p>
              <h2 className="mt-1 font-display text-[24px] font-semibold leading-tight tracking-[-0.015em] text-ink">
                All {rows.length} residents — search, sort, look up.
              </h2>
            </div>
            <CollapsibleTrigger
              className="w-auto rounded-full bg-wash px-4 py-2 text-[13.5px] shadow-none hover:bg-sunken"
              icon={<Users aria-hidden="true" />}
            >
              {open ? "Hide the directory" : `Show all ${rows.length} residents`}
            </CollapsibleTrigger>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <label className="relative flex-1 sm:max-w-[360px]">
              <span className="sr-only">Search residents by name, room or unit</span>
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted"
              />
              <input
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  if (e.target.value) setOpen(true);
                }}
                placeholder="Search by name, room or unit"
                className="vd-linput"
              />
            </label>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by band">
              <button
                type="button"
                onClick={() => {
                  setBandFilter(null);
                  setOpen(true);
                }}
                aria-pressed={bandFilter === null}
                className="vd-lpill"
              >
                All <span className="tabular">{rows.length}</span>
              </button>
              {bandOrder.map((b) => (
                <button
                  key={b}
                  type="button"
                  onClick={() => {
                    setBandFilter(bandFilter === b ? null : b);
                    setOpen(true);
                  }}
                  aria-pressed={bandFilter === b}
                  className="vd-lpill"
                >
                  <span
                    aria-hidden="true"
                    className={cn("inline-block size-2 rounded-full", BAND_COLORS[b]?.light && "ring-1 ring-inset ring-line-strong")}
                    style={{ background: BAND_COLORS[b]?.color ?? faint }}
                  />
                  {bandLabels[b] ?? b} <span className="tabular">{bandCounts[b] ?? 0}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
        <CollapsiblePanel className="mx-5 mb-5 sm:mx-6">
          <div className="px-4 pb-2 pt-3 sm:px-5">
            <div className="hidden grid-cols-[1.4fr_1fr_0.9fr_0.7fr_0.7fr_1fr] gap-3 pb-1 sm:grid">
              <SortHead k="name">Resident</SortHead>
              <SortHead k="unit">Unit · room</SortHead>
              <SortHead k="band">Band</SortHead>
              <SortHead k="minutes_week" className="text-right">Minutes</SortHead>
              <SortHead k="calls_answered" className="text-right">Calls</SortHead>
              <SortHead k="last_call_at">Last call</SortHead>
            </div>
            <div
              ref={bodyRef}
              onScroll={(e) => setScrollTop((e.target as HTMLDivElement).scrollTop)}
              className="vd-lscroll vd-lscroll-fade"
              style={{ height: Math.min(VIEWPORT, Math.max(ROW_HEIGHT, filtered.length * ROW_HEIGHT + 8)) }}
            >
              {filtered.length === 0 ? (
                <p className="px-1 py-6 text-[14px] text-ink2">
                  No resident matches &ldquo;{search}&rdquo;
                  {bandFilter ? ` in ${bandLabels[bandFilter] ?? bandFilter}` : ""}. Clear the search or pick another
                  band.
                </p>
              ) : (
                <ul>
                  {padTop > 0 ? <li aria-hidden="true" style={{ height: padTop }} /> : null}
                  {visible.map((r) => (
                    <li
                      key={r.id}
                      style={{ height: ROW_HEIGHT }}
                      className="grid grid-cols-2 items-center gap-x-3 border-b border-line/70 px-1 text-[13.5px] sm:grid-cols-[1.4fr_1fr_0.9fr_0.7fr_0.7fr_1fr]"
                    >
                      <Link
                        to={`/everyone/${r.id}`}
                        className="truncate rounded font-medium text-ink underline-offset-4 hover:underline"
                      >
                        {r.name}
                      </Link>
                      <span className="hidden truncate text-ink2 sm:block">
                        {r.unit} · {r.room}
                      </span>
                      <span className="justify-self-start sm:justify-self-auto">
                        <BandBadge band={r.band} label={r.band_label} />
                      </span>
                      <span className="hidden text-right text-ink2 tabular sm:block">{fmtNum(r.minutes_week, 1)} min</span>
                      <span className="hidden text-right text-ink2 tabular sm:block">
                        {r.calls_answered}/{r.calls_scheduled}
                      </span>
                      <span className="hidden truncate text-[12.5px] text-muted sm:block">
                        {r.last_call_at ? fmtDateTime(r.last_call_at) : "no call answered"}
                        {r.flags.length > 0 ? ` · ${r.flags.join(", ")}` : ""}
                      </span>
                    </li>
                  ))}
                  {padBottom > 0 ? <li aria-hidden="true" style={{ height: padBottom }} /> : null}
                </ul>
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 px-1 pb-1 pt-3 text-[12.5px] text-muted">
              <span>
                Showing {filtered.length} of {rows.length} residents
                {bandFilter ? ` · band: ${bandLabels[bandFilter] ?? bandFilter}` : ""}
                {search ? ` · search: “${search}”` : ""}
              </span>
              <span>Rows are rendered on scroll (windowed). Last call times are UTC.</span>
            </div>
          </div>
        </CollapsiblePanel>
      </Card>
    </Collapsible>
  );
}

function SummaryTrend({ summary }: { summary: PortfolioSummary }) {
  const reduced = usePrefersReducedMotion();
  const data = summary.trend.map((t) => ({
    week: fmtDate(t.week_start),
    minutes: Math.round(t.minutes),
    picked: t.picked_up_count,
  }));
  return (
    <div className="h-[120px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 16, right: 4, bottom: 0, left: 4 }} barCategoryGap="28%">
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
              const p = payload[0]?.payload as { week: string; minutes: number; picked: number } | undefined;
              if (!p) return null;
              return (
                <div className="rounded-lg bg-surface px-2.5 py-1.5 text-[12px] shadow-card">
                  <div className="text-muted">Week of {p.week}</div>
                  <div className="font-medium text-ink tabular">{fmtInt(p.minutes)} min</div>
                  <div className="text-ink2 tabular">{p.picked} of 100 picked up</div>
                </div>
              );
            }}
          />
          <Bar dataKey="minutes" fill={signal} radius={[4, 4, 0, 0]} {...chartMotion(reduced, 140)} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function EveryonePage() {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  const [split, setSplit] = useState<"engagement" | "wellbeing">("engagement");
  const [bandFilter, setBandFilter] = useState<string | null>(null);
  const [dirOpen, setDirOpen] = useState(false);
  const [search, setSearch] = useState("");
  const dirRef = useRef<HTMLDivElement | null>(null);

  const selectBand = (band: string) => {
    setBandFilter(band);
    setDirOpen(true);
    window.setTimeout(() => dirRef.current?.scrollIntoView({ block: "start" }), 30);
  };

  if (state.status === "loading") {
    return (
      <QuietPageD
        eyebrow="Community · 100 residents · synthetic cohort"
        title="One hundred residents, one glance."
        subtitle="The executive director's morning view: the whole community as one split, the few people who need a look, and who had a great week. The default screen never lists 100 rows."
        testId="ledger-everyone-page"
        hero
      >
        <div className="vd-lgrid mt-5 lg:grid-cols-12">
          <Card className="p-6 lg:col-span-7">
            <LoadingState label="Loading the 100-resident cohort…" rows={4} />
          </Card>
          <Card className="p-6 lg:col-span-5">
            <LoadingState label="Loading the engagement split…" rows={4} />
          </Card>
        </div>
      </QuietPageD>
    );
  }
  if (state.status === "error") {
    return (
      <QuietPageD
        eyebrow="Community · 100 residents · synthetic cohort"
        title="One hundred residents, one glance."
        subtitle="The executive director's morning view: the whole community as one split, the few people who need a look, and who had a great week. The default screen never lists 100 rows."
        testId="ledger-everyone-page"
        hero
      >
        <div className="mt-5">
          <ErrorState title="Could not load the 100-resident cohort" message={state.error} onRetry={reload} />
        </div>
      </QuietPageD>
    );
  }

  const d = state.data;
  const s = d.summary;
  const liveMode = d.data_mode !== "fake";
  const cohortNote = d.cohort.note || "The 100-resident cohort overlay is not loaded.";

  return (
    <QuietPageD
      eyebrow={liveMode ? "Live pilot · real households" : "Community · 100 residents · synthetic cohort"}
      title={liveMode ? "The hundred-resident view is the community demo." : "One hundred residents, one glance."}
      subtitle={
        liveMode
          ? "In this live pilot the dashboard shows the real households: who is here, what the companion raised, and the calls so far. The one-glance view of a hundred residents is built on the synthetic community cohort."
          : "The executive director's morning view: the whole community as one split, the few people who need a look, and who had a great week. The default screen never lists 100 rows."
      }
      testId="ledger-everyone-page"
      hero
      aside={
        d.cohort.present ? (
          <Badge variant="outline" className="h-8 px-3 text-[13px]">
            <Users aria-hidden="true" className="size-3.5" />
            Cohort · {fmtInt(s?.residents_total ?? d.cohort.residents)} residents · synthetic
          </Badge>
        ) : null
      }
    >
      {liveMode ? (
        <div className="mt-5" data-testid="everyone-live-state">
          <EmptyState
            title="The 100-resident community view is shown in the demo cohort"
            body={
              <>
                <p>
                  This is a live pilot with real households, so there is no hundred-resident community to split here yet.
                  What the companion has raised is on{" "}
                  <Link to="/alerts" className="vd-inline-link">
                    Alerts
                  </Link>
                  , and each real household is on the pilot household page.
                </p>
              </>
            }
            action={
              <div className="flex flex-wrap gap-2" data-testid="everyone-live-links">
                <Link to="/residents" className={buttonVariants({ variant: "secondary", size: "sm" })}>
                  Pilot household
                </Link>
                <Link to="/story" className={buttonVariants({ variant: "ghost", size: "sm" })}>
                  The proof
                </Link>
                <Link to="/alerts" className={buttonVariants({ variant: "ghost", size: "sm" })}>
                  Alerts
                </Link>
              </div>
            }
          />
        </div>
      ) : !d.cohort.present || !s ? (
        <div className="mt-5">
          <EmptyState
            title="The 100-resident cohort is not loaded"
            body={
              <>
                <p>{cohortNote}</p>
                <p className="mt-2 text-[14px] text-muted">
                  {d.reason ? `API reason: ${d.reason}. ` : ""}Run{" "}
                  <code className="rounded bg-wash px-1">scripts/seed_cohort.py</code> with DATA_MODE=fake, then reload.
                </p>
              </>
            }
            action={
              <Link to="/sim" className={buttonVariants({ variant: "secondary", size: "sm" })}>
                Sim &amp; dev
              </Link>
            }
          />
        </div>
      ) : (
        <EveryoneBody
          d={d}
          s={s}
          split={split}
          setSplit={setSplit}
          bandFilter={bandFilter}
          setBandFilter={setBandFilter}
          selectBand={selectBand}
          dirOpen={dirOpen}
          setDirOpen={setDirOpen}
          search={search}
          setSearch={setSearch}
          dirRef={dirRef}
        />
      )}
    </QuietPageD>
  );
}

function EveryoneBody({
  d,
  s,
  split,
  setSplit,
  bandFilter,
  setBandFilter,
  selectBand,
  dirOpen,
  setDirOpen,
  search,
  setSearch,
  dirRef,
}: {
  d: PortfolioResponse;
  s: PortfolioSummary;
  split: "engagement" | "wellbeing";
  setSplit: (v: "engagement" | "wellbeing") => void;
  bandFilter: string | null;
  setBandFilter: (b: string | null) => void;
  selectBand: (b: string) => void;
  dirOpen: boolean;
  setDirOpen: (o: boolean) => void;
  search: string;
  setSearch: (s: string) => void;
  dirRef: React.RefObject<HTMLDivElement | null>;
}) {
  const bandOrder = ["thriving", "steady", "needs_a_look", "not_reachable"];
  const bandLabels: Record<string, string> = {};
  const bandCounts: Record<string, number> = {};
  for (const b of s.engagement_bands) {
    bandLabels[b.band] = b.label;
    bandCounts[b.band] = b.count;
  }
  const engagementSlices: DonutSlice[] = s.engagement_bands.map((b) => ({
    key: b.band,
    label: b.label,
    count: b.count,
    color: BAND_COLORS[b.band]?.color ?? faint,
    light: BAND_COLORS[b.band]?.light,
    definition: b.definition,
  }));
  const noCheckin = Math.max(0, s.residents_total - s.checkin.answered);
  const wellbeingSlices: DonutSlice[] = [
    { key: "yes", label: "Yes", count: s.checkin.yes, color: WELLBEING_COLORS.yes.color, definition: "Said yes to “Would you like another call?”" },
    { key: "unsure", label: "Unsure", count: s.checkin.unsure, color: WELLBEING_COLORS.unsure.color, definition: "Was not sure about another call." },
    { key: "no", label: "No", count: s.checkin.no, color: WELLBEING_COLORS.no.color, light: true, definition: "Said no to another call." },
    { key: "none", label: "No check-in this week", count: noCheckin, color: WELLBEING_COLORS.none.color, light: true, definition: "Did not answer a call, so no check-in was recorded." },
  ];

  const now = s.trend[s.trend.length - 1];
  const prior = s.trend[s.trend.length - 2];
  const fmtWow = (v: number | null) => (v == null ? DASH : `${v >= 0 ? "up" : "down"} ${Math.abs(v).toFixed(1)}%`);

  return (
    <>
      {/* ---------- Value panel + split ---------- */}
      <div className="vd-lgrid mt-5 lg:grid-cols-12">
        <Card className="flex flex-col self-start p-0 lg:col-span-7">
          <div className="flex-1 p-5 sm:p-6">
            <Label>
              This week · {d.week ? `${fmtDate(d.week.start)} – ${fmtDate(d.week.end)}` : DASH}
            </Label>
            <div className="mt-3 flex flex-wrap items-end gap-x-8 gap-y-4">
              <Kpi
                size="lg"
                label="Minutes in conversation"
                value={fmtInt(s.minutes_this_week)}
                unit="min"
                sub={
                  <>
                    {fmtSigned(s.delta_minutes, 1)} min ({fmtWow(s.wow_pct)}) on last week&apos;s{" "}
                    {fmtInt(s.minutes_last_week)} min
                  </>
                }
                info={s.basis?.minutes_this_week || "Sum of answered-call minutes in the newest cohort week across the 100 residents."}
              />
              <div className="flex-1">
                <Label>4-week trend · minutes</Label>
                <SummaryTrend summary={s} />
              </div>
            </div>

            <figure className="vd-lwell mt-5 px-4 py-3.5 sm:px-5">
              <blockquote className="font-display text-[21px] font-medium leading-snug tracking-[-0.01em] text-ink sm:text-[23px]">
                &ldquo;{s.value_story}&rdquo;
              </blockquote>
              <figcaption className="mt-1.5 text-[12.5px] text-muted">
                The value story, assembled by plain code — read it aloud in a budget meeting.
              </figcaption>
            </figure>

            <hr className="vd-ldivider" />
            <div className="mt-5 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
              <Kpi
                size="sm"
                label="Picked up"
                value={`${fmtInt(s.picked_up_count)} of ${fmtInt(s.residents_total)}`}
                sub="picked up at least one call"
                info={s.basis?.picked_up_count || "Residents who answered at least one call this week."}
              />
              <Kpi
                size="sm"
                label="Avg calls answered"
                value={fmtNum(s.avg_calls_answered, 2)}
                sub={`of ${d.thresholds.calls_per_week} scheduled per resident`}
                info={s.basis?.avg_calls_answered || "Answered calls this week ÷ residents total."}
              />
              <Kpi
                size="sm"
                label="Check-in &ldquo;yes&rdquo;"
                value={fmtPct(s.checkin_yes_rate)}
                sub={`${s.checkin.yes} yes · ${s.checkin.unsure} unsure · ${s.checkin.no} no`}
                info={s.checkin.basis || "Check-in 'yes' answers ÷ all check-in answers given this week."}
              />
              <Kpi
                size="sm"
                label="Calls answered"
                value={`${fmtInt(s.calls_answered_total)} of ${fmtInt(s.calls_scheduled_total)}`}
                sub={`${fmtPct(s.calls_scheduled_total ? s.calls_answered_total / s.calls_scheduled_total : null)} pickup`}
                info="Answered calls ÷ scheduled calls across the 100 residents this week."
              />
            </div>
          </div>
          <ActionBanner to="/analytics">Drill into the underlying numbers in Analytics</ActionBanner>
        </Card>

        <Card className="flex flex-col p-0 lg:col-span-5">
          <div className="flex-1 p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="vd-eyebrow">Engagement split</p>
                <h2 className="mt-1 font-display text-[24px] font-semibold leading-tight tracking-[-0.015em] text-ink">
                  The whole community in one ring.
                </h2>
              </div>
              <div role="group" aria-label="Choose what the donut shows" className="vd-lseg">
                {(
                  [
                    ["engagement", "Engagement"],
                    ["wellbeing", "Wellbeing"],
                  ] as ["engagement" | "wellbeing", string][]
                ).map(([k, label]) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => setSplit(k)}
                    aria-pressed={split === k}
                    className="vd-lseg-btn"
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-5">
              <CrossFade id={split}>
                {split === "engagement" ? (
                  <DonutSplit
                    slices={engagementSlices}
                    centerValue={fmtInt(s.residents_total)}
                    centerLabel="residents"
                    activeKey={bandFilter}
                    onSelect={selectBand}
                  />
                ) : (
                  <DonutSplit
                    slices={wellbeingSlices}
                    centerValue={fmtInt(s.residents_total)}
                    centerLabel="residents"
                  />
                )}
              </CrossFade>
            </div>
            <p className="mt-4 text-[12.5px] text-muted">
              {split === "engagement"
                ? "Engagement bands are computed in plain code from each resident's week; first matching rule wins. Click a band to open the filtered directory."
                : `Check-in answers this week: ${s.checkin.answered} of ${s.residents_total} residents answered a call and gave one.`}
            </p>
          </div>
          <ActionBanner to="/analytics#agreement">How the numbers are checked</ActionBanner>
        </Card>
      </div>

      {/* ---------- Look here first ---------- */}
      <LedgerSection
        id="look-here"
        label="Look here first"
        title="Needs attention this week"
        lede={
          <>
            Exceptions from this week&apos;s calls — a longer list than Today&apos;s, which counts only today&apos;s
            calls and open alerts. Ranked by urgency, never a list of 100 rows.{" "}
            {d.exceptions_total > 0
              ? `${d.exceptions_total} exceptions in all; the ${d.exceptions_hidden} lower-priority watches (answered 3 of 7 calls, nothing else fired) stay in the directory.`
              : "Nothing fired this week."}
          </>
        }
      >
        {d.exceptions.length === 0 ? (
          <Card className="flex items-center gap-3 p-5 sm:p-6">
            <span className="flex size-10 items-center justify-center rounded-full bg-signal-soft text-signal-strong">
              <Check aria-hidden="true" className="size-5" />
            </span>
            <p className="font-display text-[22px] font-semibold text-ink">Nobody needs you right now.</p>
          </Card>
        ) : (
          <ol className="flex flex-col gap-4">
            {d.exceptions.map((ex, i) => (
              <Rise as="li" index={i} key={`${ex.resident_id}-${ex.kind}`}>
                <Card className="flex flex-col p-0">
                  <div className="flex flex-1 flex-col gap-4 p-5 sm:flex-row sm:items-start sm:p-6">
                    <span
                      aria-hidden="true"
                      className="font-display text-[30px] font-semibold leading-none tracking-[-0.02em] text-muted tabular"
                    >
                      {i + 1}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          to={`/everyone/${ex.resident_id}`}
                          className="font-display text-[22px] font-semibold leading-tight tracking-[-0.01em] text-ink underline-offset-4 hover:underline"
                        >
                          {ex.name}
                        </Link>
                        <span className="text-[13px] text-muted">
                          {ex.unit} · {ex.room}
                        </span>
                      </div>
                      <p className="mt-1.5 text-[15px] leading-relaxed text-ink">{ex.reason}</p>
                      <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[12.5px] text-muted">
                        <span className="font-medium text-ink2">{ex.kind_label}</span>
                        {ex.raised_at ? <span>Raised {fmtDate(ex.raised_at, true)}</span> : null}
                        <span className="inline-flex items-center gap-1">
                          <MessageCircle aria-hidden="true" className="size-3.5" />
                          Tell: <span className="font-medium text-ink2">{ex.tell}</span>
                        </span>
                      </div>
                    </div>
                    <div className="shrink-0">
                      <SeverityChip severity={ex.severity} />
                    </div>
                  </div>
                  <ActionBanner to={`/everyone/${ex.resident_id}`}>{ex.next_step}</ActionBanner>
                </Card>
              </Rise>
            ))}
          </ol>
        )}
        {d.exceptions_hidden > 0 ? (
          <p className="vd-lnote">
            And {d.exceptions_hidden} lower-priority watches — answered 3 of 7 calls with no other signal — are in the
            directory.{" "}
            <button
              type="button"
              onClick={() => selectBand("needs_a_look")}
              className="font-medium text-ink underline underline-offset-4"
            >
              Open the Needs a look list
            </button>
          </p>
        ) : null}
      </LedgerSection>

      {/* ---------- Worth celebrating ---------- */}
      <LedgerSection
        id="celebrate"
        label="Worth celebrating"
        title="Who had a great week."
        lede="Very happy residents — positive signals and one quotable moment from a call. A moment, never a finding."
      >
        {d.celebrate.length === 0 ? (
          <EmptyState title="No celebrations to show" body="Celebration cards appear when residents have a thriving week." />
        ) : (
          <div className="vd-lgrid sm:grid-cols-2 xl:grid-cols-4">
            {d.celebrate.map((c, i) => (
              <Rise as={Card} index={i} key={c.resident_id} className="vd-lwell--sand flex flex-col p-0">
                <div className="flex-1 p-5">
                  <div className="flex items-baseline justify-between gap-2">
                    <h3 className="font-display text-[21px] font-semibold leading-tight tracking-[-0.01em] text-ink">
                      {shortName(c.name)}
                    </h3>
                    <span className="text-[12px] text-muted">
                      {c.unit} · {c.room}
                    </span>
                  </div>
                  <p className="mt-1 text-[13.5px] text-ink2">{c.why}</p>
                  <div className="mt-3">
                    <MessageGroup>
                      <Message align="start">
                        <MessageAvatar className="bg-surface">{shortName(c.name).charAt(0)}</MessageAvatar>
                        <MessageContent align="start" className="bg-surface">
                          <MessageHeader>
                            {shortName(c.name)}{" "}
                            <MessageMeta>{c.quote_date ? fmtDate(c.quote_date, true) : "this week"}</MessageMeta>
                          </MessageHeader>
                          &ldquo;{c.quote}&rdquo;
                        </MessageContent>
                      </Message>
                    </MessageGroup>
                  </div>
                  <ul className="mt-3 flex flex-wrap gap-1.5">
                    {c.signals.slice(0, 4).map((sig) => (
                      <li key={sig} className="rounded-full bg-surface px-2.5 py-0.5 text-[11.5px] text-ink2">
                        {sig}
                      </li>
                    ))}
                    {c.signals.length > 4 ? (
                      <li className="rounded-full px-2 py-0.5 text-[11.5px] text-muted">+{c.signals.length - 4} more</li>
                    ) : null}
                  </ul>
                </div>
                <ActionBanner to={`/everyone/${c.resident_id}`} className="bg-surface/60 hover:bg-surface">
                  Open {shortName(c.name)}&apos;s week
                </ActionBanner>
              </Rise>
            ))}
          </div>
        )}
      </LedgerSection>

      {/* ---------- Directory ---------- */}
      <section id="directory" ref={dirRef} aria-label="All residents directory" className="mt-10 scroll-mt-28">
        <Directory
          rows={d.directory}
          bandOrder={bandOrder}
          bandLabels={bandLabels}
          bandCounts={bandCounts}
          bandFilter={bandFilter}
          setBandFilter={setBandFilter}
          search={search}
          setSearch={setSearch}
          open={dirOpen}
          setOpen={setDirOpen}
        />
      </section>

      {/* ---------- Thresholds ---------- */}
      <section aria-label="How the bands are defined" className="mt-5">
        <CollapsibleThresholds d={d} />
      </section>

      <p className="vd-lfoot">
        The 100-resident community is deterministic synthetic fake data ({d.cohort.version}) and is separate from the
        pilot household of four residents on the Proof screen. {now ? `This week: ${fmtDate(now.week_start)} – ${fmtDate(now.week_end)}` : ""}
        {prior ? `, compared with the week of ${fmtDate(prior.week_start)}.` : "."} Cost per resident stays deferred.
      </p>
    </>
  );
}

function CollapsibleThresholds({ d }: { d: PortfolioResponse }) {
  const t = d.thresholds;
  const items = [
    { band: "not_reachable", text: `Not reachable — answered ${t.not_reachable.max_answered} or fewer of ${t.calls_per_week} calls, or missed the last ${t.not_reachable.missed_streak} or more calls in a row.` },
    { band: "needs_a_look", text: `Needs a look — answered at least ${t.needs_a_look.max_answered} of ${t.calls_per_week} calls, and at least one signal fired: ${t.needs_a_look.triggers.map((x) => x.replace(/_/g, " ")).join(", ")} (falling sentiment means down ${fmtNum(t.needs_a_look.falling_sentiment_drop, 1)} point or more).` },
    { band: "thriving", text: `Thriving — answered at least ${t.thriving.min_answered} of ${t.calls_per_week} calls, check-in "${t.thriving.checkin}", and weekly sentiment of +${fmtNum(t.thriving.min_sentiment, 1)} or higher.` },
    { band: "steady", text: `Steady — everything else that answered at least ${t.steady.min_answered} of ${t.calls_per_week} calls and fired no signal.` },
  ];
  return (
    <Collapsible>
      <CollapsibleTrigger icon={<Flag aria-hidden="true" />} meta="Plain-code thresholds">
        How the bands are defined
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <div className="p-4 sm:p-5">
          <p className="text-[13.5px] text-ink2">
            Bands are computed, not stored. Rule order: {t.rule_order.join(" → ")} — {t.rule}. Sentiment scale:{" "}
            {t.sentiment_scale.min} to +{t.sentiment_scale.max}.
          </p>
          <ul className="mt-4 grid gap-3 sm:grid-cols-2">
            {items.map((it) => (
              <li key={it.band} className="flex items-start gap-2.5 rounded-[12px] bg-wash px-4 py-3 text-[13.5px] text-ink2">
                <span
                  aria-hidden="true"
                  className={cn("mt-1 inline-block size-3 shrink-0 rounded-full", BAND_COLORS[it.band]?.light && "ring-1 ring-inset ring-line-strong")}
                  style={{ background: BAND_COLORS[it.band]?.color ?? faint }}
                />
                <span>{it.text}</span>
              </li>
            ))}
          </ul>
          <div className="mt-4">
            <Label>Exact band sentences shown in the legend</Label>
            <ul className="mt-2 flex flex-col gap-1.5 text-[13px] text-ink2">
              {t.bands.map((b) => (
                <li key={b.band}>
                  <span className="font-medium font-semibold text-ink">{b.label}:</span> {b.definition}
                </li>
              ))}
            </ul>
          </div>
          <p className="mt-3 text-[12.5px] text-muted">
            Exception cards are capped at {t.exceptions_cap}; celebrations at {t.celebrate_cap}.
          </p>
        </div>
      </CollapsiblePanel>
    </Collapsible>
  );
}
