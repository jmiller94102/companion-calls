import { useEffect, useMemo, useState } from "react";
import type { TodayBlock } from "@/lib/types";
import { cn } from "@/lib/utils";
import { bucketReadout, buildTimeline, hourLabel } from "./model";

/**
 * The morning-round timeline: one full-width bar for 8:00–12:00, one tick per scheduled
 * call placed at its scheduled time (ink = completed, red = not reached, faint = still to
 * come). The bar fills proportionally to completed / scheduled. Hovering or focusing an hour
 * bucket shows that hour's outcomes, so a weak hour stands out at a glance.
 */
export function TimelineD({ today, reduced }: { today: TodayBlock; reduced: boolean }) {
  const timeline = useMemo(() => buildTimeline(today.calls ?? []), [today.calls]);
  const [activeHour, setActiveHour] = useState<number | null>(null);

  const ratio = today.scheduled > 0 ? Math.min(1, Math.max(0, today.completed / today.scheduled)) : 0;
  // Fill starts empty and grows once on mount; reduced motion renders the final width.
  const [fill, setFill] = useState(reduced ? ratio : 0);
  useEffect(() => {
    if (reduced) {
      setFill(ratio);
      return;
    }
    const id = requestAnimationFrame(() => setFill(ratio));
    return () => cancelAnimationFrame(id);
  }, [ratio, reduced]);

  const active = activeHour == null ? null : (timeline.buckets.find((b) => b.hour === activeHour) ?? null);
  const bounds = [...timeline.buckets.map((b) => b.hour), timeline.endHour];

  return (
    <section className="vd-timeline" aria-label="Morning round timeline" data-testid="vd-timeline">
      <div className="vd-tl-top">
        <p className="vd-tl-legend">
          Each tick is one scheduled call. <span className="vd-tl-legend-red">Red = not reached.</span>
        </p>
        <p className="vd-tl-readout" data-testid="vd-tl-readout" aria-live="polite">
          {active ? (
            bucketReadout(active)
          ) : (
            <span className="vd-tl-hint">Hover or focus an hour to see its outcomes</span>
          )}
        </p>
      </div>

      <div
        className="vd-tl-track"
        role="group"
        aria-label={`Scheduled calls by hour, ${hourLabel(timeline.startHour)} to ${hourLabel(timeline.endHour)}`}
      >
        <div
          data-testid="vd-tl-fill"
          aria-hidden="true"
          className={cn("vd-tl-fill", !reduced && "vd-tl-fill--anim")}
          style={{ width: `${fill * 100}%` }}
        />
        {timeline.buckets.map((b) => (
          <button
            key={b.hour}
            type="button"
            data-testid="vd-bucket"
            data-hour={b.hour}
            aria-label={bucketReadout(b)}
            className={cn("vd-tl-bucket", activeHour === b.hour && "is-active")}
            onMouseEnter={() => setActiveHour(b.hour)}
            onMouseLeave={() => setActiveHour((h) => (h === b.hour ? null : h))}
            onFocus={() => setActiveHour(b.hour)}
            onBlur={() => setActiveHour((h) => (h === b.hour ? null : h))}
          >
            {b.ticks.map((t) => (
              <span
                key={t.key}
                aria-hidden="true"
                data-testid="vd-tick"
                data-status={t.tone}
                data-hour={b.hour}
                title={`${t.name} · ${t.room} · ${t.tone === "done" ? "Completed" : t.tone === "missed" ? "Not reached" : "Still to come"}`}
                className={cn("vd-tick", `vd-tick--${t.tone}`, !reduced && "vd-tick--in")}
                style={reduced ? { left: `${t.pos * 100}%` } : { left: `${t.pos * 100}%`, animationDelay: `${Math.min(t.order * 12, 380)}ms` }}
              />
            ))}
          </button>
        ))}
      </div>

      <div className="vd-tl-hours" aria-hidden="true">
        {bounds.map((h, i) => (
          <span
            key={h}
            className="vd-tl-hour"
            style={{
              left: `${(i / (bounds.length - 1)) * 100}%`,
              transform: i === 0 ? "none" : i === bounds.length - 1 ? "translateX(-100%)" : "translateX(-50%)",
            }}
          >
            {hourLabel(h)}
          </span>
        ))}
      </div>
    </section>
  );
}
