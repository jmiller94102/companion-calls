import { AudioLines, Check, Info, PanelRight, PanelRightClose, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { CrossFade } from "@/components/motion/Motion";
import { firstName, fmtClock, initials } from "@/lib/demoCall";
import { usePrefersReducedMotion } from "@/lib/motion";
import type { DemoCallResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { MessageBubble } from "./MessageBubble";

const BARS = 40;
const FLAT = 0.08;
/** localStorage key for the "dock to the right sidebar" preference ("1" docked, "0" floating). */
export const DOCK_KEY = "vd-call-dock";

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
const GATE_HELP = "The browser noise gate mutes quiet background sound before it reaches the companion.";

export const STATE_LABEL: Record<string, string> = {
  connecting: "Connecting…",
  on_call: "On call",
  wrap_up: "Wrap-up",
  completed: "Done",
  failed: "Failed",
};

export const STATE_TONE: Record<string, string> = {
  connecting: "neutral",
  on_call: "live",
  wrap_up: "drift",
  completed: "good",
  failed: "urgent",
};

/** Mission progress indicator: a gentle fill that reaches done on completion (decorative). */
const MISSION_PROGRESS: Record<string, number> = {
  connecting: 8,
  on_call: 55,
  wrap_up: 85,
  completed: 100,
  failed: 55,
};

/** 40 bars from the API's rolling `levels` window (last 40), clamped to 0–1. Flat unless audio is live. */
function barLevels(levels: number[] | null | undefined, live: boolean): number[] {
  const out = new Array<number>(BARS).fill(FLAT);
  if (!live) return out;
  const src = Array.isArray(levels) ? levels.slice(-BARS) : [];
  const offset = BARS - src.length;
  src.forEach((v, i) => {
    const n = typeof v === "number" && Number.isFinite(v) ? Math.max(0, Math.min(1, v)) : 0;
    out[offset + i] = Math.max(FLAT, n);
  });
  return out;
}

export function placeText(resident: DemoCallResponse["resident"]): string {
  const floor = resident.floor_label?.trim() || (typeof resident.floor === "number" ? `Floor ${resident.floor}` : "");
  return [resident.room, floor].filter(Boolean).join(" · ");
}

export function minutesText(call: DemoCallResponse): string | null {
  const d = call.outcome?.duration_min;
  if (typeof d === "number" && Number.isFinite(d)) return `${d.toFixed(1)} min`;
  if (typeof call.elapsed_s === "number" && Number.isFinite(call.elapsed_s)) return `${(call.elapsed_s / 60).toFixed(1)} min`;
  return null;
}

/** Outcome lines on completion: only facts the response carries (completed, mission, report). */
export function outcomeLines(call: DemoCallResponse): string[] {
  const lines: string[] = [];
  const completed = call.outcome?.completed !== false;
  if (completed) lines.push(`${firstName(call.resident.name)} moved to Completed`);
  if (completed && call.mission) lines.push("Mission complete");
  if (call.report) lines.push("Report added to Community pulse");
  return lines;
}

/**
 * The demo call card that floats bottom-right (full-width bottom sheet on mobile) while a
 * call from "Call again" is running: resident header with a state chip and LIVE dot, the
 * live waveform and timer, the noise gate row, the message thread, the mission line and
 * the footer (Cancel / Wrapping up… / completed confirmation with View transcript + Done).
 * Every value is the API's. The page behind stays usable.
 *
 * While a call is active the card is tall (min(78vh, 720px) on desktop) and the Messages
 * thread fills it and scrolls; completed/failed keep their natural height. The header's dock
 * button snaps the card to a full-height right sidebar (the conversation is the star), and
 * the choice is remembered in localStorage for the next call.
 */
export function CallToast({
  call,
  onCancel,
  onFinishNow,
  onDismiss,
  onViewTranscript,
  onOpenResident,
}: {
  call: DemoCallResponse;
  onCancel: () => void;
  onFinishNow: () => void;
  onDismiss: () => void;
  onViewTranscript: () => void;
  /** Optional: open the called resident's page (shown on the completed card when the id is known). */
  onOpenResident?: () => void;
}) {
  const reduced = usePrefersReducedMotion();
  const threadRef = useRef<HTMLDivElement | null>(null);
  const [docked, setDocked] = useState<boolean>(readDockPref);
  const toggleDock = useCallback(() => {
    setDocked((prev) => {
      const next = !prev;
      writeDockPref(next);
      return next;
    });
  }, []);
  const turns = call.transcript ?? [];
  const state = call.state;
  const live = state === "on_call";
  const closed = state === "completed" || state === "failed";
  const residentFirst = firstName(call.resident.name) || "Resident";
  const bars = barLevels(call.levels, live || state === "wrap_up");
  const gate = call.noise_filter;
  const gateLevel = gate?.level === "closed" ? "closed" : "open";
  const progress = MISSION_PROGRESS[state] ?? 0;
  const elapsed = typeof call.elapsed_s === "number" ? call.elapsed_s : 0;
  const tone = STATE_TONE[state] ?? "neutral";

  // Newest turns scroll into view as they arrive.
  useEffect(() => {
    const el = threadRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns.length]);

  return (
    <section
      className={cn(
        "vd-call-toast",
        !reduced && "vd-call-toast--in",
        live && "is-live",
        state === "completed" && "is-done",
        !closed && "is-active",
        docked && "is-docked",
      )}
      role="dialog"
      aria-label={`Call with ${call.resident.name}`}
      data-testid="vd-call-toast"
      data-state={state}
      data-mode={call.mode}
    >
      <header className="vd-call-head">
        <span className="vd-call-avatar" aria-hidden="true">
          {initials(call.resident.name)}
        </span>
        <div className="vd-call-who">
          <p className="vd-call-name" data-testid="vd-call-name">
            {call.resident.name}
          </p>
          <p className="vd-call-place" data-testid="vd-call-place">
            {placeText(call.resident)}
          </p>
        </div>
        <div className="vd-call-head-right">
          {live ? (
            <span className="vd-call-live" data-testid="vd-call-live">
              <span aria-hidden="true" className="vd-live-dot" />
              LIVE
            </span>
          ) : null}
          <div className="vd-call-state" data-testid="vd-call-state" data-state={state}>
            <CrossFade id={state}>
              <span className={cn("vd-status-chip", `vd-call-chip--${tone}`)}>{STATE_LABEL[state] ?? state}</span>
            </CrossFade>
          </div>
          <button
            type="button"
            className="vd-call-x vd-call-dock"
            aria-label={docked ? "Undock call" : "Dock call to the side"}
            aria-pressed={docked}
            title={docked ? "Undock call" : "Dock call to the side"}
            data-testid="vd-call-dock"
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
            aria-label={closed ? "Close call panel" : "Cancel call and close"}
            data-testid="vd-call-close"
            onClick={closed ? onDismiss : onCancel}
          >
            <X aria-hidden="true" size={15} strokeWidth={2.25} />
          </button>
        </div>
      </header>

      <div className="vd-call-wave-row">
        <div
          className="vd-call-wave"
          role="img"
          aria-label={live || state === "wrap_up" ? "Call audio level" : "Call audio level, quiet"}
          data-testid="vd-call-wave"
          data-live={live ? "true" : "false"}
        >
          {bars.map((v, i) => (
            <span
              key={i}
              className="vd-call-bar"
              data-testid="vd-call-bar"
              style={
                reduced
                  ? { transform: `scaleY(${v})` }
                  : { transform: `scaleY(${v})`, transition: "transform 180ms cubic-bezier(0.2, 0.8, 0.2, 1)" }
              }
            />
          ))}
        </div>
        <span className="vd-call-timer" data-testid="vd-call-timer" aria-label={`Call time ${fmtClock(elapsed)}`}>
          {fmtClock(elapsed)}
        </span>
      </div>

      <div className="vd-call-gate" data-testid="vd-call-gate" data-level={gateLevel}>
        <span className="vd-call-gate-pill">
          <AudioLines aria-hidden="true" size={13} strokeWidth={2.1} />
          <span data-testid="vd-call-gate-label">{gate?.label || "Noise gate"}</span>
        </span>
        <span
          className={cn("vd-call-gate-state", gateLevel === "closed" ? "is-closed" : "is-open")}
          data-testid="vd-call-gate-level"
        >
          <span aria-hidden="true" className="vd-call-gate-dot" />
          {gateLevel === "closed" ? "closed — background noise" : "open"}
        </span>
        <span className="vd-call-info" role="img" aria-label={GATE_HELP} title={GATE_HELP} data-testid="vd-call-gate-info">
          <Info aria-hidden="true" size={12} strokeWidth={2.1} />
        </span>
      </div>

      <div className="vd-call-messages">
        <div className="vd-call-messages-head">
          <span className="vd-eyebrow">Messages</span>
          <span className="vd-call-turn-count" data-testid="vd-call-turn-count">
            {turns.length} {turns.length === 1 ? "turn" : "turns"}
          </span>
        </div>
        <div className="vd-call-thread vd-scroll" ref={threadRef} data-testid="vd-call-thread" aria-live="polite">
          {turns.length === 0 ? (
            <p className="vd-call-thread-empty" data-testid="vd-call-thread-empty">
              {state === "connecting" ? "Connecting the call…" : "Waiting for the first words…"}
            </p>
          ) : (
            <ol className="vd-msg-list">
              {turns.map((t, i) => (
                <MessageBubble
                  key={`${t.i}-${t.speaker}-${i}`}
                  index={i}
                  speaker={t.speaker}
                  label={t.speaker === "resident" ? residentFirst : "Companion"}
                  text={t.text}
                  testId="vd-call-bubble"
                />
              ))}
            </ol>
          )}
        </div>
        <div aria-hidden="true" className="vd-fade vd-fade--wash" />
      </div>

      {call.mission ? (
        <div className="vd-call-mission" data-testid="vd-call-mission">
          <span className="vd-call-mission-text">
            Mission · <b>{call.mission.title}</b>
          </span>
          <span className="vd-call-mission-track" aria-hidden="true">
            <span
              className="vd-call-mission-fill"
              data-testid="vd-call-mission-fill"
              style={reduced ? { width: `${progress}%` } : { width: `${progress}%`, transition: "width 420ms cubic-bezier(0.32, 0.72, 0, 1)" }}
            />
          </span>
        </div>
      ) : null}

      {state === "completed" ? (
        <div className="vd-call-done" data-testid="vd-call-done">
          <div className="vd-call-done-head">
            <span className="vd-call-done-check" aria-hidden="true">
              <Check size={14} strokeWidth={2.75} />
            </span>
            <div className="vd-call-done-text">
              <p className="vd-call-done-title" data-testid="vd-call-done-title">
                Call completed{minutesText(call) ? ` · ${minutesText(call)}` : ""}
              </p>
              {outcomeLines(call).length > 0 ? (
                <p className="vd-call-outcome" data-testid="vd-call-outcome">
                  {outcomeLines(call).join(" · ")}
                </p>
              ) : null}
            </div>
          </div>
          <div className="vd-call-foot">
            <button type="button" className="vd-call-btn vd-call-btn--primary" data-testid="vd-call-view-transcript" onClick={onViewTranscript}>
              View transcript
            </button>
            {onOpenResident && call.resident?.id ? (
              <button
                type="button"
                className="vd-call-btn vd-call-btn--quiet"
                data-testid="vd-call-open-resident"
                onClick={onOpenResident}
              >
                Open resident
              </button>
            ) : null}
            <button type="button" className="vd-call-btn vd-call-btn--quiet" data-testid="vd-call-done-btn" onClick={onDismiss}>
              Done
            </button>
          </div>
        </div>
      ) : state === "failed" ? (
        <div className="vd-call-failed" data-testid="vd-call-failed">
          <p className="vd-call-error" role="alert">
            The call could not be completed. The resident is still on the list.
          </p>
          <div className="vd-call-foot">
            <button type="button" className="vd-call-btn vd-call-btn--quiet" data-testid="vd-call-failed-close" onClick={onDismiss}>
              Close
            </button>
          </div>
        </div>
      ) : state === "wrap_up" ? (
        <div className="vd-call-foot">
          <span className="vd-call-wrapping" data-testid="vd-call-wrapping" role="status">
            Wrapping up…
          </span>
        </div>
      ) : (
        <div className="vd-call-foot">
          {call.mode === "simulated" ? (
            <button type="button" className="vd-call-btn vd-call-btn--quiet" data-testid="vd-call-finish" onClick={onFinishNow}>
              Finish now
            </button>
          ) : null}
          <button type="button" className="vd-call-btn vd-call-btn--text" data-testid="vd-call-cancel" onClick={onCancel}>
            Cancel
          </button>
        </div>
      )}
    </section>
  );
}
