import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CallSurface } from "@/components/variants/d/CallSurface";
import type { DemoCallHandle } from "@/lib/demoCall";
import type { DemoCallResponse } from "@/lib/types";
import alertsBoard from "./fixtures/alerts-board.json";
import alertsLog from "./fixtures/alerts.json";
import analytics from "./fixtures/analytics.json";
import driftingBoard from "./fixtures/drifting-board.json";
import familyBoard from "./fixtures/family-board.json";
import missionBoard from "./fixtures/mission-board.json";
import portfolio from "./fixtures/portfolio.json";
import portfolioResidentAlbert from "./fixtures/portfolio-resident-albert.json";
import pulseBoard from "./fixtures/pulse-board.json";
import residentAlpha from "./fixtures/resident-alpha.json";
import residentCharlie from "./fixtures/resident-charlie.json";
import residents from "./fixtures/residents.json";
import { mockApi, renderApp } from "./helpers";

/* C12 journey wiring: every clause of the pass rule is checked here so the milestone check
 * command (`vitest run src/test/journey-wiring.test.tsx`) covers it. The simulated greeting
 * (called resident's first name) is backend behaviour and is checked by
 * tests/dash/test_demo_call_api.py::test_simulated_script_greets_the_called_resident_by_name. */

const ALBERT_ID = "fa4e0001-0000-0000-0000-b01800000000";
const ALPHA_ID = "fa4e0001-0000-0000-0000-00000000a001";
const CHARLIE_ID = "fa4e0001-0000-0000-0000-00000000a003";

/* Phase 2 journey wiring: pages that read no data of their own still get the mode banner
 * and the story-overlay card; the transcript links onward; the shell footer drops the
 * "Analytics deep dive" link while already on Analytics. */

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const CALL = {
  call_id: "call-7",
  mode: "simulated",
  data_mode: "fake",
  state: "completed",
  elapsed_s: 372,
  resident: { id: "fa4e0001-0000-0000-0000-b00b00000000", name: "Helen Cohort", room: "G-204", floor: 1, floor_label: "Floor 1" },
  noise_filter: { enabled: true, level: "open", label: "Noise gate on" },
  levels: [],
  transcript: [
    { i: 0, speaker: "companion", text: "Hello Helen, it's your companion calling.", at_ms: 2200 },
    { i: 1, speaker: "resident", text: "Oh, hello there. It's going all right, thank you.", at_ms: 4600 },
  ],
  mission: { id: "m-1", title: "Feedback on the Fireworks Nexus Buildathon" },
  report: { summary: "Helen enjoyed the session.", themes: ["demos"], quote: "The demos were my favourite.", sentiment: "positive" },
  outcome: { completed: true, duration_min: 6.2 },
};

describe("Journey wiring", () => {
  it("/sim in fake mode resolves the mode banner and the story-overlay card", async () => {
    const fetchMock = mockApi({
      "/api/v2/residents": { body: residents },
    });
    renderApp("/sim");
    await screen.findByTestId("ledger-sim-page");
    // The shell fetched one small v2 envelope for the banner.
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/residents")).toBe(true);
    await waitFor(() => expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA"));
    const page = screen.getByTestId("ledger-sim-page");
    await waitFor(() => expect(within(page).getByText(/106 synthetic calls are loaded/i)).toBeInTheDocument());
    expect(within(page).queryByText(/Waiting for the first API response/i)).toBeNull();
  });

  it("the call transcript links to the resident, the mission and Community pulse", async () => {
    mockApi({ "/api/v2/demo/call/call-7": { body: CALL } });
    renderApp("/calls/call-7");
    await screen.findByTestId("call-transcript-body");
    expect(screen.getByTestId("vd-report-pulse-link")).toHaveAttribute("href", "/pulse");
    expect(screen.getByTestId("vd-transcript-resident-link")).toHaveAttribute("href", `/everyone/${CALL.resident.id}`);
    expect(screen.getByTestId("vd-transcript-mission-link")).toHaveAttribute("href", "/missions");
    expect(screen.getByTestId("vd-transcript-pulse-link")).toHaveAttribute("href", "/pulse");
    expect(screen.getByTestId("vd-transcript-back-today")).toHaveAttribute("href", "/today");
  });

  it("the call transcript omits the mission link when the call had no mission", async () => {
    mockApi({ "/api/v2/demo/call/call-7": { body: { ...CALL, mission: null, report: null } } });
    renderApp("/calls/call-7");
    await screen.findByTestId("call-transcript-body");
    expect(screen.queryByTestId("vd-transcript-mission-link")).toBeNull();
    expect(screen.queryByTestId("vd-transcript-pulse-link")).toBeNull();
    expect(screen.getByTestId("vd-transcript-resident-link")).toBeInTheDocument();
  });

  it("the footer hides 'Analytics deep dive' on Analytics itself and keeps the existing-app link", async () => {
    mockApi({ "/api/v2/analytics": { body: analytics } });
    renderApp("/analytics");
    await screen.findByTestId("ledger-analytics-page");
    const footer = document.querySelector("footer") as HTMLElement;
    expect(within(footer).queryByRole("link", { name: /Analytics deep dive/i })).toBeNull();
    expect(within(footer).getByRole("link", { name: /Existing app/i })).toHaveAttribute("href", "/");
  });

  it("the footer shows 'Analytics deep dive' on other pages", async () => {
    mockApi({ "/api/v2/portfolio": { body: portfolio } });
    renderApp("/everyone");
    await screen.findByTestId("ledger-everyone-page");
    const footer = document.querySelector("footer") as HTMLElement;
    expect(within(footer).getByRole("link", { name: /Analytics deep dive/i })).toHaveAttribute("href", "/analytics");
  });

  it("a cohort resident page links to Today as well as back to Everyone", async () => {
    mockApi({ "/api/v2/portfolio/fa4e0001-0000-0000-0000-00000000b018": { body: portfolioResidentAlbert } });
    renderApp("/everyone/fa4e0001-0000-0000-0000-00000000b018");
    await screen.findByTestId("ledger-cohort-resident-page");
    await waitFor(() => expect(screen.getByTestId("cohort-resident-today-link")).toHaveAttribute("href", "/today"));
    expect(screen.getByTestId("cohort-resident-today-link")).toBeInTheDocument();
  });

  it("a missing page offers Today and Everyone", async () => {
    mockApi({});
    renderApp("/not-a-page");
    const page = await screen.findByTestId("ledger-not-found-page");
    const hrefs = within(page).getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("/today");
    expect(hrefs).toContain("/everyone");
  });
});

/* ---------- C12 pass rule: completed toast opens the resident ---------- */

function surfaceCall(state: DemoCallResponse["state"]): DemoCallResponse {
  return {
    call_id: "call-9",
    mode: "simulated",
    state,
    elapsed_s: state === "completed" ? 372 : 40,
    resident: { id: ALBERT_ID, name: "Albert Cohort", room: "S-106", floor: 1, floor_label: "Floor 1" },
    noise_filter: { enabled: true, level: "open", label: "Noise gate on" },
    levels: [],
    transcript: [{ i: 0, speaker: "companion", text: "Hello Albert, it's your companion calling.", at_ms: 2200 }],
    mission: { id: "m-1", title: "Feedback on the Fireworks Nexus Buildathon" },
    report: null,
    outcome: state === "completed" ? { completed: true, duration_min: 6.2 } : null,
  };
}

function renderSurface(call: DemoCallResponse) {
  const demo: DemoCallHandle = {
    call,
    startingId: null,
    error: null,
    active: call.state === "on_call" || call.state === "connecting",
    start: vi.fn(),
    cancel: vi.fn(),
    finishNow: vi.fn(),
    dismiss: vi.fn(),
  };
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<CallSurface demo={demo} />} />
        <Route path="/everyone/:id" element={<p data-testid="landed-resident">resident page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Journey wiring — completed call toast opens the resident", () => {
  it("shows Open resident only when the call is completed and navigates to /everyone/:id", async () => {
    const view = renderSurface(surfaceCall("completed"));
    const toast = await screen.findByTestId("vd-call-toast");
    const open = within(toast).getByTestId("vd-call-open-resident");
    expect(open).toHaveTextContent("Open resident");
    fireEvent.click(open);
    await waitFor(() => expect(screen.getByTestId("landed-resident")).toBeInTheDocument());
    // Dismissed the toast on the way; the router landed on the resident's page.
    expect(view.container.querySelector('[data-testid="vd-call-toast"]')).toBeNull();
  });

  it("does not show Open resident while the call is still on call", async () => {
    renderSurface(surfaceCall("on_call"));
    const toast = await screen.findByTestId("vd-call-toast");
    expect(within(toast).queryByTestId("vd-call-open-resident")).toBeNull();
    expect(within(toast).getByTestId("vd-call-cancel")).toBeInTheDocument();
  });
});

/* ---------- C12 pass rule: alerts-legacy is merged into /alerts ---------- */

describe("Journey wiring — alerts-legacy merged into /alerts", () => {
  const alertsRoutes = {
    "/api/v2/alerts-board": { body: alertsBoard },
    "/api/v2/alerts": { body: alertsLog },
  };

  it("/alerts renders the Alerts desk and, below it, the full log with clinician flags and resident links", async () => {
    mockApi(alertsRoutes);
    renderApp("/alerts");
    const page = await screen.findByTestId("quiet-alerts-page");
    // The desk (community cohort) is present.
    expect(within(page).getByTestId("vd-ab-rail")).toBeInTheDocument();
    // The merged log sits below the desk.
    const log = await within(page).findByTestId("quiet-alerts-log");
    expect(within(log).getByTestId("alerts-log-body")).toBeInTheDocument();
    expect(within(page).getByText(/Alerts & flags — full log/i)).toBeInTheDocument();
    // The log body loads its own payload (/api/v2/alerts) after the page renders.
    await waitFor(() => {
      const hrefs = within(log)
        .getAllByRole("link")
        .map((a) => a.getAttribute("href") ?? "");
      expect(hrefs.some((h) => /^\/flags\/[0-9a-f-]+$/.test(h))).toBe(true);
      expect(hrefs.some((h) => /^\/residents\/[0-9a-f-]+$/.test(h))).toBe(true);
      expect(hrefs.some((h) => h === "/alerts-legacy")).toBe(false);
    });
  });

  it("/alerts-legacy lands on /alerts with the merged log", async () => {
    mockApi(alertsRoutes);
    renderApp("/alerts-legacy");
    const page = await screen.findByTestId("quiet-alerts-page");
    expect(await within(page).findByTestId("quiet-alerts-log")).toBeInTheDocument();
    expect(within(page).getByTestId("vd-ab-rail")).toBeInTheDocument();
  });

  it("no link to /alerts-legacy remains in the source; the old route only redirects to /alerts", () => {
    const sources = import.meta.glob(["../**/*.{ts,tsx,css}", "!../test/**"], {
      query: "?raw",
      import: "default",
      eager: true,
    }) as Record<string, string>;
    const offenders = Object.entries(sources)
      .filter(([, text]) => /to=\{?["'`]\/alerts-legacy|href=["']\/alerts-legacy/.test(text))
      .map(([file]) => file);
    expect(offenders).toEqual([]);
    const app = sources["../App.tsx"] ?? "";
    expect(app).toMatch(/path="\/alerts-legacy" element=\{<Navigate to="\/alerts" replace \/>\}/);
  });
});

/* ---------- C12 pass rule: Today Missions tile reads the mission-board summary ---------- */

describe("Journey wiring — Today Missions tile", () => {
  it("reads the mission-board summary (9 active · 1 due soon), not the flat mission rows", async () => {
    mockApi({
      "/api/v2/portfolio": { body: portfolio },
      "/api/v2/mission-board": { body: missionBoard },
    });
    renderApp("/today");
    const count = await screen.findByTestId("vd-tile-missions-count");
    await waitFor(() => expect(count).toHaveTextContent("9 active · 1 due soon"));
    expect(count).not.toHaveTextContent("13 active");
  });
});

/* ---------- C12 pass rule: the two resident pages share one template ---------- */

describe("Journey wiring — one resident template", () => {
  it("the cohort resident page uses the shared frame: Next row with back to Everyone and Today", async () => {
    mockApi({ [`/api/v2/portfolio/${ALBERT_ID}`]: { body: portfolioResidentAlbert } });
    renderApp(`/everyone/${ALBERT_ID}`);
    await screen.findByRole("heading", { level: 1, name: "Albert Cohort" });
    const page = screen.getByTestId("ledger-cohort-resident-page");
    const next = await within(page).findByTestId("resident-next-row");
    expect(within(next).getByTestId("resident-next-back")).toHaveAttribute("href", "/everyone");
    expect(within(next).getByTestId("cohort-resident-today-link")).toHaveAttribute("href", "/today");
    expect(within(next).getByTestId("resident-next-alerts")).toHaveAttribute("href", "/alerts");
    // The shared status card is the first section.
    expect(within(page).getByTestId("resident-status-card")).toBeInTheDocument();
  });

  it("the pilot resident page uses the same frame: Next row with back to Pilot household, Today and the flag", async () => {
    mockApi({ [`/api/v2/residents/${CHARLIE_ID}`]: { body: residentCharlie } });
    renderApp(`/residents/${CHARLIE_ID}`);
    await screen.findByRole("heading", { level: 1, name: "Charlie" });
    const page = screen.getByTestId("ledger-resident-page");
    const next = await within(page).findByTestId("resident-next-row");
    expect(within(next).getByTestId("resident-next-back")).toHaveAttribute("href", "/residents");
    expect(within(next).getByTestId("resident-next-today")).toHaveAttribute("href", "/today");
    const flagId = residentCharlie.flags[0].flag_id;
    expect(within(next).getByTestId("resident-next-flag")).toHaveAttribute("href", `/flags/${flagId}`);
    expect(within(page).getByTestId("resident-status-card")).toBeInTheDocument();
    // Same header frame markers on both pages (eyebrow, hero title, back chip).
    expect(page.querySelector(".vd-qpage-head .vd-eyebrow")).not.toBeNull();
    expect(page.querySelector("h1.vd-qpage-title--hero")).not.toBeNull();
  });
});

/* ---------- C12 pass rule: deep links on the unified resident page ---------- */

describe("Journey wiring — resident deep links", () => {
  it("?open=transcript&call_id=<id> opens the transcript expander and asks the API for that call", async () => {
    const call = residentAlpha.judge_scores?.[1]?.call_id ?? residentAlpha.judge_scores[1].call_id;
    const fn = mockApi({ [`/api/v2/residents/${ALPHA_ID}`]: { body: residentAlpha } });
    renderApp(`/residents/${ALPHA_ID}?open=transcript&call_id=${call}`);
    expect(await screen.findByText(residentAlpha.transcript.turns[0].text)).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).includes(`call_id=${call}`))).toBe(true);
    expect(screen.getByLabelText("Call")).toBeInTheDocument();
  });

  it("?open=alerts scrolls to the alerts section on the resident page", async () => {
    mockApi({ [`/api/v2/residents/${CHARLIE_ID}`]: { body: residentCharlie } });
    const scroll = Element.prototype.scrollIntoView as unknown as ReturnType<typeof vi.fn>;
    scroll.mockClear();
    renderApp(`/residents/${CHARLIE_ID}?open=alerts`);
    await screen.findByRole("heading", { level: 1, name: "Charlie" });
    await waitFor(() => expect(scroll).toHaveBeenCalled());
    expect(document.getElementById("alerts-heading")).not.toBeNull();
    expect(screen.getByRole("heading", { name: /Alerts and flags on this account/i })).toBeInTheDocument();
  });
});

/* ---------- C12 pass rule: no quiet-page row is a dead end ---------- */

const ONWARD: Record<string, RegExp> = {
  alerts: /^\/everyone\/[0-9a-f-]+$/,
  drifting: /^\/everyone\/[0-9a-f-]+$/,
  missions: /^\/everyone\/[0-9a-f-]+$|^\/pulse$/,
  pulse: /^\/everyone\/[0-9a-f-]+$|^\/missions$/,
  family: /^\/everyone\/[0-9a-f-]+$/,
};

interface QuietDeskCase {
  name: string;
  route: string;
  pageTestId: string;
  routes: Record<string, { body: unknown }>;
  railTestId: string;
  rowTestId: string;
  maxRows?: number;
}

const QUIET_DESKS: QuietDeskCase[] = [
  {
    name: "alerts",
    route: "/alerts",
    pageTestId: "quiet-alerts-page",
    routes: {
      "/api/v2/alerts-board": { body: alertsBoard },
      "/api/v2/alerts": { body: alertsLog },
    },
    railTestId: "vd-ab-rail",
    rowTestId: "vd-ab-rail-row",
  },
  {
    name: "drifting",
    route: "/drifting",
    pageTestId: "quiet-drifting-page",
    routes: { "/api/v2/drifting-board": { body: driftingBoard } },
    railTestId: "vd-db-rail",
    rowTestId: "vd-db-rail-row",
  },
  {
    name: "missions",
    route: "/missions",
    pageTestId: "quiet-missions-page",
    routes: {
      "/api/v2/mission-board": { body: missionBoard },
      "/api/v2/portfolio": { body: portfolio },
    },
    railTestId: "vd-mb-rail",
    rowTestId: "vd-mb-rail-row",
  },
  {
    name: "family",
    route: "/family",
    pageTestId: "quiet-family-page",
    routes: {
      "/api/v2/family-board": { body: familyBoard },
      "/api/v2/portfolio": { body: portfolio },
    },
    railTestId: "vd-fb-rail",
    rowTestId: "vd-fb-rail-row",
    maxRows: 5,
  },
];

describe("Journey wiring — no quiet-page row is a dead end", () => {
  for (const desk of QUIET_DESKS) {
    it(`every row on /${desk.name} opens a workspace that links onward, and the page has a back chip to Today`, async () => {
      mockApi(desk.routes);
      renderApp(desk.route);
      const page = await screen.findByTestId(desk.pageTestId);
      // Back chip to Today.
      const back = await within(page).findByTestId("vd-back-today");
      expect(back).toHaveAttribute("href", "/today");
      const rail = await within(page).findByTestId(desk.railTestId);
      const rows = within(rail).getAllByTestId(desk.rowTestId);
      expect(rows.length).toBeGreaterThan(0);
      const onward = ONWARD[desk.name]!;
      const limit = Math.min(rows.length, desk.maxRows ?? rows.length);
      for (let i = 0; i < limit; i += 1) {
        const row = within(rail).getAllByTestId(desk.rowTestId)[i]!;
        fireEvent.click(row);
        await waitFor(() => {
          const hrefs = within(page)
            .getAllByRole("link")
            .map((a) => a.getAttribute("href") ?? "");
          expect(hrefs.some((h) => onward.test(h))).toBe(true);
        });
      }
    });
  }

  it("a mission-report topic on /pulse links onward to its mission and the resident", async () => {
    const base = pulseBoard.pulse_board.items[0]!;
    const report = {
      ...base,
      id: "fa4e0001-0000-0000-0000-d00900000000",
      type: "report",
      title: "Feedback on the Fireworks Nexus Buildathon",
      mission_id: "fa4e0001-0000-0000-0000-c00a00000000",
      resident_id: ALBERT_ID,
    };
    const board = { ...pulseBoard, pulse_board: { ...pulseBoard.pulse_board, items: [report, ...pulseBoard.pulse_board.items] } };
    mockApi({ "/api/v2/pulse-board": { body: board }, "/api/v2/portfolio": { body: portfolio } });
    renderApp("/pulse");
    const page = await screen.findByTestId("quiet-pulse-page");
    expect(await within(page).findByTestId("vd-back-today")).toHaveAttribute("href", "/today");
    await waitFor(() => expect(within(page).getByTestId("vd-pb-mission-link")).toHaveAttribute("href", "/missions"));
    expect(within(page).getByTestId("vd-pb-resident-link")).toHaveAttribute("href", `/everyone/${ALBERT_ID}`);
  });

  it("/value is a summary page: it has the back chip to Today (no row list to dead-end)", async () => {
    mockApi({ "/api/v2/portfolio": { body: portfolio } });
    renderApp("/value");
    const page = await screen.findByTestId("quiet-value-page");
    expect(await within(page).findByTestId("vd-back-today")).toHaveAttribute("href", "/today");
  });
});
