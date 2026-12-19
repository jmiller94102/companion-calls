import { ArrowRight, Check, ChevronDown, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { CountUp, Fade } from "@/components/motion/Motion";
import { useApi } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { PortfolioResponse, PulseBoard, PulseBoardItem, PulseBoardSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

/* ---------------------------------------------------------------------------
 * Pulse — the "Pulse desk" (redesign/05-pulse-family-desk.md §1).
 *
 * The unit is a feedback topic (meal, event or mission report), not a row in a list. The
 * rail keeps every topic of the week visible with its sentiment; the workspace reads one
 * topic top to bottom — what they said → themes → what we did about it — and the action
 * (write the note, Mark addressed, Reopen) happens on this page. Counts are plain code
 * over /api/v2/pulse-board; nothing is invented.
 * ------------------------------------------------------------------------- */

const ADDRESSED_BY = ["Activity coordinator", "Wellness director", "Care team"] as const;

type Filter = "all" | "needs" | "addressed" | "meals" | "events" | "reports";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "needs", label: "Needs a response" },
  { key: "addressed", label: "Addressed" },
  { key: "meals", label: "Meals" },
  { key: "events", label: "Events" },
  { key: "reports", label: "Mission feedback" },
];

const NOTE_MAX = 300;

function cap(s: string): string {
  return s ? s[0]!.toUpperCase() + s.slice(1) : s;
}

function typeLabel(type: string): string {
  const t = (type ?? "").toLowerCase();
  if (t === "event") return "Event";
  if (t === "meal") return "Meal";
  if (t === "report") return "Mission report";
  return type ? cap(type) : "Feedback";
}

function sentimentTone(sentiment: string): "positive" | "mixed" | "negative" {
  const s = (sentiment ?? "").toLowerCase();
  return s === "positive" ? "positive" : s === "mixed" ? "mixed" : "negative";
}

const SENTIMENT_WORD: Record<string, string> = { positive: "Positive", mixed: "Mixed", negative: "Negative" };

function sentimentClass(sentiment: string): string {
  const tone = sentimentTone(sentiment);
  if (tone === "positive") return "vd-status-chip--positive";
  if (tone === "mixed") return "vd-status-chip--mixed";
  return "vd-status-chip--negative";
}

function needsResponse(item: PulseBoardItem): boolean {
  const tone = sentimentTone(item.sentiment);
  return !item.addressed && (tone === "mixed" || tone === "negative");
}

function weekLabel(start: string | null | undefined, end: string | null | undefined): string {
  if (!start || !end) return "This week";
  return `${fmtDate(start)} – ${fmtDate(end)}`;
}

function plural(n: number, one: string, many: string): string {
  return n === 1 ? one : many;
}

function matchesFilter(item: PulseBoardItem, filter: Filter): boolean {
  switch (filter) {
    case "needs":
      return needsResponse(item);
    case "addressed":
      return item.addressed;
    case "meals":
      return item.type === "meal";
    case "events":
      return item.type === "event";
    case "reports":
      return item.type === "report";
    default:
      return true;
  }
}

function matchesQuery(item: PulseBoardItem, query: string): boolean {
  const q = query.trim().toLowerCase();
  if (!q) return true;
  return (
    item.title.toLowerCase().includes(q) ||
    (item.summary ?? "").toLowerCase().includes(q) ||
    typeLabel(item.type).toLowerCase().includes(q)
  );
}

/* ---------- summary strip ---------- */

function SummaryStrip({ summary }: { summary: PulseBoardSummary }) {
  const s = summary;
  const needs = s.needs_response > 0;
  return (
    <section className="vd-pb-strip" data-testid="vd-pb-strip" aria-label="Community pulse at a glance">
      <div className="vd-pb-tile" data-testid="vd-pb-tile-topics">
        <span className="vd-pb-tile-label">Topics this week</span>
        <span className="vd-pb-tile-value">
          <CountUp value={s.topics} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-pb-tile-sub">meals, events and mission feedback</span>
      </div>
      <div className="vd-pb-tile" data-testid="vd-pb-tile-responses">
        <span className="vd-pb-tile-label">Residents gave feedback</span>
        <span className="vd-pb-tile-value">
          <CountUp value={s.responses} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-pb-tile-sub">
          across {s.topics} {plural(s.topics, "topic", "topics")}
        </span>
      </div>
      <div className={cn("vd-pb-tile", needs && "is-urgent")} data-testid="vd-pb-tile-needs" data-urgent={needs ? "true" : "false"}>
        <span className="vd-pb-tile-label">
          {needs ? <span aria-hidden="true" className="vd-pb-dot" /> : null}
          Needs a response
        </span>
        <span className="vd-pb-tile-value">
          <CountUp value={s.needs_response} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-pb-tile-sub">
          {needs
            ? `${s.needs_response_title ?? "Mixed or negative feedback"} · ${s.needs_response} ${plural(s.needs_response, "topic", "topics")} waiting`
            : "Nothing is waiting for a response"}
        </span>
      </div>
      <div className="vd-pb-tile" data-testid="vd-pb-tile-addressed">
        <span className="vd-pb-tile-label">Addressed</span>
        <span className="vd-pb-tile-value">
          <CountUp value={s.addressed} format={(n) => String(Math.round(n))} />
        </span>
        <span className="vd-pb-tile-sub">
          of {s.topics} {plural(s.topics, "topic", "topics")} this week
        </span>
      </div>
    </section>
  );
}

/* ---------- rail row ---------- */

function RailRow({ item, active, onSelect }: { item: PulseBoardItem; active: boolean; onSelect: (id: string) => void }) {
  const tone = sentimentTone(item.sentiment);
  return (
    <button
      type="button"
      className={cn("vd-pb-row", active && "is-active", item.addressed && "is-addressed")}
      aria-pressed={active}
      data-testid="vd-pb-rail-row"
      data-id={item.id}
      data-type={item.type}
      data-sentiment={tone}
      onClick={() => onSelect(item.id)}
    >
      <span className="vd-pb-row-top">
        <span className="vd-pb-row-type" data-testid="vd-pb-row-type">
          {typeLabel(item.type)}
        </span>
        <span className={cn("vd-status-chip", sentimentClass(item.sentiment))} data-testid="vd-pb-row-sentiment">
          {SENTIMENT_WORD[tone]}
        </span>
      </span>
      <span className="vd-pb-row-title">{item.title}</span>
      <span className="vd-pb-row-meta">
        {item.responses} {plural(item.responses, "resident", "residents")}
        {item.addressed ? (
          <span className="vd-pb-row-done" data-testid="vd-pb-row-addressed">
            <Check aria-hidden="true" size={11} strokeWidth={2.75} />
            Addressed
          </span>
        ) : needsResponse(item) ? (
          <span className="vd-pb-row-needs">Needs a response</span>
        ) : null}
      </span>
    </button>
  );
}

/* ---------- workspace ---------- */

function PulseWorkspace({
  item,
  week,
  quoteNote,
  residentName,
  saving,
  error,
  onAddress,
  onReopen,
  onDismissError,
}: {
  item: PulseBoardItem;
  week: string;
  quoteNote: string;
  residentName: string | null;
  saving: boolean;
  error: string | null;
  onAddress: (note: string, by: string) => void;
  onReopen: () => void;
  onDismissError: () => void;
}) {
  const [note, setNote] = useState("");
  const [by, setBy] = useState<string>(ADDRESSED_BY[0]);
  const [touched, setTouched] = useState(false);

  // A different topic starts with a clean note field; once addressed the draft is cleared.
  useEffect(() => {
    setNote("");
    setTouched(false);
  }, [item.id]);
  useEffect(() => {
    if (item.addressed) {
      setNote("");
      setTouched(false);
    }
  }, [item.addressed]);

  const trimmed = note.trim();
  const tone = sentimentTone(item.sentiment);
  const isReport = item.type === "report";
  const attributionParts = isReport
    ? [
        residentName ?? "a resident",
        item.call_date ? `from their call on ${fmtDate(item.call_date)}` : null,
      ].filter(Boolean)
    : ["a resident said"];
  const attribution = attributionParts.join(" · ");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (!trimmed || trimmed.length > NOTE_MAX) return;
    onAddress(trimmed, by);
  };

  return (
    <Fade key={item.id} className="vd-pb-ws" data-testid="vd-pb-workspace" data-id={item.id} data-type={item.type}>
      <div className="vd-pb-ws-chips">
        <span className="vd-pb-type" data-testid="vd-pb-type">
          {typeLabel(item.type)}
        </span>
        <span className={cn("vd-status-chip", sentimentClass(item.sentiment))} data-testid="vd-pb-sentiment">
          {SENTIMENT_WORD[tone]}
        </span>
        <span className="vd-pb-week" data-testid="vd-pb-week">
          {week}
        </span>
      </div>
      <h2 className="vd-pb-title" data-testid="vd-pb-title">
        {item.title}
      </h2>
      <p className="vd-pb-meta" data-testid="vd-pb-responses">
        {item.responses} {plural(item.responses, "resident", "residents")} gave feedback
      </p>

      <section className="vd-pb-well" aria-label="What they said">
        <span className="vd-pb-well-label">What they said</span>
        {item.summary ? (
          <p className="vd-pb-summary" data-testid="vd-pb-summary">
            {item.summary}
          </p>
        ) : null}
        {item.quote ? (
          <figure className="vd-pb-quotefig">
            <blockquote className="vd-pb-quote" data-testid="vd-pb-quote">
              “{item.quote}”
            </blockquote>
            <figcaption className="vd-pb-quote-src" data-testid="vd-pb-quote-who">
              — {attribution}
            </figcaption>
          </figure>
        ) : null}
        {item.quote && quoteNote ? (
          <p className="vd-pb-quote-note" data-testid="vd-pb-quote-note">
            {quoteNote}
          </p>
        ) : null}
        {item.themes && item.themes.length > 0 ? (
          <div className="vd-pb-themes" data-testid="vd-pb-themes">
            {item.themes.map((t) => (
              <span key={t} className="vd-pb-theme">
                {t}
              </span>
            ))}
          </div>
        ) : null}
        {isReport ? (
          <div className="vd-pb-links">
            <Link to="/missions" className="vd-pb-link" data-testid="vd-pb-mission-link">
              Mission · {item.title} <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
            </Link>
            {item.resident_id ? (
              <Link
                to={`/everyone/${encodeURIComponent(item.resident_id)}`}
                className="vd-pb-link"
                data-testid="vd-pb-resident-link"
              >
                Open resident <ArrowRight aria-hidden="true" size={12} strokeWidth={2.25} />
              </Link>
            ) : null}
          </div>
        ) : null}
      </section>

      <section className="vd-pb-action" aria-label="What we did about it">
        <div className="vd-pb-action-head">
          <h3 className="vd-pb-h3">What we did about it</h3>
          {item.addressed ? (
            <span className="vd-status-chip vd-status-chip--good" data-testid="vd-pb-addressed-chip">
              <Check aria-hidden="true" size={11} strokeWidth={2.75} />
              Addressed
            </span>
          ) : null}
        </div>

        {item.addressed ? (
          <div className="vd-pb-addressed" data-testid="vd-pb-addressed">
            <p className="vd-pb-action-note" data-testid="vd-pb-action-note">
              {item.action_note || "Addressed."}
            </p>
            <div className="vd-pb-addressed-foot">
              <span className="vd-pb-action-meta" data-testid="vd-pb-action-meta">
                Addressed by {item.addressed_by || "the team"}
                {item.addressed_at ? ` · ${fmtDate(item.addressed_at)}` : ""}
              </span>
              <button
                type="button"
                className="vd-pb-quiet-btn"
                data-testid="vd-pb-reopen-btn"
                onClick={onReopen}
                disabled={saving}
              >
                Reopen
              </button>
            </div>
          </div>
        ) : (
          <form className="vd-pb-form" onSubmit={submit} noValidate>
            <label className="vd-pb-field">
              <span className="sr-only">What we did about it</span>
              <textarea
                className={cn("vd-pb-textarea", touched && !trimmed && "is-invalid")}
                data-testid="vd-pb-note"
                rows={3}
                maxLength={NOTE_MAX}
                value={note}
                placeholder="e.g. Asked the dining team to keep the barley soup on the list."
                aria-invalid={touched && !trimmed}
                aria-describedby="vd-pb-note-help"
                onChange={(e) => setNote(e.target.value)}
                onBlur={() => setTouched(true)}
                disabled={saving}
              />
            </label>
            {touched && !trimmed ? (
              <p className="vd-pb-field-error" role="alert" data-testid="vd-pb-note-error">
                Write a line about what was done first.
              </p>
            ) : null}
            <div className="vd-pb-form-row">
              <label className="vd-pb-by">
                <span className="vd-pb-by-label">Addressed by</span>
                <span className="vd-pb-select-wrap">
                  <select
                    className="vd-pb-select"
                    data-testid="vd-pb-by"
                    value={by}
                    onChange={(e) => setBy(e.target.value)}
                    disabled={saving}
                  >
                    {ADDRESSED_BY.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                  <ChevronDown aria-hidden="true" size={13} strokeWidth={2.25} />
                </span>
              </label>
              <button
                type="submit"
                className="vd-pb-btn vd-pb-btn--primary"
                data-testid="vd-pb-address-btn"
                disabled={saving || !trimmed}
              >
                {saving ? "Saving…" : "Mark addressed"}
              </button>
            </div>
            <p id="vd-pb-note-help" className="vd-pb-hint">
              Saved with this topic and shown here and on the summary strip.
            </p>
          </form>
        )}
        {error ? (
          <div className="vd-pb-error" role="alert" data-testid="vd-pb-action-error">
            <span>{error}</span>
            <button type="button" className="vd-pb-error-x" aria-label="Dismiss" onClick={onDismissError}>
              <RefreshCw aria-hidden="true" size={12} />
            </button>
          </div>
        ) : null}
      </section>
    </Fade>
  );
}

/* ---------- the desk ---------- */

export function PulseD({ board }: { board: PulseBoard | null }) {
  const [localBoard, setLocalBoard] = useState<PulseBoard | null>(board);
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
    () => items.find((i) => i.id === selectedId) ?? items[0] ?? null,
    [items, selectedId],
  );
  const visible = useMemo(
    () => items.filter((i) => matchesFilter(i, filter) && matchesQuery(i, query)),
    [items, filter, query],
  );

  // When a filter or search hides the selected topic, land on the first visible one.
  useEffect(() => {
    if (!selectedId || !visible.some((i) => i.id === selectedId)) {
      if (visible.length > 0) setSelectedId(visible[0]!.id);
    }
  }, [visible, selectedId]);

  // Report rows carry a resident_id but no name: the directory resolves it when one is shown.
  const hasReport = items.some((i) => i.type === "report" && i.resident_id);
  const dirApi = useApi<PortfolioResponse>(hasReport ? "/api/v2/portfolio" : null);
  const residentName = useMemo(() => {
    if (!selected?.resident_id || dirApi.state.status !== "ready") return null;
    const found = (dirApi.state.data.directory ?? []).find((d) => d.id === selected.resident_id);
    return found ? [found.name, found.room, found.floor_label].filter(Boolean).join(" · ") : null;
  }, [selected, dirApi.state]);

  const send = useCallback(
    async (item: PulseBoardItem, payload: Record<string, unknown>): Promise<boolean> => {
      setSaving(true);
      setActionError(null);
      try {
        const res = await fetch(`/api/v2/pulse/${encodeURIComponent(item.id)}`, {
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
        const out = (body ?? {}) as { pulse_board?: PulseBoard | null };
        if (out.pulse_board) setLocalBoard(out.pulse_board);
        return true;
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "That did not work. Try again shortly.");
        return false;
      } finally {
        setSaving(false);
      }
    },
    [],
  );

  const onSelect = (id: string) => {
    setSelectedId(id);
    setActionError(null);
  };

  const onAddress = (note: string, by: string) => {
    if (!selected) return;
    void send(selected, { op: "address", note, by });
  };
  const onReopen = () => {
    if (!selected) return;
    void send(selected, { op: "reopen" });
  };

  /* live mode / no cohort overlay: honest empty state */
  if (!localBoard) {
    return (
      <div className="vd-pb" data-testid="vd-pb">
        <section className="vd-pb-empty" data-testid="vd-pb-empty">
          <p className="vd-eyebrow">Resident feedback</p>
          <h2 className="vd-pb-empty-title">Community feedback appears with the community dataset.</h2>
          <p className="vd-pb-empty-sub">
            This data mode has no community cohort yet, so there is nothing residents have told their companion
            about events and meals to show. Switch to the community dataset to read and respond to feedback.
          </p>
        </section>
      </div>
    );
  }

  const week = weekLabel(localBoard.week?.start, localBoard.week?.end);

  if (items.length === 0) {
    return (
      <div className="vd-pb" data-testid="vd-pb">
        <section className="vd-pb-empty" data-testid="vd-pb-empty">
          <p className="vd-eyebrow">Resident feedback</p>
          <h2 className="vd-pb-empty-title">No feedback has been summarized yet.</h2>
          <p className="vd-pb-empty-sub">
            When residents tell their companion about an event or a meal, the summary appears here.
          </p>
        </section>
      </div>
    );
  }

  return (
    <div className="vd-pb" data-testid="vd-pb">
      <SummaryStrip summary={localBoard.summary} />
      <div className="vd-pb-body">
        <aside className="vd-pb-rail" data-testid="vd-pb-rail" aria-label="Feedback topics">
          <div className="vd-pb-rail-head">
            <span className="vd-pb-rail-title">Topics</span>
            <span className="vd-pb-rail-count" data-testid="vd-pb-rail-count">
              {visible.length} of {items.length}
            </span>
          </div>
          <label className="vd-pb-search">
            <Search aria-hidden="true" size={14} strokeWidth={2.1} />
            <span className="sr-only">Search feedback topics</span>
            <input
              type="search"
              value={query}
              placeholder="Find a topic"
              data-testid="vd-pb-search"
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
          <div className="vd-pb-pills" role="group" aria-label="Filter topics">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                className={cn("vd-pb-pill", filter === f.key && "is-on")}
                aria-pressed={filter === f.key}
                data-testid={`vd-pb-filter-${f.key}`}
                onClick={() => setFilter(f.key)}
              >
                {f.label}
              </button>
            ))}
          </div>
          <div className="vd-pb-rail-scroll" data-testid="vd-pb-rail-scroll">
            {visible.length === 0 ? (
              <p className="vd-pb-rail-empty" data-testid="vd-pb-rail-empty">
                No topics match.
              </p>
            ) : (
              visible.map((i) => (
                <RailRow key={i.id} item={i} active={selected?.id === i.id} onSelect={onSelect} />
              ))
            )}
          </div>
        </aside>

        <main className="vd-pb-main" data-testid="vd-pb-main">
          {selected ? (
            <PulseWorkspace
              item={selected}
              week={week}
              quoteNote={localBoard.quote_note}
              residentName={residentName}
              saving={saving}
              error={actionError}
              onAddress={onAddress}
              onReopen={onReopen}
              onDismissError={() => setActionError(null)}
            />
          ) : null}
        </main>
      </div>
    </div>
  );
}
