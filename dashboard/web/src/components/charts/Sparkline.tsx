import { GrowBar } from "@/components/motion/Motion";
import { fmtNum } from "@/lib/format";

/**
 * Two-point trend: the earlier half of judged calls vs the most recent half (the only trend
 * the API computes). Two bars, labelled — no interpolation, no invented middle points.
 */
export function TrendBars({
  prior,
  recent,
  scaleMax,
}: {
  prior: number | null;
  recent: number | null;
  scaleMax: number;
}) {
  if (prior === null || recent === null) {
    return <p className="text-[13px] text-muted">Trend not yet computed (needs at least 2 reviews).</p>;
  }
  const pct = (v: number) => Math.max(4, Math.min(100, (v / scaleMax) * 100));
  return (
    <div className="flex items-end gap-4" aria-label={`Earlier half ${fmtNum(prior, 2)}, recent half ${fmtNum(recent, 2)}`}>
      {[
        { label: "Earlier half", value: prior },
        { label: "Recent half", value: recent },
      ].map((b, i) => (
        <div key={b.label} className="flex w-[84px] flex-col gap-1.5">
          <span className="text-[12px] text-ink2 tabular">
            {b.label} <span className="font-semibold text-ink">{fmtNum(b.value, 2)}</span>
          </span>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-wash" aria-hidden="true">
            <GrowBar
              index={i}
              pct={pct(b.value)}
              className={b.label === "Recent half" ? "h-full rounded-full bg-signal" : "h-full rounded-full bg-chart-2"}
              style={{ height: "100%" }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
