import { AlertCircle, ArrowLeft, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";
import "@/theme.variantD.css";
import "@/theme.ledger.css";

/**
 * Quiet Ledger page shell: the same neutral canvas as Today, a page header with a back link
 * (default "← Today"), an eyebrow, a Bricolage title and a one-line subtitle, then the
 * full-page body. Used by the deeper pages (/alerts, /drifting, …) and by the older pages
 * restyled into the Quiet Ledger (Everyone, Residents, Analytics, Sim & dev, Story, flags,
 * alerts-legacy), which pass their own `backTo` / `backLabel`.
 */
export function QuietPageD({
  eyebrow,
  title,
  subtitle,
  testId,
  aside,
  backTo = "/today",
  backLabel = "Today",
  hero = false,
  children,
}: {
  eyebrow: string;
  title: string;
  subtitle: ReactNode;
  testId: string;
  aside?: ReactNode;
  /** Where the back pill goes; null hides it (the Story landing is the root). */
  backTo?: string | null;
  backLabel?: string;
  /** Larger display title for the Story landing hero. */
  hero?: boolean;
  children: ReactNode;
}) {
  const isToday = backTo === "/today";
  return (
    <div className="variant-d vd-page vd-qpage vd-ledger" data-testid={testId}>
      <div className="vd-wrap">
        <header className="vd-qpage-head">
          <div className="vd-qpage-head-top">
            {backTo ? (
              <Link
                to={backTo}
                className="vd-back"
                data-testid={isToday ? "vd-back-today" : "vd-back"}
              >
                <ArrowLeft aria-hidden="true" size={14} strokeWidth={2.25} />
                {backLabel}
              </Link>
            ) : null}
            <p className="vd-eyebrow">{eyebrow}</p>
          </div>
          <div className="vd-qpage-head-row">
            <div className="vd-qpage-titles">
              <h1 className={cn("vd-qpage-title", hero && "vd-qpage-title--hero")}>{title}</h1>
              <p className="vd-qpage-sub">{subtitle}</p>
            </div>
            {aside ? <div className="vd-qpage-aside">{aside}</div> : null}
          </div>
        </header>
        {children}
      </div>
    </div>
  );
}

/**
 * Section block inside a Quiet Ledger page: eyebrow + Bricolage h2 + optional one-line lede,
 * with a consistent 40px rhythm and 16px gap to its body. `id` lands on the section (anchor
 * targets such as #agreement or #look-here keep working); the heading gets `${id}-heading`.
 */
export function LedgerSection({
  id,
  label,
  title,
  lede,
  aside,
  children,
  className,
}: {
  id?: string;
  label: string;
  title: ReactNode;
  lede?: ReactNode;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const headingId = id ? `${id}-heading` : undefined;
  return (
    <section
      id={id}
      aria-labelledby={headingId}
      aria-label={!headingId && typeof title === "string" ? title : undefined}
      className={cn("vd-lsec scroll-mt-28", className)}
    >
      <div className="vd-lsec-head">
        <div className="vd-lsec-titles">
          <p className="vd-eyebrow">{label}</p>
          <h2 id={headingId} className="vd-lsec-title">
            {title}
          </h2>
          {lede ? <p className="vd-lsec-lede">{lede}</p> : null}
        </div>
        {aside ? <div className="vd-lsec-aside">{aside}</div> : null}
      </div>
      {children}
    </section>
  );
}

/** Quiet loading card for the deeper pages: a title-sized bar and a few row bars. */
export function QuietLoadingD({ label }: { label: string }) {
  return (
    <section className="vd-card vd-qcard" role="status" aria-live="polite" data-testid="vd-page-loading">
      <span className="sr-only">{label}</span>
      <div className="vd-skel-rows" aria-hidden="true">
        <div className="vd-skel" style={{ height: 28, width: "34%" }} />
        <div className="vd-skel" style={{ height: 16, width: "62%" }} />
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="vd-skel" style={{ height: 44, width: "100%" }} />
        ))}
      </div>
    </section>
  );
}

/** Quiet error card for the deeper pages, keeping the data-mode banner above it. */
export function QuietErrorD({ title, message, onRetry }: { title: string; message: string; onRetry: () => void }) {
  return (
    <section className="vd-card vd-qcard vd-qcard--state" role="alert" data-testid="vd-page-error">
      <span className="vd-state-icon">
        <AlertCircle aria-hidden="true" size={18} />
      </span>
      <h2 className="vd-state-title">{title}</h2>
      <p className="vd-state-body">{message}</p>
      <button type="button" className="vd-retry" onClick={onRetry}>
        <RefreshCw aria-hidden="true" size={14} />
        Try again
      </button>
    </section>
  );
}
