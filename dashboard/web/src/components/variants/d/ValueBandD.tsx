import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { fmtInt, fmtNum, fmtSigned, isNum } from "@/lib/format";
import { useCountUp } from "@/lib/motion";
import type { ValueBlock } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Slim one-line "Value this week" band for the Today overview (≈ 56–64px tall): minutes in
 * conversation (+ week-over-week), residents talked with, check-ins done today and estimated
 * staff hours saved — every number read from the API's `value` block — with an arrow link
 * to the full Value page. The minutes count up once (instant under reduced motion).
 */
export function ValueBandD({ value }: { value: ValueBlock | null | undefined }) {
  const minutes = value ? value.minutes_in_conversation : null;
  const ticked = useCountUp(minutes, 700, 0);
  const shownMinutes = minutes == null ? null : Math.round(ticked ?? minutes);

  if (!value) {
    return (
      <section className="vd-vband vd-vband--empty" aria-label="Value this week" data-testid="vd-value-band">
        <p className="vd-vband-empty" data-testid="vd-value-band-empty">
          No value summary yet — the weekly numbers appear once calls are recorded.
        </p>
        <Link to="/value" className="vd-vband-link" data-testid="vd-value-band-link">
          Value page
          <ArrowRight aria-hidden="true" size={14} strokeWidth={2.25} />
        </Link>
      </section>
    );
  }

  return (
    <section className="vd-vband" aria-label="Value this week" data-testid="vd-value-band">
      <p className="vd-vband-label">This week</p>
      <p className="vd-vband-line" data-testid="vd-value-band-line">
        <span className="vd-vband-item">
          <span className="vd-vband-num" data-testid="vd-value-band-minutes">
            {fmtInt(shownMinutes ?? value.minutes_in_conversation)}
          </span>{" "}
          min in conversation
          {isNum(value.wow_pct) ? (
            <>
              {" "}
              <span
                className={cn("vd-vband-delta", value.wow_pct < 0 && "is-down")}
                data-testid="vd-value-band-wow"
              >
                ({fmtSigned(value.wow_pct, 1, "%")})
              </span>
            </>
          ) : null}
        </span>
        <span aria-hidden="true" className="vd-vband-sep">
          ·
        </span>
        <span className="vd-vband-item" data-testid="vd-value-band-reach">
          {fmtInt(value.residents_talked)} of {fmtInt(value.residents_total)} talked
        </span>
        <span aria-hidden="true" className="vd-vband-sep">
          ·
        </span>
        <span className="vd-vband-item" data-testid="vd-value-band-checkins">
          <span className="vd-vband-num">{fmtInt(value.checkins_completed_today)}</span> check-ins today
        </span>
        {isNum(value.staff_hours_saved_week) ? (
          <>
            <span aria-hidden="true" className="vd-vband-sep">
              ·
            </span>
            <span className="vd-vband-item" data-testid="vd-value-band-hours">
              ≈ {fmtNum(value.staff_hours_saved_week, 1)} staff hours saved{" "}
              <span className="vd-vband-tag">estimate</span>
            </span>
          </>
        ) : null}
      </p>
      <Link to="/value" className="vd-vband-link" data-testid="vd-value-band-link">
        Value
        <ArrowRight aria-hidden="true" size={14} strokeWidth={2.25} />
      </Link>
    </section>
  );
}
