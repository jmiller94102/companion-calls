import { useState, type CSSProperties } from "react";
import type { TodayCall } from "@/lib/types";
import { cn } from "@/lib/utils";

type Tone = "done" | "pending" | "missed";

const TONE_WORD: Record<Tone, string> = {
  done: "Completed",
  pending: "Still to come",
  missed: "Not reached",
};

/** API call status → matrix tone. Anything not finished and not missed is still to come. */
export function toneOf(status: string): Tone {
  if (status === "completed") return "done";
  if (status === "missed" || status === "dropped" || status === "error") return "missed";
  return "pending";
}

function columnsFor(count: number): number {
  if (count >= 60) return 10;
  return Math.max(1, Math.ceil(Math.sqrt(count)));
}

function clamp(n: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, n));
}

/**
 * The community at a glance: one dot per real call row in today's schedule (100 residents →
 * 10 × 10). Emerald = completed, slate = still to come, rose = not reached. Dots pop in on
 * a staggered diagonal wave (skipped under reduced motion); hovering or focusing a dot shows
 * a small tooltip with name, room and status.
 */
export function DotMatrix({ calls, reduced }: { calls: TodayCall[]; reduced: boolean }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const cols = columnsFor(calls.length);
  const rows = Math.max(1, Math.ceil(calls.length / cols));
  const active = hovered != null && hovered < calls.length ? calls[hovered] : null;
  const activeTone = active ? toneOf(active.status) : null;

  let tipStyle: CSSProperties | undefined;
  let tipBelow = false;
  if (hovered != null && active && activeTone) {
    const row = Math.floor(hovered / cols);
    const col = hovered % cols;
    // Clamp the anchor so the pill never spills past the matrix edges.
    const left = clamp(((col + 0.5) / cols) * 100, 18, 82);
    const top = (row / rows) * 100;
    tipBelow = row === 0;
    tipStyle = { left: `${left}%`, top: `${top}%` };
  }

  return (
    <div className="vc-matrix-wrap">
      <div
        role="group"
        aria-label={`Today's calls: one dot per resident — ${calls.length} residents`}
        data-testid="vc-matrix"
        className="vc-matrix"
        style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
        onMouseLeave={() => setHovered(null)}
      >
        {calls.map((call, i) => {
          const tone = toneOf(call.status);
          const row = Math.floor(i / cols);
          const col = i % cols;
          return (
            <button
              key={call.resident_id}
              type="button"
              tabIndex={-1}
              data-testid="vc-dot"
              data-status={tone}
              aria-label={`${call.name}, room ${call.room}, ${TONE_WORD[tone].toLowerCase()}`}
              className={cn(
                "vc-dot",
                `vc-dot--${tone}`,
                !reduced && "vc-dot--wave",
                hovered === i && "vc-dot--active",
              )}
              style={reduced ? undefined : { animationDelay: `${(row + col) * 24}ms` }}
              onMouseEnter={() => setHovered(i)}
              onFocus={() => setHovered(i)}
              onBlur={() => setHovered((h) => (h === i ? null : h))}
            />
          );
        })}
      </div>

      {active && activeTone && tipStyle ? (
        <div
          role="tooltip"
          data-testid="vc-tooltip"
          className={cn("vc-tip", tipBelow ? "vc-tip--below" : "vc-tip--above")}
          style={tipStyle}
        >
          <span className="vc-tip-name">{active.name}</span>
          <span className="vc-tip-room">{active.room}</span>
          <span className="vc-tip-status">
            <span aria-hidden="true" className={cn("vc-tip-dot", `vc-tip-dot--${activeTone}`)} />
            {TONE_WORD[activeTone]}
          </span>
        </div>
      ) : null}
    </div>
  );
}
