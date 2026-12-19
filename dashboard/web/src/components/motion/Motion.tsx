import type { CSSProperties, ComponentType, ElementType, ReactNode, SVGProps } from "react";
import { DUR, EASE_UI, staggerDelay, useCountUp, useEntered, usePrefersReducedMotion } from "@/lib/motion";
import { cn } from "@/lib/utils";
import "./motion.css";

/* ---------------------------------------------------------------------------
 * Shared motion kit (redesign/03-visual-direction.md §2.4).
 * Every primitive is load-triggered and renders its final state immediately when the
 * visitor prefers reduced motion. Use these instead of one-off animations per page.
 * ------------------------------------------------------------------------- */

type DivProps = React.ComponentPropsWithoutRef<"div">;

/** Leading number of a string ("≈ 69.6", "4,175", "96 of 100"): prefix, number, suffix. */
const LEADING_NUM = /^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$/;

/** Formats a ticked number like the original sample ("4,175" keeps commas, "5.22" keeps 2 decimals). */
function formatLike(n: number, sample: string): string {
  const decimals = sample.includes(".") ? sample.split(".")[1]!.length : 0;
  const grouped = sample.includes(",");
  const fixed = n.toFixed(decimals);
  if (!grouped) return fixed;
  const [whole, frac] = fixed.split(".");
  const withCommas = whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return frac ? `${withCommas}.${frac}` : withCommas;
}

/** Counts a number up to its value with a caller-supplied formatter; instant under reduced motion. */
export function CountUp({
  value,
  format,
  fallback = "—",
  duration = DUR.count,
  delay = 0,
  className,
}: {
  value: number | null | undefined;
  format: (n: number) => string;
  /** Rendered when the value is null or missing. */
  fallback?: ReactNode;
  duration?: number;
  delay?: number;
  className?: string;
}) {
  const target = typeof value === "number" && Number.isFinite(value) ? value : null;
  const ticked = useCountUp(target, duration, delay);
  if (target == null || ticked == null) return <span className={className}>{fallback}</span>;
  return <span className={className}>{format(ticked)}</span>;
}

/** Counts the leading number of a formatted string ("4,175 min", "96 of 100", "≈ 69.6"); the rest stays as is. */
export function CountUpText({
  value,
  duration = DUR.count,
  delay = 80,
}: {
  value: string;
  duration?: number;
  delay?: number;
}) {
  const m = LEADING_NUM.exec(value);
  const target = m ? Number(m[2]!.replace(/,/g, "")) : null;
  const ticked = useCountUp(target, duration, delay);
  if (!m || target == null || ticked == null) return <>{value}</>;
  return (
    <>
      {m[1]}
      {formatLike(ticked, m[2]!)}
      {m[3]}
    </>
  );
}

interface StaggerProps {
  /** Element to render (default div). */
  as?: ElementType;
  /** Position in the list: stagger 40 ms each, capped at 6 items. */
  index?: number;
  /** Explicit delay in ms; overrides `index`. */
  delay?: number;
  className?: string;
  style?: CSSProperties;
  /** For `as="a"` links. */
  href?: string;
  children?: ReactNode;
}

function motionStyle(reduced: boolean, style: CSSProperties | undefined, ms: number): CSSProperties | undefined {
  if (reduced) return style;
  return { ...style, ["--m-delay" as string]: `${ms}ms` };
}

/** Entrance: translateY 8px + opacity, 420 ms ease-card, staggered 40 ms (cap 6). Instant under reduced motion. */
export function Rise({ as: Tag = "div", index = 0, delay, className, style, children, ...rest }: StaggerProps & DivProps) {
  const reduced = usePrefersReducedMotion();
  const Comp = Tag as ComponentType<DivProps>;
  return (
    <Comp
      className={cn(className, !reduced && "m-rise")}
      style={motionStyle(reduced, style, delay ?? staggerDelay(index))}
      {...rest}
    >
      {children}
    </Comp>
  );
}

/** Fade only: opacity 0 → 1, 420 ms ease-card, staggered 40 ms (cap 6). Instant under reduced motion. */
export function Fade({ as: Tag = "div", index = 0, delay, className, style, children, ...rest }: StaggerProps & DivProps) {
  const reduced = usePrefersReducedMotion();
  const Comp = Tag as ComponentType<DivProps>;
  return (
    <Comp
      className={cn(className, !reduced && "m-fade")}
      style={motionStyle(reduced, style, delay ?? staggerDelay(index))}
      {...rest}
    >
      {children}
    </Comp>
  );
}

/** Slide-in: translateY 6px + opacity, 200 ms ease-ui (confirmation chips, suggested openers). Instant under reduced motion. */
export function SlideIn({ as: Tag = "div", index = 0, delay, className, style, children, ...rest }: StaggerProps & DivProps) {
  const reduced = usePrefersReducedMotion();
  const Comp = Tag as ComponentType<DivProps>;
  return (
    <Comp
      className={cn(className, !reduced && "m-slide")}
      style={motionStyle(reduced, style, delay ?? staggerDelay(index))}
      {...rest}
    >
      {children}
    </Comp>
  );
}

/**
 * SVG path that draws itself once on mount via stroke-dashoffset (pathLength normalised to 1,
 * 700 ms ease-ui). Under reduced motion it renders as a plain finished path.
 */
export function DrawPath({
  d,
  delay = 0,
  duration = DUR.count,
  className,
  style,
  ...rest
}: SVGProps<SVGPathElement> & { d: string; delay?: number; duration?: number }) {
  const reduced = usePrefersReducedMotion();
  const entered = useEntered(delay);
  if (reduced) return <path d={d} className={className} style={style} {...rest} />;
  return (
    <path
      d={d}
      className={className}
      pathLength={1}
      strokeDasharray="1 1"
      strokeDashoffset={entered ? 0 : 1}
      style={{ transition: `stroke-dashoffset ${duration}ms ${EASE_UI}`, ...style }}
      {...rest}
    />
  );
}

/**
 * Bar that grows once from its baseline on mount (width for axis "x", height for axis "y"),
 * 700 ms ease-ui, staggered 40 ms by index. Under reduced motion it renders at final size.
 */
export function GrowBar({
  as: Tag = "div",
  pct,
  axis = "x",
  index = 0,
  delay,
  duration = DUR.count,
  className,
  style,
  ...rest
}: DivProps & {
  as?: ElementType;
  /** Final size as a percentage of the track (0–100). */
  pct: number;
  axis?: "x" | "y";
  index?: number;
  delay?: number;
  duration?: number;
}) {
  const reduced = usePrefersReducedMotion();
  const ms = delay ?? staggerDelay(index);
  const entered = useEntered(ms);
  const Comp = Tag as ComponentType<DivProps>;
  const safe = Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0));
  const size = axis === "x" ? "width" : "height";
  const growStyle: CSSProperties = reduced
    ? { [size]: `${safe}%`, ...style }
    : {
        ...style,
        [size]: entered ? `${safe}%` : "0%",
        transition: `${size} ${duration}ms ${EASE_UI} ${ms}ms`,
      };
  return <Comp className={className} style={growStyle} {...rest} />;
}

export interface RingSegment {
  key: string;
  value: number;
  color: string;
  /** Hover tooltip text (e.g. "Thriving: 40 — definition"). */
  title?: string;
  /** Dimmed when another segment is selected. */
  dimmed?: boolean;
  onSelect?: () => void;
}

/**
 * Donut / ring made of SVG circles that sweeps once on load (stroke-dasharray grows segment
 * by segment, 700 ms ease-ui, 90 ms apart). Click a segment to select it. Under reduced
 * motion the full ring renders immediately.
 */
export function RingSweep({
  segments,
  size = 188,
  strokeWidth = 28,
  gap = 1.2,
  delay = 80,
  step = 90,
  duration = DUR.count,
  center,
  ariaLabel,
  className,
}: {
  segments: RingSegment[];
  size?: number;
  strokeWidth?: number;
  /** Gap between segments in percent of the ring. */
  gap?: number;
  delay?: number;
  step?: number;
  duration?: number;
  center?: ReactNode;
  ariaLabel?: string;
  className?: string;
}) {
  const reduced = usePrefersReducedMotion();
  const entered = useEntered(delay);
  const total = segments.reduce((n, s) => n + Math.max(0, s.value), 0) || 1;
  const r = (size - strokeWidth) / 2;
  const c = size / 2;
  const starts = segments.reduce<number[]>((acc, _seg, i) => {
    const prev = i === 0 ? 0 : acc[i - 1]! + (Math.max(0, segments[i - 1]!.value) / total) * 100;
    acc.push(prev);
    return acc;
  }, []);
  return (
    <div className={cn("m-ring", className)} style={{ width: size, height: size }}>
      <svg
        viewBox={`0 0 ${size} ${size}`}
        width={size}
        height={size}
        role="img"
        aria-label={ariaLabel}
        className="m-ring-svg"
      >
        {segments.map((s, i) => {
          const frac = Math.max(0, s.value) / total;
          const len = Math.max(0, frac * 100 - (segments.length > 1 ? gap : 0));
          const start = starts[i]!;
          if (len <= 0) return null;
          const dash = `${len} ${100 - len}`;
          return (
            <circle
              key={s.key}
              cx={c}
              cy={c}
              r={r}
              fill="none"
              stroke={s.color}
              strokeWidth={strokeWidth}
              pathLength={100}
              transform={`rotate(-90 ${c} ${c})`}
              className={cn("m-ring-seg", s.onSelect && "is-clickable")}
              onClick={s.onSelect}
              style={
                reduced
                  ? { strokeDasharray: dash, strokeDashoffset: -start, opacity: s.dimmed ? 0.35 : 1 }
                  : {
                      strokeDasharray: entered ? dash : `0 ${100}`,
                      strokeDashoffset: -start,
                      opacity: s.dimmed ? 0.35 : 1,
                      transition: `stroke-dasharray ${duration}ms ${EASE_UI} ${i * step}ms, opacity ${DUR.micro}ms ${EASE_UI}`,
                    }
              }
            >
              {s.title ? <title>{s.title}</title> : null}
            </circle>
          );
        })}
      </svg>
      {center ? <div className="m-ring-center">{center}</div> : null}
    </div>
  );
}

/**
 * Soft expand on open: grid-template-rows 0fr → 1fr + opacity, 200 ms ease-ui. Closing
 * unmounts immediately so collapsed content is never left lingering or hidden. Under reduced
 * motion the content simply appears.
 */
export function Collapse({
  open,
  className,
  children,
}: {
  open: boolean;
  className?: string;
  children: ReactNode;
}) {
  const reduced = usePrefersReducedMotion();
  if (!open) return null;
  return (
    <div className={cn("m-collapse", !reduced && "m-collapse--anim", className)}>
      <div className="m-collapse-inner">{children}</div>
    </div>
  );
}

/** Cross-fade for filter / tab content changes: remounts on `id` change with a 160 ms opacity fade. */
export function CrossFade({ id, className, children }: { id: string; className?: string; children: ReactNode }) {
  const reduced = usePrefersReducedMotion();
  return (
    <div key={id} className={cn(className, !reduced && "m-crossfade")}>
      {children}
    </div>
  );
}
