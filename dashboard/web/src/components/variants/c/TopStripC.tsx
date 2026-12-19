import { useEffect, useState } from "react";
import { useMode } from "@/lib/api";
import { useCountUp } from "@/lib/motion";
import type { TodayBlock } from "@/lib/types";
import { VariantSwitcher } from "./VariantSwitcher";

const WEEKDAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

/** "2026-12-06" → "SUN 06 DEC". Plain UTC date math so it never shifts. */
function shortDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return null;
  const weekday = WEEKDAYS[new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))).getUTCDay()];
  return `${weekday} ${m[3]} ${MONTHS[Number(m[2]) - 1] ?? m[2]}`;
}

/** "2026-12-06T10:30:00" → "10:30". */
function clock(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]}` : null;
}

/** Seconds since the last successful fetch, ticking once a second. */
function useElapsedSeconds(since: number | null): number | null {
  const [now, setNow] = useState<number>(() => Date.now());
  useEffect(() => {
    if (since == null) return;
    setNow(Date.now());
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [since]);
  return since == null ? null : Math.max(0, Math.floor((now - since) / 1000));
}

export type TopStripStatus = "loading" | "error" | "ready";

/**
 * Variant C top strip: "Good morning" 36–40px with a mono dateline beside it
 * ("SUN 06 DEC · 10:30 · 76/100 DONE"), the "● LIVE" pill and the ticking ticker in mono.
 * The variant switcher sits top-right of the page content area.
 */
export function TopStripC({ today, status }: { today: TodayBlock | null; status: TopStripStatus }) {
  const { envelope } = useMode();
  const ticked = useCountUp(today ? today.completed : null, 700, 0);

  const [lastSuccessAt, setLastSuccessAt] = useState<number | null>(null);
  useEffect(() => {
    if (status === "ready") setLastSuccessAt(Date.now());
  }, [status]);
  const seconds = useElapsedSeconds(lastSuccessAt);
  const updatedLabel =
    seconds == null
      ? status === "error"
        ? "not connected"
        : "connecting…"
      : seconds < 2
        ? "updated just now"
        : `updated ${seconds}s ago`;

  const datePart = shortDate(today?.date ?? envelope?.as_of ?? null) ?? "TODAY";
  const clockPart = clock(today?.as_of);
  const donePart = today
    ? `${today.completed}/${today.scheduled} DONE`
    : status === "loading"
      ? "LOADING"
      : status === "error"
        ? "OFFLINE"
        : "NO CHECK-IN YET";
  const dateline = [datePart, clockPart, donePart].filter(Boolean).join(" · ");

  return (
    <section aria-labelledby="vc-greeting" className="vc-top">
      <div className="vc-wrap vc-top-inner">
        <div className="vc-top-meta">
          <p className="vc-eyebrow">Community overview · Today</p>
          <VariantSwitcher current="C" />
        </div>

        <div className="vc-top-row">
          <div className="min-w-0">
            <div className="vc-greeting-line">
              <h1 id="vc-greeting" className="vc-greeting">
                Good morning
              </h1>
              <p className="vc-dateline" data-testid="vc-dateline">
                {dateline}
              </p>
            </div>
          </div>

          <div className="vc-top-right">
            <span data-testid="vc-live-chip" className="vc-live-pill">
              <span aria-hidden="true" className="vc-live-dot" />
              <span>LIVE</span>
              <span aria-hidden="true" className="vc-live-sep">
                ·
              </span>
              <span className="vc-live-updated">{updatedLabel}</span>
            </span>

            {today ? (
              <p data-testid="vc-ticker" className="vc-ticker">
                <span className="vc-ticker-num">{ticked == null ? today.completed : Math.round(ticked)}</span> of{" "}
                {today.scheduled} calls completed today
              </p>
            ) : (
              <p data-testid="vc-ticker" className="vc-ticker">
                {status === "loading"
                  ? "Loading today's calls…"
                  : status === "error"
                    ? "Today's calls are unavailable right now."
                    : "Today's calls have not been recorded yet."}
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
