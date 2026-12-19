import type { CSSProperties, ReactNode } from "react";
import { cn } from "@/lib/utils";

/** "204 · Floor 2" from the API's room + floor_label (falls back to the floor number). */
export function placeD(room: string | null | undefined, floor: number | null | undefined, floorLabel: string | null | undefined): string {
  const floorText = floorLabel?.trim() || (typeof floor === "number" ? `Floor ${floor}` : "");
  return [room?.trim(), floorText].filter(Boolean).join(" · ");
}

/** "2026-12-06T09:12:00+00:00" → "09:12" (local wall time as written); null when absent. */
export function clockTime(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /T(\d{2}):(\d{2})/.exec(iso);
  return m ? `${m[1]}:${m[2]}` : null;
}

/**
 * The quiet empty line a panel shows when its API block is null, missing or empty.
 * Honest about what is missing; never invents data.
 */
export function EmptyLineD({ testId, children }: { testId?: string; children: ReactNode }) {
  return (
    <p className="vd-card-empty" data-testid={testId ?? "vd-card-empty"}>
      {children}
    </p>
  );
}

/**
 * Self-contained Quiet Ledger panel card for the step-2 sections: surface card, radius 16,
 * shadow-card, padding 24, eyebrow + Bricolage title + optional one-line note, and an aside
 * for counts chips. Slides in once (opacity + 8px translateY, 420ms ease-card, stagger ≤ 6);
 * instant under reduced motion.
 */
export function PanelCardD({
  id,
  title,
  eyebrow,
  note,
  aside,
  index,
  reduced,
  compact,
  bare,
  bareEyebrow,
  children,
  testId,
}: {
  id: string;
  title: string;
  eyebrow?: string;
  note?: string;
  aside?: ReactNode;
  /** Position in the stack; stagger is capped at 6 items. */
  index: number;
  reduced: boolean;
  /** Tighter padding and gap for a summary card (the NOI panel). */
  compact?: boolean;
  /**
   * On a deeper page the page header already carries the eyebrow, title and subtitle, so the
   * card drops its duplicate heading and keeps only its count chips (aria-label keeps the name).
   */
  bare?: boolean;
  /** In bare mode, keep the eyebrow line (it carries page-level meta such as the week). */
  bareEyebrow?: boolean;
  children: ReactNode;
  testId?: string;
}) {
  if (bare) {
    return (
      <section
        className={cn("vd-card vd-card--bare", compact && "vd-card--compact", !reduced && "vd-rise")}
        style={{ "--vd-i": Math.min(index, 5) } as CSSProperties}
        aria-label={title}
        data-testid={testId ?? `vd-card-${id}`}
      >
        {aside || (bareEyebrow && eyebrow) ? (
          <div className="vd-card-bare-top">
            {bareEyebrow && eyebrow ? <p className="vd-eyebrow">{eyebrow}</p> : <span />}
            {aside ? <div className="vd-card-aside vd-card-aside--bare">{aside}</div> : null}
          </div>
        ) : null}
        {children}
      </section>
    );
  }
  return (
    <section
      className={cn("vd-card", compact && "vd-card--compact", !reduced && "vd-rise")}
      style={{ "--vd-i": Math.min(index, 5) } as CSSProperties}
      aria-labelledby={`${id}-title`}
      data-testid={testId ?? `vd-card-${id}`}
    >
      <header className="vd-card-head">
        <div className="vd-card-titles">
          {eyebrow ? <p className="vd-eyebrow vd-card-eyebrow">{eyebrow}</p> : null}
          <h2 id={`${id}-title`} className="vd-card-title">
            {title}
          </h2>
          {note ? <p className="vd-card-note">{note}</p> : null}
        </div>
        {aside ? <div className="vd-card-aside">{aside}</div> : null}
      </header>
      {children}
    </section>
  );
}
