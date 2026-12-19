import { FlaskConical, Radio, ShieldAlert } from "lucide-react";
import { useMode } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { cn } from "@/lib/utils";

// Always visible on every screen, loading, error and empty included (CONTRACT.md: fake, sim
// or live is always named; never hidden).
export function DataModeBanner() {
  const { envelope } = useMode();
  const mode = envelope?.data_mode ?? null;
  const label =
    mode === "fake" ? "FAKE DATA" : mode === "sim" ? "SIMULATED" : mode === "live" ? "LIVE" : "DATA MODE";
  const Icon = mode === "fake" ? FlaskConical : mode === "live" ? Radio : ShieldAlert;
  const sentence =
    mode === "fake"
      ? "Sample Resident fixtures — not real people."
      : mode === "sim"
        ? "AI personas talking to AI — not real people."
        : mode === "live"
          ? "Real voice calls with a real person."
          : "Checking which data mode this server is running…";

  return (
    <div className="bg-ink text-paper" data-testid="data-mode-banner" role="status">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-3 gap-y-1 px-4 py-1.5 text-[12px] sm:px-8 lg:px-[72px]">
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold tracking-[0.06em]",
            mode === "fake" && "bg-accent text-surface",
            mode === "sim" && "bg-sim text-ink",
            mode === "live" && "bg-live text-ink",
            !mode && "bg-ink2 text-paper",
          )}
        >
          <Icon aria-hidden="true" className="size-3" />
          {label}
        </span>
        <span className="text-paper/90">{sentence}</span>
        <span className="ml-auto hidden items-center gap-3 text-paper/70 md:flex">
          {envelope?.db ? <span className="tabular">{envelope.db}</span> : null}
          {envelope?.as_of ? <span>as of {fmtDate(envelope.as_of, true)}</span> : null}
          <span className="text-paper/90">Research prototype, not a diagnosis.</span>
        </span>
      </div>
    </div>
  );
}
