import { ChevronDown, Info } from "lucide-react";
import { useId, useState } from "react";
import { Collapse, CountUp, Rise } from "@/components/motion/Motion";
import { DASH, fmtDate, fmtInt, fmtNum, fmtPct, fmtSigned, isNum } from "@/lib/format";
import type { ValueBlock } from "@/lib/types";
import { cn } from "@/lib/utils";

/** "Nov 30 – Dec 6" from the API's week bounds; null when either date is missing. */
function weekLabel(week: ValueBlock["week"] | null | undefined): string | null {
  if (!week?.start || !week?.end) return null;
  return `${fmtDate(week.start)} – ${fmtDate(week.end)}`;
}

function EmptyValueD() {
  return (
    <section className="vd-value vd-value--empty" aria-label="Value this week" data-testid="vd-value">
      <p className="vd-value-empty-title" data-testid="vd-value-empty">
        No value summary yet
      </p>
      <p className="vd-value-empty-body">
        Once calls are recorded for this week, the minutes in conversation, check-ins done, staff hours saved and
        satisfaction will appear here.
      </p>
    </section>
  );
}

/**
 * The "Wins / value" strip under the morning check-in: what a community paying for the
 * companion shows its financial decision-maker. One headline (minutes in conversation this
 * week) and three cards — wellness check-ins & staff hours saved, missions & community
 * feedback, satisfaction & staying power. Every number is read from the API's `value`
 * block; nothing is computed or invented here. Calm and factual, no confetti.
 */
export function ValueStripD({ value }: { value: ValueBlock | null | undefined }) {
  const [open, setOpen] = useState(false);
  const notesId = useId();

  if (!value) return <EmptyValueD />;

  const week = weekLabel(value.week);
  const basis = value.staff_hours_saved_basis?.trim() || null;

  return (
    <section className="vd-value" aria-labelledby="vd-value-title" data-testid="vd-value">
      <header className="vd-value-band">
        <div className="vd-value-headline-block">
          <p className="vd-eyebrow vd-value-eyebrow">{week ? `Value this week · ${week}` : "Value this week"}</p>
          <h2 id="vd-value-title" className="vd-value-headline" data-testid="vd-value-headline">
            <span className="vd-value-big-num" data-testid="vd-value-minutes">
              <CountUp value={value.minutes_in_conversation} format={fmtInt} delay={80} />
            </span>{" "}
            minutes in conversation this week
          </h2>
          <p className="vd-value-sub">
            {isNum(value.wow_pct) ? (
              <span
                className={cn("vd-value-delta", value.wow_pct < 0 && "is-down")}
                data-testid="vd-value-wow"
              >
                {fmtSigned(value.wow_pct, 1, "%")} vs last week
              </span>
            ) : null}
            {isNum(value.wow_pct) ? <span aria-hidden="true" className="vd-value-sep">·</span> : null}
            <span data-testid="vd-value-reach">
              The companion talked with {fmtInt(value.residents_talked)} of {fmtInt(value.residents_total)} residents.
            </span>
          </p>
        </div>

        <button
          type="button"
          className="vd-value-info-btn"
          aria-expanded={open}
          aria-controls={notesId}
          data-testid="vd-value-info-toggle"
          onClick={() => setOpen((v) => !v)}
        >
          <Info aria-hidden="true" size={14} strokeWidth={2} />
          How this is counted
          <ChevronDown aria-hidden="true" size={14} strokeWidth={2.25} className="vd-value-info-chev" />
        </button>
      </header>

      <div className="vd-value-cards">
        <Rise as="article" index={0} className="vd-vcard" data-testid="vd-vcard-wellness" aria-labelledby="vd-vcard-wellness-title">
          <h3 id="vd-vcard-wellness-title" className="vd-vcard-title">
            Wellness check-ins
          </h3>
          <p className="vd-vcard-big" data-testid="vd-vcard-wellness-today">
            <span className="vd-vcard-num">
              <CountUp value={value.checkins_completed_today} format={fmtInt} delay={140} />
            </span>{" "}
            check-ins done today
          </p>
          <p className="vd-vcard-line" data-testid="vd-vcard-wellness-week">
            {fmtInt(value.checkins_completed_week)} this week
          </p>
          <p className="vd-vcard-line vd-vcard-line--saved" data-testid="vd-vcard-staff-hours">
            <span className="vd-vcard-num vd-vcard-num--sm">
              ≈ <CountUp value={value.staff_hours_saved_week} format={(n) => fmtNum(n, 1)} delay={180} />
            </span>{" "}
            staff hours saved this week{" "}
            <span className="vd-vcard-tag">estimate</span>
          </p>
          <p className="vd-vcard-quiet">Staff did not have to walk to the room to check in.</p>
          {basis ? (
            <p className="vd-vcard-basis" data-testid="vd-value-basis">
              {basis}
            </p>
          ) : null}
        </Rise>

        <Rise as="article" index={1} className="vd-vcard" data-testid="vd-vcard-missions" aria-labelledby="vd-vcard-missions-title">
          <h3 id="vd-vcard-missions-title" className="vd-vcard-title">
            Missions &amp; community feedback
          </h3>
          <p className="vd-vcard-big" data-testid="vd-vcard-missions-week">
            <span className="vd-vcard-num">
              <CountUp value={value.missions_completed_week} format={fmtInt} delay={180} />
            </span>{" "}
            missions completed this week
          </p>
          <p className="vd-vcard-quiet">Community feedback on events and meals lands here next.</p>
        </Rise>

        <Rise
          as="article"
          index={2}
          className="vd-vcard"
          data-testid="vd-vcard-satisfaction"
          aria-labelledby="vd-vcard-satisfaction-title"
        >
          <h3 id="vd-vcard-satisfaction-title" className="vd-vcard-title">
            Satisfaction &amp; staying power
          </h3>
          <p className="vd-vcard-big" data-testid="vd-vcard-yes-rate">
            <span className="vd-vcard-num">
              <CountUp value={value.checkin_yes_rate} format={(n) => fmtPct(n, 0)} delay={220} />
            </span>{" "}
            said yes to “did you enjoy today's call?”
          </p>
          <p className="vd-vcard-line" data-testid="vd-vcard-engagement">
            <span className="vd-vcard-num vd-vcard-num--sm">
              <CountUp value={value.engagement_rate} format={(n) => fmtPct(n, 0)} delay={260} />
            </span>{" "}
            engagement — {fmtInt(value.residents_talked)} of {fmtInt(value.residents_total)} residents picked up at least
            one call
          </p>
          <p className="vd-vcard-line" data-testid="vd-vcard-avg-call">
            <span className="vd-vcard-num vd-vcard-num--sm">
              <CountUp value={value.avg_call_duration_min} format={(n) => fmtNum(n, 1)} delay={300} /> min
            </span>{" "}
            average call
          </p>
          <p className="vd-vcard-quiet">Satisfaction that keeps residents at the community longer.</p>
        </Rise>
      </div>

      <Collapse open={open}>
        <div className="vd-value-notes" id={notesId} data-testid="vd-value-notes">
          <dl className="vd-value-dl">
            <div>
              <dt>Minutes in conversation</dt>
              <dd>
                Total talk time on completed calls this week. Last week:{" "}
                {isNum(value.minutes_prev_week) ? `${fmtInt(value.minutes_prev_week)} minutes` : DASH}
                {isNum(value.wow_pct) ? ` (${fmtSigned(value.wow_pct, 1, "%")}).` : "."}
              </dd>
            </div>
            <div>
              <dt>Check-ins done</dt>
              <dd>
                One per completed call: {fmtInt(value.checkins_completed_today)} today,{" "}
                {fmtInt(value.checkins_completed_week)} this week ({fmtInt(value.calls_completed_week)} completed calls).
              </dd>
            </div>
            <div>
              <dt>Staff hours saved</dt>
              <dd>
                ≈ {fmtNum(value.staff_hours_saved_week, 1)} hours this week. {basis ?? "Estimate only."}
              </dd>
            </div>
            <div>
              <dt>Missions completed</dt>
              <dd>Missions finished on calls this week: {fmtInt(value.missions_completed_week)}.</dd>
            </div>
            <div>
              <dt>Said yes</dt>
              <dd>Share of today's completed check-ins that answered yes to “did you enjoy today's call?”</dd>
            </div>
            <div>
              <dt>Engagement</dt>
              <dd>
                Residents who picked up at least one call this week, of all residents in the community (
                {fmtInt(value.residents_talked)} of {fmtInt(value.residents_total)}).
              </dd>
            </div>
            <div>
              <dt>Average call</dt>
              <dd>Mean length of completed calls this week.</dd>
            </div>
          </dl>
        </div>
      </Collapse>
    </section>
  );
}
