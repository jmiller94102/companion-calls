import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * A scroll well with direction-aware edge fades. The top fade appears only when there is
 * content hidden above (scrollTop > 0) and the bottom fade only when there is content hidden
 * below; both are measured on mount, on scroll, on resize and whenever `resetKey` changes
 * (e.g. the rail switches filter). The fades are pointer-transparent overlays, so they never
 * block a row click.
 */
export function ScrollWellD({
  className,
  bodyClassName,
  bodyTestId,
  fadePrefix,
  resetKey,
  children,
}: {
  className?: string;
  bodyClassName?: string;
  bodyTestId?: string;
  /** Testids are `${fadePrefix}-top` and `${fadePrefix}-bottom`. */
  fadePrefix: string;
  /** Changing this re-measures (and re-checks) the overflow, e.g. when the list content swaps. */
  resetKey?: string | number;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [canUp, setCanUp] = useState(false);
  const [canDown, setCanDown] = useState(false);

  const measure = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const max = el.scrollHeight - el.clientHeight;
    const top = el.scrollTop;
    // 1px slack: sub-pixel layout rounds scrollTop/scrollHeight and would flicker the fades.
    setCanUp(max > 1 && top > 1);
    setCanDown(max > 1 && top < max - 1);
  }, []);

  // Re-measure when the content changes (new filter rows, a floor expanded) and on resize.
  useEffect(() => {
    measure();
    const el = ref.current;
    if (!el) return;
    const raf = requestAnimationFrame(measure);
    const ro = typeof ResizeObserver === "function" ? new ResizeObserver(measure) : null;
    ro?.observe(el);
    for (const child of Array.from(el.children)) ro?.observe(child);
    window.addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [measure, resetKey, children]);

  return (
    <div className={cn("vd-scrollwell", className)}>
      <div
        ref={ref}
        className={cn("vd-scroll vd-scrollwell-body", bodyClassName)}
        data-testid={bodyTestId}
        onScroll={measure}
      >
        {children}
      </div>
      {canUp ? (
        <div aria-hidden="true" className="vd-fade-edge vd-fade-edge--top" data-testid={`${fadePrefix}-top`} />
      ) : null}
      {canDown ? (
        <div aria-hidden="true" className="vd-fade-edge vd-fade-edge--bottom" data-testid={`${fadePrefix}-bottom`} />
      ) : null}
    </div>
  );
}
