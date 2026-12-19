import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { chartMotion, usePrefersReducedMotion } from "@/lib/motion";
import { chart2, ink, ink2, ramp1, signal, signalStrong, surface, wash } from "@/lib/theme";
import type { JudgeDistribution } from "@/lib/types";

// Single-hue sequential ramp for the 1–5 score scale (light → dark = low → high), in the
// Quiet Ledger palette: pale neutral → sage → signal teal → deep teal → ink.
export const SCORE_COLORS: Record<string, string> = {
  "1": ramp1,
  "2": chart2,
  "3": signal,
  "4": signalStrong,
  "5": ink,
};

interface Row {
  label: string;
  s1: number;
  s2: number;
  s3: number;
  s4: number;
  s5: number;
}

interface TooltipProps {
  active?: boolean;
  payload?: { payload?: Row }[];
}

function DistTooltip({ active, payload }: TooltipProps) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0]?.payload;
  if (!row) return null;
  return (
    <div className="rounded-lg bg-surface px-2.5 py-1.5 text-[12px] shadow-card">
      <div className="mb-1 font-medium text-ink">{row.label}</div>
      {[1, 2, 3, 4, 5].map((score) => (
        <div key={score} className="flex items-center justify-between gap-4 text-ink2 tabular">
          <span className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block size-2 rounded-sm"
              style={{ background: SCORE_COLORS[String(score)] }}
            />
            Score {score}
          </span>
          <span>{row[`s${score}` as keyof Row]}</span>
        </div>
      ))}
    </div>
  );
}

/** Stacked horizontal bars: how the 25 judge reviews spread across scores 1–5 per dimension. */
export function JudgeDistributionChart({ distribution }: { distribution: JudgeDistribution }) {
  const reduced = usePrefersReducedMotion();
  const rows: Row[] = distribution.dimensions.map((d) => ({
    label: d.label,
    s1: d.counts["1"] ?? 0,
    s2: d.counts["2"] ?? 0,
    s3: d.counts["3"] ?? 0,
    s4: d.counts["4"] ?? 0,
    s5: d.counts["5"] ?? 0,
  }));

  return (
    <div className="w-full" style={{ height: Math.max(180, rows.length * 44 + 16) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }} barSize={18}>
          <XAxis type="number" hide domain={[0, "dataMax"]} />
          <YAxis
            type="category"
            dataKey="label"
            width={124}
            tick={{ fontSize: 12, fill: ink2 }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip content={<DistTooltip />} cursor={{ fill: wash }} />
          {[1, 2, 3, 4, 5].map((s) => (
            <Bar
              key={s}
              dataKey={`s${s}`}
              stackId="score"
              fill={SCORE_COLORS[String(s)]}
              stroke={surface}
              strokeWidth={2}
              {...chartMotion(reduced, 120 + (s - 1) * 60)}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
