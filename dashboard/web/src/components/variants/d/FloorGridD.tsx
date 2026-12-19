import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Collapse } from "@/components/motion/Motion";
import type { TodayBlock } from "@/lib/types";
import { cn } from "@/lib/utils";
import { groupByFloor, TONE_WORD, type FloorGroup, type FloorResident } from "./model";
import { ScrollWellD } from "./ScrollWellD";

function residentAria(r: FloorResident): string {
  return `${r.name}, room ${r.room}, ${TONE_WORD[r.tone].toLowerCase()}`;
}

function FloorRow({
  group,
  open,
  onToggle,
}: {
  group: FloorGroup;
  open: boolean;
  onToggle: () => void;
}) {
  const openId = `vd-floor-${group.floor}-residents`;
  return (
    <li className={cn("vd-floor", open && "is-open")} data-testid="vd-floor" data-floor={group.floor}>
      <button
        type="button"
        className="vd-floor-btn"
        aria-expanded={open}
        aria-controls={openId}
        data-testid="vd-floor-toggle"
        onClick={onToggle}
      >
        <ChevronRight aria-hidden="true" className="vd-floor-chev" size={14} strokeWidth={2.25} />
        <span className="vd-floor-label">{group.label}</span>
        <span className="vd-floor-dots" aria-hidden="true">
          {group.residents.map((r) => (
            <span
              key={r.resident_id}
              data-testid="vd-dot"
              data-status={r.tone}
              title={residentAria(r)}
              className={cn("vd-dot", `vd-dot--${r.tone}`)}
            />
          ))}
        </span>
        <span className="vd-floor-counts" aria-hidden="true">
          <span className={cn("vd-count vd-count--done", group.done === 0 && "is-zero")}>{group.done} done</span>
          <span className={cn("vd-count vd-count--pending", group.pending === 0 && "is-zero")}>
            {group.pending} to come
          </span>
          <span className={cn("vd-count vd-count--missed", group.missed === 0 && "is-zero")}>{group.missed} missed</span>
        </span>
        <span className="sr-only">
          {group.residents.length} residents: {group.done} completed, {group.pending} still to come, {group.missed} not
          reached
        </span>
      </button>

      <Collapse open={open}>
        <ul id={openId} className="vd-floor-open" aria-label={`${group.label} residents`}>
          {group.residents.map((r) => (
            <li key={r.resident_id}>
              <Link
                to={`/everyone/${r.resident_id}`}
                data-testid="vd-floor-resident"
                data-status={r.tone}
                className={cn("vd-chip", `vd-chip--${r.tone}`)}
                title={residentAria(r)}
              >
                <span aria-hidden="true" className={cn("vd-chip-dot", `vd-chip-dot--${r.tone}`)} />
                <span className="vd-chip-name">{r.name}</span>
                <span className="vd-chip-room">{r.room}</span>
                <span className="sr-only">, {TONE_WORD[r.tone]}</span>
              </Link>
            </li>
          ))}
        </ul>
      </Collapse>
    </li>
  );
}

/**
 * The building at a glance, organised by floor: one compact collapsible row per floor
 * (label + one dot per resident + tiny counts). Expanding a floor reveals its residents
 * inline as compact chips that link to their pages. The grid sits in its own shaded well
 * (separate from the right rail) and scrolls with edge fades when there are more floors
 * than fit.
 */
export function FloorGridD({ today }: { today: TodayBlock }) {
  const groups = groupByFloor(today);
  const [openFloors, setOpenFloors] = useState<Set<number>>(() => new Set());

  const toggle = (floor: number) => {
    setOpenFloors((prev) => {
      const next = new Set(prev);
      if (next.has(floor)) next.delete(floor);
      else next.add(floor);
      return next;
    });
  };

  return (
    <section
      className="vd-floors-wrap"
      role="region"
      aria-label="Residents by floor"
      data-testid="vd-floor-panel"
    >
      <div className="vd-section-head">
        <h3 className="vd-section-title">By floor</h3>
        <p className="vd-section-meta">
          {groups.length} {groups.length === 1 ? "floor" : "floors"} · one dot per resident · select a floor to see who
          lives there
        </p>
      </div>
      {groups.length === 0 ? (
        <p className="vd-empty-line">No residents are on today's schedule.</p>
      ) : (
        <ScrollWellD
          className="vd-floors-scroll"
          bodyClassName="vd-floors-body"
          bodyTestId="vd-floors-scroll"
          fadePrefix="vd-floors-fade"
          resetKey={groups.length}
        >
          <ul className="vd-floors" data-testid="vd-floors">
            {groups.map((g) => (
              <FloorRow key={g.floor} group={g} open={openFloors.has(g.floor)} onToggle={() => toggle(g.floor)} />
            ))}
          </ul>
        </ScrollWellD>
      )}
    </section>
  );
}
