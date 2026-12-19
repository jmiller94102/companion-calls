import { ArrowRight, Check, ChevronDown, Plus, Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CountUp, Fade, GrowBar } from "@/components/motion/Motion";
import { useApi } from "@/lib/api";
import { firstName } from "@/lib/demoCall";
import type {
  MissionBoard,
  MissionBoardMission,
  MissionBoardReport,
  MissionBoardResident,
  MissionProgressPoint,
  MissionBoardSummary,
  PortfolioResponse,
} from "@/lib/types";
import { cn } from "@/lib/utils";

/* ---------------------------------------------------------------------------
 * Missions — the "Mission desk" (redesign/options/missions/option-4/recommended.md).
 *
 * Mission-first: the board (/api/v2/mission-board) is one object per mission and the
 * residents are rows inside it. A compact rail keeps the whole programme visible while the
 * workspace reads one mission top to bottom: goal → heard back → residents → what came
 * back → close. Creating, editing, extending, closing and reopening all happen on this page.
 * The health metric is answered / waiting (plain code); weekly progress bars are a small
 * detail inside a resident row, never the headline.
 * ------------------------------------------------------------------------- */

const KINDS = ["feedback", "recovery", "welcome", "social", "family", "community", "activity"];
const GIVERS = ["Wellness director", "Activity coordinator", "Care team"];
const DEFAULT_START = "2026-12-06";
const DEFAULT_DUE = "2026-12-20";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WORDS = [
  "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
  "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
  "nineteen", "twenty",
];

type Filter = "all" | "attention" | "active" | "completed";
type Mode = { kind: "view" } | { kind: "new" } | { kind: "edit"; key: string } | { kind: "add"; key: string };

interface PickerResident {
  id: string;
  name: string;
  room: string;
  floor: number | null;
  floor_label: string | null;
}

interface DraftState {
  title: string;
  count: number;
  starts_on: string;
  ends_on: string;
}

type ComposerSubmit =
  | {
      kind: "new";
      body: {
        title: string;
        note: string;
        kind: string;
        given_by: string;
        starts_on: string;
        ends_on: string;
        resident_ids: string[];
      };
    }
  | { kind: "edit"; body: { op: "edit"; title: string; note: string; given_by: string; ends_on: string } }
  | { kind: "add"; body: { op: "add_residents"; resident_ids: string[] } };

/* ---------- small formatters (plain code, no locale surprises) ---------- */

function cap(s: string): string {
  return s ? s[0]!.toUpperCase() + s.slice(1) : s;
}

function intFmt(n: number): string {
  return String(Math.round(n));
}

function wordNum(n: number): string {
  return n >= 0 && n < WORDS.length ? WORDS[n]! : String(n);
}

function fmtDay(iso: string | null | undefined): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const month = Number(m[2]);
  const day = Number(m[3]);
  return `${MONTHS[month - 1] ?? ""} ${day}`;
}

function diffDays(start: string, end: string): number | null {
  const a = /^(\d{4})-(\d{2})-(\d{2})$/.exec(start);
  const b = /^(\d{4})-(\d{2})-(\d{2})$/.exec(end);
  if (!a || !b) return null;
  const ta = Date.UTC(Number(a[1]), Number(a[2]) - 1, Number(a[3]));
  const tb = Date.UTC(Number(b[1]), Number(b[2]) - 1, Number(b[3]));
  return Math.round((tb - ta) / 86_400_000);
}

function kindLabel(kind: string | null | undefined): string {
  return cap((kind ?? "").replace(/_/g, " "));
}

function placeText(room: string | null | undefined, floorLabel: string | null | undefined): string {
  return [room, floorLabel].filter(Boolean).join(" · ");
}

function plural(n: number, one: string, many: string): string {
  return n === 1 ? one : many;
}

/** "Feedback on the Fireworks Nexus Buildathon" → "Fireworks feedback" (tile sub-line only). */
function shortMissionTitle(title: string | null | undefined): string {
  if (!title) return "";
  const m = /^Feedback on the\s+(.+)$/i.exec(title);
  if (!m) return title;
  return `${m[1]!.replace(/\s+Nexus Buildathon$/i, "")} feedback`;
}

function isDone(status: string | null | undefined): boolean {
  return status === "done" || status === "completed" || status === "complete";
}

/**
 * The due chip always pairs a word with its colour (never colour alone). For a mission with
 * several residents it counts to the NEXT window to close (the earliest waiting resident) —
 * never one resident's date wearing the mission's name.
 */
function dueChip(m: MissionBoardMission): { text: string; cls: string } {
  if (isDone(m.status)) return { text: "Done", cls: "vd-status-chip--good" };
  const first = m.residents.find((r) => !isDone(r.status));
  if (first && typeof first.days_left === "number") {
    const d = first.days_left;
    if (d <= 2) {
      return {
        text: d <= 0 ? "Due today" : `Due in ${d} ${plural(d, "day", "days")}`,
        cls: "vd-status-chip--urgent",
      };
    }
    return { text: `${d} ${plural(d, "day", "days")} left`, cls: "vd-status-chip--neutral" };
  }
  return { text: "Due today", cls: "vd-status-chip--urgent" };
}

function railMeta(m: MissionBoardMission): string {
  const n = m.residents_total;
  const people = `${n} ${plural(n, "resident", "residents")}`;
  if (n > 1 && m.first_closes_on) {
    return `${kindLabel(m.kind)} · ${people} · first closes ${fmtDay(m.first_closes_on)}`;
  }
  return `${kindLabel(m.kind)} · ${people} · ${fmtDay(m.starts_on)} – ${fmtDay(m.ends_on)}`;
}

function windowSpan(m: MissionBoardMission): string {
  const base = `${fmtDay(m.starts_on)} → ${fmtDay(m.ends_on)}`;
  const staggered =
    m.residents_total > 1 &&
    m.first_closes_on &&
    m.first_closes_on !== m.ends_on &&
    m.first_closes_resident &&
    m.waiting > 0;
  if (!staggered) return base;
  return `${base} · first window closes ${fmtDay(m.first_closes_on)} (${firstName(m.first_closes_resident!.name)})`;
}

function floorsCount(m: MissionBoardMission): number {
  const set = new Set(m.residents.map((r) => r.floor ?? r.floor_label ?? "?"));
  return set.size;
}

function confirmText(m: MissionBoardMission): string {
  if (m.waiting <= 0) {
    return "Everyone has answered. Marking the mission done closes it; their answers stay saved in Community pulse.";
  }
  const who =
    m.residents_total === 1
      ? `${m.residents[0]?.name ?? "The resident"} hasn't answered yet.`
      : `${m.waiting} of ${m.residents_total} residents haven't answered yet.`;
  if (m.answered > 0) {
    return `${who} Their answers stop being collected, and the ${m.answered} ${plural(m.answered, "answer", "answers")} you have ${plural(m.answered, "stays", "stay")} saved in Community pulse.`;
  }
  return `${who} No answers are saved yet, and their answers will not be collected.`;
}

/* ---------- summary strip ---------- */

function SummaryStrip({ summary, dueMission }: { summary: MissionBoardSummary; dueMission: MissionBoardMission | null }) {
  const s = summary;
  const due = s.due_soon > 0;
  const days = s.due_soon_days_left ?? 0;
  const stillToAnswer = dueMission?.waiting ?? null;
  return (
    <section className="vd-mb-strip" data-testid="vd-mb-strip" aria-label="Missions at a glance">
      <div className="vd-mb-tile" data-testid="vd-mb-tile-active">
        <span className="vd-mb-tile-label">Active missions</span>
        <span className="vd-mb-tile-value">
          <CountUp value={s.active} format={intFmt} />
        </span>
        <span className="vd-mb-tile-sub">
          {s.done} {plural(s.done, "completed", "completed")} so far
        </span>
      </div>
      <div className="vd-mb-tile" data-testid="vd-mb-tile-residents">
        <span className="vd-mb-tile-label">Residents on a mission</span>
        <span className="vd-mb-tile-value">
          <CountUp value={s.residents_on_mission} format={intFmt} /> <small>of {s.residents_total}</small>
        </span>
        <span className="vd-mb-tile-sub">across the community</span>
      </div>
      <div className="vd-mb-tile" data-testid="vd-mb-tile-answers">
        <span className="vd-mb-tile-label">Answers back</span>
        <span className="vd-mb-tile-value">
          <CountUp value={s.answered} format={intFmt} /> <small>of {s.asked} asked</small>
        </span>
        <span
          className="vd-mb-meter"
          role="img"
          aria-label={`${s.answered} of ${s.asked} asked have answered`}
        >
          <GrowBar
            axis="x"
            pct={s.asked > 0 ? Math.round((s.answered / s.asked) * 100) : 0}
            className="vd-mb-meter-fill"
          />
        </span>
      </div>
      <div className={cn("vd-mb-tile", due && "is-urgent")} data-testid="vd-mb-tile-due" data-urgent={due ? "true" : "false"}>
        <span className="vd-mb-tile-label">
          {due ? (
            <>
              <span aria-hidden="true" className="vd-mb-dot" />
              Due in {days} {plural(days, "day", "days")}
            </>
          ) : (
            "Due in 2 days"
          )}
        </span>
        <span className="vd-mb-tile-value">
          {due ? <CountUp value={s.due_soon} format={intFmt} /> : "0"}
        </span>
        <span className="vd-mb-tile-sub">
          {due
            ? [firstName(s.due_soon_resident ?? ""), shortMissionTitle(s.due_soon_mission), stillToAnswer != null ? `${stillToAnswer} still to answer` : null]
                .filter(Boolean)
                .join(" · ")
            : "Nothing due in the next 2 days"}
        </span>
      </div>
    </section>
  );
}

/* ---------- rail row ---------- */

function RailRow({ m, active, onSelect }: { m: MissionBoardMission; active: boolean; onSelect: (key: string) => void }) {
  const chip = dueChip(m);
  const multi = m.residents_total > 1;
  const done = isDone(m.status);
  return (
    <button
      type="button"
      className={cn("vd-mb-row", active && "is-active", done && "is-done")}
      aria-pressed={active}
      data-testid="vd-mb-rail-row"
      data-key={m.key}
      data-status={m.status}
      onClick={() => onSelect(m.key)}
    >
      <span className="vd-mb-row-top">
        <span className="vd-mb-row-title">{m.title}</span>
        <span className={cn("vd-status-chip", chip.cls)} data-testid="vd-mb-row-chip">
          {done ? <Check aria-hidden="true" size={11} strokeWidth={2.75} /> : null}
          {chip.text}
        </span>
      </span>
      <span className="vd-mb-row-meta">{railMeta(m)}</span>
      <span className="vd-mb-row-progress">
        {multi ? (
          <>
            <span
              className="vd-mb-segs"
              role="img"
              aria-label={`${m.answered} of ${m.residents_total} residents answered`}
              data-testid="vd-mb-segs"
            >
              {m.residents.map((r, i) => (
                <span key={r.resident_id} className="vd-mb-seg">
                  <GrowBar
                    axis="x"
                    pct={isDone(r.status) ? 100 : 0}
                    index={i}
                    className={cn("vd-mb-seg-fill", isDone(r.status) && "is-done")}
                  />
                </span>
              ))}
            </span>
            <span className="vd-mb-row-count">
              {m.answered} of {m.residents_total} answered
            </span>
          </>
        ) : (
          <span className="vd-mb-row-count">{done ? "Answered" : "Waiting for their call"}</span>
        )}
      </span>
    </button>
  );
}

/* ---------- resident weekly progress (small detail, never the headline) ---------- */

function MiniProgress({ points }: { points: MissionProgressPoint[] }) {
  const pts = (points ?? []).slice(-4);
  if (pts.length === 0) return null;
  const label = pts.map((p) => `${Math.round(p.pct)}%`).join(", ");
  return (
    <span className="vd-mb-mini" role="img" aria-label={`Weekly progress: ${label}`} title="Weekly progress (weekly check-in)">
      <span className="vd-mb-mini-label" aria-hidden="true">
        Weekly
      </span>
      <span className="vd-mb-mini-bars" aria-hidden="true">
        {pts.map((p, i) => (
          <span key={p.week_start} className="vd-mb-mini-bar">
            <GrowBar
              axis="y"
              pct={Math.max(0, Math.min(100, p.pct))}
              index={i}
              className={cn("vd-mb-mini-fill", i === pts.length - 1 && "is-latest")}
            />
          </span>
        ))}
      </span>
    </span>
  );
}

/* ---------- report card ---------- */

function ReportCard({ report, mission }: { report: MissionBoardReport; mission: MissionBoardMission }) {
  const who = mission.residents.find((r) => r.resident_id === report.resident_id);
  const parts = [who?.name, who?.room, who?.floor_label].filter(Boolean) as string[];
  const attribution = [
    ...parts,
    report.call_date ? `from their call on ${fmtDay(report.call_date)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const tone =
    report.sentiment === "positive"
      ? "vd-status-chip--good"
      : report.sentiment === "mixed"
        ? "vd-status-chip--drift"
        : "vd-status-chip--urgent";
  return (
    <article className="vd-mb-report" data-testid="vd-mb-report" data-sentiment={report.sentiment}>
      <div className="vd-mb-report-top">
        <span className={cn("vd-status-chip", tone)} data-testid="vd-mb-report-sentiment">
          {cap(report.sentiment || "report")}
        </span>
        {attribution ? (
          <span className="vd-mb-report-who" data-testid="vd-mb-report-who">
            {attribution}
          </span>
        ) : null}
      </div>
      {report.quote ? (
        <blockquote className="vd-mb-quote" data-testid="vd-mb-report-quote">
          “{report.quote}”
        </blockquote>
      ) : null}
      {report.summary ? (
        <p className="vd-mb-summary" data-testid="vd-mb-report-summary">
          {report.summary}
        </p>
      ) : null}
      <div className="vd-mb-report-foot">
        {report.themes && report.themes.length > 0 ? (
          <span className="vd-mb-themes" data-testid="vd-mb-report-themes">
            {report.themes.map((t) => (
              <span key={t} className="vd-mb-theme">
                {t}
              </span>
            ))}
          </span>
        ) : (
          <span />
        )}
        <Link to="/pulse" className="vd-mb-open" data-testid="vd-mb-report-link">
          Open in Community pulse <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
        </Link>
      </div>
    </article>
  );
}

/* ---------- workspace ---------- */

function ResidentRow({
  r,
  saving,
  onExtend,
}: {
  r: MissionBoardResident;
  saving: boolean;
  onExtend: (r: MissionBoardResident) => void;
}) {
  const done = isDone(r.status);
  const d = typeof r.days_left === "number" ? r.days_left : null;
  const urgent = !done && d != null && d <= 2;
  const chipText = done
    ? "Answered"
    : d == null
      ? "Waiting"
      : d <= 0
        ? "Due today"
        : urgent
          ? `Due in ${d} ${plural(d, "day", "days")}`
          : `${d} ${plural(d, "day", "days")} left`;
  return (
    <li className={cn("vd-mb-resident", done && "is-done")} data-testid="vd-mb-resident-row" data-status={r.status} data-resident={r.resident_id}>
      <div className="vd-mb-resident-main">
        <div className="vd-mb-resident-line">
          <span className="vd-mb-resident-name">{r.name}</span>
          <span className="vd-mb-resident-place">{placeText(r.room, r.floor_label)}</span>
        </div>
        {r.note ? <p className="vd-mb-resident-ask">{r.note}</p> : null}
      </div>
      <MiniProgress points={r.progress} />
      <span
        className={cn(
          "vd-status-chip",
          done ? "vd-status-chip--good" : urgent ? "vd-status-chip--urgent" : "vd-status-chip--neutral",
        )}
        data-testid="vd-mb-resident-chip"
      >
        {done ? <Check aria-hidden="true" size={11} strokeWidth={2.75} /> : null}
        {chipText}
      </span>
      <span className="vd-mb-resident-actions">
        {!done ? (
          <button
            type="button"
            className="vd-mb-quiet-btn"
            data-testid="vd-mb-extend"
            disabled={saving}
            onClick={() => onExtend(r)}
          >
            Extend 1 week
          </button>
        ) : null}
        <Link to={`/everyone/${r.resident_id}`} className="vd-mb-open" data-testid="vd-mb-open-resident">
          Open <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
        </Link>
      </span>
    </li>
  );
}

function MissionWorkspace({
  mission,
  saving,
  confirmingDone,
  onEdit,
  onAdd,
  onExtend,
  onConfirmStart,
  onConfirmCancel,
  onMarkDone,
  onReopen,
}: {
  mission: MissionBoardMission;
  saving: boolean;
  confirmingDone: boolean;
  onEdit: () => void;
  onAdd: () => void;
  onExtend: (r: MissionBoardResident) => void;
  onConfirmStart: () => void;
  onConfirmCancel: () => void;
  onMarkDone: () => void;
  onReopen: () => void;
}) {
  const [openNotes, setOpenNotes] = useState(false);
  useEffect(() => {
    setOpenNotes(false);
  }, [mission.key]);

  const done = isDone(mission.status);
  const multi = mission.residents_total > 1;
  const firstWaiting = mission.residents.find((r) => !isDone(r.status)) ?? null;
  const uniqueNotes = Array.from(new Set(mission.residents.map((r) => r.note).filter(Boolean) as string[]));
  const sharedNote = mission.note || uniqueNotes[0] || "";
  const differing = uniqueNotes.length > 1;
  const floors = floorsCount(mission);
  const chip = dueChip(mission);
  const waitingCount = mission.waiting;

  return (
    <article className="vd-mb-ws" data-testid="vd-mb-ws" data-key={mission.key} data-status={mission.status}>
      <header className="vd-mb-ws-head">
        <div className="vd-mb-ws-chips">
          <span className="vd-mb-kind" data-testid="vd-mb-kind">
            {kindLabel(mission.kind)}
          </span>
          <span
            className={cn("vd-status-chip", done ? "vd-status-chip--good" : "vd-status-chip--neutral")}
            data-testid="vd-mb-status"
          >
            {done ? "Completed" : "Active"}
          </span>
          {!done && mission.due_soon ? (
            <span className="vd-status-chip vd-status-chip--urgent" data-testid="vd-mb-due-soon">
              {chip.text}
            </span>
          ) : null}
          <span className="vd-mb-window" data-testid="vd-mb-window">
            {windowSpan(mission)}
          </span>
        </div>
        <div className="vd-mb-ws-actions">
          <button type="button" className="vd-mb-quiet-btn" data-testid="vd-mb-edit" onClick={onEdit} disabled={saving}>
            Edit mission
          </button>
          <button type="button" className="vd-mb-quiet-btn" data-testid="vd-mb-add" onClick={onAdd} disabled={saving}>
            Add residents
          </button>
        </div>
      </header>

      <h2 className="vd-mb-title" data-testid="vd-mb-title">
        {mission.title}
      </h2>
      <p className="vd-mb-meta" data-testid="vd-mb-meta">
        Given by {mission.given_by ?? "the community"} · {mission.residents_total}{" "}
        {plural(mission.residents_total, "resident", "residents")} · {floors} {plural(floors, "floor", "floors")}
      </p>

      <section className="vd-mb-goal" data-testid="vd-mb-goal" aria-label="What we asked the companion to find out">
        <div className="vd-mb-goal-main">
          <p className="vd-mb-well-label">What we asked the companion to find out</p>
          <p className="vd-mb-goal-text" data-testid="vd-mb-goal-text">
            {sharedNote || "No wording recorded — the companion asks simply."}
          </p>
          {differing ? (
            <button
              type="button"
              className="vd-mb-quiet-link"
              aria-expanded={openNotes}
              aria-controls="vd-mb-notes"
              data-testid="vd-mb-notes-toggle"
              onClick={() => setOpenNotes((v) => !v)}
            >
              {openNotes ? "Hide each resident's own wording" : "Show each resident's own wording"}
              <ChevronDown aria-hidden="true" size={14} strokeWidth={2.25} className={cn("vd-mb-chev", openNotes && "is-open")} />
            </button>
          ) : null}
        </div>
        <div className="vd-mb-goal-side">
          <span className="vd-mb-well-label">Asked on</span>
          <span className="vd-mb-goal-side-text">Each resident&apos;s next call</span>
        </div>
      </section>
      {openNotes && differing ? (
        <ul className="vd-mb-notes" id="vd-mb-notes" data-testid="vd-mb-notes">
          {mission.residents.map((r) => (
            <li key={r.resident_id}>
              <b>{r.name}</b>
              <span> — {r.note ?? "No wording recorded."}</span>
            </li>
          ))}
        </ul>
      ) : null}

      <section className="vd-mb-band" data-testid="vd-mb-band" aria-label="Mission progress">
        <div className="vd-mb-band-cell" data-testid="vd-mb-heard">
          <span className="vd-mb-band-label">Heard back</span>
          <span className="vd-mb-band-value">
            {multi ? (
              <>
                <b>{mission.answered}</b> of {mission.residents_total}
              </>
            ) : done ? (
              "Answered"
            ) : (
              "Waiting"
            )}
          </span>
          <span className="vd-mb-band-sub">
            {mission.answered > 0
              ? `${mission.answered} ${plural(mission.answered, "resident", "residents")} answered`
              : "No one has answered yet"}
          </span>
        </div>
        <div className="vd-mb-band-cell" data-testid="vd-mb-waiting">
          <span className="vd-mb-band-label">Still waiting</span>
          <span className="vd-mb-band-value">
            <b>{waitingCount}</b> {plural(waitingCount, "resident", "residents")}
          </span>
          <span className="vd-mb-band-sub">
            {waitingCount > 0 && firstWaiting?.ends_on
              ? `Next window closes ${fmtDay(firstWaiting.ends_on)}`
              : "Everyone has answered"}
          </span>
        </div>
        <div className="vd-mb-band-cell" data-testid="vd-mb-span">
          <span className="vd-mb-band-label">Window</span>
          <span className="vd-mb-band-value">
            {fmtDay(mission.starts_on)} – {fmtDay(mission.ends_on)}
          </span>
          <span className="vd-mb-band-sub">
            {mission.residents_total} {plural(mission.residents_total, "resident", "residents")} · {floors}{" "}
            {plural(floors, "floor", "floors")}
          </span>
        </div>
      </section>

      <section className="vd-mb-people" aria-label="Residents">
        <div className="vd-mb-h3-row">
          <h3 className="vd-mb-h3">
            Residents <span className="vd-mb-h3-count">{mission.residents_total}</span>
          </h3>
          <span className="vd-mb-h3-note">Ordered by due date</span>
        </div>
        <ul className="vd-mb-residents" data-testid="vd-mb-residents">
          {mission.residents.map((r) => (
            <ResidentRow key={r.resident_id} r={r} saving={saving} onExtend={onExtend} />
          ))}
        </ul>
      </section>

      <section className="vd-mb-results" data-testid="vd-mb-results" aria-label="What came back">
        <div className="vd-mb-h3-row">
          <h3 className="vd-mb-h3">What came back</h3>
          <span className="vd-mb-h3-note" data-testid="vd-mb-reports-count">
            {mission.reports.length === 0
              ? "Nothing yet"
              : `${mission.reports.length} ${plural(mission.reports.length, "reply", "replies")}`}
          </span>
        </div>
        {mission.reports.length === 0 ? (
          <p className="vd-mb-zero" data-testid="vd-mb-results-empty">
            Nothing back yet. The companion asks each resident on their next call; answers appear here and in
            Community pulse.
          </p>
        ) : (
          <ul className="vd-mb-reports" data-testid="vd-mb-reports">
            {mission.reports.map((rep) => (
              <li key={rep.id}>
                <ReportCard report={rep} mission={mission} />
              </li>
            ))}
          </ul>
        )}
        {waitingCount > 0 ? (
          <p className="vd-mb-waiting-strip" data-testid="vd-mb-waiting-strip">
            {multi
              ? `${cap(wordNum(waitingCount))} more ${plural(waitingCount, "resident", "residents")} will be asked on their next call. Nothing else to do — the companion carries it.`
              : `The companion will ask ${firstName(firstWaiting?.name ?? "")} on their next call. Nothing else to do — the companion carries it.`}
          </p>
        ) : null}
      </section>

      <footer className="vd-mb-close" data-testid="vd-mb-close">
        {done ? (
          <>
            <span className="vd-mb-close-note" data-testid="vd-mb-completed-note">
              Completed · {mission.answered} of {mission.residents_total} answered
            </span>
            <button
              type="button"
              className="vd-mb-quiet-btn"
              data-testid="vd-mb-reopen"
              disabled={saving}
              onClick={onReopen}
            >
              Reopen mission
            </button>
          </>
        ) : confirmingDone ? (
          <div className="vd-mb-confirm" role="group" aria-label="Confirm marking the mission done" data-testid="vd-mb-confirm">
            <p className="vd-mb-confirm-text" data-testid="vd-mb-confirm-text">
              {confirmText(mission)}
            </p>
            <div className="vd-mb-confirm-actions">
              <button
                type="button"
                className="vd-mb-quiet-btn"
                data-testid="vd-mb-keep-running"
                disabled={saving}
                onClick={onConfirmCancel}
              >
                Keep it running
              </button>
              <button
                type="button"
                className="vd-mb-btn vd-mb-btn--primary"
                data-testid="vd-mb-mark-done-confirm"
                disabled={saving}
                onClick={onMarkDone}
              >
                {saving ? "Saving…" : "Mark done anyway"}
              </button>
            </div>
          </div>
        ) : (
          <>
            <span className="vd-mb-close-note">
              {waitingCount > 0
                ? `${waitingCount} ${plural(waitingCount, "resident is", "residents are")} still to answer.`
                : "Everyone has answered."}
            </span>
            <button
              type="button"
              className="vd-mb-quiet-btn"
              data-testid="vd-mb-mark-done"
              disabled={saving}
              onClick={onConfirmStart}
            >
              Mark mission done
            </button>
          </>
        )}
      </footer>
    </article>
  );
}

/* ---------- composer (new / edit / add residents) ---------- */

function joinNames(names: string[]): string {
  if (names.length === 0) return "";
  if (names.length === 1) return names[0]!;
  if (names.length === 2) return `${names[0]} and ${names[1]}`;
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

function Composer({
  mode,
  mission,
  directory,
  directoryLoading,
  board,
  saving,
  error,
  onCancel,
  onSubmit,
  onDraft,
}: {
  mode: { kind: "new" } | { kind: "edit"; key: string } | { kind: "add"; key: string };
  mission: MissionBoardMission | null;
  directory: PickerResident[];
  directoryLoading: boolean;
  board: MissionBoard;
  saving: boolean;
  error: string | null;
  onCancel: () => void;
  onSubmit: (payload: ComposerSubmit) => void;
  onDraft: (d: DraftState) => void;
}) {
  const editing = mode.kind === "edit";
  const adding = mode.kind === "add";
  const [title, setTitle] = useState(editing || adding ? (mission?.title ?? "") : "");
  const [note, setNote] = useState(editing ? (mission?.note ?? "") : "");
  const [kind, setKind] = useState(editing ? (mission?.kind ?? "feedback") : "feedback");
  const [givenBy, setGivenBy] = useState(
    editing && mission?.given_by ? mission.given_by : "Wellness director",
  );
  const [startsOn, setStartsOn] = useState(
    editing || adding ? (mission?.starts_on ?? DEFAULT_START) : DEFAULT_START,
  );
  const [endsOn, setEndsOn] = useState(
    editing || adding ? (mission?.ends_on ?? DEFAULT_DUE) : DEFAULT_DUE,
  );
  const [selected, setSelected] = useState<string[]>(
    editing ? (mission?.residents.map((r) => r.resident_id) ?? []) : [],
  );
  const [query, setQuery] = useState("");
  const [floor, setFloor] = useState<number | null>(null);
  const [touched, setTouched] = useState(false);
  const [titleTouched, setTitleTouched] = useState(false);
  const [dateTouched, setDateTouched] = useState(false);

  // Who is already on which mission (for the "On N missions" tag and add-mode exclusion).
  const missionCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const m of board.missions) {
      for (const r of m.residents) counts.set(r.resident_id, (counts.get(r.resident_id) ?? 0) + 1);
    }
    return counts;
  }, [board]);

  const onMissionIds = useMemo(
    () => new Set((mission?.residents ?? []).map((r) => r.resident_id)),
    [mission],
  );

  const nameOf = useMemo(() => {
    const map = new Map<string, PickerResidentName>();
    for (const d of directory) map.set(d.id, { name: d.name, room: d.room, floor_label: d.floor_label });
    for (const r of mission?.residents ?? []) {
      if (!map.has(r.resident_id)) map.set(r.resident_id, { name: r.name, room: r.room, floor_label: r.floor_label });
    }
    return map;
  }, [directory, mission]);

  const floors = useMemo(() => {
    const set = new Set<number>();
    for (const d of directory) if (typeof d.floor === "number") set.add(d.floor);
    return Array.from(set).sort((a, b) => a - b);
  }, [directory]);

  const candidates = useMemo(() => {
    const q = query.trim().toLowerCase();
    return directory.filter((d) => {
      if (adding && onMissionIds.has(d.id)) return false;
      if (floor != null && d.floor !== floor) return false;
      if (!q) return true;
      return d.name.toLowerCase().includes(q) || (d.room ?? "").toLowerCase().includes(q);
    });
  }, [directory, query, floor, adding, onMissionIds]);

  const days = diffDays(startsOn, endsOn);
  const datesOk = days != null && days >= 0;
  const titleOk = title.trim().length > 0;
  const residentsOk = editing || selected.length > 0;
  const valid = titleOk && residentsOk && datesOk && !saving;

  const toggle = (id: string) =>
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  // Select all / Clear for the CURRENT filter (floor pill + search text together).
  const candidateIds = useMemo(() => candidates.map((d) => d.id), [candidates]);
  const allCandidatesSelected =
    candidateIds.length > 0 && candidateIds.every((id) => selected.includes(id));
  const filterScope = useMemo(() => {
    const q = query.trim();
    if (floor != null && q) return `on Floor ${floor} matching “${q}”`;
    if (floor != null) return `on Floor ${floor}`;
    if (q) return "matching";
    return "";
  }, [floor, query]);
  const selectAllLabel =
    candidateIds.length === 0
      ? "Select all"
      : allCandidatesSelected
        ? filterScope
          ? `Clear ${candidateIds.length} ${filterScope}`
          : `Clear ${candidateIds.length}`
        : filterScope
          ? `Select all ${candidateIds.length} ${filterScope}`
          : `Select all ${candidateIds.length}`;
  const selectAllMatching = () =>
    setSelected((prev) => {
      const have = new Set(prev);
      return [...prev, ...candidateIds.filter((id) => !have.has(id))];
    });
  const clearMatching = () => {
    const drop = new Set(candidateIds);
    setSelected((prev) => prev.filter((id) => !drop.has(id)));
  };

  const draftRef = useRef(onDraft);
  draftRef.current = onDraft;
  useEffect(() => {
    draftRef.current({ title: title.trim(), count: selected.length, starts_on: startsOn, ends_on: endsOn });
  }, [title, selected, startsOn, endsOn]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!valid) return;
    if (mode.kind === "new") {
      onSubmit({
        kind: "new",
        body: {
          title: title.trim(),
          note: note.trim(),
          kind,
          given_by: givenBy,
          starts_on: startsOn,
          ends_on: endsOn,
          resident_ids: selected,
        },
      });
    } else if (mode.kind === "edit") {
      onSubmit({
        kind: "edit",
        body: { op: "edit", title: title.trim(), note: note.trim(), given_by: givenBy, ends_on: endsOn },
      });
    } else {
      onSubmit({ kind: "add", body: { op: "add_residents", resident_ids: selected } });
    }
  };

  const selectedFirst = selected.map((id) => firstName(nameOf.get(id)?.name ?? ""));
  const preview =
    selected.length === 0
      ? null
      : selected.length <= 3
        ? `On their next call, ${joinNames(selectedFirst)} will ${selected.length === 1 ? "be asked" : "each be asked"}…`
        : `On their next call, ${selectedFirst.slice(0, 3).join(", ")} and ${selected.length - 3} more will each be asked…`;

  const heading = editing ? "Edit mission" : adding ? `Add residents to ${mission?.title ?? "this mission"}` : "New mission";

  return (
    <form className="vd-mb-composer" data-testid="vd-mb-composer" data-mode={mode.kind} onSubmit={submit} noValidate>
      <div className="vd-mb-comp-head">
        <h2 className="vd-mb-title" data-testid="vd-mb-composer-title">
          {heading}
        </h2>
        {adding ? (
          <p className="vd-mb-comp-sub">
            Pick residents who are not on this mission yet. The companion will ask them on their next call.
          </p>
        ) : null}
      </div>

      {!adding ? (
        <>
          <div className="vd-mb-field">
            <label className="vd-mb-label" htmlFor="vd-mb-title-input">
              What should the companion find out?
            </label>
            <input
              id="vd-mb-title-input"
              className={cn("vd-mb-input", touched && !titleOk && "is-invalid")}
              data-testid="vd-mb-title-input"
              type="text"
              value={title}
              maxLength={120}
              placeholder="Feedback on the holiday concert"
              autoComplete="off"
              aria-invalid={touched && !titleOk}
              onChange={(e) => setTitle(e.target.value)}
              onBlur={() => setTitleTouched(true)}
            />
            {((touched && !titleOk) || (titleTouched && !titleOk)) && (
              <p className="vd-mb-field-error" role="alert" data-testid="vd-mb-title-error">
                Give the mission a title.
              </p>
            )}
          </div>
          <div className="vd-mb-field">
            <label className="vd-mb-label" htmlFor="vd-mb-note-input">
              What to ask <span className="vd-mb-optional">(optional)</span>
            </label>
            <textarea
              id="vd-mb-note-input"
              className="vd-mb-input vd-mb-textarea"
              data-testid="vd-mb-note-input"
              value={note}
              maxLength={400}
              rows={2}
              placeholder="Ask what they enjoyed and whether they would come again."
              onChange={(e) => setNote(e.target.value)}
            />
            <p className="vd-mb-hint">The companion asks each resident in their own words; leave blank and it asks simply.</p>
          </div>
          <div className="vd-mb-field-row">
            {!editing ? (
              <div className="vd-mb-field" role="group" aria-label="Kind">
                <span className="vd-mb-label">Kind</span>
                <div className="vd-mb-pills">
                  {KINDS.map((k) => (
                    <button
                      key={k}
                      type="button"
                      className={cn("vd-mb-pill", kind === k && "is-on")}
                      aria-pressed={kind === k}
                      data-testid={`vd-mb-kind-${k}`}
                      onClick={() => setKind(k)}
                    >
                      {kindLabel(k)}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div className="vd-mb-field">
                <span className="vd-mb-label">Kind</span>
                <span className="vd-mb-static">{kindLabel(kind)}</span>
              </div>
            )}
            <div className="vd-mb-field" role="group" aria-label="Given by">
              <span className="vd-mb-label">Given by</span>
              <div className="vd-mb-pills">
                {GIVERS.map((g) => (
                  <button
                    key={g}
                    type="button"
                    className={cn("vd-mb-pill", givenBy === g && "is-on")}
                    aria-pressed={givenBy === g}
                    data-testid={`vd-mb-giver-${g.split(" ")[0]!.toLowerCase()}`}
                    onClick={() => setGivenBy(g)}
                  >
                    {g}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <div className="vd-mb-field-row">
            <div className="vd-mb-field">
              <label className="vd-mb-label" htmlFor="vd-mb-starts-input">
                Starts
              </label>
              <input
                id="vd-mb-starts-input"
                className="vd-mb-input"
                data-testid="vd-mb-starts-input"
                type="date"
                value={startsOn}
                disabled={editing || adding}
                onChange={(e) => setStartsOn(e.target.value)}
              />
            </div>
            <div className="vd-mb-field">
              <label className="vd-mb-label" htmlFor="vd-mb-ends-input">
                Due
              </label>
              <input
                id="vd-mb-ends-input"
                className={cn("vd-mb-input", (touched || dateTouched) && !datesOk && "is-invalid")}
                data-testid="vd-mb-ends-input"
                type="date"
                value={endsOn}
                aria-invalid={(touched || dateTouched) && !datesOk}
                onChange={(e) => setEndsOn(e.target.value)}
                onBlur={() => setDateTouched(true)}
              />
            </div>
            <p className={cn("vd-mb-duration", !datesOk && "is-error")} data-testid="vd-mb-duration" role="status">
              {datesOk
                ? `${days} ${plural(days, "day", "days")} — about ${wordNum(days)} ${plural(days, "chance", "chances")} to ask on a daily call`
                : "Choose a due date on or after the start date."}
            </p>
          </div>
        </>
      ) : null}

      {!editing ? (
        <div className="vd-mb-picker" data-testid="vd-mb-picker">
          <div className="vd-mb-picker-head">
            <span className="vd-mb-label">{adding ? "Who should be added?" : "Who is it for?"}</span>
            <span className="vd-mb-picker-count" data-testid="vd-mb-picked-count">
              {selected.length} {plural(selected.length, "resident", "residents")} selected
            </span>
          </div>
          {selected.length > 0 ? (
            <div className="vd-mb-chips" data-testid="vd-mb-selected-chips">
              {selected.map((id) => {
                const nm = nameOf.get(id)?.name ?? id;
                return (
                  <span key={id} className="vd-mb-chip" data-testid="vd-mb-selected-chip">
                    {nm}
                    <button
                      type="button"
                      className="vd-mb-chip-x"
                      aria-label={`Remove ${nm}`}
                      onClick={() => toggle(id)}
                    >
                      <X aria-hidden="true" size={11} strokeWidth={2.5} />
                    </button>
                  </span>
                );
              })}
            </div>
          ) : null}
          <div className="vd-mb-picker-controls">
            <label className="vd-mb-search vd-mb-search--picker">
              <Search aria-hidden="true" size={14} strokeWidth={2.1} />
              <span className="sr-only">Search residents by name or room</span>
              <input
                type="search"
                value={query}
                placeholder="Search name or room"
                data-testid="vd-mb-pick-search"
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <div className="vd-mb-pills vd-mb-pills--floors" role="group" aria-label="Filter by floor">
              <button
                type="button"
                className={cn("vd-mb-pill", floor == null && "is-on")}
                aria-pressed={floor == null}
                data-testid="vd-mb-floor-all"
                onClick={() => setFloor(null)}
              >
                All floors
              </button>
              {floors.map((f) => (
                <button
                  key={f}
                  type="button"
                  className={cn("vd-mb-pill", floor === f && "is-on")}
                  aria-pressed={floor === f}
                  data-testid={`vd-mb-floor-${f}`}
                  onClick={() => setFloor(f)}
                >
                  Floor {f}
                </button>
              ))}
            </div>
          </div>
          <div className="vd-mb-selectrow">
            <button
              type="button"
              className={cn("vd-mb-selectall", allCandidatesSelected && "is-clear")}
              data-testid="vd-mb-select-all"
              aria-label={selectAllLabel}
              disabled={candidateIds.length === 0}
              onClick={allCandidatesSelected ? clearMatching : selectAllMatching}
            >
              {allCandidatesSelected ? (
                <X aria-hidden="true" size={12} strokeWidth={2.5} />
              ) : (
                <Check aria-hidden="true" size={12} strokeWidth={2.5} />
              )}
              {selectAllLabel}
            </button>
            <span className="vd-mb-selectrow-note">
              {candidateIds.length === 0
                ? "No residents match."
                : `${candidateIds.length} ${plural(candidateIds.length, "resident matches", "residents match")} this filter`}
            </span>
          </div>
          <div className="vd-mb-picklist" data-testid="vd-mb-picklist">
            {directoryLoading ? (
              <p className="vd-mb-pick-empty">Loading residents…</p>
            ) : candidates.length === 0 ? (
              <p className="vd-mb-pick-empty" data-testid="vd-mb-pick-empty">
                {directory.length === 0 ? "No residents are available in this data mode." : "No residents match."}
              </p>
            ) : (
              candidates.map((d) => {
                const on = selected.includes(d.id);
                const count = missionCounts.get(d.id) ?? 0;
                return (
                  <label key={d.id} className={cn("vd-mb-pick-row", on && "is-on")} data-testid="vd-mb-pick-row">
                    <input type="checkbox" checked={on} onChange={() => toggle(d.id)} />
                    <span className="vd-mb-pick-name">{d.name}</span>
                    <span className="vd-mb-pick-place">{placeText(d.room, d.floor_label)}</span>
                    {count > 0 ? (
                      <span className="vd-mb-pick-tag" data-testid="vd-mb-pick-tag">
                        On {count} {plural(count, "mission", "missions")}
                      </span>
                    ) : null}
                  </label>
                );
              })
            )}
          </div>
          {preview ? (
            <p className="vd-mb-preview" data-testid="vd-mb-preview" aria-live="polite">
              {preview}
            </p>
          ) : null}
          {touched && !residentsOk ? (
            <p className="vd-mb-field-error" role="alert" data-testid="vd-mb-residents-error">
              Choose at least one resident.
            </p>
          ) : null}
        </div>
      ) : (
        <div className="vd-mb-field">
          <span className="vd-mb-label">Residents</span>
          <div className="vd-mb-chips" data-testid="vd-mb-edit-residents">
            {(mission?.residents ?? []).map((r) => (
              <span key={r.resident_id} className="vd-mb-chip vd-mb-chip--static">
                {r.name}
              </span>
            ))}
          </div>
          <p className="vd-mb-hint">Use Add residents to bring more people onto this mission.</p>
        </div>
      )}

      {error ? (
        <p className="vd-mb-field-error" role="alert" data-testid="vd-mb-composer-error">
          {error}
        </p>
      ) : null}

      <div className="vd-mb-comp-foot">
        <button type="button" className="vd-mb-quiet-btn" data-testid="vd-mb-comp-cancel" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
        <button type="submit" className="vd-mb-btn vd-mb-btn--primary" data-testid="vd-mb-comp-submit" disabled={!valid}>
          {saving
            ? "Saving…"
            : editing
              ? "Save changes"
              : adding
                ? `Add ${selected.length} ${plural(selected.length, "resident", "residents")}`
                : "Create mission"}
        </button>
      </div>
    </form>
  );
}

interface PickerResidentName {
  name: string;
  room: string;
  floor_label: string | null;
}

/* ---------- the page body ---------- */

export function MissionsD({
  board,
  newMissionTick = 0,
}: {
  board: MissionBoard | null;
  /** Incremented by the page-header "New mission" button to open the composer. */
  newMissionTick?: number;
}) {
  const [localBoard, setLocalBoard] = useState<MissionBoard | null>(board);
  useEffect(() => {
    setLocalBoard(board);
  }, [board]);

  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>({ kind: "view" });
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [completedOpen, setCompletedOpen] = useState(true);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [composerError, setComposerError] = useState<string | null>(null);
  const [confirmingDone, setConfirmingDone] = useState(false);
  const [draft, setDraft] = useState<DraftState | null>(null);

  const tickRef = useRef(newMissionTick);
  useEffect(() => {
    if (newMissionTick !== tickRef.current) {
      tickRef.current = newMissionTick;
      if (localBoard) {
        setActionError(null);
        setComposerError(null);
        setConfirmingDone(false);
        setDraft(null);
        setMode({ kind: "new" });
      }
    }
  }, [newMissionTick, localBoard]);

  const needsDirectory = mode.kind === "new" || mode.kind === "add";
  const dirApi = useApi<PortfolioResponse>(needsDirectory ? "/api/v2/portfolio" : null);
  const directory: PickerResident[] = useMemo(() => {
    if (dirApi.state.status !== "ready") return [];
    return (dirApi.state.data.directory ?? []).map((d) => ({
      id: d.id,
      name: d.name,
      room: d.room,
      floor: d.floor ?? null,
      floor_label: d.floor_label ?? (typeof d.floor === "number" ? `Floor ${d.floor}` : null),
    }));
  }, [dirApi.state]);
  const directoryLoading = needsDirectory && (dirApi.state.status === "loading" || dirApi.state.status === "error");

  const missions = useMemo(() => localBoard?.missions ?? [], [localBoard]);
  const selected = useMemo(
    () => missions.find((m) => m.key === selectedKey) ?? missions[0] ?? null,
    [missions, selectedKey],
  );

  const dueMission = useMemo(
    () => missions.find((m) => m.title === localBoard?.summary.due_soon_mission) ?? null,
    [missions, localBoard],
  );

  const applyResponse = useCallback((body: { mission?: MissionBoardMission; mission_board?: MissionBoard | null }) => {
    if (body.mission_board) setLocalBoard(body.mission_board);
    if (body.mission?.key) setSelectedKey(body.mission.key);
  }, []);

  const send = useCallback(
    async (method: "POST" | "PATCH", url: string, payload: unknown, onError: (msg: string) => void): Promise<boolean> => {
      setSaving(true);
      onError("");
      try {
        const res = await fetch(url, {
          method,
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(payload),
        });
        let body: unknown = null;
        try {
          body = await res.json();
        } catch {
          body = null;
        }
        if (!res.ok) {
          const err = (body ?? {}) as { detail?: string };
          throw new Error(err.detail || "That did not work. Try again shortly.");
        }
        applyResponse((body ?? {}) as { mission?: MissionBoardMission; mission_board?: MissionBoard | null });
        return true;
      } catch (e) {
        onError(e instanceof Error ? e.message : "That did not work. Try again shortly.");
        return false;
      } finally {
        setSaving(false);
      }
    },
    [applyResponse],
  );

  const openNew = () => {
    setActionError(null);
    setComposerError(null);
    setConfirmingDone(false);
    setDraft(null);
    setMode({ kind: "new" });
  };

  const onSelect = (key: string) => {
    setSelectedKey(key);
    setConfirmingDone(false);
    setActionError(null);
    setMode({ kind: "view" });
  };

  const onExtend = (mission: MissionBoardMission, r: MissionBoardResident) => {
    void send("PATCH", `/api/v2/missions/${mission.key}`, { op: "extend", resident_id: r.resident_id, days: 7 }, setActionError);
  };
  const onMarkDone = (mission: MissionBoardMission) => {
    void send("PATCH", `/api/v2/missions/${mission.key}`, { op: "mark_done" }, setActionError).then((ok) => {
      if (ok) setConfirmingDone(false);
    });
  };
  const onReopen = (mission: MissionBoardMission) => {
    void send("PATCH", `/api/v2/missions/${mission.key}`, { op: "reopen" }, setActionError);
  };

  const onComposerSubmit = (payload: ComposerSubmit) => {
    if (payload.kind === "new") {
      void send("POST", "/api/v2/missions", payload.body, setComposerError).then((ok) => {
        if (ok) {
          setMode({ kind: "view" });
          setDraft(null);
        }
      });
    } else if (payload.kind === "edit" && selected) {
      void send("PATCH", `/api/v2/missions/${selected.key}`, payload.body, setComposerError).then((ok) => {
        if (ok) {
          setMode({ kind: "view" });
          setDraft(null);
        }
      });
    } else if (payload.kind === "add" && selected) {
      void send("PATCH", `/api/v2/missions/${selected.key}`, payload.body, setComposerError).then((ok) => {
        if (ok) {
          setMode({ kind: "view" });
          setDraft(null);
        }
      });
    }
  };

  const composerMission = mode.kind === "edit" || mode.kind === "add" ? missions.find((m) => m.key === mode.key) ?? null : null;

  /* live mode / no cohort overlay: honest empty state */
  if (!localBoard) {
    return (
      <div className="vd-mb" data-testid="vd-mb">
        <section className="vd-mb-empty" data-testid="vd-mb-empty">
          <p className="vd-eyebrow">Community follow-ups</p>
          <h2 className="vd-mb-empty-title">Missions appear with the community dataset.</h2>
          <p className="vd-mb-empty-sub">
            This data mode has no community cohort yet, so there are no missions to show. Switch to the
            community dataset to set and track missions.
          </p>
        </section>
      </div>
    );
  }

  if (missions.length === 0 && mode.kind === "view") {
    return (
      <div className="vd-mb" data-testid="vd-mb">
        <section className="vd-mb-empty" data-testid="vd-mb-empty">
          <p className="vd-eyebrow">Community follow-ups</p>
          <h2 className="vd-mb-empty-title">No missions yet — set the first one for the companion.</h2>
          <p className="vd-mb-empty-sub">
            A mission is a goal the community gives the companion: who it is for, what to ask, and when it
            closes. Answers come back here and in Community pulse.
          </p>
          <button type="button" className="vd-mb-btn vd-mb-btn--primary" data-testid="vd-mb-empty-new" onClick={openNew}>
            <Plus aria-hidden="true" size={15} strokeWidth={2.25} /> New mission
          </button>
        </section>
      </div>
    );
  }

  const q = query.trim().toLowerCase();
  const matches = (m: MissionBoardMission): boolean => {
    const okQuery =
      !q ||
      m.title.toLowerCase().includes(q) ||
      kindLabel(m.kind).toLowerCase().includes(q) ||
      (m.given_by ?? "").toLowerCase().includes(q) ||
      m.residents.some((r) => r.name.toLowerCase().includes(q) || (r.room ?? "").toLowerCase().includes(q));
    const okFilter =
      filter === "all" ||
      (filter === "attention" && m.due_soon) ||
      (filter === "active" && !isDone(m.status)) ||
      (filter === "completed" && isDone(m.status));
    return okQuery && okFilter;
  };
  const activeList = missions.filter((m) => !isDone(m.status) && matches(m));
  const completedList = missions.filter((m) => isDone(m.status) && matches(m));
  const showCompleted = filter === "all" || filter === "completed";
  const completedExpanded = filter === "completed" ? true : completedOpen;
  const railEmpty = activeList.length === 0 && (!showCompleted || completedList.length === 0);

  const filters: { key: Filter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "attention", label: "Needs attention" },
    { key: "active", label: "Active" },
    { key: "completed", label: "Completed" },
  ];

  return (
    <div className="vd-mb" data-testid="vd-mb" data-mode={mode.kind}>
      <SummaryStrip summary={localBoard.summary} dueMission={dueMission} />

      {actionError ? (
        <div className="vd-mb-error" role="alert" data-testid="vd-mb-action-error">
          <span>{actionError}</span>
          <button type="button" className="vd-mb-quiet-btn" onClick={() => setActionError(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      <div className="vd-mb-body">
        <aside className="vd-mb-rail" aria-label="Missions list" data-testid="vd-mb-rail">
          <div className="vd-mb-rail-head">
            <span className="vd-mb-rail-title">Missions</span>
            <span className="vd-mb-rail-count" data-testid="vd-mb-rail-count">
              {missions.length}
            </span>
          </div>
          <label className="vd-mb-search">
            <Search aria-hidden="true" size={14} strokeWidth={2.1} />
            <span className="sr-only">Find a mission or resident</span>
            <input
              type="search"
              value={query}
              placeholder="Find a mission or resident"
              data-testid="vd-mb-search"
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="vd-mb-pills vd-mb-pills--filters" role="group" aria-label="Filter missions">
            {filters.map((f) => (
              <button
                key={f.key}
                type="button"
                className={cn("vd-mb-pill", filter === f.key && "is-on")}
                aria-pressed={filter === f.key}
                data-testid={`vd-mb-filter-${f.key}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>

          {mode.kind !== "view" ? (
            <div className="vd-mb-row vd-mb-draft" data-testid="vd-mb-draft" aria-current="false">
              <span className="vd-mb-row-top">
                <span className="vd-mb-row-title">{draft?.title || "New mission"}</span>
                <span className="vd-status-chip vd-status-chip--draft">Draft</span>
              </span>
              <span className="vd-mb-row-meta">
                {draft
                  ? `${draft.count} ${plural(draft.count, "resident", "residents")} · ${fmtDay(draft.starts_on)} – ${fmtDay(draft.ends_on)}`
                  : "Fill in the details"}
              </span>
            </div>
          ) : null}

          <div className="vd-mb-rail-scroll" data-testid="vd-mb-rail-list">
            {railEmpty ? (
              <p className="vd-mb-rail-empty" data-testid="vd-mb-rail-empty">
                No missions match.
              </p>
            ) : null}
            {activeList.length > 0 ? (
              <div className="vd-mb-group">
                <p className="vd-mb-group-label">
                  Active <span>{activeList.length}</span>
                </p>
                {activeList.map((m) => (
                  <RailRow key={m.key} m={m} active={mode.kind === "view" && selected?.key === m.key} onSelect={onSelect} />
                ))}
              </div>
            ) : null}
            {showCompleted && completedList.length > 0 ? (
              <div className="vd-mb-group">
                <button
                  type="button"
                  className="vd-mb-group-toggle"
                  aria-expanded={completedExpanded}
                  data-testid="vd-mb-completed-toggle"
                  onClick={() => setCompletedOpen((v) => !v)}
                >
                  Completed <span>{completedList.length}</span>
                  <ChevronDown aria-hidden="true" size={13} strokeWidth={2.25} className={cn("vd-mb-chev", completedExpanded && "is-open")} />
                </button>
                {completedExpanded
                  ? completedList.map((m) => (
                      <RailRow key={m.key} m={m} active={mode.kind === "view" && selected?.key === m.key} onSelect={onSelect} />
                    ))
                  : null}
              </div>
            ) : null}
          </div>
          <Link to="/pulse" className="vd-mb-archive" data-testid="vd-mb-archive">
            Mission archive in Community pulse <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
          </Link>
        </aside>

        <div className="vd-mb-main" data-testid="vd-mb-main">
          {mode.kind === "view" && selected ? (
            <Fade key={selected.key} className="vd-mb-workspace" data-testid="vd-mb-workspace" data-key={selected.key}>
              <MissionWorkspace
                mission={selected}
                saving={saving}
                confirmingDone={confirmingDone}
                onEdit={() => {
                  setComposerError(null);
                  setDraft(null);
                  setMode({ kind: "edit", key: selected.key });
                }}
                onAdd={() => {
                  setComposerError(null);
                  setDraft(null);
                  setMode({ kind: "add", key: selected.key });
                }}
                onExtend={(r) => onExtend(selected, r)}
                onConfirmStart={() => setConfirmingDone(true)}
                onConfirmCancel={() => setConfirmingDone(false)}
                onMarkDone={() => onMarkDone(selected)}
                onReopen={() => onReopen(selected)}
              />
            </Fade>
          ) : mode.kind !== "view" ? (
            <Fade key={`${mode.kind}-${"key" in mode ? mode.key : "new"}`} className="vd-mb-workspace">
              <Composer
                mode={mode}
                mission={composerMission}
                directory={directory}
                directoryLoading={directoryLoading}
                board={localBoard}
                saving={saving}
                error={composerError}
                onCancel={() => {
                  setComposerError(null);
                  setDraft(null);
                  setMode({ kind: "view" });
                }}
                onSubmit={onComposerSubmit}
                onDraft={setDraft}
              />
            </Fade>
          ) : null}
        </div>
      </div>
    </div>
  );
}
