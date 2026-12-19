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

/** "2026-12-06" → "Sunday, December 6, 2026". Plain date math in UTC so it never shifts. */
function longDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return null;
  const y = Number(m[1]);
  const mo = Number(m[2]);
  const d = Number(m[3]);
  const weekday = WEEKDAYS[new Date(Date.UTC(y, mo - 1, d)).getUTCDay()];
  return `${weekday}, ${MONTHS[mo - 1] ?? m[2]} ${d}, ${y}`;
}

/** "2026-12-06T10:30:00" → "10:30 UTC". */
function clock(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]} UTC` : null;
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
 * The approved top strip of /today: the ambient ribbon (behind the greeting only, never behind
 * data), "Good morning" hero, date line, the "● LIVE · updated Xs ago" chip and the ticker
 * "62 of 100 calls completed today" whose number ticks up when the data changes.
 */
export function TopStrip({ today, status }: { today: TodayBlock | null; status: TopStripStatus }) {
  const { envelope } = useMode();
  const ticked = useCountUp(today ? today.completed : null, 700, 0);

  // The "updated Xs ago" count starts from the last successful fetch.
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

  const dateText = longDate(today?.date ?? envelope?.as_of ?? null);
  const asOfClock = clock(today?.as_of);
  const dateLine = [dateText, asOfClock ? `as of ${asOfClock}` : null].filter(Boolean).join(" · ") || "Today";

  return (
    <section aria-labelledby="today-greeting" className="relative overflow-hidden">
      {/* Ambient ribbon — signal-soft → sand → periwinkle at 14–18% opacity, 32 s drift.
          Confined to the greeting strip; fades to canvas so it is never behind data. */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0 h-[220px] overflow-hidden">
        <div
          className="animate-ambient absolute -inset-x-[10%] inset-y-0 opacity-[0.16]"
          style={{
            background:
              "linear-gradient(100deg, var(--color-signal-soft) 0%, var(--color-sand) 48%, var(--color-periwinkle) 100%)",
          }}
        />
        <div
          className="absolute inset-0"
          style={{ background: "linear-gradient(to bottom, transparent 35%, var(--color-canvas) 100%)" }}
        />
      </div>

      <div className="relative mx-auto max-w-[1440px] px-4 pb-8 pt-8 sm:px-8 sm:pt-10 lg:px-[72px]">
        <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between md:gap-8">
          <div className="min-w-0">
            <h1
              id="today-greeting"
              className="font-display text-[44px] font-semibold leading-[1.02] tracking-[-0.02em] text-ink sm:text-[52px]"
            >
              Good morning
            </h1>
            <p data-testid="today-date" className="mt-2 text-[15px] text-muted">
              {dateLine}
            </p>
          </div>

          <div className="flex flex-col items-start gap-2.5 md:items-end">
            <span
              data-testid="live-chip"
              className="inline-flex items-center gap-2 rounded-full border border-signal-line bg-signal-soft/80 px-3 py-1 text-[12px] font-semibold tracking-[0.06em] text-signal-strong shadow-xs"
            >
              <span aria-hidden="true" className="animate-live-dot size-1.5 rounded-full bg-good" />
              <span>LIVE</span>
              <span className="font-medium normal-case tracking-normal text-ink2">· {updatedLabel}</span>
            </span>

            {today ? (
              <p data-testid="today-ticker" className="text-[15px] text-ink2">
                <span className="font-display text-[24px] font-semibold leading-none tracking-[-0.02em] tabular text-ink">
                  {ticked == null ? today.completed : Math.round(ticked)}
                </span>{" "}
                of {today.scheduled} calls completed today
              </p>
            ) : (
              <p data-testid="today-ticker" className="text-[15px] text-muted">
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
