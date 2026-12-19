import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  Collapse,
  CountUp,
  CountUpText,
  CrossFade,
  DrawPath,
  Fade,
  GrowBar,
  RingSweep,
  Rise,
  SlideIn,
} from "@/components/motion/Motion";
import { staggerDelay } from "@/lib/motion";

/** Switch the matchMedia mock between reduced motion (setup.ts default) and motion allowed. */
function setMotion(reduced: boolean) {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query: string) => ({
      matches: reduced && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  setMotion(true);
});

describe("motion kit — reduced motion renders the final state immediately", () => {
  it("CountUp and CountUpText show the final formatted value with no tick", () => {
    render(
      <div>
        <span data-testid="num">
          <CountUp value={4175} format={(n) => Math.round(n).toLocaleString("en-US")} />
        </span>
        <span data-testid="text">
          <CountUpText value="96 of 100" />
        </span>
        <span data-testid="fallback">
          <CountUp value={null} format={String} fallback="—" />
        </span>
      </div>,
    );
    expect(screen.getByTestId("num")).toHaveTextContent("4,175");
    expect(screen.getByTestId("text")).toHaveTextContent("96 of 100");
    expect(screen.getByTestId("fallback")).toHaveTextContent("—");
  });

  it("Rise, Fade and SlideIn render their children with no animation class and no delay", () => {
    render(
      <div>
        <Rise index={3} data-testid="rise">
          <span>row</span>
        </Rise>
        <Fade index={2} data-testid="fade">
          <span>pill</span>
        </Fade>
        <SlideIn data-testid="slide">
          <span>confirm</span>
        </SlideIn>
      </div>,
    );
    for (const id of ["rise", "fade", "slide"]) {
      const el = screen.getByTestId(id);
      expect(el.textContent).toBeTruthy();
      expect(el.className).not.toMatch(/\bm-(rise|fade|slide)\b/);
      expect(el.getAttribute("style") ?? "").not.toContain("--m-delay");
    }
  });

  it("DrawPath renders a plain finished path (no dash offset)", () => {
    const { container } = render(
      <svg>
        <DrawPath data-testid="draw" className="line" d="M0,0 L10,10" />
      </svg>,
    );
    const path = container.querySelector("path.line")!;
    expect(path).not.toBeNull();
    expect(path.getAttribute("stroke-dasharray")).toBeNull();
    expect(path.getAttribute("stroke-dashoffset")).toBeNull();
    expect(path.getAttribute("pathLength")).toBeNull();
  });

  it("GrowBar renders at its final size with no transition", () => {
    render(
      <div>
        <GrowBar data-testid="grow-x" pct={76} />
        <GrowBar data-testid="grow-y" pct={60} axis="y" />
      </div>,
    );
    expect(screen.getByTestId("grow-x").style.width).toBe("76%");
    expect(screen.getByTestId("grow-x").style.transition).toBe("");
    expect(screen.getByTestId("grow-y").style.height).toBe("60%");
  });

  it("RingSweep draws every segment at its final dash array", () => {
    const { container } = render(
      <RingSweep
        segments={[
          { key: "a", value: 60, color: "#111" },
          { key: "b", value: 40, color: "#222" },
        ]}
        center={<span>100</span>}
      />,
    );
    const segs = container.querySelectorAll<SVGCircleElement>("circle.m-ring-seg");
    expect(segs).toHaveLength(2);
    expect(segs[0]!.style.strokeDasharray).toMatch(/^58\.8 /);
    expect(segs[1]!.style.strokeDasharray).toMatch(/^38\.8 /);
    expect(container.textContent).toContain("100");
  });

  it("Collapse renders children only when open; CrossFade renders children", () => {
    const { rerender } = render(
      <Collapse open>
        <p>floor residents</p>
      </Collapse>,
    );
    const inner = screen.getByText("floor residents");
    expect(inner.closest(".m-collapse")!.className).not.toContain("m-collapse--anim");
    rerender(
      <Collapse open={false}>
        <p>floor residents</p>
      </Collapse>,
    );
    expect(screen.queryByText("floor residents")).toBeNull();

    render(
      <CrossFade id="engagement">
        <p>donut</p>
      </CrossFade>,
    );
    expect(screen.getByText("donut").parentElement!.className).not.toContain("m-crossfade");
  });
});

describe("motion kit — with motion allowed", () => {
  function useFakeFrames() {
    vi.useFakeTimers();
    let now = 0;
    vi.stubGlobal("requestAnimationFrame", (cb: (t: number) => void) =>
      setTimeout(() => {
        now += 16;
        cb(now);
      }, 16),
    );
    vi.stubGlobal("cancelAnimationFrame", (id: number) => clearTimeout(id));
  }

  it("staggerDelay is 40 ms per item, capped at 6", () => {
    expect(staggerDelay(0)).toBe(0);
    expect(staggerDelay(2)).toBe(80);
    expect(staggerDelay(5)).toBe(200);
    expect(staggerDelay(20)).toBe(200);
  });

  it("CountUp ticks from 0 and reaches the final value", () => {
    setMotion(false);
    useFakeFrames();
    render(
      <span data-testid="num">
        <CountUp value={179.1} format={(n) => n.toFixed(1)} delay={0} duration={700} />
      </span>,
    );
    expect(screen.getByTestId("num")).toHaveTextContent("0.0");
    act(() => {
      vi.advanceTimersByTime(400);
    });
    const mid = Number(screen.getByTestId("num").textContent);
    expect(mid).toBeGreaterThan(0);
    expect(mid).toBeLessThan(179.1);
    act(() => {
      vi.advanceTimersByTime(1200);
    });
    expect(screen.getByTestId("num")).toHaveTextContent("179.1");
  });

  it("Rise adds the animation class and a staggered delay", () => {
    setMotion(false);
    render(
      <Rise index={2} data-testid="rise">
        <span>row</span>
      </Rise>,
    );
    const el = screen.getByTestId("rise");
    expect(el.className).toContain("m-rise");
    expect(el.style.getPropertyValue("--m-delay")).toBe("80ms");
  });

  it("DrawPath starts undrawn and finishes at dash offset 0", () => {
    setMotion(false);
    useFakeFrames();
    const { container } = render(
      <svg>
        <DrawPath className="line" d="M0,0 L10,10" delay={40} />
      </svg>,
    );
    const path = container.querySelector("path.line")!;
    expect(path.getAttribute("pathLength")).toBe("1");
    expect(path.getAttribute("stroke-dasharray")).toBe("1 1");
    expect(path.getAttribute("stroke-dashoffset")).toBe("1");
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(path.getAttribute("stroke-dashoffset")).toBe("0");
  });

  it("GrowBar starts at 0% with a width transition and grows to its final size", () => {
    setMotion(false);
    useFakeFrames();
    render(<GrowBar data-testid="grow" pct={76} index={1} />);
    const el = screen.getByTestId("grow");
    expect(el.style.width).toBe("0%");
    expect(el.style.transition).toContain("width 700ms");
    expect(el.style.transition).toContain("40ms");
    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(el.style.width).toBe("76%");
  });
});
