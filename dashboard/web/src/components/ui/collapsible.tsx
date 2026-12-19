import { Collapsible as BaseCollapsible } from "@base-ui/react/collapsible";
import { ChevronDown } from "lucide-react";
import * as React from "react";
import { cn } from "@/lib/utils";

// shadcn-style Collapsible on Base UI. No open/close animation (motion is reserved for the
// Story landing and guided-demo steps).
export const Collapsible = BaseCollapsible.Root;

export interface CollapsibleTriggerProps extends React.ComponentProps<typeof BaseCollapsible.Trigger> {
  icon?: React.ReactNode;
  meta?: React.ReactNode;
}

export function CollapsibleTrigger({ className, children, icon, meta, ...props }: CollapsibleTriggerProps) {
  return (
    <BaseCollapsible.Trigger
      className={cn(
        "group flex w-full items-center gap-3 rounded-[14px] bg-surface px-4 py-3.5 text-left text-[15px] font-medium text-ink shadow-card transition-[background-color,transform] duration-100 active:scale-[0.995] hover:bg-wash sm:px-5",
        className,
      )}
      {...props}
    >
      {icon ? <span className="text-muted [&_svg]:size-[18px]">{icon}</span> : null}
      <span className="min-w-0 flex-1">{children}</span>
      {meta ? <span className="hidden text-[13px] font-normal text-muted sm:inline">{meta}</span> : null}
      <ChevronDown
        aria-hidden="true"
        className="size-4 shrink-0 text-muted transition-transform duration-150 group-data-[panel-open]:rotate-180"
      />
    </BaseCollapsible.Trigger>
  );
}

export function CollapsiblePanel({ className, ...props }: React.ComponentProps<typeof BaseCollapsible.Panel>) {
  return (
    <BaseCollapsible.Panel
      className={cn("mt-1.5 overflow-hidden rounded-[14px] bg-surface shadow-card", className)}
      {...props}
    />
  );
}
