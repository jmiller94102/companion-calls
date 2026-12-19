import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";

/** The same four states — loading, empty, error, populated — on every data view. */

export function LoadingState({ label = "Loading…", rows = 3 }: { label?: string; rows?: number }) {
  return (
    <Card className="p-5 sm:p-6" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      <div className="flex flex-col gap-3">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-10 w-48" />
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-4 w-full" />
        ))}
      </div>
    </Card>
  );
}

export function ErrorState({
  title = "Could not load this view",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Card className="flex flex-col items-start gap-3 p-5 sm:p-6" role="alert">
      <span className="flex items-center gap-2 font-display text-[20px] font-semibold text-ink">
        <AlertCircle aria-hidden="true" className="size-5 text-accent" />
        {title}
      </span>
      <p className="max-w-[60ch] text-[15px] text-ink2">{message}</p>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RefreshCw aria-hidden="true" />
          Try again
        </Button>
      ) : null}
    </Card>
  );
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <Card className="flex flex-col items-start gap-3 p-5 sm:p-6">
      <span className="flex size-9 items-center justify-center rounded-full bg-wash text-ink2">
        <Inbox aria-hidden="true" className="size-[18px]" />
      </span>
      <span className="font-display text-[20px] font-semibold text-ink">{title}</span>
      <div className="max-w-[62ch] text-[15px] text-ink2">{body}</div>
      {action}
    </Card>
  );
}
