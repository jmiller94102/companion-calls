import { ArrowRight } from "lucide-react";
import * as React from "react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

// One action banner per card (01-personas §10.4): a full-width row at the foot of a card with
// a short sentence on the left and an arrow on the right. Put it after the card's padded body
// inside a `flex flex-col p-0` Card. Internal links use `to`, external links use `href`.
const base =
  "mt-auto flex items-center justify-between gap-3 rounded-b-card bg-wash px-5 py-3 text-[13.5px] font-medium text-ink transition-colors duration-100 hover:bg-sunken sm:px-6";
const accent =
  "mt-auto flex items-center justify-between gap-3 rounded-b-card bg-urgent-soft px-5 py-3 text-[13.5px] font-semibold text-urgent-strong transition-colors duration-100 hover:bg-urgent-soft/70 sm:px-6";

export function ActionBanner({
  to,
  href,
  children,
  tone = "default",
  className,
}: {
  to?: string;
  href?: string;
  children: React.ReactNode;
  tone?: "default" | "accent";
  className?: string;
}) {
  const cls = cn(tone === "accent" ? accent : base, className);
  const inner = (
    <>
      <span className="min-w-0">{children}</span>
      <ArrowRight aria-hidden="true" className="size-4 shrink-0" />
    </>
  );
  if (to) {
    return (
      <Link to={to} className={cls}>
        {inner}
      </Link>
    );
  }
  return (
    <a href={href ?? "#"} className={cls}>
      {inner}
    </a>
  );
}
