import { useCallback, useEffect, useRef, useState } from "react";
import type { DemoCallResponse } from "./types";

/**
 * Demo call client: the "Call again" flow on Today.
 *   POST /api/v2/demo/call              {resident_id} → 201 DemoCallResponse (state "connecting")
 *   GET  /api/v2/demo/call/{call_id}    → DemoCallResponse (polled every ~700 ms while open)
 *   POST /api/v2/demo/call/{call_id}/cancel
 *   POST /api/v2/demo/call/{call_id}/complete   (simulated mode only: "Finish now")
 * Every field shown in the toast comes from these responses; nothing is invented client-side.
 */

export const POLL_MS = 700;
/** Real calls poll GET once a second (the call page keeps its own meters). */
export const LIVE_POLL_MS = 1000;

/**
 * True when this call is a real voice call the dashboard can host in the overlay: the POST
 * (or the latest GET) says mode "live" and carries a live.page_url to embed. Simulated
 * calls, older backends without the `live` object and failed launches stay on the toast.
 */
export function isLiveCall(call: Pick<DemoCallResponse, "mode" | "live"> | null | undefined): boolean {
  return !!call && call.mode === "live" && typeof call.live?.page_url === "string" && call.live.page_url.trim() !== "";
}

async function readJson(res: Response): Promise<Record<string, unknown> | null> {
  try {
    const body = (await res.json()) as unknown;
    return body && typeof body === "object" ? (body as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function errorDetail(body: Record<string, unknown> | null, fallback: string): string {
  const detail = body && typeof body.detail === "string" ? body.detail : null;
  return detail && detail.trim() ? detail : fallback;
}

export async function startDemoCall(residentId: string, signal?: AbortSignal): Promise<DemoCallResponse> {
  const res = await fetch("/api/v2/demo/call", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ resident_id: residentId }),
    signal,
  });
  const body = await readJson(res);
  if (!res.ok || !body) {
    throw new Error(errorDetail(body, "Could not start the call. Try again shortly."));
  }
  return body as unknown as DemoCallResponse;
}

export async function fetchDemoCall(callId: string, signal?: AbortSignal): Promise<DemoCallResponse> {
  const res = await fetch(`/api/v2/demo/call/${encodeURIComponent(callId)}`, {
    headers: { Accept: "application/json" },
    signal,
  });
  const body = await readJson(res);
  if (!res.ok || !body) {
    throw new Error(errorDetail(body, "Could not read the call. Try again shortly."));
  }
  return body as unknown as DemoCallResponse;
}

export async function cancelDemoCall(callId: string): Promise<void> {
  await fetch(`/api/v2/demo/call/${encodeURIComponent(callId)}/cancel`, {
    method: "POST",
    headers: { Accept: "application/json" },
  });
}

export async function completeDemoCall(callId: string): Promise<void> {
  await fetch(`/api/v2/demo/call/${encodeURIComponent(callId)}/complete`, {
    method: "POST",
    headers: { Accept: "application/json" },
  });
}

/** True once the call reached a state where nothing more will change. */
export function isCallClosed(call: Pick<DemoCallResponse, "state"> | null | undefined): boolean {
  return !!call && (call.state === "completed" || call.state === "failed");
}

/** 134 → "02:14". */
export function fmtClock(totalSeconds: number | null | undefined): string {
  const s = Math.max(0, Math.floor(Number.isFinite(totalSeconds ?? NaN) ? (totalSeconds as number) : 0));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

/** "Harold Cohort" → "HC". */
export function initials(name: string | null | undefined): string {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  const first = parts[0]![0] ?? "";
  const last = parts.length > 1 ? (parts[parts.length - 1]![0] ?? "") : "";
  return (first + last).toUpperCase();
}

/** "Harold Cohort" → "Harold". */
export function firstName(name: string | null | undefined): string {
  return (name ?? "").trim().split(/\s+/)[0] ?? "";
}

export interface DemoCallHandle {
  call: DemoCallResponse | null;
  /** Resident whose "Call again" POST is in flight. */
  startingId: string | null;
  /** Quiet inline error when the POST (or the poll) fails. */
  error: string | null;
  /** True while a call toast is open and the call is still going. */
  active: boolean;
  start: (residentId: string) => void;
  cancel: () => void;
  finishNow: () => void;
  dismiss: () => void;
}

/**
 * Holds the one demo call shown in the CallToast on Today. Polls GET every POLL_MS while the
 * call is open, stops at completed/failed, and calls `onCompleted` once when it completes
 * (so the page reloads the portfolio). `onCompleted` is kept in a ref so a new callback
 * identity never restarts the poll.
 */
export function useDemoCall(onCompleted: () => void): DemoCallHandle {
  const [call, setCall] = useState<DemoCallResponse | null>(null);
  const [startingId, setStartingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const completedRef = useRef(onCompleted);
  completedRef.current = onCompleted;
  const callIdRef = useRef<string | null>(null);
  const startAbortRef = useRef<AbortController | null>(null);
  const reloadedForRef = useRef<string | null>(null);

  const start = useCallback((residentId: string) => {
    startAbortRef.current?.abort();
    const controller = new AbortController();
    startAbortRef.current = controller;
    setStartingId(residentId);
    setError(null);
    startDemoCall(residentId, controller.signal)
      .then((res) => {
        if (controller.signal.aborted) return;
        callIdRef.current = res.call_id;
        setCall(res);
      })
      .catch((e: unknown) => {
        if (controller.signal.aborted) return;
        setError(e instanceof Error && e.message ? e.message : "Could not start the call. Try again shortly.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setStartingId(null);
      });
  }, []);

  const callId = call?.call_id ?? null;
  const state = call?.state ?? null;
  const mode = call?.mode ?? null;

  // Poll GET every POLL_MS (every LIVE_POLL_MS for a real call) while the call is
  // connecting / on call / wrapping up.
  useEffect(() => {
    if (!callId || !state || state === "completed" || state === "failed") return;
    let alive = true;
    let inFlight = false;
    const tick = () => {
      if (inFlight) return;
      inFlight = true;
      fetchDemoCall(callId)
        .then((next) => {
          if (!alive) return;
          setCall((prev) => {
            if (!prev || prev.call_id !== callId) return prev;
            // A GET without the live block (older backend) keeps the one the POST gave us.
            return { ...next, live: next.live ?? prev.live ?? null };
          });
        })
        .catch(() => {
          /* transient poll failure: keep the last good state, try again next tick */
        })
        .finally(() => {
          inFlight = false;
        });
    };
    const id = window.setInterval(tick, mode === "live" ? LIVE_POLL_MS : POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [callId, state, mode]);

  // Once the call completes, refresh the dashboard (portfolio re-fetch), once per call.
  useEffect(() => {
    if (call && call.state === "completed" && reloadedForRef.current !== call.call_id) {
      reloadedForRef.current = call.call_id;
      completedRef.current();
    }
  }, [call]);

  const cancel = useCallback(() => {
    const id = callIdRef.current;
    if (id) {
      void cancelDemoCall(id).catch(() => {
        /* closing the toast is what matters; the server call times out on its own */
      });
    }
    callIdRef.current = null;
    setCall(null);
    setError(null);
  }, []);

  const finishNow = useCallback(() => {
    const id = callIdRef.current;
    if (id) {
      void completeDemoCall(id).catch(() => {
        /* the next poll reports the real state */
      });
    }
  }, []);

  const dismiss = useCallback(() => {
    callIdRef.current = null;
    setCall(null);
  }, []);

  const active = !!call && call.state !== "completed" && call.state !== "failed";

  return { call, startingId, error, active, start, cancel, finishNow, dismiss };
}
