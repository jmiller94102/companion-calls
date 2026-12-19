import { ArrowRight, BellRing, Check, ChevronDown, Copy, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CountUp, Fade } from "@/components/motion/Motion";
import { fmtDate } from "@/lib/format";
import type { AlertsBoard, AlertsBoardItem, AlertsBoardSummary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { clockTime } from "./PanelCardD";

/* ---------------------------------------------------------------------------
 * Alerts — the "Alerts desk" (redesign/06-alerts-drifting-desk.md §1).
 *
 * The unit is one alert (a cohort_exceptions row), not a list row. The rail keeps every
 * alert of the day visible with its urgency and status; the workspace reads one alert top
 * to bottom — what the companion noticed → a suggested opener → what happened next — and
 * the action (Acknowledge, Close with a note, Reopen) happens on this page. Counts are
 * plain code over GET /api/v2/alerts-board; nothing is invented.
 * ------------------------------------------------------------------------- */

const HANDLERS = ["Care team", "Wellness director", "Activity coordinator"] as const;
const NOTE_MAX = 300;

type Filter = "all" | "needs" | "ack" | "closed" | "urgent" | "soft";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "needs", label: "Needs a person" },
  { key: "ack", label: "Acknowledged" },
  { key: "closed", label: "Closed" },
  { key: "urgent", label: "Urgent" },
  { key: "soft", label: "Soft" },
];

function statusOf(item: AlertsBoardItem): "open" | "acknowledged" | "closed" {
  const s = (item.status ?? "").toLowerCase();
  if (s === "closed") return "closed";
  if (s === "acknowledged") return "acknowledged";
  return "open";
}

const STATUS_WORD: Record<string, string> = { open: "Open", acknowledged: "Acknowledged", closed: "Closed" };

function statusChipClass(item: AlertsBoardItem): string {
  const st = statusOf(item);
  if (st === "closed") return "vd-status-chip--good";
  if (st === "acknowledged") return "vd-ab-chip--ack";
  return item.urgent ? "vd-status-chip--urgent" : "vd-status-chip--drift";
}

/** The person who handles an alert: the alert's owner when it is one of the three teams. */
function handlerFor(item: AlertsBoardItem): string {
  return item.owner && (HANDLERS as readonly string[]).includes(item.owner) ? item.owner : "Care team";
}

function placeText(item: { room?: string | null; floor?: number | null; floor_label?: string | null }): string {
  const floor = item.floor_label?.trim() || (typeof item.floor === "number" ? `Floor ${item.floor}` : "");
  return [item.room, floor].filter(Boolean).join(" · ");
}

function whenText(item: AlertsBoardItem): string {
  if (item.urgent && item.paged_at) {
    const t = clockTime(item.paged_at);
    if (t) return `Paged ${t}`;
  }
  return item.raised_at ? `Raised ${fmtDate(item.raised_at)}` : "";
}

function matchesFilter(item: AlertsBoardItem, filter: Filter): boolean {
  const st = statusOf(item);
  switch (filter) {
    case "needs":
      return st === "open";
    case "ack":
      return st === "acknowledged";
    case "closed":
      return st === "closed";
    case "urgent":
      return item.urgent && st !== "closed";
    case "soft":
      return !item.urgent && st !== "closed";
    default:
      return true;
  }
}

function matchesQuery(item: AlertsBoardItem, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return (
    item.name.toLowerCase().includes(q) ||
    item.title.toLowerCase().includes(q) ||
    (item.room ?? "").toLowerCase().includes(q) ||
    (item.kind_label ?? "").toLowerCase().includes(q)
  );
}

/* ---------- summary strip ---------- */

function SummaryStrip({ summary }: { summary: AlertsBoardSummary }) {
  const s = summary;
  const needs = s.needs_a_person > 0;
  const urgentTint = needs && s.first_open_urgent;
  return (
    <section className="vd-ab-strip" data-testid="vd-ab-strip" aria-label="Alerts at a glance">
      <div
        className={cn("vd-ab-tile", urgentTint && "is-urgent")}
        data-testid="vd-ab-tile-needs"
        data-urgent={urgentTint ? "true" : "false"}
      >
        <span className="vd-ab-tile-label">
          {needs ? <span aria-hidden="true" className="vd-ab-dot" /> : null}
          Needs a person
        </span>
        <span className="vd-ab-tile-value">
          <CountUp value={s.needs_a_person} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-ab-tile-sub">
          {needs
            ? `${s.first_open_name ?? "Someone"} · ${s.first_open_title ?? "waiting for a person"}`
            : "Nobody is waiting for a person"}
        </span>
      </div>
      <div className="vd-ab-tile" data-testid="vd-ab-tile-urgent">
        <span className="vd-ab-tile-label">Urgent</span>
        <span className="vd-ab-tile-value">
          <CountUp value={s.urgent_open} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-ab-tile-sub">{s.urgent_open > 0 ? "open now — a person was paged" : "nothing urgent is open"}</span>
      </div>
      <div className="vd-ab-tile" data-testid="vd-ab-tile-ack">
        <span className="vd-ab-tile-label">Acknowledged</span>
        <span className="vd-ab-tile-value">
          <CountUp value={s.acknowledged} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-ab-tile-sub">{s.acknowledged > 0 ? "someone is on it" : "no one has picked one up yet"}</span>
      </div>
      <div className="vd-ab-tile" data-testid="vd-ab-tile-closed">
        <span className="vd-ab-tile-label">Closed</span>
        <span className="vd-ab-tile-value">
          <CountUp value={s.closed} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-ab-tile-sub">closed by a person</span>
      </div>
    </section>
  );
}

/* ---------- rail row ---------- */

function RailRow({ item, active, onSelect }: { item: AlertsBoardItem; active: boolean; onSelect: (id: string) => void }) {
  const st = statusOf(item);
  return (
    <button
      type="button"
      className={cn("vd-ab-row", active && "is-active", item.urgent && "is-urgent", st === "closed" && "is-closed")}
      aria-pressed={active}
      data-testid="vd-ab-rail-row"
      data-id={item.id}
      data-urgent={item.urgent ? "true" : "false"}
      data-status={st}
      onClick={() => onSelect(item.id)}
    >
      <span className="vd-ab-row-top">
        <span className="vd-ab-row-title">
          {item.urgent ? <span aria-hidden="true" className="vd-ab-row-dot" /> : null}
          {item.title}
        </span>
        <span className={cn("vd-status-chip", statusChipClass(item))} data-testid="vd-ab-row-status">
          {STATUS_WORD[st]}
        </span>
      </span>
      <span className="vd-ab-row-meta">
        <span>
          {item.name}
          {placeText(item) ? ` · ${placeText(item)}` : ""}
        </span>
        <span className="vd-ab-row-when" data-testid="vd-ab-row-when">
          {whenText(item)}
        </span>
      </span>
    </button>
  );
}

/* ---------- workspace ---------- */

type CopyState = "idle" | "copied" | "failed";

function AlertsWorkspace({
  item,
  saving,
  error,
  onAcknowledge,
  onClose,
  onReopen,
  onDismissError,
}: {
  item: AlertsBoardItem;
  saving: boolean;
  error: string | null;
  onAcknowledge: (by: string) => void;
  onClose: (note: string, by: string) => void;
  onReopen: () => void;
  onDismissError: () => void;
}) {
  const st = statusOf(item);
  const [confirming, setConfirming] = useState(false);
  const [note, setNote] = useState("");
  const [by, setBy] = useState<string>(handlerFor(item));
  const [copy, setCopy] = useState<CopyState>("idle");

  // A different alert starts clean; a status change closes the confirm panel.
  useEffect(() => {
    setConfirming(false);
    setNote("");
    setBy(handlerFor(item));
    setCopy("idle");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.id]);
  useEffect(() => {
    if (st !== "open" && st !== "acknowledged") setConfirming(false);
  }, [st]);

  const trimmed = note.trim();
  const paged = item.urgent ? clockTime(item.paged_at) : null;

  const submitClose = (e: FormEvent) => {
    e.preventDefault();
    onClose(trimmed, by);
  };

  const copyOpener = async () => {
    if (!item.opener) return;
    try {
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(item.opener);
        setCopy("copied");
      } else {
        setCopy("failed");
      }
    } catch {
      setCopy("failed");
    }
  };

  return (
    <Fade
      key={item.id}
      className="vd-ab-ws"
      data-testid="vd-ab-workspace"
      data-id={item.id}
      data-urgent={item.urgent ? "true" : "false"}
      data-status={st}
    >
      <div className="vd-ab-ws-chips">
        <span
          className={cn("vd-status-chip", item.urgent ? "vd-status-chip--urgent" : "vd-status-chip--neutral")}
          data-testid="vd-ab-urgency"
        >
          {item.urgent ? "Urgent" : "Soft"}
        </span>
        <span className="vd-ab-kind" data-testid="vd-ab-kind">
          {item.kind_label}
        </span>
        <span className={cn("vd-status-chip", statusChipClass(item))} data-testid="vd-ab-status">
          {STATUS_WORD[st]}
        </span>
        <span className="vd-ab-when" data-testid="vd-ab-when">
          {whenText(item)}
        </span>
      </div>

      <h2 className="vd-ab-title" data-testid="vd-ab-title">
        {item.title}
      </h2>
      <p className="vd-ab-who">
        <span data-testid="vd-ab-resident">
          {item.name}
          {placeText(item) ? ` · ${placeText(item)}` : ""}
        </span>
        <Link to={`/everyone/${encodeURIComponent(item.resident_id)}`} className="vd-ab-link" data-testid="vd-ab-resident-link">
          Open resident <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
        </Link>
      </p>

      {item.urgent ? (
        <p className="vd-ab-paged" data-testid="vd-ab-paged">
          <BellRing aria-hidden="true" size={13} strokeWidth={2.25} />
          Already paged{paged ? ` · ${paged}` : ""}
        </p>
      ) : null}

      <section className="vd-ab-well" aria-label="What the companion noticed">
        <span className="vd-ab-well-label">What the companion noticed</span>
        {item.detail ? (
          <p className="vd-ab-detail" data-testid="vd-ab-detail">
            {item.detail}
          </p>
        ) : null}
        <dl className="vd-ab-facts">
          {item.tell ? (
            <div className="vd-ab-fact">
              <dt>Who to tell</dt>
              <dd data-testid="vd-ab-tell">{item.tell}</dd>
            </div>
          ) : null}
          {item.owner ? (
            <div className="vd-ab-fact">
              <dt>Owner</dt>
              <dd data-testid="vd-ab-owner">{item.owner}</dd>
            </div>
          ) : null}
          {item.next_step ? (
            <div className="vd-ab-fact vd-ab-fact--wide">
              <dt>Next step</dt>
              <dd data-testid="vd-ab-next">{item.next_step}</dd>
            </div>
          ) : null}
        </dl>
      </section>

      {item.opener ? (
        <section className="vd-ab-opener" aria-label="A suggested opener">
          <div className="vd-ab-opener-head">
            <span className="vd-ab-well-label">A suggested opener for staff</span>
            <button
              type="button"
              className={cn("vd-ab-copy", copy === "copied" && "is-copied")}
              data-testid="vd-ab-copy"
              onClick={() => void copyOpener()}
            >
              {copy === "copied" ? (
                <>
                  <Check aria-hidden="true" size={12} strokeWidth={2.75} />
                  Copied
                </>
              ) : (
                <>
                  <Copy aria-hidden="true" size={12} strokeWidth={2.25} />
                  {copy === "failed" ? "Could not copy" : "Copy opener"}
                </>
              )}
            </button>
          </div>
          <blockquote className="vd-ab-opener-quote" data-testid="vd-ab-opener">
            “{item.opener}”
          </blockquote>
        </section>
      ) : null}

      <section className="vd-ab-action" aria-label="What happened next">
        <div className="vd-ab-action-head">
          <h3 className="vd-ab-h3">What happened next</h3>
        </div>

        {st === "open" ? (
          <>
            <div className="vd-ab-actions">
              <button
                type="button"
                className="vd-ab-quiet-btn"
                data-testid="vd-ab-ack-btn"
                onClick={() => onAcknowledge(handlerFor(item))}
                disabled={saving || confirming}
              >
                {saving && !confirming ? "Saving…" : "Acknowledge"}
              </button>
              <button
                type="button"
                className="vd-ab-quiet-btn"
                data-testid="vd-ab-close-btn"
                aria-expanded={confirming}
                onClick={() => {
                  setNote("");
                  setConfirming((c) => !c);
                }}
                disabled={saving}
              >
                Close…
              </button>
            </div>
            {confirming ? (
              <form className="vd-ab-confirm" data-testid="vd-ab-confirm" onSubmit={submitClose} noValidate>
                <label className="vd-ab-field">
                  <span className="vd-ab-field-label">What was done? (optional)</span>
                  <textarea
                    className="vd-ab-textarea"
                    data-testid="vd-ab-close-note"
                    rows={3}
                    maxLength={NOTE_MAX}
                    value={note}
                    placeholder="e.g. Called the care team; they will visit this morning."
                    onChange={(e) => setNote(e.target.value)}
                    disabled={saving}
                  />
                </label>
                <div className="vd-ab-confirm-row">
                  <label className="vd-ab-by">
                    <span className="vd-ab-by-label">Handled by</span>
                    <span className="vd-ab-select-wrap">
                      <select
                        className="vd-ab-select"
                        data-testid="vd-ab-by"
                        value={by}
                        onChange={(e) => setBy(e.target.value)}
                        disabled={saving}
                      >
                        {HANDLERS.map((n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                      <ChevronDown aria-hidden="true" size={13} strokeWidth={2.25} />
                    </span>
                  </label>
                  <div className="vd-ab-confirm-btns">
                    <button
                      type="button"
                      className="vd-ab-quiet-btn"
                      data-testid="vd-ab-close-cancel"
                      onClick={() => {
                        setConfirming(false);
                        setNote("");
                      }}
                      disabled={saving}
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="vd-ab-btn vd-ab-btn--primary"
                      data-testid="vd-ab-close-submit"
                      disabled={saving}
                    >
                      {saving ? "Saving…" : "Close alert"}
                    </button>
                  </div>
                </div>
              </form>
            ) : null}
          </>
        ) : null}

        {st === "acknowledged" ? (
          <div className="vd-ab-well vd-ab-well--ack" data-testid="vd-ab-ack">
            <p className="vd-ab-action-note" data-testid="vd-ab-ack-meta">
              Acknowledged by {item.handled_by || "the team"}
              {item.acknowledged_at ? ` · ${fmtDate(item.acknowledged_at)}` : ""}
            </p>
            {confirming ? (
              <form className="vd-ab-confirm" data-testid="vd-ab-confirm" onSubmit={submitClose} noValidate>
                <label className="vd-ab-field">
                  <span className="vd-ab-field-label">What was done? (optional)</span>
                  <textarea
                    className="vd-ab-textarea"
                    data-testid="vd-ab-close-note"
                    rows={3}
                    maxLength={NOTE_MAX}
                    value={note}
                    placeholder="e.g. Called the care team; they will visit this morning."
                    onChange={(e) => setNote(e.target.value)}
                    disabled={saving}
                  />
                </label>
                <div className="vd-ab-confirm-row">
                  <label className="vd-ab-by">
                    <span className="vd-ab-by-label">Handled by</span>
                    <span className="vd-ab-select-wrap">
                      <select
                        className="vd-ab-select"
                        data-testid="vd-ab-by"
                        value={by}
                        onChange={(e) => setBy(e.target.value)}
                        disabled={saving}
                      >
                        {HANDLERS.map((n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                      <ChevronDown aria-hidden="true" size={13} strokeWidth={2.25} />
                    </span>
                  </label>
                  <div className="vd-ab-confirm-btns">
                    <button
                      type="button"
                      className="vd-ab-quiet-btn"
                      data-testid="vd-ab-close-cancel"
                      onClick={() => {
                        setConfirming(false);
                        setNote("");
                      }}
                      disabled={saving}
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="vd-ab-btn vd-ab-btn--primary"
                      data-testid="vd-ab-close-submit"
                      disabled={saving}
                    >
                      {saving ? "Saving…" : "Close alert"}
                    </button>
                  </div>
                </div>
              </form>
            ) : (
              <div className="vd-ab-ack-foot">
                <button
                  type="button"
                  className="vd-ab-quiet-btn"
                  data-testid="vd-ab-close-btn"
                  aria-expanded={false}
                  onClick={() => {
                    setNote("");
                    setConfirming(true);
                  }}
                  disabled={saving}
                >
                  Close…
                </button>
                <button
                  type="button"
                  className="vd-ab-quiet-btn"
                  data-testid="vd-ab-reopen-btn"
                  onClick={onReopen}
                  disabled={saving}
                >
                  Reopen
                </button>
              </div>
            )}
          </div>
        ) : null}

        {st === "closed" ? (
          <div className="vd-ab-well vd-ab-closed" data-testid="vd-ab-closed">
            <p className="vd-ab-action-note" data-testid="vd-ab-closed-note">
              {item.outcome_note || "No note was left."}
            </p>
            <div className="vd-ab-ack-foot">
              <span className="vd-ab-action-meta" data-testid="vd-ab-closed-meta">
                Closed by {item.handled_by || "the team"}
                {item.closed_at ? ` · ${fmtDate(item.closed_at)}` : ""}
              </span>
              <button
                type="button"
                className="vd-ab-quiet-btn"
                data-testid="vd-ab-reopen-btn"
                onClick={onReopen}
                disabled={saving}
              >
                Reopen
              </button>
            </div>
          </div>
        ) : null}

        {error ? (
          <div className="vd-ab-error" role="alert" data-testid="vd-ab-action-error">
            <span>{error}</span>
            <button type="button" className="vd-ab-error-x" aria-label="Dismiss" onClick={onDismissError}>
              <RefreshCw aria-hidden="true" size={12} />
            </button>
          </div>
        ) : null}
      </section>
    </Fade>
  );
}

/* ---------- the desk ---------- */

export function AlertsD({ board }: { board: AlertsBoard | null }) {
  const [localBoard, setLocalBoard] = useState<AlertsBoard | null>(board);
  useEffect(() => {
    setLocalBoard(board);
  }, [board]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const items = useMemo(() => localBoard?.items ?? [], [localBoard]);
  const selected = useMemo(() => items.find((i) => i.id === selectedId) ?? items[0] ?? null, [items, selectedId]);
  const visible = useMemo(
    () => items.filter((i) => matchesFilter(i, filter) && matchesQuery(i, query)),
    [items, filter, query],
  );

  // When a filter or search hides the selected alert, land on the first visible one.
  useEffect(() => {
    if (!selectedId || !visible.some((i) => i.id === selectedId)) {
      if (visible.length > 0) setSelectedId(visible[0]!.id);
    }
  }, [visible, selectedId]);

  const send = useCallback(async (item: AlertsBoardItem, payload: Record<string, unknown>): Promise<boolean> => {
    setSaving(true);
    setActionError(null);
    try {
      const res = await fetch(`/api/v2/alerts/${encodeURIComponent(item.id)}`, {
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
      const out = (body ?? {}) as { alerts_board?: AlertsBoard | null; item?: AlertsBoardItem | null };
      if (out.alerts_board) setLocalBoard(out.alerts_board);
      // A derived alert's id becomes a real uuid once acted on: keep it selected.
      if (out.item?.id) setSelectedId(out.item.id);
      return true;
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "That did not work. Try again shortly.");
      return false;
    } finally {
      setSaving(false);
    }
  }, []);

  const onSelect = (id: string) => {
    setSelectedId(id);
    setActionError(null);
  };
  const onAcknowledge = (by: string) => {
    if (!selected) return;
    void send(selected, { op: "acknowledge", by });
  };
  const onClose = (note: string, by: string) => {
    if (!selected) return;
    const payload: Record<string, unknown> = { op: "close", by };
    if (note) payload.note = note;
    void send(selected, payload);
  };
  const onReopen = () => {
    if (!selected) return;
    void send(selected, { op: "reopen" });
  };

  /* no board: fake mode with no cohort overlay, or a board that has no alerts */
  if (!localBoard || items.length === 0) {
    return (
      <div className="vd-ab" data-testid="vd-ab">
        <section className="vd-ab-empty" data-testid="vd-ab-empty">
          <p className="vd-eyebrow">Raised by the companion</p>
          <h2 className="vd-ab-empty-title">No alerts right now.</h2>
          <p className="vd-ab-empty-sub">
            {localBoard
              ? "Nobody needs a person for an alert. When the companion raises one, it appears here with a suggested opener and room to record what happened next."
              : "Alerts appear with the community dataset. Switch to the community dataset to triage alerts and record what happened next."}
          </p>
        </section>
      </div>
    );
  }

  return (
    <div className="vd-ab" data-testid="vd-ab">
      <SummaryStrip summary={localBoard.summary} />
      <div className="vd-ab-body">
        <aside className="vd-ab-rail" data-testid="vd-ab-rail" aria-label="Alerts">
          <div className="vd-ab-rail-head">
            <span className="vd-ab-rail-title">Alerts</span>
            <span className="vd-ab-rail-count" data-testid="vd-ab-rail-count">
              {visible.length} of {items.length}
            </span>
          </div>
          <label className="vd-ab-search">
            <Search aria-hidden="true" size={14} strokeWidth={2.1} />
            <span className="sr-only">Search alerts</span>
            <input
              type="search"
              value={query}
              placeholder="Find a resident or alert"
              data-testid="vd-ab-search"
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="vd-ab-pills" role="group" aria-label="Filter alerts">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                className={cn("vd-ab-pill", filter === f.key && "is-on")}
                aria-pressed={filter === f.key}
                data-testid={`vd-ab-filter-${f.key}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
          <div className="vd-ab-rail-scroll" data-testid="vd-ab-rail-scroll">
            {visible.length === 0 ? (
              <p className="vd-ab-rail-empty" data-testid="vd-ab-rail-empty">
                No alerts match.
              </p>
            ) : (
              visible.map((i) => <RailRow key={i.id} item={i} active={selected?.id === i.id} onSelect={onSelect} />)
            )}
          </div>
        </aside>

        <main className="vd-ab-main" data-testid="vd-ab-main">
          {selected ? (
            <AlertsWorkspace
              item={selected}
              saving={saving}
              error={actionError}
              onAcknowledge={onAcknowledge}
              onClose={onClose}
              onReopen={onReopen}
              onDismissError={() => setActionError(null)}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}
