import * as React from "react";
import { cn } from "@/lib/utils";

// shadcn Message anatomy (Base UI variant compatible): MessageGroup stacks a run of turns,
// Message aligns a bubble by speaker, the tail sits on the last bubble of a grouped run,
// and bubbles cap at 80% width.

export function MessageGroup({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col gap-1.5", className)} {...props} />;
}

export interface MessageProps extends React.HTMLAttributes<HTMLDivElement> {
  align?: "start" | "end";
  /** True on the last bubble of a consecutive run from the same speaker (gets the tail). */
  tail?: boolean;
}

export function Message({ className, align = "start", tail = true, ...props }: MessageProps) {
  return (
    <div
      data-align={align}
      className={cn("flex w-full gap-2", align === "end" ? "flex-row-reverse" : "flex-row", className)}
      {...props}
    />
  );
}

export function MessageAvatar({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-wash text-[11px] font-semibold text-ink2",
        className,
      )}
      {...props}
    />
  );
}

export interface MessageContentProps extends React.HTMLAttributes<HTMLDivElement> {
  align?: "start" | "end";
  tail?: boolean;
}

export function MessageContent({ className, align = "start", tail = true, ...props }: MessageContentProps) {
  return (
    <div
      className={cn(
        "max-w-[80%] rounded-2xl px-3.5 py-2 text-[14px] leading-relaxed",
        align === "start"
          ? "bg-wash text-ink"
          : "bg-signal-soft text-ink",
        align === "start" && tail && "rounded-bl-md",
        align === "end" && tail && "rounded-br-md",
        className,
      )}
      {...props}
    />
  );
}

export function MessageHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("mb-0.5 flex items-baseline gap-2 text-[11px] font-medium text-muted", className)}
      {...props}
    />
  );
}

export function MessageMeta({ className, ...props }: React.HTMLAttributes<HTMLSpanElement>) {
  return <span className={cn("text-[11px] font-normal text-muted", className)} {...props} />;
}
