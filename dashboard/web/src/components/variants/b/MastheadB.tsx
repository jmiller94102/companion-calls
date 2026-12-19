import { useEffect, useState } from "react";
import { useMode } from "@/lib/api";
import type { TodayBlock } from "@/lib/types";
import { VariantSwitcherB } from "./VariantSwitcherB";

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

/** "2026-12-06" → "Sunday, December 6". Plain UTC date math so it never shifts a day. */
function longDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return null;
  const y = Number(m[1]);
  const mo = Number(m[2]);
  const d = Number(m[3]);
  const weekday = WEEKDAYS[new Date(Date.UTC(y, mo - 1, d)).getUTCDay()];
  return `${weekday}, ${MONTHS[mo - 1] ?? m[2]} ${d}`;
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

export type MastheadStatus = "loading" | "error" | "ready";

/**
 * Variant B masthead: editorial serif greeting, dateline ("Sunday, December 6 · Morning edition
 * · as of 10:30"), the live chip and the A/B/C variant switcher. A soft honey/terracotta wash
 * sits behind the masthead only, never behind data.
 */
export function MastheadB({ today, status }: { today: TodayBlock | null; status: MastheadStatus }) {
  const { envelope } = useMode();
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

  const dateText = longDate(today?.date ?? envelope?.as_of ?? null) ?? "Today";
  const asOf = clock(today?.as_of ?? envelope?.as_of ?? null);

  return (
    <header className="vb-masthead">
      <div className="vb-masthead-inner">
        <div className="vb-masthead-top">
          <span className="vb-kicker">Community desk</span>
          <VariantSwitcherB current="B" />
        </div>
        <div className="vb-masthead-main">
          <div className="min-w-0">
            <h1 id="vb-greeting" className="vb-greeting">
              Good morning
            </h1>
            <p data-testid="vb-dateline" className="vb-dateline">
              {dateText}
              {" · "}
              <span className="vb-dateline-edition">Morning edition</span>
              {asOf ? <> · as of {asOf}</> : null}
            </p>
          </div>
          <span data-testid="vb-live-chip" className="vb-live-chip">
            <span aria-hidden="true" className="vb-live-dot" />
            <span>LIVE</span>
            <span className="vb-live-meta">· {updatedLabel}</span>
          </span>
        </div>
        <div aria-hidden="true" className="vb-double-rule" />
      </div>
    </header>
  );
}
