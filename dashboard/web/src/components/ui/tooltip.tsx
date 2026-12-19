import { Tooltip } from "@base-ui/react/tooltip";
import { Info } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The small ⓘ that carries a definition or threshold next to a KPI (01-personas §10.3).
 * Base UI Tooltip: opens on hover and keyboard focus, closes on Escape.
 */
export function InfoTip({ text, label, className }: { text: string; label?: string; className?: string }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger
        aria-label={label ? `Definition: ${label}` : "Definition"}
        className={cn(
          "inline-flex size-5 shrink-0 items-center justify-center rounded-full text-muted hover:bg-wash hover:text-ink",
          className,
        )}
      >
        <Info aria-hidden="true" className="size-3.5" />
      </Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Positioner sideOffset={6} className="z-50">
          <Tooltip.Popup className="max-w-[300px] rounded-lg bg-ink px-3 py-2 text-[12.5px] leading-snug text-paper shadow-[0_8px_24px_rgba(24,24,27,0.22)]">
            {text}
          </Tooltip.Popup>
        </Tooltip.Positioner>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}
