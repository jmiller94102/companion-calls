import { Clock, PhoneCall, Users } from "lucide-react";
import { CountUp, Rise } from "@/components/motion/Motion";
import { fmtInt, fmtNum, fmtPct, isNum } from "@/lib/format";
import type { NoiBlock } from "@/lib/types";
import { EmptyLineD, PanelCardD } from "./PanelCardD";

/**
 * "The case for keeping the companion" (NOI): three big stat blocks side by side — staff
 * hours saved this week, residents kept this quarter (both marked as estimates with their
 * basis string) and the engagement rate measured from call records. Compact summary; the
 * full value strip above stays the headline.
 */
export function NoiD({ noi, index, reduced }: { noi: NoiBlock | null | undefined; index: number; reduced: boolean }) {
  const picked =
    noi && isNum(noi.engagement_rate) && isNum(noi.residents_total)
      ? Math.round(noi.engagement_rate * noi.residents_total)
      : null;

  return (
    <PanelCardD
      id="vd-noi"
      eyebrow="NOI · what the community gets back"
      title="The case for keeping the companion"
      index={index}
      reduced={reduced}
      compact
      testId="vd-card-noi"
    >
      {!noi ? (
        <EmptyLineD testId="vd-noi-empty">No NOI summary is available from the API yet.</EmptyLineD>
      ) : (
        <>
          <div className="vd-noi-grid" data-testid="vd-noi-grid">
            <Rise as="article" index={0} className="vd-noi-stat" data-testid="vd-noi-hours">
              <p className="vd-noi-label">
                <Clock aria-hidden="true" size={13} strokeWidth={2.25} />
                Staff time
              </p>
              <p className="vd-noi-big">
                <span className="vd-noi-num">
                  ≈ <CountUp value={noi.staff_hours_saved_week} format={(n) => fmtNum(n, 1)} delay={140} />
                </span>
                <span className="vd-noi-unit">staff hours saved this week</span>
                <span className="vd-estimate-chip">estimate</span>
              </p>
              {noi.staff_hours_saved_basis ? (
                <p className="vd-noi-basis" data-testid="vd-noi-hours-basis">
                  {noi.staff_hours_saved_basis}
                </p>
              ) : null}
            </Rise>

            <Rise as="article" index={1} className="vd-noi-stat" data-testid="vd-noi-kept">
              <p className="vd-noi-label">
                <Users aria-hidden="true" size={13} strokeWidth={2.25} />
                Staying power
              </p>
              <p className="vd-noi-big">
                <span className="vd-noi-num">
                  <CountUp value={noi.residents_kept} format={fmtInt} delay={180} />
                </span>
                <span className="vd-noi-unit">residents kept this quarter</span>
                <span className="vd-estimate-chip">estimate</span>
              </p>
              {noi.residents_kept_basis ? (
                <p className="vd-noi-basis" data-testid="vd-noi-kept-basis">
                  {noi.residents_kept_basis}
                </p>
              ) : null}
            </Rise>

            <Rise as="article" index={2} className="vd-noi-stat" data-testid="vd-noi-engagement">
              <p className="vd-noi-label">
                <PhoneCall aria-hidden="true" size={13} strokeWidth={2.25} />
                Measured from call records
              </p>
              <p className="vd-noi-big">
                <span className="vd-noi-num">
                  <CountUp value={noi.engagement_rate} format={(n) => fmtPct(n, 0)} delay={220} />
                </span>
                <span className="vd-noi-unit">engagement rate</span>
              </p>
              <p className="vd-noi-sub" data-testid="vd-noi-engagement-sub">
                {picked != null ? `${fmtInt(picked)} of ${fmtInt(noi.residents_total)} residents picked up a call` : "Pickup not yet computed"}
                {isNum(noi.checkin_yes_rate) ? ` · check-in yes ${fmtPct(noi.checkin_yes_rate, 0)}` : ""}
              </p>
              {isNum(noi.minutes_in_conversation) || isNum(noi.calls_completed_week) ? (
                <p className="vd-noi-basis" data-testid="vd-noi-volume">
                  {fmtInt(noi.minutes_in_conversation)} minutes in conversation · {fmtInt(noi.calls_completed_week)} completed calls this week
                </p>
              ) : null}
            </Rise>
          </div>
          <p className="vd-noi-footnote" data-testid="vd-noi-footnote">
            Hours saved and residents kept are estimates; engagement rate is measured from call records.
          </p>
        </>
      )}
    </PanelCardD>
  );
}
