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
import { chartMotion, usePrefersReducedMotion } from "@/lib/motion";
import { faint, line, muted, signal, surface, sunken, urgent } from "@/lib/theme";
import type { Baseline, SeriesPoint, TrackedMetric } from "@/lib/types";

interface TooltipProps {
  active?: boolean;
  payload?: { payload?: { date: string; value: number | null } }[];
}

function TrendTooltip({ active, payload, metric }: TooltipProps & { metric: TrackedMetric }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="rounded-lg bg-surface px-2.5 py-1.5 text-[12px] shadow-card">
      <div className="text-muted">{fmtDate(row.date, true)}</div>
      <div className="font-medium text-ink tabular">{metricValue(metric.key, row.value)}</div>
    </div>
  );
}

/**
 * Story card chart: one metric over the story window (60 days with the overlay, 7 without).
 * The wash band is the resident's own 2×MAD band around her 10-call baseline; the accent line
 * marks the flagged week when there is one.
 */
export function StoryTrendChart({
  series,
  metric,
  baseline,
  flagDate,
}: {
  series: SeriesPoint[];
  metric: TrackedMetric;
  baseline: Baseline | null;
  flagDate?: string | null;
}) {
  const reduced = usePrefersReducedMotion();
  const data = series.map((p) => ({
    date: p.date,
    value: typeof p[metric.key] === "number" ? (p[metric.key] as number) : null,
  }));

  return (
    <div className="h-[190px] w-full" aria-hidden="false">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 6, bottom: 0, left: -14 }}>
          <CartesianGrid vertical={false} stroke={line} strokeDasharray="2 4" />
          {baseline ? (
            <ReferenceArea
              y1={baseline.band.low}
              y2={baseline.band.high}
              fill={sunken}
              fillOpacity={1}
              ifOverflow="extendDomain"
              stroke="none"
            />
          ) : null}
          {baseline ? (
            <ReferenceLine y={baseline.median} stroke={faint} strokeDasharray="4 4" ifOverflow="extendDomain" />
          ) : null}
          {flagDate ? (
            <ReferenceLine x={flagDate} stroke={urgent} strokeDasharray="3 3" strokeWidth={1.5} />
          ) : null}
          <XAxis
            dataKey="date"
            tickFormatter={(d: string) => fmtDate(d)}
            tick={{ fontSize: 11, fill: muted }}
            tickLine={false}
            axisLine={{ stroke: line }}
            minTickGap={42}
            tickMargin={6}
          />
          <YAxis
            tick={{ fontSize: 11, fill: muted }}
            tickLine={false}
            axisLine={false}
            width={46}
            allowDecimals={false}
          />
          <Tooltip content={<TrendTooltip metric={metric} />} cursor={{ stroke: faint, strokeWidth: 1 }} />
          <Line
            type="monotone"
            dataKey="value"
            stroke={signal}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: signal, stroke: surface, strokeWidth: 2 }}
            {...chartMotion(reduced)}
            connectNulls
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
