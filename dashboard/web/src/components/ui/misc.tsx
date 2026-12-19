import * as React from "react";
import { cn } from "@/lib/utils";

/** Static loading block — same card geometry as the populated view, no pulse animation. */
export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden="true" className={cn("rounded-[10px] bg-wash", className)} {...props} />;
}

export function Separator({ className, ...props }: React.HTMLAttributes<HTMLHRElement>) {
  return <hr className={cn("border-0 border-t border-line", className)} {...props} />;
}

export function Table({ className, ...props }: React.TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="w-full overflow-x-auto">
      <table className={cn("w-full border-collapse text-left text-[13.5px]", className)} {...props} />
    </div>
  );
}

export function Th({ className, ...props }: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      scope="col"
      className={cn(
        "pb-2 pr-4 text-[11px] font-semibold uppercase tracking-[0.09em] text-muted last:pr-0",
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-line/70 py-2.5 pr-4 align-top text-ink2 last:pr-0", className)} {...props} />;
}

/** Page heading block used by every non-Story screen. */
export function PageHeading({
  title,
  lede,
  aside,
}: {
  title: string;
  lede?: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="max-w-[54ch]">
        <h1 className="font-display text-[32px] font-semibold leading-[1.08] tracking-[-0.022em] text-ink">
          {title}
        </h1>
        {lede ? <p className="mt-1 text-[14px] leading-relaxed text-muted">{lede}</p> : null}
      </div>
      {aside ? <div className="shrink-0">{aside}</div> : null}
    </div>
  );
}
