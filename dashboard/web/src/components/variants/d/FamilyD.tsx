import { ArrowRight, Check, ChevronDown, Lock, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CountUp, Fade } from "@/components/motion/Motion";
import { firstName } from "@/lib/demoCall";
import { fmtDate } from "@/lib/format";
import type { FamilyBoard, FamilyBoardItem } from "@/lib/types";
import { cn } from "@/lib/utils";

/* ---------------------------------------------------------------------------
 * Family — the "Family desk" (redesign/05-pulse-family-desk.md §2).
 *
 * The unit is one resident's weekly family note (all 100 residents, not only the featured
 * rows). The rail keeps the week visible grouped Quiet drafts / Held / Sent with search,
 * status and floor filters; the workspace shows the note exactly as the family will read
 * it, and the person's decision happens here: Send to family (inline confirm), Hold (inline
 * confirm, reversible via Restore draft) or nothing — a sent note cannot be unsent.
 *
 * HARD RULE: a held row (or any row without a note) never renders a note, whatever the data.
 * ------------------------------------------------------------------------- */

type StatusFilter = "all" | "draft" | "held" | "sent";
type GroupKey = "draft" | "held" | "sent";
type Confirm = null | "send" | "hold";

const FILTERS: { key: StatusFilter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "draft", label: "Quiet drafts" },
  { key: "held", label: "Held" },
  { key: "sent", label: "Sent" },
];

const GROUPS: { key: GroupKey; label: string }[] = [
  { key: "draft", label: "Quiet drafts" },
  { key: "held", label: "Held" },
  { key: "sent", label: "Sent" },
];

const STATUS_LABEL: Record<string, string> = { draft: "Quiet draft", held: "Held", sent: "Sent" };
const MODE_LABEL: Record<string, string> = { quiet: "Quiet", hold: "Hold", normal: "Normal" };
const STATUS_CHIP: Record<string, string> = {
  draft: "vd-status-chip--draft",
  held: "vd-status-chip--held",
  sent: "vd-status-chip--sent",
};

function placeText(room: string | null | undefined, floorLabel: string | null | undefined): string {
  return [room, floorLabel].filter(Boolean).join(" · ");
}

/** A row is held when the API says so, or when either field says hold — never trust a note on it. */
function isHeldRow(item: FamilyBoardItem): boolean {
  return item.held === true || item.status === "held" || item.share_mode === "hold";
}

/** The note is only ever readable for a non-held row that carries text. */
function readableNote(item: FamilyBoardItem): string | null {
  if (isHeldRow(item)) return null;
  const n = typeof item.note === "string" ? item.note.trim() : "";
  return n ? n : null;
}

function statusKey(item: FamilyBoardItem): GroupKey {
  if (isHeldRow(item)) return "held";
  return item.status === "sent" ? "sent" : "draft";
}

function weekLabel(start: string | null | undefined, end: string | null | undefined): string {
  if (!start || !end) return "This week";
  return `Week of ${fmtDate(start)} – ${fmtDate(end)}`;
}

function matchesQuery(item: FamilyBoardItem, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return (
    item.name.toLowerCase().includes(q) ||
    (item.room ?? "").toLowerCase().includes(q) ||
    (item.floor_label ?? "").toLowerCase().includes(q)
  );
}

/* ---------- summary strip (also the status filter) ---------- */

function SummaryStrip({
  board,
  filter,
  onFilter,
}: {
  board: FamilyBoard;
  filter: StatusFilter;
  onFilter: (f: StatusFilter) => void;
}) {
  const c = board.counts;
  const tiles: {
    key: StatusFilter;
    testId: string;
    label: string;
    value: number;
    sub: string;
    cls?: string;
  }[] = [
    { key: "sent", testId: "vd-fb-tile-sent", label: "Sent", value: c.sent, sub: "to families this week" },
    { key: "draft", testId: "vd-fb-tile-draft", label: "Quiet drafts", value: c.draft, sub: "waiting for a person" },
    { key: "held", testId: "vd-fb-tile-held", label: "Held", value: c.held, sub: "not shared" },
    { key: "all", testId: "vd-fb-tile-total", label: "Residents", value: board.total, sub: "one note each this week" },
  ];
  return (
    <section className="vd-fb-strip" data-testid="vd-fb-strip" aria-label="Family updates at a glance">
      {tiles.map((t) => {
        const active = filter === t.key;
        return (
          <button
            key={t.key}
            type="button"
            className={cn("vd-fb-tile", t.key === "draft" && "is-attention", active && t.key !== "all" && "is-on")}
            aria-pressed={active}
            data-testid={t.testId}
            onClick={() => onFilter(active && t.key !== "all" ? "all" : t.key)}
          >
            <span className="vd-fb-tile-label">{t.label}</span>
            <span className="vd-fb-tile-value">
              <CountUp value={t.value} format={(n) => String(Math.round(n))} />
            </span>
            <span className="vd-fb-tile-sub">{t.sub}</span>
          </button>
        );
      })}
    </section>
  );
}

/* ---------- rail ---------- */

function RailRow({ item, active, onSelect }: { item: FamilyBoardItem; active: boolean; onSelect: (id: string) => void }) {
  const key = statusKey(item);
  return (
    <button
      type="button"
      className={cn("vd-fb-row", active && "is-active")}
      aria-pressed={active}
      data-testid="vd-fb-rail-row"
      data-id={item.resident_id}
      data-status={key}
      onClick={() => onSelect(item.resident_id)}
    >
      <span className="vd-fb-row-main">
        <span className="vd-fb-row-name">{item.name}</span>
        <span className="vd-fb-row-place">{placeText(item.room, item.floor_label)}</span>
      </span>
      <span className={cn("vd-status-chip", STATUS_CHIP[key])} data-testid="vd-fb-row-chip">
        {STATUS_LABEL[key]}
      </span>
    </button>
  );
}

/* ---------- workspace ---------- */

function FamilyWorkspace({
  item,
  week,
  saving,
  error,
  confirm,
  onAsk,
  onCancel,
  onOp,
}: {
  item: FamilyBoardItem;
  week: string;
  saving: boolean;
  error: string | null;
  confirm: Confirm;
  onAsk: (c: Confirm) => void;
  onCancel: () => void;
  onOp: (op: "send" | "hold" | "restore") => void;
}) {
  const key = statusKey(item);
  const held = key === "held";
  const note = readableNote(item);
  const first = firstName(item.name) || "the resident";
  const where = placeText(item.room, item.floor_label);

  return (
    <Fade key={item.resident_id} className="vd-fb-ws" data-testid="vd-fb-workspace" data-id={item.resident_id} data-status={key}>
      <div className="vd-fb-ws-chips">
        <span className={cn("vd-status-chip", STATUS_CHIP[key])} data-testid="vd-fb-status">
          {STATUS_LABEL[key]}
        </span>
        <span className="vd-fb-mode" data-testid="vd-fb-mode">
          {MODE_LABEL[(item.share_mode ?? "").toLowerCase()] ?? item.share_mode} mode
        </span>
        <span className="vd-fb-week" data-testid="vd-fb-week">
          {week}
        </span>
      </div>
      <h2 className="vd-fb-title" data-testid="vd-fb-name">
        {item.name}
      </h2>
      {where ? (
        <p className="vd-fb-meta" data-testid="vd-fb-place">
          {where}
        </p>
      ) : null}

      <section className="vd-fb-well" aria-label="The note, as the family will read it">
        <span className="vd-fb-well-label">The note, as the family will read it</span>
        {held || note === null ? (
          <div className="vd-fb-held" data-testid="vd-fb-held">
            <p className="vd-fb-held-title">
              <Lock aria-hidden="true" size={14} strokeWidth={2.1} /> Held — not shared.
            </p>
            <p className="vd-fb-held-sub">Nothing goes to the family for this resident this week.</p>
          </div>
        ) : (
          <blockquote className="vd-fb-quote" data-testid="vd-fb-note">
            “{note}”
          </blockquote>
        )}
      </section>

      <p className="vd-fb-rule" data-testid="vd-fb-rule">
        Family notes carry moments, never findings. A quiet draft is only sent when a person releases it; a held note
        is not sent.
      </p>

      <div className="vd-fb-actions" data-testid="vd-fb-actions">
        {key === "draft" ? (
          confirm === "send" ? (
            <div className="vd-fb-confirm" data-testid="vd-fb-confirm-send" role="group" aria-label="Confirm sending">
              <p className="vd-fb-confirm-title">Send this moment to {first}'s family?</p>
              {note ? <p className="vd-fb-confirm-note">“{note}”</p> : null}
              <div className="vd-fb-confirm-row">
                <button
                  type="button"
                  className="vd-fb-btn vd-fb-btn--primary"
                  data-testid="vd-fb-confirm-send-ok"
                  disabled={saving}
                  onClick={() => onOp("send")}
                >
                  {saving ? "Sending…" : "Send"}
                </button>
                <button
                  type="button"
                  className="vd-fb-quiet-btn"
                  data-testid="vd-fb-confirm-send-cancel"
                  onClick={onCancel}
                  disabled={saving}
                >
                  Keep as draft
                </button>
              </div>
            </div>
          ) : confirm === "hold" ? (
            <div className="vd-fb-confirm" data-testid="vd-fb-confirm-hold" role="group" aria-label="Confirm holding">
              <p className="vd-fb-confirm-title">Hold this note? It will not be sent this week.</p>
              <p className="vd-fb-confirm-sub">You can restore it to a quiet draft later.</p>
              <div className="vd-fb-confirm-row">
                <button
                  type="button"
                  className="vd-fb-btn vd-fb-btn--primary"
                  data-testid="vd-fb-confirm-hold-ok"
                  disabled={saving}
                  onClick={() => onOp("hold")}
                >
                  {saving ? "Holding…" : "Hold"}
                </button>
                <button
                  type="button"
                  className="vd-fb-quiet-btn"
                  data-testid="vd-fb-confirm-hold-cancel"
                  onClick={onCancel}
                  disabled={saving}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <>
              <button
                type="button"
                className="vd-fb-btn vd-fb-btn--primary"
                data-testid="vd-fb-send-btn"
                onClick={() => onAsk("send")}
                disabled={saving || note === null}
              >
                Send to family
              </button>
              <button
                type="button"
                className="vd-fb-quiet-btn"
                data-testid="vd-fb-hold-btn"
                onClick={() => onAsk("hold")}
                disabled={saving}
              >
                Hold
              </button>
            </>
          )
        ) : key === "held" ? (
          item.can_restore ? (
            <>
              <span className="vd-fb-state-note" data-testid="vd-fb-held-note">
                Held — not shared. The draft is kept so you can bring it back.
              </span>
              <button
                type="button"
                className="vd-fb-quiet-btn"
                data-testid="vd-fb-restore-btn"
                onClick={() => onOp("restore")}
                disabled={saving}
              >
                {saving ? "Restoring…" : "Restore draft"}
              </button>
            </>
          ) : (
            <span className="vd-fb-state-note" data-testid="vd-fb-held-note">
              Held — not shared. Nothing goes to the family for this resident this week.
            </span>
          )
        ) : (
          <span className="vd-fb-state-note" data-testid="vd-fb-sent-note">
            <Check aria-hidden="true" size={14} strokeWidth={2.6} /> Sent to the family. A sent note cannot be
            unsent.
          </span>
        )}
      </div>

      {error ? (
        <p className="vd-fb-error" role="alert" data-testid="vd-fb-action-error">
          {error}
        </p>
      ) : null}

      <div className="vd-fb-foot">
        <Link to={`/everyone/${encodeURIComponent(item.resident_id)}`} className="vd-fb-link" data-testid="vd-fb-open-resident">
          Open {first}'s resident page <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
        </Link>
      </div>
    </Fade>
  );
}

/* ---------- the desk ---------- */

export function FamilyD({ board }: { board: FamilyBoard | null }) {
  const [localBoard, setLocalBoard] = useState<FamilyBoard | null>(board);
  useEffect(() => {
    setLocalBoard(board);
  }, [board]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [floor, setFloor] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [openGroups, setOpenGroups] = useState<Record<GroupKey, boolean>>({ draft: true, held: true, sent: true });
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const items = useMemo(() => localBoard?.items ?? [], [localBoard]);
  const floors = useMemo(() => {
    const set = new Set<number>();
    for (const i of items) if (typeof i.floor === "number") set.add(i.floor);
    return [...set].sort((a, b) => a - b);
  }, [items]);

  const visible = useMemo(
    () =>
      items.filter(
        (i) =>
          (filter === "all" || statusKey(i) === filter) &&
          (floor == null || i.floor === floor) &&
          matchesQuery(i, query),
      ),
    [items, filter, floor, query],
  );

  const selected = useMemo(
    () => items.find((i) => i.resident_id === selectedId) ?? visible[0] ?? items[0] ?? null,
    [items, visible, selectedId],
  );

  // When a filter hides the selected resident, land on the first visible one.
  useEffect(() => {
    if (!selectedId || !visible.some((i) => i.resident_id === selectedId)) {
      if (visible.length > 0) setSelectedId(visible[0]!.resident_id);
    }
  }, [visible, selectedId]);

  const onSelect = (id: string) => {
    setSelectedId(id);
    setConfirm(null);
    setActionError(null);
  };

  const onFilter = (f: StatusFilter) => {
    setFilter(f);
    setConfirm(null);
    setActionError(null);
  };

  const onOp = useCallback(
    async (item: FamilyBoardItem, op: "send" | "hold" | "restore") => {
      setSaving(true);
      setActionError(null);
      try {
        const res = await fetch(`/api/v2/family/${encodeURIComponent(item.resident_id)}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify({ op }),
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
        const out = (body ?? {}) as { family_board?: FamilyBoard | null };
        if (out.family_board) setLocalBoard(out.family_board);
        setConfirm(null);
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "That did not work. Try again shortly.");
      } finally {
        setSaving(false);
      }
    },
    [],
  );

  /* live mode / no cohort overlay: honest empty state */
  if (!localBoard) {
    return (
      <div className="vd-fb" data-testid="vd-fb">
        <section className="vd-fb-empty" data-testid="vd-fb-empty">
          <p className="vd-eyebrow">Family updates</p>
          <h2 className="vd-fb-empty-title">Family updates appear with the community dataset.</h2>
          <p className="vd-fb-empty-sub">
            This data mode has no community cohort yet, so there are no weekly family notes to review. Switch to the
            community dataset to read, send or hold notes.
          </p>
        </section>
      </div>
    );
  }

  const week = weekLabel(localBoard.week?.start, localBoard.week?.end);

  if (items.length === 0) {
    return (
      <div className="vd-fb" data-testid="vd-fb">
        <section className="vd-fb-empty" data-testid="vd-fb-empty">
          <p className="vd-eyebrow">Family updates</p>
          <h2 className="vd-fb-empty-title">No family updates this week.</h2>
          <p className="vd-fb-empty-sub">When a week's notes are ready, they appear here for review.</p>
        </section>
      </div>
    );
  }

  return (
    <div className="vd-fb" data-testid="vd-fb">
      <SummaryStrip board={localBoard} filter={filter} onFilter={onFilter} />
      <div className="vd-fb-body">
        <aside className="vd-fb-rail" data-testid="vd-fb-rail" aria-label="Residents">
          <div className="vd-fb-rail-head">
            <span className="vd-fb-rail-title">Residents</span>
            <span className="vd-fb-rail-count" data-testid="vd-fb-rail-count">
              {visible.length} of {items.length}
            </span>
          </div>
          <label className="vd-fb-search">
            <Search aria-hidden="true" size={14} strokeWidth={2.1} />
            <span className="sr-only">Search residents by name or room</span>
            <input
              type="search"
              value={query}
              placeholder="Find a resident"
              data-testid="vd-fb-search"
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="vd-fb-pills" role="group" aria-label="Filter by status">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                className={cn("vd-fb-pill", filter === f.key && "is-on")}
                aria-pressed={filter === f.key}
                data-testid={`vd-fb-filter-${f.key}`}
                onClick={() => onFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
          <div className="vd-fb-pills vd-fb-pills--floors" role="group" aria-label="Filter by floor">
            <button
              type="button"
              className={cn("vd-fb-pill", floor == null && "is-on")}
              aria-pressed={floor == null}
              data-testid="vd-fb-floor-all"
              onClick={() => setFloor(null)}
            >
              All floors
            </button>
            {floors.map((f) => (
              <button
                key={f}
                type="button"
                className={cn("vd-fb-pill", floor === f && "is-on")}
                aria-pressed={floor === f}
                data-testid={`vd-fb-floor-${f}`}
                onClick={() => setFloor(f)}
              >
                Floor {f}
              </button>
            ))}
          </div>
          <div className="vd-fb-rail-scroll" data-testid="vd-fb-rail-scroll">
            {visible.length === 0 ? (
              <p className="vd-fb-rail-empty" data-testid="vd-fb-rail-empty">
                No residents match.
              </p>
            ) : (
              GROUPS.map((g) => {
                const rows = visible.filter((i) => statusKey(i) === g.key);
                if (rows.length === 0) return null;
                const open = openGroups[g.key];
                return (
                  <div key={g.key} className="vd-fb-group" data-testid={`vd-fb-group-${g.key}`} data-group={g.key}>
                    <button
                      type="button"
                      className="vd-fb-group-toggle"
                      aria-expanded={open}
                      data-testid={`vd-fb-group-toggle-${g.key}`}
                      onClick={() => setOpenGroups((o) => ({ ...o, [g.key]: !o[g.key] }))}
                    >
                      <ChevronDown aria-hidden="true" size={13} strokeWidth={2.25} className={cn("vd-fb-chev", open && "is-open")} />
                      {g.label} <span>{rows.length}</span>
                    </button>
                    {open
                      ? rows.map((i) => (
                          <RailRow key={i.resident_id} item={i} active={selected?.resident_id === i.resident_id} onSelect={onSelect} />
                        ))
                      : null}
                  </div>
                );
              })
            )}
          </div>
        </aside>

        <main className="vd-fb-main" data-testid="vd-fb-main">
          {selected ? (
            <FamilyWorkspace
              item={selected}
              week={week}
              saving={saving}
              error={actionError}
              confirm={confirm}
              onAsk={(c) => {
                setActionError(null);
                setConfirm(c);
              }}
              onCancel={() => setConfirm(null)}
              onOp={(op) => void onOp(selected, op)}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}
