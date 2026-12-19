import { ArrowUpRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Rise } from "@/components/motion/Motion";
import { Card, Label } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { QuietPageD } from "./QuietPageD";

/**
 * The one resident-page template shared by /everyone/:id (the 100-resident community) and
 * /residents/:id (the pilot household): the same QuietPageD header grammar (back chip →
 * sentence-case "Resident · …" eyebrow → Bricolage name → one-line scope + status subtitle →
 * chips), the same first "status" card (tinted urgent-soft when the resident needs a look),
 * the same LedgerSection rhythm, and the same "Next" row at the foot. Each page then shows
 * only the sections its API actually carries — nothing is invented for either scope.
 */

/** Sentence-case eyebrow for a resident page: "Resident · pilot household · 60 days" or
 * "Resident · Maple Hall · Room M-332". */
export function residentEyebrow(place: string): string {
  return `Resident · ${place}`;
}

/** The foot-of-page "Next" row: where to go from a resident. Every resident page ends here. */
export function ResidentNextRow({
  backTo,
  backLabel,
  todayTestId = "resident-next-today",
  links = [],
  trailing,
}: {
  backTo: string;
  backLabel: string;
  todayTestId?: string;
  /** Extra next steps specific to the scope (e.g. Alerts, The pilot household, Analytics). */
  links?: { to: string; label: string; testId?: string }[];
  /** Extra non-route actions (e.g. the edit-actions hand-off to the existing app). */
  trailing?: ReactNode;
}) {
  return (
    <nav className="vd-lfoot" aria-label="Next" data-testid="resident-next-row">
      <span className="font-medium text-ink">Next</span>
      <Link to={backTo} data-testid="resident-next-back">
        Back to {backLabel}
      </Link>
      <span aria-hidden="true">·</span>
      <Link to="/today" data-testid={todayTestId}>
        Today
      </Link>
      {links.map((l) => (
        <span key={l.to + l.label} className="contents">
          <span aria-hidden="true">·</span>
          <Link to={l.to} data-testid={l.testId}>
            {l.label}
          </Link>
        </span>
      ))}
      {trailing ? (
        <>
          <span aria-hidden="true">·</span>
          {trailing}
        </>
      ) : null}
      <span aria-hidden="true">·</span>
      <span>Research prototype, not a diagnosis.</span>
    </nav>
  );
}

/** The unified resident page: QuietPageD header + body + the Next row. */
export function ResidentPageFrame({
  eyebrow,
  title,
  subtitle,
  aside,
  backTo,
  backLabel,
  nextLinks = [],
  nextTrailing,
  todayTestId,
  testId,
  children,
}: {
  eyebrow: string;
  title: string;
  subtitle: ReactNode;
  aside?: ReactNode;
  backTo: string;
  backLabel: string;
  nextLinks?: { to: string; label: string; testId?: string }[];
  nextTrailing?: ReactNode;
  todayTestId?: string;
  testId: string;
  children: ReactNode;
}) {
  return (
    <QuietPageD
      eyebrow={eyebrow}
      title={title}
      subtitle={subtitle}
      testId={testId}
      backTo={backTo}
      backLabel={backLabel}
      hero
      aside={aside}
    >
      {children}
      <ResidentNextRow
        backTo={backTo}
        backLabel={backLabel}
        todayTestId={todayTestId}
        links={nextLinks}
        trailing={nextTrailing}
      />
    </QuietPageD>
  );
}

/**
 * The first section of every resident page: one plain sentence saying where this resident
 * stands ("Why this band" for the community cohort, "What changed" for the pilot household),
 * plus the rule or definition behind it. Tinted urgent-soft only when the resident needs a look.
 */
export function ResidentStatusCard({
  label,
  sentence,
  definition,
  attention = false,
  index = 0,
  testId = "resident-status-card",
}: {
  label: string;
  sentence: ReactNode;
  definition?: ReactNode;
  attention?: boolean;
  index?: number;
  testId?: string;
}) {
  return (
    <Rise as={Card} index={index} className={cn("p-5 sm:p-6", attention && "bg-urgent-soft")} data-testid={testId}>
      <div className="flex flex-col gap-2">
        <Label>{label}</Label>
        <p className="font-display text-[22px] font-semibold leading-snug tracking-[-0.01em] text-ink">{sentence}</p>
        {definition ? <p className="max-w-[64ch] text-[13.5px] text-ink2">{definition}</p> : null}
      </div>
    </Rise>
  );
}

/**
 * "Edit actions live in the existing app ↗" — the one wording for the hand-off to the old
 * app, used both as the header button and as the note under an exception's action banner.
 */
export function ExistingAppLink({
  href,
  children = "Edit actions in the existing app",
  note = false,
  testId,
}: {
  href: string;
  children?: ReactNode;
  note?: boolean;
  testId?: string;
}) {
  return (
    <a
      href={href}
      data-testid={testId}
      className={cn(
        "inline-flex items-center gap-1 underline-offset-4 hover:underline",
        note ? "vd-lnote" : "text-[13px] font-medium text-ink",
      )}
    >
      {children}
      <ArrowUpRight aria-hidden="true" className="size-3.5 shrink-0" />
    </a>
  );
}
