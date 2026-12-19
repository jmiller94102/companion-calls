import * as React from "react";
import { CountUpText } from "@/components/motion/Motion";
import { InfoTip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/**
 * KPI stat block (01-personas §10.3): big number, short sub-label underneath, optional ⓘ
 * tooltip carrying the definition or threshold. Hairline-separated rows of these replace
 * dense card grids. A string value whose leading token is a number counts up once on load.
 */
export type KpiStatus = "good" | "drift" | "neutral";

const KPI_DOT: Record<KpiStatus, string> = {
  good: "bg-good",
  drift: "bg-drift",
  neutral: "bg-faint",
};

const KPI_VERDICT: Record<KpiStatus, string> = {
  good: "bg-good-soft text-good",
  drift: "bg-drift-soft text-drift",
  neutral: "bg-wash text-ink2",
};

export function Kpi({
  label,
  value,
  unit,
  sub,
  info,
  size = "md",
  className,
  status,
  statusLabel,
}: {
  label: string;
  value: React.ReactNode;
  unit?: React.ReactNode;
  sub?: React.ReactNode;
  info?: string;
  size?: "sm" | "md" | "lg";
  className?: string;
  /** Health of the number: a small good / drift / neutral dot beside the label (never colour alone). */
  status?: KpiStatus;
  /** Short verdict word paired with the dot, e.g. "Below goal", "Not answered yet". */
  statusLabel?: string;
}) {
  return (
    <div className={cn("flex min-w-0 flex-col", className)}>
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
        <div className="flex min-w-0 items-center gap-1.5">
          {status ? (
            <span
              aria-hidden="true"
              data-testid="kpi-status-dot"
              data-status={status}
              className={cn("size-2 shrink-0 rounded-full", KPI_DOT[status])}
            />
          ) : null}
          <span className="text-[11px] font-semibold uppercase leading-4 tracking-[0.09em] text-muted">{label}</span>
          {info ? <InfoTip text={info} label={label} /> : null}
        </div>
        {statusLabel ? (
          <span
            data-testid="kpi-verdict"
            data-status={status ?? "neutral"}
            className={cn(
              "inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-semibold leading-4",
              KPI_VERDICT[status ?? "neutral"],
            )}
          >
            {statusLabel}
          </span>
        ) : null}
      </div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span
          className={cn(
            "font-display font-semibold leading-none tracking-[-0.02em] text-ink tabular",
            size === "lg" ? "text-[44px]" : size === "sm" ? "text-[28px]" : "text-[36px]",
          )}
        >
          {typeof value === "string" ? <CountUpText value={value} /> : value}
        </span>
        {unit ? <span className="text-[14px] text-muted">{unit}</span> : null}
      </div>
      {sub ? <p className="mt-1.5 text-[13px] leading-snug text-ink2">{sub}</p> : null}
    </div>
  );
}
