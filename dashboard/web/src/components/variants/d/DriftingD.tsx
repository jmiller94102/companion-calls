import { ArrowRight, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type CSSProperties, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CountUp, Fade } from "@/components/motion/Motion";
import { fmtDate, fmtNum, fmtSigned } from "@/lib/format";
import { DUR, EASE_UI, useEntered, usePrefersReducedMotion } from "@/lib/motion";
import type { DriftingBoard, DriftingBoardItem, DriftingBoardSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

/* ---------------------------------------------------------------------------
 * Drifting — the "Drifting desk" (redesign/06-alerts-drifting-desk.md §2).
 *
 * One drifting resident at a time: their four weeks of talk time against their own usual
 * week, the plain reason sentence, and "What we did about it" (Watching, Checked in with a
 * note, Nothing to worry about, Reopen) in place. Dismissed residents stay in the rail under
 * the Dismissed filter so Reopen is always reachable; the board's counts come from plain code.
 * ------------------------------------------------------------------------- */

const NOTE_MAX = 300;

type Filter = "all" | "open" | "watching" | "checked" | "dismissed";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "open", label: "Needs a look" },
  { key: "watching", label: "Watching" },
  { key: "checked", label: "Checked in" },
  { key: "dismissed", label: "Dismissed" },
];

type Status = "open" | "watching" | "checked_in" | "dismissed";

function statusOf(item: DriftingBoardItem): Status {
  const s = (item.status ?? "").toLowerCase();
  if (s === "watching") return "watching";
  if (s === "checked_in") return "checked_in";
  if (s === "dismissed") return "dismissed";
  return "open";
}

const STATUS_WORD: Record<Status, string> = {
  open: "Needs a look",
  watching: "Watching",
  checked_in: "Checked in",
  dismissed: "Dismissed",
};

const STATUS_CHIP: Record<Status, string> = {
  open: "vd-status-chip--drift",
  watching: "vd-status-chip--mixed",
  checked_in: "vd-status-chip--good",
  dismissed: "vd-status-chip--neutral",
};

function isUp(item: DriftingBoardItem): boolean {
  return item.direction === "up" || (item.direction !== "down" && (item.delta_pct ?? 0) > 0);
}

function deltaDigits(v: number | null | undefined): number {
  const n = v ?? 0;
  return Number.isInteger(n) ? 0 : 1;
}

/** "−100% vs usual" */
function deltaText(item: DriftingBoardItem): string {
  return `${fmtSigned(item.delta_pct, deltaDigits(item.delta_pct), "%")} vs usual`;
}

/** Rail chip: "Down 100%" / "Up 25%". */
function deltaChipText(item: DriftingBoardItem): string {
  const up = isUp(item);
  const mag = Math.abs(item.delta_pct ?? 0);
  return `${up ? "Up" : "Down"} ${fmtNum(mag, deltaDigits(mag))}%`;
}

function placeText(item: { room?: string | null; floor?: number | null; floor_label?: string | null }): string {
  const floor = item.floor_label?.trim() || (typeof item.floor === "number" ? `Floor ${item.floor}` : "");
  return [item.room, floor].filter(Boolean).join(" · ");
}

function matchesFilter(item: DriftingBoardItem, filter: Filter): boolean {
  const st = statusOf(item);
  switch (filter) {
    case "open":
      return st === "open";
    case "watching":
      return st === "watching";
    case "checked":
      return st === "checked_in";
    case "dismissed":
      return st === "dismissed";
    default:
      return true;
  }
}

function matchesQuery(item: DriftingBoardItem, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return (
    item.name.toLowerCase().includes(q) ||
    (item.room ?? "").toLowerCase().includes(q) ||
    (item.floor_label ?? "").toLowerCase().includes(q)
  );
}

/* ---------- summary strip ---------- */

function SummaryStrip({ summary }: { summary: DriftingBoardSummary }) {
  const s = summary;
  const hasDrop = s.biggest_drop_name != null && s.biggest_drop_pct != null;
  const dropPct = s.biggest_drop_pct ?? 0;
  return (
    <section className="vd-db-strip" data-testid="vd-db-strip" aria-label="Drifting at a glance">
      <div className="vd-db-tile" data-testid="vd-db-tile-drifting">
        <span className="vd-db-tile-label">Drifting</span>
        <span className="vd-db-tile-value">
          <CountUp value={s.drifting} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-db-tile-sub">
          {s.drifting === 1 ? "resident still away from their usual" : "residents still away from their usual"}
        </span>
      </div>
      <div className={cn("vd-db-tile", hasDrop && "is-drift")} data-testid="vd-db-tile-biggest">
        <span className="vd-db-tile-label">Biggest drop</span>
        <span className="vd-db-tile-value vd-db-tile-value--name" data-testid="vd-db-biggest">
          {hasDrop
            ? `${fmtSigned(dropPct, deltaDigits(dropPct), "%")} · ${s.biggest_drop_name}`
            : "—"}
        </span>
        <span className="vd-db-tile-sub">{hasDrop ? "largest move away from their usual" : "no drop this week"}</span>
      </div>
      <div className="vd-db-tile" data-testid="vd-db-tile-watching">
        <span className="vd-db-tile-label">Watching</span>
        <span className="vd-db-tile-value">
          <CountUp value={s.watching} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-db-tile-sub">{s.watching > 0 ? "someone is keeping an eye on it" : "nobody is watching one yet"}</span>
      </div>
      <div className="vd-db-tile" data-testid="vd-db-tile-checked">
        <span className="vd-db-tile-label">Checked in</span>
        <span className="vd-db-tile-value">
          <CountUp value={s.checked_in} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-db-tile-sub" data-testid="vd-db-dismissed-sub">
          {s.dismissed > 0 ? `${s.dismissed} dismissed` : "someone spoke with them"}
        </span>
      </div>
    </section>
  );
}

/* ---------- rail row ---------- */

function RailRow({
  item,
  active,
  onSelect,
}: {
  item: DriftingBoardItem;
  active: boolean;
  onSelect: (residentId: string) => void;
}) {
  const st = statusOf(item);
  const up = isUp(item);
  return (
    <button
      type="button"
      className={cn("vd-db-row", active && "is-active", st === "dismissed" && "is-dismissed")}
      aria-pressed={active}
      data-testid="vd-db-rail-row"
      data-resident-id={item.resident_id}
      data-status={st}
      onClick={() => onSelect(item.resident_id)}
    >
      <span className="vd-db-row-top">
        <span className="vd-db-row-name">{item.name}</span>
        <span
          className={cn("vd-db-delta-chip", up ? "is-up" : "is-down")}
          data-testid="vd-db-row-delta"
          data-direction={up ? "up" : "down"}
        >
          {deltaChipText(item)}
        </span>
      </span>
      <span className="vd-db-row-meta">
        <span>{placeText(item)}</span>
        {st !== "open" ? (
          <span className={cn("vd-status-chip", STATUS_CHIP[st])} data-testid="vd-db-row-status">
            {STATUS_WORD[st]}
          </span>
        ) : null}
      </span>
    </button>
  );
}

/* ---------- chart ---------- */

function WeekBar({
  x,
  y,
  w,
  h,
  value,
  index,
  latest,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  value: number;
  index: number;
  latest?: boolean;
}) {
  const reduced = usePrefersReducedMotion();
  const delay = 120 + Math.min(index, 5) * 70;
  const entered = useEntered(delay);
  const style: CSSProperties = reduced
    ? {}
    : {
        transform: entered ? "scaleY(1)" : "scaleY(0)",
        transformOrigin: "bottom",
        transformBox: "fill-box",
        transition: `transform ${DUR.count}ms ${EASE_UI} ${delay}ms`,
      };
  return (
    <rect
      className={cn("vd-db-bar", latest && "vd-db-bar--latest")}
      data-testid="vd-db-bar"
      data-index={index}
      data-minutes={value}
      x={x}
      y={y}
      width={w}
      height={Math.max(0, h)}
      rx={6}
      style={style}
    />
  );
}

function WeeksChart({ item }: { item: DriftingBoardItem }) {
  const W = 460;
  const H = 168;
  const PAD_L = 10;
  const PAD_R = 10;
  const PAD_T = 26;
  const PAD_B = 26;
  const plotH = H - PAD_T - PAD_B;
  const weeks = item.weeks ?? [];
  const vals = weeks.map((w) => (typeof w.minutes === "number" && Number.isFinite(w.minutes) ? w.minutes : 0));
  const usual =
    typeof item.usual_min === "number" && Number.isFinite(item.usual_min) ? item.usual_min : null;
  const max = Math.max(1, ...vals, usual ?? 0) * 1.16;
  const y = (v: number) => PAD_T + plotH - (Math.max(0, v) / max) * plotH;
  const base = PAD_T + plotH;
  const slot = weeks.length > 0 ? (W - PAD_L - PAD_R) / weeks.length : 0;
  const barW = Math.min(46, Math.max(14, slot * 0.46));
  const usualY = usual != null ? y(usual) : null;
  const label = `Weekly talk time, last ${vals.length} weeks: ${weeks
    .map((w, i) => `${fmtDate(w.week_start)} ${fmtNum(vals[i], 1)} min`)
    .join(", ")}${usual != null ? `. Their usual week is ${fmtNum(usual, 1)} minutes` : ""}.`;

  return (
    <svg
      className="vd-db-chart"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={label}
      data-testid="vd-db-chart"
      data-direction={isUp(item) ? "up" : "down"}
    >
      {/* faint baseline */}
      <line className="vd-db-axis" x1={PAD_L} x2={W - PAD_R} y1={base} y2={base} />
      {/* the dashed "their usual" line sits under the bars' value labels so it never strikes them through */}
      {usualY != null ? (
        <g>
          <line
            className="vd-db-usual-line"
            x1={PAD_L}
            x2={W - PAD_R}
            y1={usualY}
            y2={usualY}
            strokeDasharray="4 4"
            data-testid="vd-db-usual-line"
          />
          <text
            className="vd-db-usual-label"
            x={W - PAD_R}
            y={Math.max(12, usualY - 6)}
            textAnchor="end"
            data-testid="vd-db-usual-label"
          >
            Usual {fmtNum(usual, 1)} min
          </text>
        </g>
      ) : null}
      {weeks.map((w, i) => {
        const v = vals[i] ?? 0;
        const cx = PAD_L + slot * i + slot / 2;
        const full = fmtDate(w.week_start);
        const day = full.includes(" ") ? full.split(" ").slice(1).join(" ") : full;
        const isLatest = i === weeks.length - 1;
        return (
          <g key={w.week_start ?? i}>
            <WeekBar x={cx - barW / 2} y={y(v)} w={barW} h={base - y(v)} value={v} index={i} latest={isLatest} />
            <text
              className={cn("vd-db-bar-value", isLatest && "is-latest")}
              x={cx}
              y={Math.max(11, y(v) - 6)}
              textAnchor="middle"
            >
              {fmtNum(v, 1)}
            </text>
            <text className="vd-db-week-label" x={cx} y={H - 8} textAnchor="middle">
              {i === 0 ? full : day}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/* ---------- workspace ---------- */

type NoteMode = "checked" | "dismiss" | null;

function DriftingWorkspace({
  item,
  saving,
  error,
  onWatch,
  onCheckedIn,
  onDismiss,
  onReopen,
  onDismissError,
}: {
  item: DriftingBoardItem;
  saving: boolean;
  error: string | null;
  onWatch: () => void;
  onCheckedIn: (note: string) => void;
  onDismiss: (note: string) => void;
  onReopen: () => void;
  onDismissError: () => void;
}) {
  const st = statusOf(item);
  const up = isUp(item);
  const [noteMode, setNoteMode] = useState<NoteMode>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    setNoteMode(null);
    setNote("");
  }, [item.resident_id]);
  useEffect(() => {
    if (st !== "open") setNoteMode(null);
  }, [st]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = note.trim();
    if (noteMode === "checked") onCheckedIn(trimmed);
    if (noteMode === "dismiss") onDismiss(trimmed);
  };

  const since = item.updated_at ? fmtDate(item.updated_at) : null;
  const where = placeText(item);

  return (
    <Fade
      key={item.resident_id}
      className="vd-db-ws"
      data-testid="vd-db-workspace"
      data-resident-id={item.resident_id}
      data-status={st}
    >
      <div className="vd-db-ws-chips">
        <span
          className={cn("vd-status-chip", up ? "vd-status-chip--good" : "vd-status-chip--drift")}
          data-testid="vd-db-direction"
        >
          {up ? "Up" : "Down"}
        </span>
        <span className="vd-db-delta" data-testid="vd-db-delta">
          {deltaText(item)}
        </span>
        <span className={cn("vd-status-chip", STATUS_CHIP[st])} data-testid="vd-db-status">
          {STATUS_WORD[st]}
        </span>
      </div>

      <h2 className="vd-db-title" data-testid="vd-db-title">
        {item.name}
      </h2>
      <p className="vd-db-who">
        <span data-testid="vd-db-where">{where}</span>
        <Link
          to={`/everyone/${encodeURIComponent(item.resident_id)}`}
          className="vd-db-link"
          data-testid="vd-db-resident-link"
        >
          Open resident <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
        </Link>
      </p>

      <section className="vd-db-weeks" aria-label="Their weeks, against their usual">
        <div className="vd-db-weeks-head">
          <h3 className="vd-db-h3">Their weeks, against their usual</h3>
          <span className="vd-db-weeks-latest" data-testid="vd-db-latest">
            This week: <b>{fmtNum(item.latest_min, 1)} min</b>
          </span>
        </div>
        <WeeksChart item={item} />
        {item.reason ? (
          <p className="vd-db-reason" data-testid="vd-db-reason">
            {item.reason}
          </p>
        ) : null}
        <p className="vd-db-rule" data-testid="vd-db-rule">
          Drifting is talk time against each resident&apos;s own usual — not a diagnosis.
        </p>
      </section>

      <section className="vd-db-action" aria-label="What we did about it">
        <h3 className="vd-db-h3">What we did about it</h3>

        {st === "open" ? (
          <>
            <div className="vd-db-actions">
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-watch-btn"
                onClick={onWatch}
                disabled={saving || noteMode != null}
              >
                Watching
              </button>
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-checkin-btn"
                aria-expanded={noteMode === "checked"}
                onClick={() => {
                  setNote("");
                  setNoteMode((m) => (m === "checked" ? null : "checked"));
                }}
                disabled={saving}
              >
                Checked in…
              </button>
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-dismiss-btn"
                aria-expanded={noteMode === "dismiss"}
                onClick={() => {
                  setNote("");
                  setNoteMode((m) => (m === "dismiss" ? null : "dismiss"));
                }}
                disabled={saving}
              >
                Nothing to worry about…
              </button>
            </div>

            {noteMode ? (
              <form
                className="vd-db-confirm"
                data-testid={noteMode === "checked" ? "vd-db-checkin-form" : "vd-db-dismiss-form"}
                onSubmit={submit}
                noValidate
              >
                <label className="vd-db-field">
                  <span className="vd-db-field-label">
                    {noteMode === "checked" ? "How did it go? (optional)" : "Anything to note? (optional)"}
                  </span>
                  <textarea
                    className="vd-db-textarea"
                    data-testid={noteMode === "checked" ? "vd-db-checkin-note" : "vd-db-dismiss-note"}
                    rows={3}
                    maxLength={NOTE_MAX}
                    value={note}
                    placeholder={
                      noteMode === "checked"
                        ? "e.g. Sat with her at lunch; she was tired but in good spirits."
                        : "e.g. She was away visiting family — talk time will come back next week."
                    }
                    onChange={(e) => setNote(e.target.value)}
                    disabled={saving}
                  />
                </label>
                <div className="vd-db-confirm-row">
                  <span className="vd-db-hint">
                    {noteMode === "checked"
                      ? "Saved with the resident's follow-up so the next person knows what happened."
                      : "Dismissed residents leave the board and Today's drifting tile; Reopen brings them back."}
                  </span>
                  <div className="vd-db-confirm-btns">
                    <button
                      type="button"
                      className="vd-db-quiet-btn"
                      data-testid="vd-db-cancel"
                      onClick={() => setNoteMode(null)}
                      disabled={saving}
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="vd-db-btn vd-db-btn--primary"
                      data-testid={noteMode === "checked" ? "vd-db-checkin-save" : "vd-db-dismiss-save"}
                      disabled={saving}
                    >
                      {saving ? "Saving…" : noteMode === "checked" ? "Save check-in" : "Dismiss"}
                    </button>
                  </div>
                </div>
              </form>
            ) : null}
          </>
        ) : null}

        {st === "watching" ? (
          <div className="vd-db-well vd-db-well--watching" data-testid="vd-db-state" data-status="watching">
            <p className="vd-db-state-note" data-testid="vd-db-state-note">
              Watching{since ? ` · since ${since}` : ""}
            </p>
            <div className="vd-db-state-foot">
              <span className="vd-db-hint">Still on the board; nobody has spoken with them yet.</span>
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-reopen-btn"
                onClick={onReopen}
                disabled={saving}
              >
                Reopen
              </button>
            </div>
          </div>
        ) : null}

        {st === "checked_in" ? (
          <div className="vd-db-well vd-db-well--checked" data-testid="vd-db-state" data-status="checked_in">
            <p className="vd-db-state-note" data-testid="vd-db-state-note">
              Checked in{since ? ` · ${since}` : ""}
            </p>
            <p className="vd-db-state-body" data-testid="vd-db-state-note-body">
              {item.note || "No note was left."}
            </p>
            <div className="vd-db-state-foot">
              <span className="vd-db-hint">A person spoke with them; still on the board.</span>
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-reopen-btn"
                onClick={onReopen}
                disabled={saving}
              >
                Reopen
              </button>
            </div>
          </div>
        ) : null}

        {st === "dismissed" ? (
          <div className="vd-db-well vd-db-well--dismissed" data-testid="vd-db-state" data-status="dismissed">
            <p className="vd-db-state-note" data-testid="vd-db-state-note">
              Dismissed — not shown on the board
            </p>
            {item.note ? (
              <p className="vd-db-state-body" data-testid="vd-db-state-note-body">
                {item.note}
              </p>
            ) : null}
            <div className="vd-db-state-foot">
              <span className="vd-db-hint">Off the board and off Today&apos;s drifting tile.</span>
              <button
                type="button"
                className="vd-db-quiet-btn"
                data-testid="vd-db-reopen-btn"
                onClick={onReopen}
                disabled={saving}
              >
                Reopen
              </button>
            </div>
          </div>
        ) : null}

        {error ? (
          <div className="vd-db-error" role="alert" data-testid="vd-db-action-error">
            <span>{error}</span>
            <button type="button" className="vd-db-error-x" aria-label="Dismiss" onClick={onDismissError}>
              <RefreshCw aria-hidden="true" size={12} />
            </button>
          </div>
        ) : null}
      </section>
    </Fade>
  );
}

/* ---------- the desk ---------- */

export function DriftingD({ board }: { board: DriftingBoard | null }) {
  const [localBoard, setLocalBoard] = useState<DriftingBoard | null>(board);
  useEffect(() => {
    setLocalBoard(board);
  }, [board]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const items = useMemo(() => localBoard?.items ?? [], [localBoard]);
  const selected = useMemo(
    () => items.find((i) => i.resident_id === selectedId) ?? items[0] ?? null,
    [items, selectedId],
  );
  const visible = useMemo(
    () => items.filter((i) => matchesFilter(i, filter) && matchesQuery(i, query)),
    [items, filter, query],
  );

  // When a filter or search hides the selected resident, land on the first visible one.
  useEffect(() => {
    if (!selectedId || !visible.some((i) => i.resident_id === selectedId)) {
      if (visible.length > 0) setSelectedId(visible[0]!.resident_id);
    }
  }, [visible, selectedId]);

  const send = useCallback(
    async (item: DriftingBoardItem, payload: Record<string, unknown>): Promise<boolean> => {
      setSaving(true);
      setActionError(null);
      try {
        const res = await fetch(`/api/v2/drifting/${encodeURIComponent(item.resident_id)}`, {
          method: "PATCH",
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
        const out = (body ?? {}) as { drifting_board?: DriftingBoard | null; item?: DriftingBoardItem | null };
        if (out.drifting_board) {
          const nextBoard = out.drifting_board;
          setLocalBoard(nextBoard);
          const nextItem =
            out.item ?? nextBoard.items.find((i) => i.resident_id === item.resident_id) ?? null;
          if (nextItem) {
            setSelectedId(nextItem.resident_id);
            // If the current filter no longer includes them, show All so they stay selected.
            if (!matchesFilter(nextItem, filter)) setFilter("all");
          }
        }
        return true;
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "That did not work. Try again shortly.");
        return false;
      } finally {
        setSaving(false);
      }
    },
    [filter],
  );

  const onSelect = (residentId: string) => {
    setSelectedId(residentId);
    setActionError(null);
  };
  const onWatch = () => {
    if (selected) void send(selected, { op: "watch" });
  };
  const onCheckedIn = (note: string) => {
    if (!selected) return;
    const payload: Record<string, unknown> = { op: "checked_in" };
    if (note) payload.note = note;
    void send(selected, payload);
  };
  const onDismiss = (note: string) => {
    if (!selected) return;
    const payload: Record<string, unknown> = { op: "dismiss" };
    if (note) payload.note = note;
    void send(selected, payload);
  };
  const onReopen = () => {
    if (selected) void send(selected, { op: "reopen" });
  };

  if (!localBoard || items.length === 0) {
    return (
      <div className="vd-db" data-testid="vd-db">
        <section className="vd-db-empty" data-testid="vd-db-empty">
          <p className="vd-eyebrow">Talk time, gently</p>
          <h2 className="vd-db-empty-title">
            {localBoard ? "Nobody is drifting from their usual this week." : "Drifting appears with the community dataset."}
          </h2>
          <p className="vd-db-empty-sub">
            {localBoard
              ? "Every resident is close to their own usual week of talk time. When someone moves away from their usual, they appear here with their weeks side by side."
              : "Switch to the community dataset to see residents whose talk time moved away from their own usual week — and record what the community did about it."}
          </p>
        </section>
      </div>
    );
  }

  return (
    <div className="vd-db" data-testid="vd-db">
      <SummaryStrip summary={localBoard.summary} />
      <div className="vd-db-body">
        <aside className="vd-db-rail" data-testid="vd-db-rail" aria-label="Drifting residents">
          <div className="vd-db-rail-head">
            <span className="vd-db-rail-title">Drifting</span>
            <span className="vd-db-rail-count" data-testid="vd-db-rail-count">
              {visible.length} of {items.length}
            </span>
          </div>
          <label className="vd-db-search">
            <Search aria-hidden="true" size={14} strokeWidth={2.1} />
            <span className="sr-only">Search residents</span>
            <input
              type="search"
              value={query}
              placeholder="Find a resident or room"
              data-testid="vd-db-search"
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="vd-db-pills" role="group" aria-label="Filter drifting residents">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                className={cn("vd-db-pill", filter === f.key && "is-on")}
                aria-pressed={filter === f.key}
                data-testid={`vd-db-filter-${f.key}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
          <div className="vd-db-rail-scroll" data-testid="vd-db-rail-scroll">
            {visible.length === 0 ? (
              <p className="vd-db-rail-empty" data-testid="vd-db-rail-empty">
                No residents match.
              </p>
            ) : (
              visible.map((i) => (
                <RailRow key={i.resident_id} item={i} active={selected?.resident_id === i.resident_id} onSelect={onSelect} />
              ))
            )}
          </div>
        </aside>

        <main className="vd-db-main" data-testid="vd-db-main">
          {selected ? (
            <DriftingWorkspace
              item={selected}
              saving={saving}
              error={actionError}
              onWatch={onWatch}
              onCheckedIn={onCheckedIn}
              onDismiss={onDismiss}
              onReopen={onReopen}
              onDismissError={() => setActionError(null)}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}
