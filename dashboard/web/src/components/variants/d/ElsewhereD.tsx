import { ArrowRight, BellRing, Mail, MessageSquareQuote, Target, Waves } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { Rise } from "@/components/motion/Motion";
import type { AlertsBlock, DriftingItem, FamilyBlock, MissionBoardSummary, MissionItem, PulseBlock } from "@/lib/types";

const UNAVAILABLE = "Not available yet";

function missionDone(status: string | null | undefined): boolean {
  const s = (status ?? "").toLowerCase();
  return s === "done" || s === "completed" || s === "complete";
}

interface ElsewhereItem {
  key: string;
  to: string;
  title: string;
  icon: LucideIcon;
  count: string;
}

/**
 * "Elsewhere this week": five compact shaded tiles on the Today overview, one per deeper
 * page — Alerts, Drifting, Missions, Family updates, Community pulse. Each tile is a link
 * with an icon, a title, a short count line read from the real API blocks (or an honest
 * "Not available yet" when the block is null) and an arrow.
 */
export function ElsewhereD({
  alerts,
  drifting,
  missions,
  missionSummary,
  family,
  pulse,
}: {
  alerts: AlertsBlock | null | undefined;
  drifting: DriftingItem[] | null | undefined;
  missions: MissionItem[] | null | undefined;
  /** The mission-board summary (same source as the Missions desk). When present its active and
   * due-soon counts are the tile's numbers; the flat portfolio rows are only the fallback. */
  missionSummary?: MissionBoardSummary | null;
  family: FamilyBlock | null | undefined;
  pulse: PulseBlock | null | undefined;
}) {
  const alertUrgent = alerts ? (alerts.counts?.urgent ?? alerts.urgent?.length ?? 0) : null;
  const alertSoft = alerts ? (alerts.counts?.soft ?? alerts.soft?.length ?? 0) : null;

  const activeMissions = missions ? missions.filter((m) => !missionDone(m.status)) : null;
  const dueSoon = activeMissions
    ? activeMissions.filter((m) => typeof m.days_left === "number" && m.days_left <= 2).length
    : null;
  const missionsCount =
    missionSummary != null
      ? `${missionSummary.active} active · ${missionSummary.due_soon} due soon`
      : activeMissions == null
        ? UNAVAILABLE
        : `${activeMissions.length} active · ${dueSoon} due soon`;

  const items: ElsewhereItem[] = [
    {
      key: "alerts",
      to: "/alerts",
      title: "Alerts",
      icon: BellRing,
      count: alertUrgent == null ? UNAVAILABLE : `${alertUrgent} urgent · ${alertSoft} soft`,
    },
    {
      key: "drifting",
      to: "/drifting",
      title: "Drifting from their usual",
      icon: Waves,
      count:
        drifting == null
          ? UNAVAILABLE
          : `${drifting.length} ${drifting.length === 1 ? "resident" : "residents"}`,
    },
    {
      key: "missions",
      to: "/missions",
      title: "Missions",
      icon: Target,
      count: missionsCount,
    },
    {
      key: "family",
      to: "/family",
      title: "Family updates",
      icon: Mail,
      count: family ? `${family.counts.sent} sent · ${family.counts.draft} drafts · ${family.counts.held} held` : UNAVAILABLE,
    },
    {
      key: "pulse",
      to: "/pulse",
      title: "Community pulse",
      icon: MessageSquareQuote,
      count: pulse ? `${pulse.items.length} ${pulse.items.length === 1 ? "topic" : "topics"}` : UNAVAILABLE,
    },
  ];

  return (
    <section className="vd-elsewhere" aria-labelledby="vd-elsewhere-title" data-testid="vd-elsewhere">
      <h2 id="vd-elsewhere-title" className="vd-eyebrow vd-elsewhere-title">
        Elsewhere this week
      </h2>
      <ul className="vd-elsewhere-row">
        {items.map((item, i) => {
          const Icon = item.icon;
          return (
            <Rise as="li" index={i} key={item.key}>
              <Link to={item.to} className={`vd-tile vd-tile--${item.key}`} data-testid={`vd-tile-${item.key}`}>
                <span className="vd-tile-icon" aria-hidden="true">
                  <Icon size={16} strokeWidth={2.1} />
                </span>
                <span className="vd-tile-text">
                  <span className="vd-tile-title">{item.title}</span>
                  <span className="vd-tile-count" data-testid={`vd-tile-${item.key}-count`}>
                    {item.count}
                  </span>
                </span>
                <ArrowRight aria-hidden="true" className="vd-tile-arrow" size={15} strokeWidth={2.25} />
              </Link>
            </Rise>
          );
        })}
      </ul>
    </section>
  );
}
