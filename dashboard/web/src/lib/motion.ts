import { useEffect, useRef, useState } from "react";

/** Motion tokens (redesign/03-visual-direction.md §2.4): two curves, four durations. */
export const EASE_UI = "cubic-bezier(0.2, 0.8, 0.2, 1)";
export const EASE_CARD = "cubic-bezier(0.32, 0.72, 0, 1)";
export const DUR = { micro: 120, std: 200, crossfade: 160, reveal: 420, count: 700 } as const;
export const STAGGER_MS = 40;
export const STAGGER_CAP = 6;

/** Stagger delay in ms for the i-th item: 40 ms each, capped at 6 items (0–200 ms). */
export function staggerDelay(index = 0, step = STAGGER_MS, cap = STAGGER_CAP): number {
  return Math.min(Math.max(0, index), cap - 1) * step;
}

/** True when the visitor asked the OS to reduce motion. Every animation reads this. */
export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });
  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);
  return reduced;
}

/**
 * False on first paint, true after `delay` ms plus one frame, so a CSS transition or SVG
 * draw can run from its initial state once on mount (load-triggered, never scroll-triggered).
 * Always true under reduced motion, so the final state renders immediately.
 */
export function useEntered(delay = 0): boolean {
  const reduced = usePrefersReducedMotion();
  const [entered, setEntered] = useState(reduced);
  useEffect(() => {
    if (reduced) {
      setEntered(true);
      return;
    }
    let raf = 0;
    const timer = window.setTimeout(() => {
      raf = requestAnimationFrame(() => setEntered(true));
    }, delay);
    return () => {
      window.clearTimeout(timer);
      cancelAnimationFrame(raf);
    };
  }, [reduced, delay]);
  return reduced || entered;
}

/**
 * Counts a number to its target, ease-ui, and ticks from the value already on screen when
 * the target changes (data-triggered, never scroll-triggered). With reduced motion it
 * returns the final value immediately.
 */
export function useCountUp(target: number | null, duration = 900, delay = 140): number | null {
  const reduced = usePrefersReducedMotion();
  const [value, setValue] = useState<number | null>(target == null ? null : reduced ? target : 0);
  const shownRef = useRef<number | null>(value);

  useEffect(() => {
    if (target == null) {
      shownRef.current = null;
      setValue(null);
      return;
    }
    if (reduced) {
      shownRef.current = target;
      setValue(target);
      return;
    }
    const from = shownRef.current ?? 0;
    if (from === target) return;
    let raf = 0;
    let start = 0;
    const tick = (t: number) => {
      if (!start) start = t;
      const p = Math.min(1, Math.max(0, (t - start - delay) / duration));
      // Ease-out cubic: the close analytic match for ease-ui cubic-bezier(.2,.8,.2,1).
      const eased = 1 - Math.pow(1 - p, 3);
      const next = p < 1 ? from + (target - from) * eased : target;
      shownRef.current = next;
      setValue(next);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, reduced, duration, delay]);

  return value;
}

/**
 * Props for a Recharts series that draws or grows once on mount (bar grow, line draw).
 * Under reduced motion the series renders at its final state with no animation.
 */
export function chartMotion(reduced: boolean, begin = 120) {
  return reduced
    ? ({ isAnimationActive: false } as const)
    : ({
        isAnimationActive: true,
        animationBegin: begin,
        animationDuration: DUR.count,
        animationEasing: "ease-out",
      } as const);
}
