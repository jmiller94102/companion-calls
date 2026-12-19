import { useEffect, useState } from "react";
import { useMode } from "@/lib/api";
import { useCountUp } from "@/lib/motion";
import type { TodayBlock } from "@/lib/types";

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** "2026-12-06" → "Sunday, December 6, 2026". Plain UTC date math so it never shifts. */
function longDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return null;
  const weekday = WEEKDAYS[new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))).getUTCDay()];
  return `${weekday}, ${MONTHS[Number(m[2]) - 1] ?? m[2]} ${Number(m[3])}, ${m[1]}`;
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
 * Quiet Ledger top strip: neutral "Good morning", the date · as-of line, the "● LIVE ·
 * updated Xs ago" chip and the ticking "76 of 100 calls completed today".
 */
export function TopStripD({
  today,
  status,
  eyebrow = "Community overview · Today",
  emptyText = "Today's calls have not been recorded yet.",
}: {
  today: TodayBlock | null;
  status: TopStripStatus;
  /** Page-level eyebrow; the live Today passes its own so the cohort wording is not shown. */
  eyebrow?: string;
  /** Ticker line when there is no schedule block (fake/sim wording by default). */
  emptyText?: string;
}) {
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

  const datePart = longDate(today?.date ?? envelope?.as_of ?? null) ?? "Today";
  const clockPart = clock(today?.as_of);
  const dateline = [datePart, clockPart ? `as of ${clockPart}` : null].filter(Boolean).join(" · ");

  return (
    <section aria-labelledby="vd-greeting" className="vd-top">
      <div className="vd-wrap">
        <div className="vd-top-meta">
          <p className="vd-eyebrow">{eyebrow}</p>
        </div>
        <div className="vd-top-row">
          <div className="vd-greeting-block">
            <h1 id="vd-greeting" className="vd-greeting">
              Good morning
            </h1>
            <p className="vd-dateline" data-testid="vd-dateline">
              {dateline}
            </p>
          </div>
          <div className="vd-top-right">
            <span data-testid="vd-live-chip" className="vd-live-pill">
              <span aria-hidden="true" className="vd-live-dot" />
              <span>LIVE</span>
              <span aria-hidden="true" className="vd-live-sep">
                ·
              </span>
              <span className="vd-live-updated">{updatedLabel}</span>
            </span>
            {today ? (
              <p data-testid="vd-ticker" className="vd-ticker">
                <span className="vd-ticker-num">{ticked == null ? today.completed : Math.round(ticked)}</span> of{" "}
                {today.scheduled} calls completed today
              </p>
            ) : (
              <p data-testid="vd-ticker" className="vd-ticker">
                {status === "loading"
                  ? "Loading today's calls…"
                  : status === "error"
                    ? "Today's calls are unavailable right now."
                    : emptyText}
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
