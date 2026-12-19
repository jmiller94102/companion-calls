import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DemoCallResponse } from "@/lib/types";
import portfolio from "./fixtures/portfolio.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Demo call flow on Quiet Ledger: "Call again" → POST /api/v2/demo/call → CallToast
 * polling GET /api/v2/demo/call/{id} → completion reloads /api/v2/portfolio.
 * Everything is mocked at fetch level with the contract's exact response shapes.
 * ------------------------------------------------------------------------- */

const HAROLD = { resident_id: "res-harold", name: "Harold Cohort", room: "G-201", floor: 1, floor_label: "Floor 1" };
const MAE = { resident_id: "res-mae", name: "Mae Lindqvist", room: "G-202", floor: 1, floor_label: "Floor 1" };
const RESIDENT = { id: HAROLD.resident_id, name: HAROLD.name, room: HAROLD.room, floor: HAROLD.floor, floor_label: HAROLD.floor_label };
const MISSION = { id: "m-1", title: "Feedback on the Fireworks Nexus Buildathon" };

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
const HAROLD_ATTENTION = {
  resident_id: HAROLD.resident_id,
  name: HAROLD.name,
  room: HAROLD.room,
  floor: HAROLD.floor,
  floor_label: HAROLD.floor_label,
  pill: "not_reached",
  pill_label: "Not reached",
  detail: "Tried 2 times this morning — no answer.",
  urgent: true,
  suggested_action: "call_again",
};

const CALL_HAROLD_MISSED = { ...HAROLD, scheduled_at: "2026-12-06T08:00:00", status: "missed", duration_min: null };
const CALL_HAROLD_DONE = { ...HAROLD, scheduled_at: "2026-12-06T08:00:00", status: "completed", duration_min: 6.2 };
const CALL_MAE_DONE = { ...MAE, scheduled_at: "2026-12-06T08:10:00", status: "completed", duration_min: 7 };

const TODAY_BEFORE = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 76,
  pending: 14,
  not_reached_count: 10,
  not_reached: [{ ...HAROLD, wing: "Maple Hall", attempts: 2, status: "missed" }],
  calls: [CALL_HAROLD_MISSED, CALL_MAE_DONE],
};
const TODAY_AFTER = {
  ...TODAY_BEFORE,
  completed: 77,
  pending: 13,
  not_reached_count: 9,
  not_reached: [],
  calls: [CALL_HAROLD_DONE, CALL_MAE_DONE],
};

const COUNTS_BEFORE = { not_reached: 10, not_feeling_well: 1, feeling_down: 0, memory_slip: 0, off_routine: 0, doing_fine: 88 };
const COUNTS_AFTER = { ...COUNTS_BEFORE, not_reached: 9, doing_fine: 89 };

const MISSION_BASE = {
  id: MISSION.id,
  resident_id: HAROLD.resident_id,
  name: HAROLD.name,
  room: HAROLD.room,
  floor: HAROLD.floor,
  floor_label: HAROLD.floor_label,
  title: MISSION.title,
  kind: "feedback",
  given_by: "Community team",
  starts_on: "2026-12-01",
  ends_on: "2026-12-06",
  progress: [
    { week_start: "2026-11-16", pct: 25 },
    { week_start: "2026-11-23", pct: 50 },
    { week_start: "2026-11-30", pct: 75 },
  ],
  trend: "up",
  note: null,
};
const MISSIONS_BEFORE = [{ ...MISSION_BASE, days_left: 2, status: "active" }];
const MISSIONS_AFTER = [
  { ...MISSION_BASE, days_left: null, status: "done", progress: [...MISSION_BASE.progress, { week_start: "2026-12-06", pct: 100 }] },
];

const PULSE_EVENT = {
  id: "p-event-1",
  type: "event",
  title: "Holiday sing-along",
  summary: "Residents who joined talked warmly about the songs and the mince pies.",
  responses: 18,
  sentiment: "positive",
  themes: ["music", "refreshments"],
  quote: "I sang along to every carol — it took me right back.",
};
const PULSE_REPORT = {
  id: "p-report-1",
  type: "report",
  title: MISSION.title,
  summary: "Residents liked the hands-on demos and asked for a second session on the community projects.",
  responses: 1,
  sentiment: "positive",
  themes: ["hands-on demos", "community projects"],
  quote: "The robot demo was the highlight of my week.",
};
const PULSE_BEFORE = { week: { start: "2026-11-30", end: "2026-12-06" }, items: [PULSE_EVENT] };
const PULSE_AFTER = { week: { start: "2026-11-30", end: "2026-12-06" }, items: [PULSE_EVENT, PULSE_REPORT] };

const BEFORE = {
  ...portfolio,
  today: TODAY_BEFORE,
  attention: [HAROLD_ATTENTION, MAE_ATTENTION],
  attention_counts: COUNTS_BEFORE,
  missions: MISSIONS_BEFORE,
  pulse: PULSE_BEFORE,
};
const AFTER = {
  ...portfolio,
  today: TODAY_AFTER,
  attention: [MAE_ATTENTION],
  attention_counts: COUNTS_AFTER,
  missions: MISSIONS_AFTER,
  pulse: PULSE_AFTER,
};

// 48 rolling levels, varied so the bars are clearly not flat.
const LEVELS = Array.from({ length: 48 }, (_, i) => 0.2 + 0.7 * Math.abs(Math.sin(i * 0.7)));

const TRANSCRIPT_ON_CALL = [
  { i: 0, speaker: "companion", text: "Good morning, Harold. It's nice to hear your voice.", at_ms: 400 },
  { i: 1, speaker: "resident", text: "Morning! I was just putting the kettle on.", at_ms: 3200 },
  { i: 2, speaker: "companion", text: "I'd love to hear what you thought of the Fireworks Nexus Buildathon.", at_ms: 6100 },
  { i: 3, speaker: "resident", text: "The robot demo was the highlight of my week.", at_ms: 9800 },
  { i: 4, speaker: "companion", text: "That's lovely to hear. Anything you would change for next time?", at_ms: 12400 },
];
const TRANSCRIPT_DONE = [
  ...TRANSCRIPT_ON_CALL,
  { i: 5, speaker: "resident", text: "More time with the hands-on demos, please.", at_ms: 18200 },
];

const REPORT = {
  summary: PULSE_REPORT.summary,
  themes: PULSE_REPORT.themes,
  quote: PULSE_REPORT.quote,
  sentiment: "positive",
};

function callBody(state: string, over: Partial<DemoCallResponse> = {}): DemoCallResponse {
  const base: DemoCallResponse = {
    call_id: "call-1",
    mode: "simulated",
    state,
    elapsed_s: 0,
    resident: RESIDENT,
    noise_filter: { enabled: true, level: "open", label: "Noise gate on" },
    levels: [],
    transcript: [],
    mission: MISSION,
    report: null,
    outcome: null,
  };
  return { ...base, ...over };
}

const CONNECTING = callBody("connecting");
const ON_CALL = callBody("on_call", { elapsed_s: 134, levels: LEVELS, transcript: TRANSCRIPT_ON_CALL });
const COMPLETED = callBody("completed", {
  elapsed_s: 372,
  levels: LEVELS,
  transcript: TRANSCRIPT_DONE,
  report: REPORT,
  outcome: { completed: true, duration_min: 6.2, updated: { today_completed: 77 } },
});

interface Reply {
  status?: number;
  body: unknown;
}

/** Stub fetch with a method+url handler; returns the vi.fn so tests can inspect calls. */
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

/** A scripted demo-call sequence: POST returns `first`; each GET pops the next (last repeats). */
function demoSequence(first: DemoCallResponse, gets: DemoCallResponse[]) {
  let postBody: unknown = null;
  let getCount = 0;
  const handler = (method: string, url: string): Reply => {
    if (method === "POST" && url === "/api/v2/demo/call") {
      return { status: 201, body: first };
    }
    if (method === "GET" && url === "/api/v2/demo/call/call-1") {
      const next = gets[Math.min(getCount, gets.length - 1)]!;
      getCount += 1;
      return { body: next };
    }
    if (method === "POST" && url.endsWith("/cancel")) return { body: { ok: true } };
    if (method === "POST" && url.endsWith("/complete")) return { body: { ok: true } };
    if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
    return { status: 404, body: { detail: `no mock for ${method} ${url}` } };
  };
  void postBody;
  return handler;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  try {
    window.localStorage.clear();
  } catch {
    /* storage unavailable */
  }
});

describe("Call toast dock to the side", () => {
  it("renders the dock button unpressed and floating; clicking docks the card and remembers the choice", async () => {
    stubFetch(demoSequence(ON_CALL, [ON_CALL]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast.className).toContain("is-active");
    expect(toast.className).not.toContain("is-docked");
    const dock = within(toast).getByTestId("vd-call-dock");
    expect(dock).toHaveAttribute("aria-pressed", "false");
    expect(dock).toHaveAttribute("aria-label", "Dock call to the side");

    fireEvent.click(dock);
    expect(toast.className).toContain("is-docked");
    expect(dock).toHaveAttribute("aria-pressed", "true");
    expect(dock).toHaveAttribute("aria-label", "Undock call");
    expect(window.localStorage.getItem("vd-call-dock")).toBe("1");

    // Toggling back returns to the floating toast and stores "0".
    fireEvent.click(dock);
    expect(toast.className).not.toContain("is-docked");
    expect(dock).toHaveAttribute("aria-pressed", "false");
    expect(window.localStorage.getItem("vd-call-dock")).toBe("0");
  });

  it("starts docked when the stored preference is set (applies to the next call)", async () => {
    window.localStorage.setItem("vd-call-dock", "1");
    stubFetch(demoSequence(ON_CALL, [ON_CALL]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast.className).toContain("is-docked");
    const dock = within(toast).getByTestId("vd-call-dock");
    expect(dock).toHaveAttribute("aria-pressed", "true");
    expect(dock).toHaveAttribute("aria-label", "Undock call");
  });

  it("keeps the docked choice after the call is dismissed, and completed state is not stretched", async () => {
    window.localStorage.setItem("vd-call-dock", "1");
    stubFetch(demoSequence(COMPLETED, [COMPLETED]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-state", "completed");
    expect(toast.className).toContain("is-docked");
    // Completed keeps auto height: the tall active-call class is gone.
    expect(toast.className).not.toContain("is-active");
    fireEvent.click(within(toast).getByTestId("vd-call-done-btn"));
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
    expect(window.localStorage.getItem("vd-call-dock")).toBe("1");
  });
});

describe("Demo call toast (Call again)", () => {
  it("Call again shows a loading button, opens the toast Connecting → On call with LIVE dot, waveform, noise gate, mission and a companion bubble", async () => {
    let releasePost: (r: Reply) => void = () => {};
    const postGate = new Promise<Reply>((resolve) => {
      releasePost = resolve;
    });
    let getCount = 0;
    const fetchMock = stubFetch((method, url, init) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { resident_id?: string };
        expect(body.resident_id).toBe(HAROLD.resident_id);
        return postGate;
      }
      if (method === "GET" && url === "/api/v2/demo/call/call-1") {
        getCount += 1;
        return { body: ON_CALL };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });

    renderApp("/today");
    await screen.findByTestId("vd-hero");

    const row = screen.getAllByTestId("vd-att-row")[0]!;
    const btn = within(row).getByRole("button", { name: "Call again" });
    fireEvent.click(btn);

    // POST in flight: the button shows its loading state; no toast yet.
    await waitFor(() => expect(btn).toHaveTextContent("Calling…"));
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();

    // POST resolves: the toast opens in Connecting….
    releasePost({ status: 201, body: CONNECTING });
    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-state", "connecting");
    expect(toast).toHaveAttribute("data-mode", "simulated");
    expect(within(toast).getByTestId("vd-call-name")).toHaveTextContent("Harold Cohort");
    expect(within(toast).getByTestId("vd-call-place")).toHaveTextContent("G-201 · Floor 1");
    expect(within(toast).getByTestId("vd-call-state")).toHaveTextContent("Connecting…");
    expect(within(toast).queryByTestId("vd-call-live")).toBeNull();
    expect(within(toast).getByTestId("vd-call-timer")).toHaveTextContent("00:00");
    expect(within(toast).getByTestId("vd-call-thread-empty")).toHaveTextContent("Connecting the call…");

    // First poll: On call, LIVE dot, timer 02:14, waveform bars, noise gate, mission, bubbles.
    await waitFor(() => expect(within(toast).getByTestId("vd-call-state")).toHaveTextContent("On call"), { timeout: 3000 });
    expect(toast).toHaveAttribute("data-state", "on_call");
    expect(within(toast).getByTestId("vd-call-live")).toHaveTextContent("LIVE");
    expect(within(toast).getByTestId("vd-call-live").querySelector(".vd-live-dot")).not.toBeNull();
    expect(within(toast).getByTestId("vd-call-timer")).toHaveTextContent("02:14");

    const bars = within(toast).getAllByTestId("vd-call-bar");
    expect(bars).toHaveLength(40);
    // Bars follow the API levels through transform: scaleY (no height animation).
    const transforms = bars.map((b) => (b as HTMLElement).style.transform);
    expect(transforms.some((t) => /^scaleY\(0\.[2-9]/.test(t))).toBe(true);
    expect(transforms.every((t) => t.startsWith("scaleY("))).toBe(true);

    // Noise gate row: pill label, open state, help tooltip.
    expect(within(toast).getByTestId("vd-call-gate-label")).toHaveTextContent("Noise gate on");
    expect(within(toast).getByTestId("vd-call-gate-level")).toHaveTextContent("open");
    expect(within(toast).getByTestId("vd-call-gate-info")).toHaveAttribute(
      "title",
      "The browser noise gate mutes quiet background sound before it reaches the companion.",
    );

    // Transcript bubbles: companion left with "Companion" label, resident right with first name.
    const bubbles = within(toast).getAllByTestId("vd-call-bubble");
    expect(bubbles).toHaveLength(5);
    expect(within(toast).getByTestId("vd-call-turn-count")).toHaveTextContent("5 turns");
    expect(bubbles[0]).toHaveAttribute("data-speaker", "companion");
    expect(bubbles[0]).toHaveTextContent("Companion");
    expect(bubbles[0]).toHaveTextContent("Good morning, Harold. It's nice to hear your voice.");
    expect(bubbles[1]).toHaveAttribute("data-speaker", "resident");
    expect(bubbles[1]).toHaveTextContent("Harold");
    expect(bubbles[1]).not.toHaveTextContent("Companion");
    expect(bubbles[1]).toHaveTextContent("Morning! I was just putting the kettle on.");

    // Mission line with a progress indicator.
    const mission = within(toast).getByTestId("vd-call-mission");
    expect(mission).toHaveTextContent("Mission · Feedback on the Fireworks Nexus Buildathon");
    expect((within(toast).getByTestId("vd-call-mission-fill") as HTMLElement).style.width).toBe("55%");

    // Footer while on call: Finish now (simulated only) + Cancel.
    expect(within(toast).getByTestId("vd-call-finish")).toHaveTextContent("Finish now");
    expect(within(toast).getByTestId("vd-call-cancel")).toHaveTextContent("Cancel");

    // The POST was made once with JSON headers; polling hit the GET endpoint.
    const posts = fetchMock.mock.calls.filter(([, init]) => (init?.method ?? "GET").toUpperCase() === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0]![0]).toBe("/api/v2/demo/call");
    await waitFor(() => expect(getCount).toBeGreaterThanOrEqual(1));
  });

  it("shows the noise gate as closed — background noise when noise_filter.level is closed", async () => {
    const closed = callBody("on_call", {
      elapsed_s: 12,
      levels: LEVELS,
      transcript: TRANSCRIPT_ON_CALL.slice(0, 1),
      noise_filter: { enabled: true, level: "closed", label: "Noise gate on" },
    });
    stubFetch(demoSequence(closed, [closed]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    const level = within(toast).getByTestId("vd-call-gate-level");
    expect(level).toHaveTextContent("closed — background noise");
    expect(level.className).toContain("is-closed");
    expect(within(toast).getByTestId("vd-call-gate")).toHaveAttribute("data-level", "closed");
  });

  it("on completion shows Call completed + outcome lines, settles the waveform, and reloads the portfolio (77/100, Not reached 9, Harold leaves the list)", async () => {
    let portfolioCalls = 0;
    let getCount = 0;
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") {
        portfolioCalls += 1;
        return { body: portfolioCalls === 1 ? BEFORE : AFTER };
      }
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: CONNECTING };
      if (method === "GET" && url === "/api/v2/demo/call/call-1") {
        getCount += 1;
        // First poll: on call; second poll: completed.
        return { body: getCount === 1 ? ON_CALL : COMPLETED };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });

    renderApp("/today");
    await screen.findByTestId("vd-hero");

    // Before the call: 76/100, Not reached 10, Harold is on "Who needs us today".
    expect(screen.getByTestId("vd-hero")).toHaveTextContent("76/100");
    expect(screen.getByTestId("vd-filter-not_reached")).toHaveTextContent("Not reached 10");
    expect(screen.getByTestId("vd-attention")).toHaveTextContent("Harold Cohort");
    expect(screen.getAllByTestId("vd-att-row")).toHaveLength(2);
    expect(screen.getByTestId("vd-tile-missions-count")).toHaveTextContent("1 active · 1 due soon");
    expect(screen.getByTestId("vd-tile-pulse-count")).toHaveTextContent("1 topic");
    const dotsBefore = screen.getAllByTestId("vd-dot").map((d) => d.getAttribute("data-status"));
    expect(dotsBefore).toEqual(["missed", "done"]);
    const ticksBefore = screen.getAllByTestId("vd-tick").map((t) => t.getAttribute("data-status"));
    expect(ticksBefore).toEqual(["missed", "done"]);

    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    // Wait for the completed state to arrive through the poll.
    await waitFor(() => expect(screen.getByTestId("vd-call-toast")).toHaveAttribute("data-state", "completed"), {
      timeout: 4000,
    });
    const toast = screen.getByTestId("vd-call-toast");
    expect(within(toast).getByTestId("vd-call-state")).toHaveTextContent("Done");
    expect(within(toast).getByTestId("vd-call-done-title")).toHaveTextContent("Call completed · 6.2 min");
    expect(within(toast).getByTestId("vd-call-outcome")).toHaveTextContent(
      "Harold moved to Completed · Mission complete · Report added to Community pulse",
    );
    // The waveform settles to a flat line and the live dot is gone.
    expect(within(toast).queryByTestId("vd-call-live")).toBeNull();
    const settled = within(toast).getAllByTestId("vd-call-bar").map((b) => (b as HTMLElement).style.transform);
    expect(settled.every((t) => t === "scaleY(0.08)")).toBe(true);
    expect((within(toast).getByTestId("vd-call-mission-fill") as HTMLElement).style.width).toBe("100%");
    expect(within(toast).getByTestId("vd-call-view-transcript")).toHaveTextContent("View transcript");
    expect(within(toast).getByTestId("vd-call-done-btn")).toHaveTextContent("Done");

    // The portfolio reloaded: the whole dashboard shows the new numbers.
    await waitFor(() => expect(screen.getByTestId("vd-hero")).toHaveTextContent("77/100"));
    expect(screen.getByTestId("vd-ticker")).toHaveTextContent("77 of 100 calls completed today");
    expect(screen.getByTestId("vd-filter-completed")).toHaveTextContent("Completed 77");
    expect(screen.getByTestId("vd-filter-not_reached")).toHaveTextContent("Not reached 9");
    expect(screen.getByTestId("vd-attention")).not.toHaveTextContent("Harold Cohort");
    expect(screen.getAllByTestId("vd-att-row")).toHaveLength(1);
    expect(screen.getByTestId("vd-att-total")).toHaveTextContent("1 person");
    expect(screen.getByTestId("vd-tile-missions-count")).toHaveTextContent("0 active · 0 due soon");
    expect(screen.getByTestId("vd-tile-pulse-count")).toHaveTextContent("2 topics");

    // Floor dots and timeline ticks re-render with the new outcome for Harold.
    const dotsAfter = screen.getAllByTestId("vd-dot").map((d) => d.getAttribute("data-status"));
    expect(dotsAfter).toEqual(["done", "done"]);
    const ticksAfter = screen.getAllByTestId("vd-tick").map((t) => t.getAttribute("data-status"));
    expect(ticksAfter).toEqual(["done", "done"]);
    expect((screen.getByTestId("vd-tl-fill") as HTMLElement).style.width).toBe("77%");
    expect(portfolioCalls).toBe(2);

    // "View transcript" navigates to the transcript page.
    fireEvent.click(within(toast).getByTestId("vd-call-view-transcript"));
    await waitFor(() => expect(screen.getByTestId("call-transcript-page")).toBeInTheDocument());
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
    expect(screen.getByTestId("call-transcript-body")).toHaveTextContent("Harold Cohort");
    // The mode banner was already known from the portfolio response.
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("Cancel calls the cancel endpoint and closes the toast without reloading", async () => {
    let cancelled = 0;
    const fetchMock = stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: CONNECTING };
      if (method === "GET" && url === "/api/v2/demo/call/call-1") return { body: ON_CALL };
      if (method === "POST" && url === "/api/v2/demo/call/call-1/cancel") {
        cancelled += 1;
        return { body: { ok: true } };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    fireEvent.click(within(toast).getByTestId("vd-call-cancel"));

    await waitFor(() => expect(screen.queryByTestId("vd-call-toast")).toBeNull());
    expect(cancelled).toBe(1);
    const cancelCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/cancel"));
    expect(cancelCall).toBeTruthy();
    expect((cancelCall![1]?.method ?? "GET").toUpperCase()).toBe("POST");
    // The resident is still on the list; no reload happened.
    const portfolioCalls = fetchMock.mock.calls.filter(([url]) => String(url) === "/api/v2/portfolio");
    expect(portfolioCalls).toHaveLength(1);
    expect(screen.getByTestId("vd-attention")).toHaveTextContent("Harold Cohort");
    // The button is usable again.
    expect(screen.getAllByRole("button", { name: "Call again" })[0]).not.toBeDisabled();
  });

  it("Finish now (simulated) calls the complete endpoint and the poll then shows the completed toast", async () => {
    let completedCalls = 0;
    let forced = false;
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/call-1") return { body: forced ? COMPLETED : ON_CALL };
      if (method === "POST" && url === "/api/v2/demo/call/call-1/complete") {
        completedCalls += 1;
        forced = true;
        return { body: { ok: true } };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-state", "on_call");

    fireEvent.click(within(toast).getByTestId("vd-call-finish"));
    await waitFor(() => expect(screen.getByTestId("vd-call-toast")).toHaveAttribute("data-state", "completed"), {
      timeout: 3000,
    });
    expect(completedCalls).toBe(1);
  });

  it("shows wrap_up as Wrapping up… and failed as an error line with Close", async () => {
    const wrapUp = callBody("wrap_up", { elapsed_s: 30, levels: LEVELS, transcript: TRANSCRIPT_ON_CALL.slice(0, 2) });
    const failed = callBody("failed", { elapsed_s: 30, levels: [], transcript: TRANSCRIPT_ON_CALL.slice(0, 2) });
    stubFetch(demoSequence(wrapUp, [wrapUp, failed]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(within(toast).getByTestId("vd-call-state")).toHaveTextContent("Wrap-up");
    expect(within(toast).getByTestId("vd-call-wrapping")).toHaveTextContent("Wrapping up…");
    expect(within(toast).queryByTestId("vd-call-cancel")).toBeNull();

    await waitFor(() => expect(screen.getByTestId("vd-call-toast")).toHaveAttribute("data-state", "failed"), {
      timeout: 3000,
    });
    expect(screen.getByTestId("vd-call-failed")).toHaveTextContent("The call could not be completed.");
    fireEvent.click(screen.getByTestId("vd-call-failed-close"));
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
  });

  it("shows a quiet inline error when the call POST fails", async () => {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") {
        return { status: 503, body: { detail: "No call could be started right now." } };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const err = await screen.findByTestId("vd-att-call-error");
    expect(err).toHaveAttribute("role", "alert");
    expect(err).toHaveTextContent("No call could be started right now.");
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
    expect(screen.getAllByRole("button", { name: "Call again" })[0]).not.toBeDisabled();
  });

  it("under reduced motion the toast renders without transition/animation classes", async () => {
    // setup.ts reports prefers-reduced-motion: reduce.
    stubFetch(demoSequence(ON_CALL, [ON_CALL]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast.className).not.toContain("vd-call-toast--in");
    // State chip: no cross-fade wrapper class.
    expect(within(toast).getByTestId("vd-call-state").querySelector(".m-crossfade")).toBeNull();
    // Bubbles: no slide class.
    for (const b of within(toast).getAllByTestId("vd-call-bubble")) {
      expect(b.className).not.toContain("m-slide");
    }
    // Waveform bars: static transform, no transition.
    for (const b of within(toast).getAllByTestId("vd-call-bar")) {
      const el = b as HTMLElement;
      expect(el.style.transition).toBe("");
      expect(el.style.transform).toMatch(/^scaleY\(/);
    }
    expect((within(toast).getByTestId("vd-call-mission-fill") as HTMLElement).style.transition).toBe("");
  });
});

describe("Call transcript page (/calls/:callId) and report in Community pulse", () => {
  it("renders every message with speaker label and m:ss timestamp, the report card, and Back to Today", async () => {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/demo/call/call-1") return { body: COMPLETED };
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/calls/call-1");

    const page = await screen.findByTestId("call-transcript-page");
    await screen.findByTestId("call-transcript-body");
    expect(within(page).getByRole("heading", { level: 1 })).toHaveTextContent("Call transcript · Harold Cohort");
    expect(page).toHaveTextContent("G-201 · Floor 1");
    // The banner is always present; a direct load without an envelope shows its checking line.
    expect(screen.getByTestId("data-mode-banner")).toBeInTheDocument();

    const bubbles = screen.getAllByTestId("vd-transcript-bubble");
    expect(bubbles).toHaveLength(6);
    expect(bubbles[0]).toHaveAttribute("data-speaker", "companion");
    expect(bubbles[0]).toHaveTextContent("Companion");
    expect(bubbles[0]).toHaveTextContent("00:00");
    expect(bubbles[0]).toHaveTextContent("Good morning, Harold. It's nice to hear your voice.");
    expect(bubbles[1]).toHaveAttribute("data-speaker", "resident");
    expect(bubbles[1]).toHaveTextContent("Harold");
    expect(bubbles[1]).toHaveTextContent("00:03");
    expect(bubbles[3]).toHaveTextContent("00:09");
    expect(bubbles[3]).toHaveTextContent("The robot demo was the highlight of my week.");
    expect(bubbles[5]).toHaveTextContent("00:18");
    expect(bubbles[5]).toHaveTextContent("More time with the hands-on demos, please.");
    expect(screen.getByTestId("vd-transcript-count")).toHaveTextContent("6 messages");

    // Report card: summary, themes, quote, sentiment pill.
    const report = screen.getByTestId("vd-transcript-report");
    expect(report).toHaveTextContent("Mission report");
    expect(report).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    expect(within(report).getByTestId("vd-report-summary")).toHaveTextContent(PULSE_REPORT.summary);
    expect(within(report).getByTestId("vd-report-themes")).toHaveTextContent("hands-on demos");
    expect(within(report).getByTestId("vd-report-themes")).toHaveTextContent("community projects");
    expect(within(report).getByTestId("vd-report-quote")).toHaveTextContent("“The robot demo was the highlight of my week.”");
    expect(within(report).getByTestId("vd-report-sentiment")).toHaveTextContent("Positive");
    expect(within(report).getByTestId("vd-report-sentiment").className).toContain("vd-status-chip--positive");

    const back = screen.getByTestId("vd-transcript-back-today");
    expect(back).toHaveTextContent("Back to Today");
    expect(back).toHaveAttribute("href", "/today");
  });

  it("shows the transcript page's error state when the call is not found", async () => {
    stubFetch(() => ({ status: 404, body: { detail: "Call not found." } }));
    renderApp("/calls/missing");
    const err = await screen.findByTestId("vd-page-error");
    expect(err).toHaveTextContent("Could not load the call transcript");
    expect(err).toHaveTextContent("Call not found.");
  });

  it("Community pulse desk renders a mission report topic: type, title, summary, themes, quote, sentiment and the mission link", async () => {
    const reportBoard = {
      week: { start: "2026-11-30", end: "2026-12-06" },
      synthetic: true,
      quote_note: "Every quote is synthetic (fake data), never a real resident's words.",
      items: [
        {
          ...PULSE_EVENT,
          id: "p-event-1",
          quote_is_synthetic: true,
          week_start: "2026-11-30",
          week_end: "2026-12-06",
          addressed: false,
          addressed_at: null,
          action_note: null,
          addressed_by: null,
          mission_id: null,
          resident_id: null,
          call_date: null,
        },
        {
          ...PULSE_REPORT,
          quote_is_synthetic: true,
          week_start: "2026-11-30",
          week_end: "2026-12-06",
          addressed: false,
          addressed_at: null,
          action_note: null,
          addressed_by: null,
          mission_id: MISSION.id,
          resident_id: "res-harold",
          call_date: "2026-12-05",
        },
      ],
      summary: { topics: 2, responses: 19, needs_response: 0, addressed: 0, needs_response_title: null },
    };
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/pulse-board") {
        return { body: { pulse_board: reportBoard, data_mode: "fake", sources: ["fake"] } };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-strip");
    const rows = within(screen.getByTestId("vd-pb-rail")).getAllByTestId("vd-pb-rail-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Holiday sing-along");
    expect(within(rows[1]!).getByTestId("vd-pb-row-type")).toHaveTextContent("Mission report");
    expect(rows[1]).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    fireEvent.click(rows[1]!);

    const ws = screen.getByTestId("vd-pb-workspace");
    expect(within(ws).getByTestId("vd-pb-type")).toHaveTextContent("Mission report");
    expect(within(ws).getByTestId("vd-pb-title")).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    expect(within(ws).getByTestId("vd-pb-summary")).toHaveTextContent(PULSE_REPORT.summary);
    expect(within(ws).getByTestId("vd-pb-themes")).toHaveTextContent("hands-on demos");
    expect(within(ws).getByTestId("vd-pb-themes")).toHaveTextContent("community projects");
    expect(within(ws).getByTestId("vd-pb-quote")).toHaveTextContent("“The robot demo was the highlight of my week.”");
    expect(within(ws).getByTestId("vd-pb-sentiment")).toHaveTextContent("Positive");
    expect(within(ws).getByTestId("vd-pb-responses")).toHaveTextContent("1 resident gave feedback");
    expect(within(ws).getByTestId("vd-pb-mission-link")).toHaveAttribute("href", "/missions");
  });

  it("Missions shows the completed mission in the rail with a Done chip and a Completed workspace with Reopen", async () => {
    const board = {
      mission_board: {
        summary: {
          active: 0, done: 1, residents_on_mission: 1, residents_total: 100, asked: 1, answered: 1, waiting: 0,
          due_soon: 0, due_soon_mission: null, due_soon_resident: null, due_soon_closes_on: null, due_soon_days_left: null,
        },
        missions: [
          {
            key: "m-1", title: MISSION.title, kind: "feedback", given_by: "Wellness director", note: "Ask Harold what he thought of the session.",
            starts_on: "2026-11-30", ends_on: "2026-12-06", status: "done",
            residents_total: 1, answered: 1, waiting: 0, first_closes_on: null, first_closes_resident: null, due_soon: false,
            residents: [
              { resident_id: RESIDENT.id, name: RESIDENT.name, room: RESIDENT.room, floor: RESIDENT.floor, floor_label: RESIDENT.floor_label,
                note: "Ask Harold what he thought of the session.", status: "done", ends_on: "2026-12-06", days_left: 0,
                progress: [{ week_start: "2026-11-30", pct: 100 }] },
            ],
            reports: [],
          },
        ],
      },
      data_mode: "fake",
      sources: ["fake"],
    };
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/mission-board") return { body: board };
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/missions");
    const rail = await screen.findByTestId("vd-mb-rail");
    const rows = within(rail).getAllByTestId("vd-mb-rail-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveAttribute("data-status", "done");
    expect(rows[0]).toHaveTextContent(MISSION.title);
    const chip = within(rows[0]!).getByTestId("vd-mb-row-chip");
    expect(chip).toHaveTextContent("Done");
    expect(chip.className).toContain("vd-status-chip--good");
    const ws = screen.getByTestId("vd-mb-ws");
    expect(within(ws).getByTestId("vd-mb-status")).toHaveTextContent("Completed");
    expect(within(ws).getByTestId("vd-mb-reopen")).toHaveTextContent("Reopen mission");
  });
});

describe("Completed call toast opens the resident", () => {
  it("shows Open resident only when the call is completed and navigates to the resident's page", async () => {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/portfolio") return { body: BEFORE };
      if (method === "POST" && url === "/api/v2/demo/call") return { status: 201, body: ON_CALL };
      if (method === "GET" && url === "/api/v2/demo/call/call-1") return { body: COMPLETED };
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);

    const toast = await screen.findByTestId("vd-call-toast");
    await waitFor(() => expect(toast).toHaveAttribute("data-state", "completed"), { timeout: 4000 });
    const open = within(toast).getByTestId("vd-call-open-resident");
    expect(open).toHaveTextContent("Open resident");
    fireEvent.click(open);
    await waitFor(() => expect(screen.getByTestId("ledger-cohort-resident-page")).toBeInTheDocument());
    expect(screen.queryByTestId("vd-call-toast")).toBeNull();
  });

  it("does not show Open resident while the call is still on call", async () => {
    stubFetch(demoSequence(ON_CALL, [ON_CALL]));
    renderApp("/today");
    await screen.findByTestId("vd-hero");
    fireEvent.click(screen.getAllByRole("button", { name: "Call again" })[0]!);
    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveAttribute("data-state", "on_call");
    expect(within(toast).queryByTestId("vd-call-open-resident")).toBeNull();
  });
});
