import { Check, Loader, PanelRight, PanelRightClose, PhoneOff, X } from "lucide-react";
import { useEffect, useState } from "react";
import { CrossFade, Fade, SlideIn } from "@/components/motion/Motion";
import { firstName, fmtClock, initials } from "@/lib/demoCall";
import type { DemoCallResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { DOCK_KEY, minutesText, placeText, STATE_LABEL, STATE_TONE } from "./CallToast";

const MIC_HELP = "Your microphone is used only for this call. Allow microphone access when your browser asks.";

/** The dock preference is shared with the simulated CallToast (same localStorage key). */
function readDockPref(): boolean {
  try {
    return typeof window !== "undefined" && window.localStorage.getItem(DOCK_KEY) === "1";
  } catch {
    return false;
  }
}

function writeDockPref(on: boolean): void {
  try {
    window.localStorage.setItem(DOCK_KEY, on ? "1" : "0");
  } catch {
    /* storage unavailable (private mode, tests): the toggle still works for this call */
  }
}

/** Outcome facts on a real call: only what the response carries (cohort move, mission, report). */
function doneFacts(call: DemoCallResponse): string[] {
  const lines: string[] = [];
  const completed = call.outcome?.completed !== false;
  if (call.outcome && completed) {
    lines.push(`${firstName(call.resident.name)} moved to Completed`);
    if (call.mission) lines.push("Mission complete");
  }
  if (call.report) lines.push("Report added to Community pulse");
  return lines;
}

/**
 * Centered overlay dialog that hosts a REAL voice call (mode "live", live.page_url): the
 * dashboard-proxied call page runs in an iframe (mic capture, speaker/mic meters, its own
 * transcript and noise-gate slider), framed in Quiet Ledger chrome — resident monogram and
 * name, room · floor (or "Live call"), pulsing LIVE dot, cross-fading state chip, mono timer,
 * × close, a microphone helper line and a quiet End call button (two-step "End call?" while
 * on call). On completion the iframe is replaced by the completed block (Call completed · X
 * min + outcome facts + View transcript / Done); on failure by a quiet error and Close.
 * Closing while the call is running cancels it (no orphaned audio). Reduced motion: instant.
 */
export function RealCallOverlay({
  call,
  onEnd,
  onDismiss,
  onViewTranscript,
}: {
  call: DemoCallResponse;
  /** End the call now: POST cancel, remove the iframe, close the overlay. */
  onEnd: () => void;
  /** Close the overlay without cancelling (completed / failed). */
  onDismiss: () => void;
  /** Open the call's transcript page (/calls/:id). */
  onViewTranscript: () => void;
}) {
  const state = call.state;
  const live = state === "on_call";
  const closed = state === "completed" || state === "failed";
  const done = state === "completed";
  const pageUrl = call.live?.page_url ?? "";
  const name = call.resident?.name || "Resident";
  const place = placeText(call.resident) || "Live call";
  const elapsed = typeof call.elapsed_s === "number" ? call.elapsed_s : 0;
  const tone = STATE_TONE[state] ?? "neutral";
  const turns = call.transcript ?? [];
  const facts = done ? doneFacts(call) : [];
  const [loaded, setLoaded] = useState(false);
  const [armed, setArmed] = useState(false);
  const [docked, setDocked] = useState<boolean>(() => readDockPref());
  const toggleDock = () => {
    setDocked((on) => {
      const next = !on;
      writeDockPref(next);
      return next;
    });
  };

  // The two-step confirm resets whenever the call changes state.
  useEffect(() => {
    setArmed(false);
  }, [state]);

  // Esc closes: cancels a running call, dismisses a finished one.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      if (closed) onDismiss();
      else onEnd();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [closed, onDismiss, onEnd]);

  const onEndClick = () => {
    if (state === "on_call" && !armed) {
      setArmed(true);
      return;
    }
    onEnd();
  };

  return (
    <Fade className={cn("vd-realcall-backdrop", docked && "is-docked")} data-testid="vd-realcall-backdrop">
      <SlideIn
        as="div"
        className={cn("vd-realcall", !closed && "is-active", done && "is-done", docked && "is-docked")}
        role="dialog"
        aria-modal={docked ? "false" : "true"}
        aria-labelledby="vd-realcall-title"
        aria-describedby={closed ? undefined : "vd-realcall-help"}
        data-testid="vd-realcall"
        data-state={state}
        data-mode={call.mode}
      >
        <header className="vd-call-head vd-realcall-head">
          <span className="vd-call-avatar" aria-hidden="true">
            {initials(name)}
          </span>
          <div className="vd-call-who">
            <p className="vd-call-name" id="vd-realcall-title" data-testid="vd-realcall-name">
              {name}
            </p>
            <p className="vd-call-place" data-testid="vd-realcall-place">
              {place}
            </p>
          </div>
          <div className="vd-call-head-right">
            {live ? (
              <span className="vd-call-live" data-testid="vd-realcall-live">
                <span aria-hidden="true" className="vd-live-dot" />
                LIVE
              </span>
            ) : null}
            <div className="vd-call-state" data-testid="vd-realcall-state" data-state={state}>
              <CrossFade id={state}>
                <span className={cn("vd-status-chip", `vd-call-chip--${tone}`)}>{STATE_LABEL[state] ?? state}</span>
              </CrossFade>
            </div>
            <span className="vd-realcall-timer" data-testid="vd-realcall-timer" aria-label={`Call time ${fmtClock(elapsed)}`}>
              {fmtClock(elapsed)}
            </span>
            <button
              type="button"
              className="vd-call-x vd-call-dock"
              aria-label={docked ? "Undock call" : "Dock call to the side"}
              aria-pressed={docked}
              title={docked ? "Undock call" : "Dock call to the side"}
              data-testid="vd-real-dock"
              onClick={toggleDock}
            >
              {docked ? (
                <PanelRightClose aria-hidden="true" size={15} strokeWidth={2.1} />
              ) : (
                <PanelRight aria-hidden="true" size={15} strokeWidth={2.1} />
              )}
            </button>
            <button
              type="button"
              className="vd-call-x"
              aria-label={closed ? "Close call window" : "End call and close"}
              data-testid="vd-realcall-close"
              onClick={closed ? onDismiss : onEnd}
            >
              <X aria-hidden="true" size={15} strokeWidth={2.25} />
            </button>
          </div>
        </header>

        {closed ? (
          done ? (
            <div className="vd-realcall-done" data-testid="vd-realcall-done">
              <div className="vd-call-done-head">
                <span className="vd-call-done-check" aria-hidden="true">
                  <Check size={14} strokeWidth={2.75} />
                </span>
                <div className="vd-call-done-text">
                  <p className="vd-call-done-title" data-testid="vd-realcall-done-title">
                    Call completed{minutesText(call) ? ` · ${minutesText(call)}` : ""}
                  </p>
                  {facts.length > 0 ? (
                    <p className="vd-call-outcome" data-testid="vd-realcall-outcome">
                      {facts.join(" · ")}
                    </p>
                  ) : null}
                </div>
              </div>
              <div className="vd-call-foot">
                {turns.length > 0 ? (
                  <button
                    type="button"
                    className="vd-call-btn vd-call-btn--primary"
                    data-testid="vd-realcall-view-transcript"
                    onClick={onViewTranscript}
                  >
                    View transcript
                  </button>
                ) : null}
                <button
                  type="button"
                  className="vd-call-btn vd-call-btn--quiet"
                  data-testid="vd-realcall-done-btn"
                  onClick={onDismiss}
                >
                  Done
                </button>
              </div>
            </div>
          ) : (
            <div className="vd-realcall-failed" data-testid="vd-realcall-failed">
              <p className="vd-call-error" role="alert">
                The call could not be completed. The resident is still on the list.
              </p>
              <div className="vd-call-foot">
                <button
                  type="button"
                  className="vd-call-btn vd-call-btn--quiet"
                  data-testid="vd-realcall-failed-close"
                  onClick={onDismiss}
                >
                  Close
                </button>
              </div>
            </div>
          )
        ) : (
          <>
            <div className="vd-realcall-well" data-testid="vd-realcall-well">
              {pageUrl ? (
                <iframe
                  key={pageUrl}
                  className="vd-realcall-frame"
                  data-testid="vd-realcall-frame"
                  src={pageUrl}
                  title={`Live call with ${name}`}
                  allow="microphone; autoplay; camera"
                  sandbox="allow-scripts allow-same-origin allow-forms allow-modals allow-popups"
                  onLoad={() => setLoaded(true)}
                />
              ) : null}
              {!loaded ? (
                <div className="vd-realcall-loading" role="status" data-testid="vd-realcall-loading">
                  <Loader aria-hidden="true" className="vd-action-spin" size={18} strokeWidth={2.25} />
                  <span>Connecting your call…</span>
                </div>
              ) : null}
            </div>
            <p className="vd-realcall-help" id="vd-realcall-help" data-testid="vd-realcall-help">
              {MIC_HELP}
            </p>
            <footer className="vd-realcall-foot">
              {state === "wrap_up" ? (
                <span className="vd-call-wrapping" data-testid="vd-realcall-wrapping" role="status">
                  Wrapping up…
                </span>
              ) : (
                <span className="vd-realcall-hint">Closing this window ends the call.</span>
              )}
              <button
                type="button"
                className={cn("vd-call-btn", armed ? "vd-call-btn--danger" : "vd-call-btn--primary")}
                data-testid="vd-realcall-end"
                data-armed={armed ? "true" : undefined}
                onClick={onEndClick}
              >
                <PhoneOff aria-hidden="true" size={13} strokeWidth={2.25} />
                {armed ? "End call?" : "End call"}
              </button>
            </footer>
          </>
        )}
      </SlideIn>
    </Fade>
  );
}
