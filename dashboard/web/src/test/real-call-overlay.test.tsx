import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DemoCallResponse } from "@/lib/types";
import portfolio from "./fixtures/portfolio.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Real call overlay ("Call again" when POST /api/v2/demo/call answers mode "live"
 * with live.page_url): the centered dialog hosts the dashboard-proxied call page in an
 * iframe, follows GET /api/v2/demo/call/{id} every second, ends through /cancel, shows
 * the completed block and reloads the portfolio; simulated responses keep the CallToast.
 * ------------------------------------------------------------------------- */

const HOWARD = { resident_id: "res-howard", name: "Howard Cohort", room: "G-201", floor: 1, floor_label: "Floor 1" };
const MAE = { resident_id: "res-mae", name: "Mae Lindqvist", room: "G-202", floor: 1, floor_label: "Floor 1" };
const HOWARD_RESIDENT = { id: HOWARD.resident_id, name: HOWARD.name, room: HOWARD.room, floor: HOWARD.floor, floor_label: HOWARD.floor_label };
const MISSION = { id: "m-1", title: "Feedback on the Fireworks Nexus Buildathon" };
const PAGE_URL = "/call?call_id=demo1";
const LIVE_BLOCK = { page_url: PAGE_URL, ws_url: "/ws" };

const HOWARD_ATTENTION = {
  resident_id: HOWARD.resident_id,
  name: HOWARD.name,
  room: HOWARD.room,
  floor: HOWARD.floor,
  floor_label: HOWARD.floor_label,
  pill: "not_reached",
  pill_label: "Not reached",
  detail: "Tried 2 times this morning — no answer.",
  urgent: true,
  suggested_action: "call_again",
};
const MAE_ATTENTION = {
  resident_id: MAE.resident_id,
  name: MAE.name,
  room: MAE.room,
  floor: MAE.floor,
  floor_label: MAE.floor_label,
  pill: "not_feeling_well",
  pill_label: "Not feeling well",
  detail: "Said she had a poor night's sleep.",
  urgent: false,
  suggested_action: "check_in",
};

const CALL_HOWARD_MISSED = { ...HOWARD, scheduled_at: "2026-12-06T08:00:00", status: "missed", duration_min: null };
const CALL_HOWARD_DONE = { ...HOWARD, scheduled_at: "2026-12-06T08:00:00", status: "completed", duration_min: 6.2 };
const CALL_MAE_DONE = { ...MAE, scheduled_at: "2026-12-06T08:10:00", status: "completed", duration_min: 7 };

const TODAY_BEFORE = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 76,
  pending: 14,
  not_reached_count: 10,
  not_reached: [{ ...HOWARD, wing: "Maple Hall", attempts: 2, status: "missed" }],
  calls: [CALL_HOWARD_MISSED, CALL_MAE_DONE],
};
const TODAY_AFTER = {
  ...TODAY_BEFORE,
  completed: 77,
  pending: 13,
  not_reached_count: 9,
  not_reached: [],
  calls: [CALL_HOWARD_DONE, CALL_MAE_DONE],
};
const COUNTS_BEFORE = { not_reached: 10, not_feeling_well: 1, feeling_down: 0, memory_slip: 0, off_routine: 0, doing_fine: 88 };
const COUNTS_AFTER = { ...COUNTS_BEFORE, not_reached: 9, doing_fine: 89 };

const BEFORE = {
  ...portfolio,
  today: TODAY_BEFORE,
  attention: [HOWARD_ATTENTION, MAE_ATTENTION],
  attention_counts: COUNTS_BEFORE,
};
const AFTER = {
  ...portfolio,
  today: TODAY_AFTER,
  attention: [MAE_ATTENTION],
  attention_counts: COUNTS_AFTER,
};

const TRANSCRIPT_ON_CALL = [
  { i: 0, speaker: "companion", text: "Good morning, Howard. It's nice to hear your voice.", at_ms: 400 },
  { i: 1, speaker: "resident", text: "Morning! I was just putting the kettle on.", at_ms: 3200 },
];
const REPORT = {
  summary: "Residents liked the hands-on demos.",
  themes: ["hands-on demos"],
  quote: "The robot demo was the highlight of my week.",
  sentiment: "positive",
};

function liveBody(state: string, over: Partial<DemoCallResponse> = {}): DemoCallResponse {
  const base: DemoCallResponse = {
    call_id: "live-1",
    mode: "live",
    state,
    elapsed_s: 0,
    resident: HOWARD_RESIDENT,
    noise_filter: { enabled: true, level: "open", label: "Browser noise gate" },
    levels: [],
    transcript: [],
    mission: MISSION,
    report: null,
    outcome: null,
    live: LIVE_BLOCK,
    live_resident_id: HOWARD.resident_id,
    live_call_id: "live-1",
  };
  return { ...base, ...over };
}

const LIVE_CONNECTING = liveBody("connecting");
const LIVE_ON_CALL = liveBody("on_call", { elapsed_s: 134, transcript: TRANSCRIPT_ON_CALL });
const LIVE_COMPLETED = liveBody("completed", {
  elapsed_s: 324,
  transcript: TRANSCRIPT_ON_CALL,
  report: REPORT,
  outcome: { completed: true, duration_min: 5.4, updated: { today_completed: 77 } },
});
const LIVE_FAILED = liveBody("failed", { elapsed_s: 8 });

interface Reply {
  status?: number;
  body: unknown;
}

function stubFetch(handler: (method: string, url: string, init?: RequestInit) => Reply | Promise<Reply>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const r = await handler(method, url, init);
    return new Response(JSON.stringify(r.body), {
      status: r.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

/* ---------- Live-mode portfolio fixtures (one resident, live_today block) ---------- */

const NORA = "633f7d73-bac7-42d0-a4a6-8772ef99dc36";
const ENVELOPE = {
  data_mode: "live",
  sources: ["live", "sim"],
  db: "companion",
  as_of: "2026-12-18T23:31:06.885090+00:00",
  as_of_rule: "latest scheduled call in this data mode, not the wall clock",
};
const LIVE_ALERT_1 = {
  alert_id: "86da3e2a-516c-4bdb-91c6-2fdcf6a4b4f6",
  resident_id: NORA,
  resident: "Nora Fielding",
  level: "same_day",
  kind: "health_concern",
  source: "judge",
  status: "open",
  created_at: new Date(Date.now() - 3 * 3600 * 1000).toISOString(),
  excerpt: [{ text: "My knees are a little bit sore.", speaker: "resident", turn_no: 4 }],
  companion_said: null,
};
const LIVE_ALERT_2 = { ...LIVE_ALERT_1, alert_id: "2c480cec-b7bc-4d0b-8c1d-139e07f8ac2a" };
const LIVE_ALERTS = { ...ENVELOPE, alerts: [LIVE_ALERT_1, LIVE_ALERT_2], flags: [] };
const LIVE_PORTFOLIO = {
  ...ENVELOPE,
  data_source: "live",
  cohort: { present: false, version: "seed-cohort100-v1", residents: 0, note: "cohort overlay not loaded" },
  thresholds: {},
  reason: null,
  week: { start: "2026-12-14", end: "2026-12-20" },
  last_week: null,
  summary: null,
  exceptions: [],
  exceptions_total: 0,
  exceptions_hidden: 0,
  celebrate: [],
  directory: [],
  today: null,
  attention: null,
  attention_counts: null,
  value: null,
  alerts: null,
  drifting: null,
  missions: null,
  pulse: null,
  family: null,
  noi: null,
};
const LIVE_TODAY = {
  date: "2026-12-18",
  as_of: "2026-12-18T23:31:06.885090+00:00",
  residents_total: 1,
  scheduled: 4,
  completed: 3,
  missed: 1,
  pending: 0,
  calls: [
    { resident_id: NORA, name: "Nora Fielding", scheduled_at: "2026-12-18T14:00:00+00:00", status: "completed", duration_min: 5.5, room: null },
    { resident_id: NORA, name: "Nora Fielding", scheduled_at: "2026-12-18T18:00:00+00:00", status: "missed", duration_min: null, room: null },
  ],
  not_reached: [{ resident_id: NORA, name: "Nora Fielding", attempts: 1, room: null }],
  alerts: [LIVE_ALERT_1, LIVE_ALERT_2],
  week: { minutes_in_conversation: 58.1, calls_completed: 11, residents_talked: 1, residents_total: 1 },
  basis: "scheduled calls for the UTC date containing as_of",
};
const LIVE_PORTFOLIO_WITH_TODAY = { ...LIVE_PORTFOLIO, live_today: LIVE_TODAY };
const NORA_RESIDENT = { id: NORA, name: "Nora Fielding", room: "", floor: null, floor_label: null };
const NORA_LIVE_ON_CALL = liveBody("on_call", { resident: NORA_RESIDENT, elapsed_s: 12 });

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Real call overlay (Call again → mode live)", () => {
  it("opens a centered dialog with an iframe of live.page_url, the resident name and the state chip; state transitions update the chip", async () => {
    let getCount = 0;
    const fetchMock = stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_CONNECTING };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") {
        getCount += 1;
        return { body: LIVE_ON_CALL };
      }
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });

    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const overlay = await screen.findByTestId("vd-realcall");
    expect(overlay).toHaveAttribute("role", "dialog");
    expect(overlay).toHaveAttribute("aria-modal", "true");
    expect(overlay).toHaveAttribute("data-mode", "live");
    expect(overlay).toHaveAttribute("data-state", "connecting");
    // The simulated toast is not shown for a real call.
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();

    // The iframe hosts the dashboard-proxied call page with microphone permission.
    const frame = within(overlay).getByTestId("vd-realcall-frame");
    expect(frame.tagName).toBe("IFRAME");
    expect(frame).toHaveAttribute("src", PAGE_URL);
    expect(frame).toHaveAttribute("title", "Live call with Howard Cohort");
    expect(frame.getAttribute("allow")).toContain("microphone");
    expect(frame.getAttribute("allow")).toContain("autoplay");
    expect(frame.getAttribute("sandbox")).toContain("allow-same-origin");
    expect(frame.getAttribute("sandbox")).toContain("allow-scripts");

    // Header: monogram, name, room · floor, state chip, timer, close.
    expect(overlay).toHaveTextContent("HC");
    expect(within(overlay).getByTestId("vd-realcall-name")).toHaveTextContent("Howard Cohort");
    expect(within(overlay).getByTestId("vd-realcall-place")).toHaveTextContent("G-201 · Floor 1");
    expect(within(overlay).getByTestId("vd-realcall-state")).toHaveTextContent("Connecting…");
    expect(within(overlay).getByTestId("vd-realcall-timer")).toHaveTextContent("00:00");
    expect(within(overlay).getByTestId("vd-realcall-close")).toBeInTheDocument();

    // Until the iframe loads, the gentle connecting state sits over the well.
    expect(within(overlay).getByTestId("vd-realcall-loading")).toHaveTextContent("Connecting your call…");
    expect(within(overlay).getByTestId("vd-realcall-help")).toHaveTextContent(
      "Your microphone is used only for this call. Allow microphone access when your browser asks.",
    );
    fireEvent.load(frame);
    expect(within(overlay).queryByTestId("vd-realcall-loading")).toBeNull();

    // First poll (≈1 s): On call — chip cross-fades to On call, LIVE dot, timer from elapsed_s.
    await waitFor(() => expect(within(overlay).getByTestId("vd-realcall-state")).toHaveTextContent("On call"), {
      timeout: 4000,
    });
    expect(overlay).toHaveAttribute("data-state", "on_call");
    expect(within(overlay).getByTestId("vd-realcall-live")).toHaveTextContent("LIVE");
    expect(within(overlay).getByTestId("vd-realcall-live").querySelector(".vd-live-dot")).not.toBeNull();
    expect(within(overlay).getByTestId("vd-realcall-timer")).toHaveTextContent("02:14");
    // The iframe stays mounted through the state change.
    expect(within(overlay).getByTestId("vd-realcall-frame")).toHaveAttribute("src", PAGE_URL);
    expect(within(overlay).getByTestId("vd-realcall-end")).toHaveTextContent("End call");
    expect(getCount).toBeGreaterThanOrEqual(1);
    const posts = fetchMock.mock.calls.filter(([, init]) => (init?.method ?? "GET").toUpperCase() === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0]![0]).toBe("/api/v2/demo/call");
  });

  it("End call asks End call? once while on call, then POSTs cancel, removes the iframe and closes the overlay", async () => {
    let cancelled = 0;
    const fetchMock = stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: LIVE_ON_CALL };
      if (method === "POST" && url === "/api/v2/demo/call/live-1/cancel") {
        cancelled += 1;
        return { body: { ok: true } };
      }
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const overlay = await screen.findByTestId("vd-realcall");
    expect(overlay).toHaveAttribute("data-state", "on_call");
    const end = within(overlay).getByTestId("vd-realcall-end");
    expect(end).toHaveTextContent("End call");

    // First click only arms the confirm; nothing is cancelled yet.
    fireEvent.click(end);
    expect(end).toHaveTextContent("End call?");
    expect(end).toHaveAttribute("data-armed", "true");
    expect(cancelled).toBe(0);
    expect(screen.getByTestId("vd-realcall")).toBeInTheDocument();

    // Second click ends the call.
    fireEvent.click(end);
    await waitFor(() => expect(screen.queryByTestId("vd-realcall")).toBeNull());
    expect(cancelled).toBe(1);
    expect(screen.queryByTestId("vd-realcall-frame")).toBeNull();
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
    const cancelCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/cancel"));
    expect(cancelCall).toBeTruthy();
    expect((cancelCall![1]?.method ?? "GET").toUpperCase()).toBe("POST");
    // No cohort writes were applied: the resident is still on the list, no reload happened.
    expect(screen.getByTestId("vd-attention")).toHaveTextContent("Howard Cohort");
    const portfolioCalls = fetchMock.mock.calls.filter(([url]) => String(url) === "/api/v2/portfolio");
    expect(portfolioCalls).toHaveLength(1);
    // The button is usable again.
    expect(screen.getAllByRole("button", { name: "Call again" })[0]).not.toBeDisabled();
  });

  it("closing with × or Esc while on call cancels the call (no orphaned audio)", async () => {
    let cancelled = 0;
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: LIVE_ON_CALL };
      if (method === "POST" && url === "/api/v2/demo/call/live-1/cancel") {
        cancelled += 1;
        return { body: { ok: true } };
      }
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");

    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
    let overlay = await screen.findByTestId("vd-realcall");
    fireEvent.click(within(overlay).getByTestId("vd-realcall-close"));
    await waitFor(() => expect(screen.queryByTestId("vd-realcall")).toBeNull());
    expect(cancelled).toBe(1);

    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
    overlay = await screen.findByTestId("vd-realcall");
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("vd-realcall")).toBeNull());
    expect(cancelled).toBe(2);
  });

  it("on completion replaces the iframe with Call completed · X min + outcome facts, offers View transcript / Done, and reloads the portfolio", async () => {
    let portfolioCalls = 0;
    let getCount = 0;
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") {
        portfolioCalls += 1;
        return { body: portfolioCalls === 1 ? BEFORE : AFTER };
      }
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") {
        getCount += 1;
        return { body: getCount === 1 ? LIVE_ON_CALL : LIVE_COMPLETED };
      }
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    expect(screen.getByTestId("vd-hero")).toHaveTextContent("76/100");

    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
    const overlay = await screen.findByTestId("vd-realcall");
    expect(within(overlay).getByTestId("vd-realcall-frame")).toBeInTheDocument();

    await waitFor(() => expect(screen.getByTestId("vd-realcall")).toHaveAttribute("data-state", "completed"), {
      timeout: 5000,
    });
    const done = screen.getByTestId("vd-realcall");
    expect(within(done).getByTestId("vd-realcall-state")).toHaveTextContent("Done");
    expect(within(done).getByTestId("vd-realcall-done-title")).toHaveTextContent("Call completed · 5.4 min");
    expect(within(done).getByTestId("vd-realcall-outcome")).toHaveTextContent(
      "Howard moved to Completed · Mission complete · Report added to Community pulse",
    );
    // The iframe is gone; the completed block replaces the body.
    expect(within(done).queryByTestId("vd-realcall-frame")).toBeNull();
    expect(within(done).queryByTestId("vd-realcall-live")).toBeNull();
    expect(within(done).getByTestId("vd-realcall-view-transcript")).toHaveTextContent("View transcript");
    expect(within(done).getByTestId("vd-realcall-done-btn")).toHaveTextContent("Done");

    // The portfolio reloaded: the dashboard shows the new numbers.
    await waitFor(() => expect(screen.getByTestId("vd-hero")).toHaveTextContent("77/100"));
    expect(portfolioCalls).toBe(2);
    expect(screen.getByTestId("vd-attention")).not.toHaveTextContent("Howard Cohort");

    fireEvent.click(within(done).getByTestId("vd-realcall-done-btn"));
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
  });

  it("completed without a transcript hides View transcript; with one it navigates to /calls/:id", async () => {
    const completedNoTurns = liveBody("completed", {
      elapsed_s: 200,
      transcript: [],
      outcome: { completed: true, duration_min: 3.3, updated: null },
      mission: null,
      report: null,
    });
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: completedNoTurns };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: completedNoTurns };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const overlay = await screen.findByTestId("vd-realcall");
    expect(within(overlay).getByTestId("vd-realcall-done-title")).toHaveTextContent("Call completed · 3.3 min");
    expect(within(overlay).queryByTestId("vd-realcall-view-transcript")).toBeNull();
    expect(within(overlay).getByTestId("vd-realcall-done-btn")).toHaveTextContent("Done");
    // Only the fact the response carried is shown: no mission or report line is invented.
    expect(within(overlay).getByTestId("vd-realcall-outcome")).toHaveTextContent(/^Howard moved to Completed$/);
    fireEvent.click(within(overlay).getByTestId("vd-realcall-done-btn"));
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
  });

  it("shows a quiet error with Close when the call fails", async () => {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_CONNECTING };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: LIVE_FAILED };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const overlay = await screen.findByTestId("vd-realcall");
    await waitFor(() => expect(screen.getByTestId("vd-realcall")).toHaveAttribute("data-state", "failed"), {
      timeout: 4000,
    });
    const failed = within(overlay).getByTestId("vd-realcall-failed");
    expect(failed).toHaveTextContent("The call could not be completed.");
    expect(within(overlay).queryByTestId("vd-realcall-frame")).toBeNull();
    fireEvent.click(within(overlay).getByTestId("vd-realcall-failed-close"));
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
  });

  it("a simulated response still opens the existing CallToast, never the overlay", async () => {
    const simulated = liveBody("on_call", {
      mode: "simulated",
      live: null,
      live_resident_id: null,
      live_call_id: null,
      elapsed_s: 40,
      transcript: TRANSCRIPT_ON_CALL,
      noise_filter: { enabled: true, level: "open", label: "Noise gate on" },
    });
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: simulated };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: simulated };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-mode", "simulated");
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
  });

  it("under reduced motion the overlay renders without transition/animation classes", async () => {
    // setup.ts reports prefers-reduced-motion: reduce.
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: LIVE_ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: LIVE_ON_CALL };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const overlay = await screen.findByTestId("vd-realcall");
    expect(overlay.className).not.toContain("m-slide");
    expect(overlay.className).not.toContain("m-rise");
    expect(screen.getByTestId("vd-realcall-backdrop").className).not.toContain("m-fade");
    expect(within(overlay).getByTestId("vd-realcall-state").querySelector(".m-crossfade")).toBeNull();
  });
});

describe("Call again on live alerts and not-reached rows", () => {
  it("Today live rows (not reached + alerts) have Call again that starts the same flow", async () => {
    const fetchMock = stubFetch((method, url, init) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: LIVE_PORTFOLIO_WITH_TODAY };
      if (method === "POST" && url === "/api/v2/demo/call") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { resident_id?: string };
        expect(body.resident_id).toBe(NORA);
        return { status: 201, body: NORA_LIVE_ON_CALL };
      }
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: NORA_LIVE_ON_CALL };
      if (method === "POST" && url === "/api/v2/demo/call/live-1/cancel") return { body: { ok: true } };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    const needs = await screen.findByTestId("vd-live-needs");

    // Every live alert row with a resident offers Call again next to Open.
    const alertRows = within(needs).getAllByTestId("vd-live-alert-row");
    expect(alertRows).toHaveLength(2);
    for (const row of alertRows) {
      expect(within(row).getByTestId("vd-live-call-again")).toHaveTextContent("Call again");
      expect(within(row).getByTestId("vd-live-alert-open")).toBeInTheDocument();
    }

    // The not-reached row offers Call again too.
    const notReachedRow = within(needs).getByTestId("vd-live-not-reached-row");
    const callBtn = within(notReachedRow).getByTestId("vd-live-not-reached-call");
    expect(callBtn).toHaveTextContent("Call again");
    expect(within(notReachedRow).getByTestId("vd-live-not-reached-open")).toBeInTheDocument();

    fireEvent.click(callBtn);
    const overlay = await screen.findByTestId("vd-realcall");
    expect(overlay).toHaveAttribute("data-state", "on_call");
    expect(within(overlay).getByTestId("vd-realcall-name")).toHaveTextContent("Nora Fielding");
    // No room on a live resident: the place line reads "Live call".
    expect(within(overlay).getByTestId("vd-realcall-place")).toHaveTextContent("Live call");
    expect(within(overlay).getByTestId("vd-realcall-frame")).toHaveAttribute("src", PAGE_URL);

    // While a call is running, the other Call again buttons wait.
    expect(within(needs).getAllByTestId("vd-live-call-again")[0]).toBeDisabled();

    // End call (two-step while on call) closes it; no cohort writes.
    fireEvent.click(within(overlay).getByTestId("vd-realcall-end"));
    fireEvent.click(within(overlay).getByTestId("vd-realcall-end"));
    await waitFor(() => expect(screen.queryByTestId("vd-realcall")).toBeNull());
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/cancel"))).toBe(true);
  });

  it("Alerts page live rows have Call again and start the flow (simulated fallback opens the toast)", async () => {
    const simulated = liveBody("on_call", {
      mode: "simulated",
      live: null,
      resident: NORA_RESIDENT,
      elapsed_s: 20,
      transcript: TRANSCRIPT_ON_CALL,
    });
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/alerts-board") return { body: { alerts_board: null, data_mode: "live", sources: ["live", "sim"] } };
      if (method === "GET" && url === "/api/v2/portfolio") return { body: LIVE_PORTFOLIO };
      if (method === "GET" && url === "/api/v2/alerts") return { body: LIVE_ALERTS };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: simulated };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body: simulated };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/alerts");
    const card = await screen.findByTestId("vd-card-vd-alerts");
    const rows = await within(card).findAllByTestId("vd-live-alert-row");
    expect(rows).toHaveLength(2);
    const btn = within(rows[0]!).getByTestId("vd-live-call-again");
    expect(btn).toHaveTextContent("Call again");
    fireEvent.click(btn);
    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-mode", "simulated");
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
  });
});

describe("Real call overlay dock to the side", () => {
  afterEach(() => {
    try {
      window.localStorage.clear();
    } catch {
      /* storage unavailable */
    }
  });

  function openReal(body: DemoCallResponse) {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body };
      if (method === "GET" && url === "/api/v2/demo/call/live-1") return { body };
      return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
    });
    renderApp("/today");
    return screen.findByTestId("vd-hero").then(() => {
      fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
      return screen.findByTestId("vd-realcall");
    });
  }

  it("renders the dock button unpressed and floating; clicking docks the overlay, drops the dim backdrop and remembers the choice", async () => {
    const overlay = await openReal(LIVE_ON_CALL);
    const backdrop = screen.getByTestId("vd-realcall-backdrop");
    expect(overlay.className).toContain("is-active");
    expect(overlay.className).not.toContain("is-docked");
    expect(backdrop.className).not.toContain("is-docked");
    expect(overlay).toHaveAttribute("aria-modal", "true");
    const dock = within(overlay).getByTestId("vd-real-dock");
    expect(dock).toHaveAttribute("aria-pressed", "false");
    expect(dock).toHaveAttribute("aria-label", "Dock call to the side");

    fireEvent.click(dock);
    expect(overlay.className).toContain("is-docked");
    expect(overlay.className).toContain("is-active");
    expect(backdrop.className).toContain("is-docked");
    expect(overlay).toHaveAttribute("aria-modal", "false");
    expect(dock).toHaveAttribute("aria-pressed", "true");
    expect(dock).toHaveAttribute("aria-label", "Undock call");
    expect(window.localStorage.getItem("vd-call-dock")).toBe("1");
    // The iframe is still the same call page after docking.
    expect(within(overlay).getByTestId("vd-realcall-frame")).toHaveAttribute("src", PAGE_URL);

    fireEvent.click(dock);
    expect(overlay.className).not.toContain("is-docked");
    expect(backdrop.className).not.toContain("is-docked");
    expect(dock).toHaveAttribute("aria-pressed", "false");
    expect(window.localStorage.getItem("vd-call-dock")).toBe("0");
  });

  it("starts docked when the stored preference is set (shared with the simulated call card)", async () => {
    window.localStorage.setItem("vd-call-dock", "1");
    const overlay = await openReal(LIVE_ON_CALL);
    expect(overlay.className).toContain("is-docked");
    expect(screen.getByTestId("vd-realcall-backdrop").className).toContain("is-docked");
    const dock = within(overlay).getByTestId("vd-real-dock");
    expect(dock).toHaveAttribute("aria-pressed", "true");
    expect(dock).toHaveAttribute("aria-label", "Undock call");
  });

  it("a completed call keeps the docked choice but is not stretched, and dismissing keeps the preference", async () => {
    window.localStorage.setItem("vd-call-dock", "1");
    const overlay = await openReal(LIVE_COMPLETED);
    expect(overlay).toHaveAttribute("data-state", "completed");
    expect(overlay.className).toContain("is-docked");
    expect(overlay.className).not.toContain("is-active");
    expect(within(overlay).getByTestId("vd-realcall-done")).toBeInTheDocument();
    fireEvent.click(within(overlay).getByTestId("vd-realcall-done-btn"));
    expect(screen.queryByTestId("vd-realcall")).toBeNull();
    expect(window.localStorage.getItem("vd-call-dock")).toBe("1");
  });
});
