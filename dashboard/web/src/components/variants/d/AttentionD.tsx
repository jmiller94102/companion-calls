import { Check, Loader, PhoneCall } from "lucide-react";
import { useState } from "react";
import { SlideIn } from "@/components/motion/Motion";
import type { AttentionCounts, AttentionItem } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ACTION_LABEL, actionKind, confirmationFor, isUrgentItem, pillCounts, pillLabel } from "./model";

function place(item: AttentionItem): string {
  const floor = item.floor_label?.trim() || (typeof item.floor === "number" ? `Floor ${item.floor}` : "");
  return [item.room, floor].filter(Boolean).join(" · ");
}

/**
 * "Needs attention today": a highlighted, single-column list from the API's `attention` array
 * (urgent first). Each resident carries a 1–3 word reason pill and an action button.
 * "Call again" starts the demo call (the page opens the CallToast and shows a loading state
 * while the POST is in flight); "Check in" and "Tell care team" keep their quiet inline
 * confirmation in local state.
 */
export function AttentionD({
  items,
  counts,
  onCallAgain,
  callingId = null,
  callActive = false,
  callError = null,
}: {
  items: AttentionItem[] | undefined;
  counts: AttentionCounts | null | undefined;
  /** Start the demo call for this resident (POST /api/v2/demo/call). */
  onCallAgain?: (item: AttentionItem) => void;
  /** Resident whose call POST is in flight. */
  callingId?: string | null;
  /** A call is already running: other "Call again" buttons wait. */
  callActive?: boolean;
  /** Quiet inline error when the call POST failed. */
  callError?: string | null;
}) {
  const [done, setDone] = useState<Record<string, string>>({});
  const summary = pillCounts(counts);
  const list = items ?? [];

  return (
    <section className="vd-attention" aria-labelledby="vd-attention-title" data-testid="vd-attention">
      <div className="vd-att-head">
        <h3 id="vd-attention-title" className="vd-att-title">
          Needs attention today
        </h3>
        <span className="vd-att-total" data-testid="vd-att-total">
          {items === undefined ? "" : `${list.length} ${list.length === 1 ? "person" : "people"}`}
        </span>
      </div>

      <p className="vd-att-note" data-testid="vd-att-note">
        Not reached today, or an open alert or flag — one row per resident, most urgent first. Everyone else is
        doing fine.
      </p>

      {summary.length > 0 ? (
        <ul className="vd-att-counts" aria-label="Reasons, counted" data-testid="vd-att-counts">
          {summary.map((s) => (
            <li key={s.pill} className={cn("vd-att-count", s.pill === "not_reached" && "vd-att-count--urgent")}>
              <span aria-hidden="true" className={cn("vd-att-count-dot", s.pill === "not_reached" && "is-urgent")} />
              {s.label} <b>{s.count}</b>
            </li>
          ))}
          {counts && typeof counts.doing_fine === "number" && counts.doing_fine > 0 ? (
            <li className="vd-att-count vd-att-count--fine">Doing fine {counts.doing_fine}</li>
          ) : null}
        </ul>
      ) : null}

      {callError ? (
        <p className="vd-call-error vd-att-error" role="alert" data-testid="vd-att-call-error">
          {callError}
        </p>
      ) : null}

      {items === undefined ? (
        <p className="vd-rail-empty" data-testid="vd-att-empty">
          The list of who needs a look is not available from the API yet.
        </p>
      ) : list.length === 0 ? (
        <p className="vd-rail-empty" data-testid="vd-att-empty">
          No one needs a look right now.
        </p>
      ) : (
        <div className="vd-scroll vd-att-scroll">
          <ul className="vd-att-list" aria-label="Residents who need a look today">
            {list.map((item, i) => {
              const urgent = isUrgentItem(item);
              const kind = actionKind(item);
              const confirm = done[item.resident_id];
              const calling = callingId === item.resident_id;
              const callBusy = calling || callActive;
              return (
                <li
                  key={item.resident_id}
                  data-testid="vd-att-row"
                  data-pill={item.pill}
                  className={cn("vd-att", urgent && "vd-att--urgent")}
                >
                  <div className="vd-att-line1">
                    <span className="vd-att-rank" aria-hidden="true">
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span className="vd-att-name">{item.name}</span>
                    <span className="vd-att-place">{place(item)}</span>
                    <span className={cn("vd-pill", urgent ? "vd-pill--urgent" : "vd-pill--calm")} data-testid="vd-pill">
                      {!urgent ? <span aria-hidden="true" className="vd-pill-dot" /> : null}
                      {pillLabel(item)}
                    </span>
                  </div>
                  <div className="vd-att-line2">
                    <span className="vd-att-detail">{item.detail}</span>
                    {kind === "call_again" ? (
                      <button
                        type="button"
                        className="vd-action vd-action--primary"
                        data-testid="vd-action"
                        data-calling={calling ? "true" : undefined}
                        aria-busy={calling || undefined}
                        disabled={callBusy}
                        onClick={() => onCallAgain?.(item)}
                      >
                        {calling ? (
                          <Loader aria-hidden="true" className="vd-action-spin" size={12} strokeWidth={2.5} />
                        ) : (
                          <PhoneCall aria-hidden="true" size={12} strokeWidth={2.5} />
                        )}
                        {calling ? "Calling…" : ACTION_LABEL[kind]}
                      </button>
                    ) : confirm ? (
                      <SlideIn
                        as="span"
                        className="vd-confirm"
                        role="status"
                        data-testid="vd-confirm"
                        title="Demo action — nothing was sent to anyone."
                      >
                        <Check aria-hidden="true" size={12} strokeWidth={2.5} />
                        {confirm}
                        <span className="vd-confirm-tag">demo</span>
                      </SlideIn>
                    ) : (
                      <button
                        type="button"
                        className="vd-action vd-action--quiet"
                        data-testid="vd-action"
                        onClick={() => setDone((prev) => ({ ...prev, [item.resident_id]: confirmationFor(kind) }))}
                      >
                        {ACTION_LABEL[kind]}
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          <div aria-hidden="true" className="vd-fade vd-fade--wash" />
        </div>
      )}
    </section>
  );
}
