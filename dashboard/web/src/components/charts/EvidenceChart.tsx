import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtDate, metricValue } from "@/lib/format";
import { chartMotion, useEntered, usePrefersReducedMotion } from "@/lib/motion";
import { faint, line, muted, signal, surface, sunken, urgent } from "@/lib/theme";
import type { EvidenceMetric } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Row {
  date: string;
  daily: number | null;
  weekly: number | null;
  crosses: boolean;
}

interface TooltipProps {
  active?: boolean;
  payload?: { payload?: Row }[];
}

function EvidenceTooltip({ active, payload, metric }: TooltipProps & { metric: EvidenceMetric }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="rounded-lg bg-surface px-2.5 py-1.5 text-[12px] shadow-card">
      <div className="text-muted">{fmtDate(row.date, true)}</div>
      <div className="text-ink tabular">Call: {metricValue(metric.metric, row.daily)}</div>
      {row.weekly !== null ? (
        <div className={row.crosses ? "font-medium text-urgent-strong tabular" : "text-ink2 tabular"}>
          Week median: {metricValue(metric.metric, row.weekly)}
          {row.crosses ? " · past the band" : ""}
        </div>
      ) : null}
    </div>
  );
}

interface DotProps {
  cx?: number | null;
  cy?: number | null;
  payload?: Row;
}

function WeeklyDot({ cx, cy, payload }: DotProps) {
  if (cx == null || cy == null || !payload) return null;
  if (payload.crosses) {
    return <circle cx={cx} cy={cy} r={4.5} fill={urgent} stroke={surface} strokeWidth={2} />;
  }
  return <circle cx={cx} cy={cy} r={3.5} fill={surface} stroke={signal} strokeWidth={1.75} />;
}

/**
 * Flag-evidence chart for one tracked metric: every good call (thin line), the weekly medians
 * the rule actually reads (dots — accent when past the band), the 10-call baseline median, the
 * 2×MAD band (wash), and the threshold line max(2×MAD, floor) in the concerning direction.
 */
export function EvidenceChart({ metric }: { metric: EvidenceMetric }) {
  const reduced = usePrefersReducedMotion();
  // The baseline band fades in once on mount; reduced motion renders it at full opacity.
  const bandIn = useEntered(160);
  const weeklyByEnd = new Map(metric.weekly.map((w) => [w.week_end, w]));
  const rows: Row[] = metric.series.map((p) => {
    const w = weeklyByEnd.get(p.date);
    return {
      date: p.date,
      daily: p.value,
      weekly: w ? w.weekly_median : null,
      crosses: Boolean(w?.crosses),
    };
  });

  const thresholdY =
    metric.direction === "higher"
      ? metric.baseline.median + metric.threshold
      : metric.baseline.median - metric.threshold;

  return (
    <div className="h-[220px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 10, right: 10, bottom: 0, left: -10 }}>
          <CartesianGrid vertical={false} stroke={line} strokeDasharray="2 4" />
          <ReferenceArea
            y1={metric.band.low}
            y2={metric.band.high}
            fill={sunken}
            fillOpacity={1}
            stroke="none"
            ifOverflow="extendDomain"
            className={cn("m-band", bandIn && "is-in")}
          />
          <ReferenceLine
            y={metric.baseline.median}
            stroke={faint}
            strokeWidth={1.5}
            ifOverflow="extendDomain"
          />
          <ReferenceLine
            y={thresholdY}
            stroke={muted}
            strokeDasharray="5 4"
            strokeWidth={1.25}
            ifOverflow="extendDomain"
          />
          <XAxis
            dataKey="date"
            tickFormatter={(d: string) => fmtDate(d)}
            tick={{ fontSize: 11, fill: muted }}
            tickLine={false}
            axisLine={{ stroke: line }}
            minTickGap={46}
            tickMargin={6}
          />
          <YAxis
            tick={{ fontSize: 11, fill: muted }}
            tickLine={false}
            axisLine={false}
            width={52}
            domain={["auto", "auto"]}
          />
          <Tooltip content={<EvidenceTooltip metric={metric} />} cursor={{ stroke: faint, strokeWidth: 1 }} />
          <Line
            type="linear"
            dataKey="daily"
            stroke={muted}
            strokeWidth={1.25}
            dot={false}
            activeDot={false}
            {...chartMotion(reduced, 140)}
            connectNulls
          />
          <Line
            type="linear"
            dataKey="weekly"
            stroke="none"
            dot={<WeeklyDot />}
            activeDot={false}
            isAnimationActive={false}
            connectNulls
            legendType="none"
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
