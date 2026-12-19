import { ArrowLeft, ArrowRight, Check, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useApi } from "@/lib/api";
import {
  DEMO_STEPS,
  DEMO_TOTAL,
  NO_LIVE_TARGETS,
  demoIds,
  demoStepView,
  isLiveMode,
  parseDemoStep,
  resolveLiveTargets,
  type LiveDemoTargets,
} from "@/lib/demo";
import { usePrefersReducedMotion } from "@/lib/motion";
import type { PortfolioResponse, StoryResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import "@/theme.ledger.css";

/**
 * The 7-step guided demo — the visitor journey through the real product: Today → alerts → one
 * person → a call in her words → the decline caught early → value → the receipts. A non-modal
 * overlay, URL-addressable as ?demo=1..7, dismissible (X or Esc). It resolves the community
 * resident (step 3) from /api/v2/portfolio and the pilot household's call and flag (steps 4–5)
 * from /api/v2/story while active, and falls back to a page that still renders when an id is
 * missing (live mode has no cohort).
 */
export function GuidedDemo() {
  const [params, setParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const reduced = usePrefersReducedMotion();
  const step = parseDemoStep(params.get("demo"));
  const { state } = useApi<StoryResponse>(step ? "/api/v2/story" : null);
  const portfolio = useApi<PortfolioResponse>(step ? "/api/v2/portfolio" : null);
  const ids = useMemo(
    () =>
      demoIds(
        state.status === "ready" ? state.data : null,
        portfolio.state.status === "ready" ? portfolio.state.data : null,
      ),
    [state, portfolio.state],
  );
  const liveMode = isLiveMode(state.status === "ready" ? state.data : null);
  const [liveTargets, setLiveTargets] = useState<LiveDemoTargets | null>(null);
  const [leaving, setLeaving] = useState(false);
  const timer = useRef<number | null>(null);

  // Live mode: find the real person and the real saved call the demo should open. Only while
  // the demo is active; a missing or empty live pilot resolves to the fallbacks.
  const active = step != null;
  useEffect(() => {
    if (!active || !liveMode) {
      setLiveTargets(null);
      return;
    }
    const controller = new AbortController();
    let alive = true;
    setLiveTargets(null);
    resolveLiveTargets(controller.signal).then((t) => {
      if (alive) setLiveTargets(t);
    });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [active, liveMode]);
  const targets = liveTargets ?? NO_LIVE_TARGETS;

  const clearDemo = useCallback(() => {
    setLeaving(false);
    const next = new URLSearchParams(params);
    next.delete("demo");
    setParams(next, { replace: true });
  }, [params, setParams]);

  const dismiss = useCallback(() => {
    if (reduced) {
      clearDemo();
      return;
    }
    setLeaving(true);
    timer.current = window.setTimeout(clearDemo, 160);
  }, [clearDemo, reduced]);

  useEffect(() => {
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  useEffect(() => {
    if (!step) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") dismiss();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, dismiss]);

  // Deep links (e.g. /analytics?demo=7#agreement) scroll their target into view.
  useEffect(() => {
    if (!step) return;
    if (location.hash) {
      const el = document.getElementById(location.hash.slice(1));
      if (el) {
        el.scrollIntoView({ block: "start" });
        return;
      }
    }
    // A page that opens one of its own sections (?open=transcript, ?open=memory) scrolls
    // itself there; the overlay leaves it where it landed.
    if (new URLSearchParams(location.search).get("open")) return;
    window.scrollTo({ top: 0 });
  }, [step, location.pathname, location.hash, location.search]);

  // Live mode: steps 3 and 4 open a real person and a real saved call, found after the demo
  // opens. A deep link (or a Next clicked before the lookup finished) is moved to that page
  // once the lookup resolves; the demo-cohort steps are left exactly where they are.
  const liveTargetPath =
    step && liveMode && liveTargets && (step === 3 || step === 4)
      ? demoStepView(step, ids, true, liveTargets).path
      : null;
  useEffect(() => {
    if (!liveTargetPath) return;
    const want = liveTargetPath.split(/[?#]/)[0];
    if (location.pathname !== want) navigate(liveTargetPath, { replace: true });
  }, [liveTargetPath, location.pathname, navigate]);

  if (!step) return null;
  const current = demoStepView(step, ids, liveMode, targets);
  const isLast = step === DEMO_TOTAL;

  const go = (n: number) => {
    setLeaving(false);
    navigate(demoStepView(n, ids, liveMode, targets).path);
  };

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-0 z-50 px-3 pb-3 sm:px-6 sm:pb-6">
      <div
        role="region"
        aria-label={`Guided demo, step ${step} of ${DEMO_TOTAL}`}
        data-testid="guided-demo"
        className={cn("vd-demo", leaving ? "animate-overlay-out" : "animate-overlay-in")}
      >
        <div key={step} className="animate-step">
          <div className="flex items-center justify-between gap-4">
            <span className="vd-demo-eyebrow">
              Guided demo · Step {step} of {DEMO_TOTAL}
            </span>
            <button
              type="button"
              onClick={dismiss}
              aria-label="Dismiss guided demo"
              className="vd-demo-close"
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
          <div className="vd-demo-bar" aria-hidden="true">
            {DEMO_STEPS.map((s) => (
              <span
                key={s.n}
                className={cn("vd-demo-seg", s.n < step && "is-done", s.n === step && "is-current")}
              />
            ))}
          </div>
          <h2 className="vd-demo-title">{current.title}</h2>
          <p className="vd-demo-body">{current.body}</p>
        </div>
        <div className="mt-5 flex items-center justify-between gap-3">
          <Button variant="secondary" size="sm" onClick={() => go(step - 1)} disabled={step === 1}>
            <ArrowLeft aria-hidden="true" />
            Back
          </Button>
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={dismiss}>
              Exit demo
            </Button>
            {isLast ? (
              <Button size="sm" onClick={dismiss}>
                <Check aria-hidden="true" />
                Finish
              </Button>
            ) : (
              <Button size="sm" onClick={() => go(step + 1)}>
                Next
                <ArrowRight aria-hidden="true" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
