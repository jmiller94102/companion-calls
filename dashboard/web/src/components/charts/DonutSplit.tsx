import { CountUpText, RingSweep } from "@/components/motion/Motion";
import { cn } from "@/lib/utils";

export interface DonutSlice {
  key: string;
  label: string;
  count: number;
  color: string;
  /** true when the swatch is very light and needs a hairline so it reads on white. */
  light?: boolean;
  definition?: string;
}

/**
 * Donut + legend with counts (01-personas §10.2). The centre carries the total; the legend
 * lists each slice with its swatch, count and plain-language rule. The ring sweeps once on
 * load (RingSweep; instant under reduced motion). Clicking a slice or legend row selects that
 * band (when `onSelect` is given).
 */
export function DonutSplit({
  slices,
  centerValue,
  centerLabel,
  activeKey,
  onSelect,
}: {
  slices: DonutSlice[];
  centerValue: string;
  centerLabel: string;
  activeKey?: string | null;
  onSelect?: (key: string) => void;
}) {
  const total = slices.reduce((n, s) => n + s.count, 0);
  const ariaLabel = `Donut chart: ${slices.map((s) => `${s.label} ${s.count}`).join(", ")} (total ${total})`;
  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-center">
      <RingSweep
        segments={slices.map((s) => ({
          key: s.key,
          value: s.count,
          color: s.color,
          title: `${s.label}: ${s.count}${s.definition ? ` — ${s.definition}` : ""}`,
          dimmed: Boolean(activeKey && activeKey !== s.key),
          onSelect: onSelect ? () => onSelect(s.key) : undefined,
        }))}
        size={188}
        strokeWidth={28}
        ariaLabel={ariaLabel}
        center={
          <>
            <span className="font-display text-[34px] font-semibold leading-none tracking-[-0.02em] text-ink tabular">
              <CountUpText value={centerValue} delay={80} />
            </span>
            <span className="mt-1 text-[11px] font-medium uppercase tracking-[0.11em] text-muted">{centerLabel}</span>
          </>
        }
      />

      <ul className="flex w-full min-w-0 flex-col gap-2.5">
        {slices.map((s) => {
          const body = (
            <>
              <span
                aria-hidden="true"
                className={cn("mt-1 inline-block size-3 shrink-0 rounded-full", s.light && "ring-1 ring-inset ring-line-strong")}
                style={{ background: s.color }}
              />
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="text-[14px] font-medium font-semibold text-ink">{s.label}</span>
                  <span className="text-[15px] font-semibold text-ink tabular">{s.count}</span>
                </span>
                {s.definition ? <span className="mt-0.5 block text-[12.5px] leading-snug text-ink2">{s.definition}</span> : null}
              </span>
            </>
          );
          return (
            <li key={s.key}>
              {onSelect ? (
                <button
                  type="button"
                  onClick={() => onSelect(s.key)}
                  aria-pressed={activeKey === s.key}
                  className={cn(
                    "flex w-full items-start gap-2.5 rounded-lg px-1.5 py-1 text-left transition-transform duration-100 active:scale-[0.99] hover:bg-wash",
                    activeKey === s.key && "bg-wash",
                  )}
                >
                  {body}
                </button>
              ) : (
                <div className="flex items-start gap-2.5 px-1.5 py-1">{body}</div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
