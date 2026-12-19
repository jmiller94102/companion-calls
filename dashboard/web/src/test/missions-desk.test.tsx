import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { MissionBoard, MissionBoardMission, MissionBoardReport } from "@/lib/types";
import boardFixture from "./fixtures/mission-board.json";
import portfolio from "./fixtures/portfolio.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Missions — the "Mission desk" (redesign/options/missions/option-4/recommended.md).
 * Fixture: the real GET /api/v2/mission-board payload from the seeded fake cohort
 * (10 missions; Fireworks = 7 residents, 1 answered, first window closes Dec 8).
 * ------------------------------------------------------------------------- */

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

const BOARD = (boardFixture as { mission_board: MissionBoard }).mission_board;
const FIREWORKS_KEY = BOARD.missions[0]!.key;
const CLIFFORD = BOARD.missions[0]!.residents[0]!;
const DINING_KEY = BOARD.missions.find((m) => m.status === "done")!.key;

const DIR = [
  { id: "res-amos", name: "Amos Cohort", room: "G-210", floor: 1, floor_label: "Floor 1" },
  { id: "res-eugene", name: "Eugene Cohort", room: "S-112", floor: 2, floor_label: "Floor 2" },
  { id: "res-lillian", name: "Lillian Cohort", room: "G-208", floor: 1, floor_label: "Floor 1" },
  { id: CLIFFORD.resident_id, name: CLIFFORD.name, room: CLIFFORD.room, floor: CLIFFORD.floor, floor_label: CLIFFORD.floor_label },
];
const PORTFOLIO_WITH_DIR = { ...portfolio, directory: DIR };

interface Reply {
  status?: number;
  body: unknown;
}

function stubFetch(handler: (method: string, url: string, body: unknown) => Reply) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    let body: unknown = null;
    if (typeof init?.body === "string") {
      try {
        body = JSON.parse(init.body);
      } catch {
        body = init.body;
      }
    }
    const r = handler(method, url, body);
    return new Response(JSON.stringify(r.body), {
      status: r.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

function boardReply(board: MissionBoard = BOARD): Reply {
  return { body: { mission_board: board, data_mode: "fake", sources: ["fake"] } };
}

/** The base handler: GET board + portfolio; any other call is a 404 unless overridden. */
function baseHandler(over: (method: string, url: string, body: unknown) => Reply | null, board: MissionBoard = BOARD) {
  return (method: string, url: string, body: unknown): Reply => {
    const custom = over(method, url, body);
    if (custom) return custom;
    if (method === "GET" && url === "/api/v2/mission-board") return boardReply(board);
    if (method === "GET" && url === "/api/v2/portfolio") return { body: PORTFOLIO_WITH_DIR };
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  };
}

function patchBoard(mutate: (b: MissionBoard) => void): MissionBoard {
  const next = clone(BOARD);
  mutate(next);
  return next;
}

function missionOf(board: MissionBoard, key: string): MissionBoardMission {
  return board.missions.find((m) => m.key === key)!;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Mission desk — summary, rail and workspace", () => {
  it("renders the four summary tiles from the board summary", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/missions");
    const strip = await screen.findByTestId("vd-mb-strip");
    expect(within(strip).getByTestId("vd-mb-tile-active")).toHaveTextContent("Active missions");
    expect(within(strip).getByTestId("vd-mb-tile-active")).toHaveTextContent("9");
    expect(within(strip).getByTestId("vd-mb-tile-active")).toHaveTextContent("1 completed so far");
    expect(within(strip).getByTestId("vd-mb-tile-residents")).toHaveTextContent("16 of 100");
    expect(within(strip).getByTestId("vd-mb-tile-answers")).toHaveTextContent("2 of 16 asked");
    const due = within(strip).getByTestId("vd-mb-tile-due");
    expect(due).toHaveAttribute("data-urgent", "true");
    expect(due).toHaveTextContent("Due in 2 days");
    expect(due).toHaveTextContent("Clifford · Fireworks feedback · 6 still to answer");
  });

  it("shows the rail grouped Active/Completed and the Fireworks mission as the default workspace", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/missions");
    await screen.findByTestId("vd-mb-strip");
    const rail = screen.getByTestId("vd-mb-rail");
    const rows = within(rail).getAllByTestId("vd-mb-rail-row");
    expect(rows).toHaveLength(10);
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(rows[0]).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    expect(rows[0]).toHaveTextContent("1 of 7 answered");
    expect(within(rows[0]!).getByTestId("vd-mb-row-chip")).toHaveTextContent("Due in 2 days");
    expect(within(rows[0]!).getByTestId("vd-mb-segs").children).toHaveLength(7);
    expect(within(rail).getByTestId("vd-mb-archive")).toHaveAttribute("href", "/pulse");
    expect(within(rail).getByTestId("vd-mb-completed-toggle")).toHaveAttribute("aria-expanded", "true");

    const ws = screen.getByTestId("vd-mb-workspace");
    expect(within(ws).getByTestId("vd-mb-title")).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    expect(within(ws).getByTestId("vd-mb-kind")).toHaveTextContent("Feedback");
    expect(within(ws).getByTestId("vd-mb-status")).toHaveTextContent("Active");
    expect(within(ws).getByTestId("vd-mb-window")).toHaveTextContent(
      "Nov 16 → Dec 27 · first window closes Dec 8 (Clifford)",
    );
    expect(within(ws).getByTestId("vd-mb-meta")).toHaveTextContent("Given by Wellness director · 7 residents · 7 floors");

    // Goal well + per-resident wording expander.
    expect(within(ws).getByTestId("vd-mb-goal")).toHaveTextContent("What we asked the companion to find out");
    const toggle = within(ws).getByTestId("vd-mb-notes-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(ws).getByTestId("vd-mb-notes")).toHaveTextContent("Clifford Cohort");
    expect(within(ws).getByTestId("vd-mb-notes")).toHaveTextContent(
      "Find out what Clifford made of the Fireworks Nexus Buildathon demos.",
    );

    // Progress band: answered / waiting is the health metric.
    expect(within(ws).getByTestId("vd-mb-heard")).toHaveTextContent("Heard back");
    expect(within(ws).getByTestId("vd-mb-heard")).toHaveTextContent(/1\s*of 7/);
    expect(within(ws).getByTestId("vd-mb-waiting")).toHaveTextContent(/6\s*residents/);
    expect(within(ws).getByTestId("vd-mb-waiting")).toHaveTextContent("Next window closes Dec 8");
    expect(within(ws).getByTestId("vd-mb-span")).toHaveTextContent("Nov 16 – Dec 27");

    // Residents: waiting first by due date, answered last and dimmed.
    const residents = within(ws).getAllByTestId("vd-mb-resident-row");
    expect(residents).toHaveLength(7);
    expect(residents[0]).toHaveAttribute("data-status", "active");
    expect(residents[0]).toHaveTextContent("Clifford Cohort");
    expect(residents[0]).toHaveTextContent("G-215 · Floor 2");
    expect(within(residents[0]!).getByTestId("vd-mb-resident-chip")).toHaveTextContent("Due in 2 days");
    expect(within(residents[0]!).getByTestId("vd-mb-extend")).toBeInTheDocument();
    const last = residents[6]!;
    expect(last).toHaveAttribute("data-status", "done");
    expect(last.className).toContain("is-done");
    expect(last).toHaveTextContent("Howard Cohort");
    expect(within(last).getByTestId("vd-mb-resident-chip")).toHaveTextContent("Answered");
    expect(within(last).queryByTestId("vd-mb-extend")).toBeNull();
    expect(within(last).getByTestId("vd-mb-open-resident")).toHaveAttribute("href", `/everyone/${last.getAttribute("data-resident")}`);

    // What came back: honest zero state + waiting strip.
    expect(within(ws).getByTestId("vd-mb-results-empty")).toHaveTextContent(
      "Nothing back yet. The companion asks each resident on their next call; answers appear here and in Community pulse.",
    );
    expect(within(ws).getByTestId("vd-mb-waiting-strip")).toHaveTextContent(
      "Six more residents will be asked on their next call. Nothing else to do — the companion carries it.",
    );
    expect(within(ws).getByTestId("vd-mb-mark-done")).toHaveTextContent("Mark mission done");
  });

  it("filters to missions that need attention and searches by mission or resident", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/missions");
    await screen.findByTestId("vd-mb-strip");
    const rail = screen.getByTestId("vd-mb-rail");

    const attention = within(rail).getByTestId("vd-mb-filter-attention");
    fireEvent.click(attention);
    expect(attention).toHaveAttribute("aria-pressed", "true");
    expect(within(rail).getAllByTestId("vd-mb-rail-row")).toHaveLength(1);
    expect(within(rail).getAllByTestId("vd-mb-rail-row")[0]).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");

    fireEvent.click(within(rail).getByTestId("vd-mb-filter-all"));
    fireEvent.change(within(rail).getByTestId("vd-mb-search"), { target: { value: "Howard" } });
    const howardRows = within(rail).getAllByTestId("vd-mb-rail-row");
    expect(howardRows).toHaveLength(1);
    expect(howardRows[0]).toHaveTextContent("Fireworks");

    fireEvent.change(within(rail).getByTestId("vd-mb-search"), { target: { value: "zzzz" } });
    expect(within(rail).getByTestId("vd-mb-rail-empty")).toHaveTextContent("No missions match.");
  });

  it("selecting the completed mission shows Completed and Reopen; reopening PATCHes reopen", async () => {
    let reopenBody: unknown = null;
    const afterReopen = patchBoard((b) => {
      const m = missionOf(b, DINING_KEY);
      m.status = "active";
      m.residents[0]!.status = "active";
      m.residents[0]!.days_left = 21;
      m.waiting = 1;
      m.first_closes_on = m.ends_on;
      m.first_closes_resident = { id: m.residents[0]!.resident_id, name: m.residents[0]!.name };
    });
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/missions/${DINING_KEY}`) {
          reopenBody = body;
          return { body: { mission: missionOf(afterReopen, DINING_KEY), mission_board: afterReopen, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }),
    );
    renderApp("/missions");
    await screen.findByTestId("vd-mb-strip");
    const rail = screen.getByTestId("vd-mb-rail");
    const dining = within(rail)
      .getAllByTestId("vd-mb-rail-row")
      .find((r) => r.getAttribute("data-key") === DINING_KEY)!;
    expect(within(dining).getByTestId("vd-mb-row-chip")).toHaveTextContent("Done");
    fireEvent.click(dining);
    const ws = await screen.findByTestId("vd-mb-workspace");
    expect(within(ws).getByTestId("vd-mb-title")).toHaveTextContent("Try the new dining menu");
    expect(within(ws).getByTestId("vd-mb-status")).toHaveTextContent("Completed");
    expect(within(ws).getByTestId("vd-mb-completed-note")).toHaveTextContent("Completed · 1 of 1 answered");
    const reopen = within(ws).getByTestId("vd-mb-reopen");
    expect(reopen).toHaveTextContent("Reopen mission");
    fireEvent.click(reopen);
    await waitFor(() => expect(reopenBody).toEqual({ op: "reopen" }));
    await waitFor(() => expect(within(screen.getByTestId("vd-mb-ws")).getByTestId("vd-mb-status")).toHaveTextContent("Active"));
  });

  it("renders a report card in What came back when the mission has a reply", async () => {
    const report: MissionBoardReport = {
      id: "rep-1",
      title: "Feedback on the Fireworks Nexus Buildathon",
      summary: "Howard was full of praise for the demos and would go again.",
      quote: "The robot demo was the highlight of my week.",
      themes: ["hands-on demos", "going again"],
      sentiment: "positive",
      responses: 1,
      week_start: "2026-11-30",
      week_end: "2026-12-06",
      resident_id: BOARD.missions[0]!.residents.find((r) => r.status === "done")!.resident_id,
      call_date: "2026-12-05",
    };
    const withReport = patchBoard((b) => {
      missionOf(b, FIREWORKS_KEY).reports = [report];
    });
    stubFetch(baseHandler(() => null, withReport));
    renderApp("/missions");
    const ws = await screen.findByTestId("vd-mb-workspace");
    expect(within(ws).queryByTestId("vd-mb-results-empty")).toBeNull();
    expect(within(ws).getByTestId("vd-mb-reports-count")).toHaveTextContent("1 reply");
    const card = within(ws).getByTestId("vd-mb-report");
    expect(within(card).getByTestId("vd-mb-report-sentiment")).toHaveTextContent("Positive");
    expect(within(card).getByTestId("vd-mb-report-quote")).toHaveTextContent("“The robot demo was the highlight of my week.”");
    expect(within(card).getByTestId("vd-mb-report-who")).toHaveTextContent(
      "Howard Cohort · G-221 · Floor 3 · from their call on Dec 5",
    );
    expect(within(card).getByTestId("vd-mb-report-summary")).toHaveTextContent("Howard was full of praise");
    expect(within(card).getByTestId("vd-mb-report-themes")).toHaveTextContent("hands-on demos");
    expect(within(card).getByTestId("vd-mb-report-link")).toHaveAttribute("href", "/pulse");
  });
});

describe("Mission desk — actions on the page", () => {
  it("Extend 1 week PATCHes extend for that resident and shows the new days left", async () => {
    let sent: { url: string; body: unknown } | null = null;
    const afterExtend = patchBoard((b) => {
      const m = missionOf(b, FIREWORKS_KEY);
      m.residents[0]!.days_left = 9;
      m.residents[0]!.ends_on = "2026-12-15";
      m.first_closes_on = "2026-12-15";
      m.due_soon = false;
    });
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/missions/${FIREWORKS_KEY}`) {
          sent = { url, body };
          return { body: { mission: missionOf(afterExtend, FIREWORKS_KEY), mission_board: afterExtend, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }),
    );
    renderApp("/missions");
    const ws = await screen.findByTestId("vd-mb-workspace");
    fireEvent.click(within(ws).getAllByTestId("vd-mb-extend")[0]!);
    await waitFor(() =>
      expect(sent).toEqual({
        url: `/api/v2/missions/${FIREWORKS_KEY}`,
        body: { op: "extend", resident_id: CLIFFORD.resident_id, days: 7 },
      }),
    );
    await waitFor(() => expect(within(screen.getByTestId("vd-mb-ws")).getAllByTestId("vd-mb-resident-chip")[0]).toHaveTextContent("9 days left"));
  });

  it("Mark mission done asks for confirmation naming the waiting count, then PATCHes mark_done", async () => {
    let sent: unknown = null;
    const afterDone = patchBoard((b) => {
      const m = missionOf(b, FIREWORKS_KEY);
      m.status = "done";
      m.waiting = 0;
      m.due_soon = false;
      m.residents.forEach((r) => {
        r.status = "done";
      });
    });
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/missions/${FIREWORKS_KEY}`) {
          sent = body;
          return { body: { mission: missionOf(afterDone, FIREWORKS_KEY), mission_board: afterDone, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }),
    );
    renderApp("/missions");
    const ws = await screen.findByTestId("vd-mb-workspace");
    fireEvent.click(within(ws).getByTestId("vd-mb-mark-done"));
    expect(sent).toBeNull();
    const confirm = within(ws).getByTestId("vd-mb-confirm");
    expect(within(confirm).getByTestId("vd-mb-confirm-text")).toHaveTextContent(
      "6 of 7 residents haven't answered yet. Their answers stop being collected, and the 1 answer you have stays saved in Community pulse.",
    );
    // Keep it running closes the confirm without a request.
    fireEvent.click(within(confirm).getByTestId("vd-mb-keep-running"));
    expect(within(screen.getByTestId("vd-mb-ws")).queryByTestId("vd-mb-confirm")).toBeNull();
    expect(sent).toBeNull();
    // Confirm again and mark done.
    fireEvent.click(within(screen.getByTestId("vd-mb-ws")).getByTestId("vd-mb-mark-done"));
    fireEvent.click(within(screen.getByTestId("vd-mb-ws")).getByTestId("vd-mb-mark-done-confirm"));
    await waitFor(() => expect(sent).toEqual({ op: "mark_done" }));
    await waitFor(() => expect(within(screen.getByTestId("vd-mb-ws")).getByTestId("vd-mb-status")).toHaveTextContent("Completed"));
    expect(within(screen.getByTestId("vd-mb-ws")).getByTestId("vd-mb-reopen")).toBeInTheDocument();
  });
});

describe("Mission desk — composer", () => {
  it("validates, shows the live draft and preview, POSTs a new mission and selects it", async () => {
    let posted: { url: string; body: unknown } | null = null;
    const created: MissionBoardMission = {
      key: "fa4e0001-0000-0000-0000-c09900000000",
      title: "Feedback on the holiday concert",
      kind: "feedback",
      given_by: "Wellness director",
      note: "Ask what they enjoyed.",
      starts_on: "2026-12-06",
      ends_on: "2026-12-20",
      status: "active",
      residents_total: 3,
      answered: 0,
      waiting: 3,
      first_closes_on: "2026-12-20",
      first_closes_resident: { id: "res-amos", name: "Amos Cohort" },
      due_soon: false,
      residents: [
        { resident_id: "res-amos", name: "Amos Cohort", room: "G-210", floor: 1, floor_label: "Floor 1", note: "Ask what they enjoyed.", status: "active", ends_on: "2026-12-20", days_left: 14, progress: [] },
        { resident_id: "res-eugene", name: "Eugene Cohort", room: "S-112", floor: 2, floor_label: "Floor 2", note: "Ask what they enjoyed.", status: "active", ends_on: "2026-12-20", days_left: 14, progress: [] },
        { resident_id: "res-lillian", name: "Lillian Cohort", room: "G-208", floor: 1, floor_label: "Floor 1", note: "Ask what they enjoyed.", status: "active", ends_on: "2026-12-20", days_left: 14, progress: [] },
      ],
      reports: [],
    };
    const afterCreate = patchBoard((b) => {
      b.missions.unshift(created);
      b.summary.active += 1;
      b.summary.residents_on_mission += 3;
      b.summary.asked += 3;
      b.summary.waiting += 3;
    });
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "POST" && url === "/api/v2/missions") {
          posted = { url, body };
          return { status: 201, body: { mission: created, mission_board: afterCreate, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }),
    );
    renderApp("/missions");
    await screen.findByTestId("vd-mb-strip");
    fireEvent.click(screen.getByTestId("vd-mb-new"));
    const form = await screen.findByTestId("vd-mb-composer");
    const submit = within(form).getByTestId("vd-mb-comp-submit");
    expect(submit).toBeDisabled();
    expect(within(form).getByTestId("vd-mb-duration")).toHaveTextContent(
      "14 days — about fourteen chances to ask on a daily call",
    );

    // Touching the title empty shows the inline error.
    const title = within(form).getByTestId("vd-mb-title-input");
    fireEvent.blur(title);
    expect(within(form).getByTestId("vd-mb-title-error")).toHaveTextContent("Give the mission a title.");
    fireEvent.change(title, { target: { value: "Feedback on the holiday concert" } });
    expect(submit).toBeDisabled();
    expect(within(form).queryByTestId("vd-mb-title-error")).toBeNull();

    // The rail shows a live draft row.
    const draft = screen.getByTestId("vd-mb-draft");
    expect(draft).toHaveTextContent("Feedback on the holiday concert");
    expect(draft).toHaveTextContent("0 residents · Dec 6 – Dec 20");

    // Pick three residents (the directory loads from /api/v2/portfolio).
    const pick = await within(form).findByTestId("vd-mb-picklist");
    const rows = within(pick).getAllByTestId("vd-mb-pick-row");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent("Amos Cohort");
    expect(rows[3]).toHaveTextContent("On 1 mission"); // Clifford is already on Fireworks
    fireEvent.click(within(rows[0]!).getByRole("checkbox"));
    fireEvent.click(within(rows[1]!).getByRole("checkbox"));
    fireEvent.click(within(rows[2]!).getByRole("checkbox"));
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("3 residents selected");
    expect(within(form).getByTestId("vd-mb-preview")).toHaveTextContent(
      "On their next call, Amos, Eugene and Lillian will each be asked…",
    );
    expect(screen.getByTestId("vd-mb-draft")).toHaveTextContent("3 residents");

    // Floor filter narrows the picker.
    fireEvent.click(within(form).getByTestId("vd-mb-floor-2"));
    const floor2 = within(within(form).getByTestId("vd-mb-picklist")).getAllByTestId("vd-mb-pick-row");
    expect(floor2).toHaveLength(2);
    expect(floor2[0]).toHaveTextContent("Eugene Cohort");
    expect(floor2[1]).toHaveTextContent("Clifford Cohort");
    fireEvent.click(within(form).getByTestId("vd-mb-floor-all"));

    // A resident with no mission is offered first; submit.
    fireEvent.change(within(form).getByTestId("vd-mb-note-input"), { target: { value: "Ask what they enjoyed." } });
    expect(submit).not.toBeDisabled();
    fireEvent.click(submit);
    await waitFor(() =>
      expect(posted).toEqual({
        url: "/api/v2/missions",
        body: {
          title: "Feedback on the holiday concert",
          note: "Ask what they enjoyed.",
          kind: "feedback",
          given_by: "Wellness director",
          starts_on: "2026-12-06",
          ends_on: "2026-12-20",
          resident_ids: ["res-amos", "res-eugene", "res-lillian"],
        },
      }),
    );
    // The new mission is selected in the workspace and the composer closes.
    await waitFor(() => expect(screen.getByTestId("vd-mb-ws")).toHaveAttribute("data-key", created.key));
    expect(screen.getByTestId("vd-mb-title")).toHaveTextContent("Feedback on the holiday concert");
    expect(screen.queryByTestId("vd-mb-composer")).toBeNull();
    expect(within(screen.getByTestId("vd-mb-workspace")).getByTestId("vd-mb-results-empty")).toBeInTheDocument();
  });

  it("Edit mission reopens the composer pre-filled and PATCHes edit", async () => {
    let sent: unknown = null;
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/missions/${FIREWORKS_KEY}`) {
          sent = body;
          const next = patchBoard((b) => {
            missionOf(b, FIREWORKS_KEY).ends_on = "2027-01-10";
          });
          return { body: { mission: missionOf(next, FIREWORKS_KEY), mission_board: next, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }),
    );
    renderApp("/missions");
    const ws = await screen.findByTestId("vd-mb-workspace");
    fireEvent.click(within(ws).getByTestId("vd-mb-edit"));
    const form = await screen.findByTestId("vd-mb-composer");
    expect(within(form).getByTestId("vd-mb-composer-title")).toHaveTextContent("Edit mission");
    expect(within(form).getByTestId("vd-mb-title-input")).toHaveValue("Feedback on the Fireworks Nexus Buildathon");
    expect(within(form).getByTestId("vd-mb-ends-input")).toHaveValue("2026-12-27");
    expect(within(form).getByTestId("vd-mb-edit-residents")).toHaveTextContent("Howard Cohort");
    fireEvent.change(within(form).getByTestId("vd-mb-ends-input"), { target: { value: "2027-01-10" } });
    fireEvent.click(within(form).getByTestId("vd-mb-comp-submit"));
    await waitFor(() =>
      expect(sent).toEqual({
        op: "edit",
        title: "Feedback on the Fireworks Nexus Buildathon",
        note: BOARD.missions[0]!.note,
        given_by: "Wellness director",
        ends_on: "2027-01-10",
      }),
    );
    await waitFor(() => expect(screen.queryByTestId("vd-mb-composer")).toBeNull());
  });
});

describe("Mission desk — states", () => {
  it("live mode (null board) shows the honest empty state and disables New mission", async () => {
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/mission-board") {
        return { body: { mission_board: null, data_mode: "live", sources: ["live"] } };
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/missions");
    expect(await screen.findByTestId("vd-mb-empty")).toHaveTextContent("Missions appear with the community dataset.");
    expect(screen.getByTestId("vd-mb-new")).toBeDisabled();
    expect(screen.queryByTestId("vd-mb-strip")).toBeNull();
  });

  it("shows the error with retry when the board fails, then renders once it recovers", async () => {
    let calls = 0;
    stubFetch((method, url) => {
      if (method === "GET" && url === "/api/v2/mission-board") {
        calls += 1;
        return calls === 1
          ? { status: 500, body: { error: "server_error", detail: "Something broke.", data_mode: "fake", sources: ["fake"] } }
          : boardReply();
      }
      return { status: 404, body: { detail: "unmocked" } };
    });
    renderApp("/missions");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load missions");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-mb-strip")).toBeInTheDocument();
  });
});

/* ---------------------------------------------------------------------------
 * Picker "Select all" / "Clear" for the current filter (floor pill + search).
 * ------------------------------------------------------------------------- */

const PICKER_DIR = [
  ["p1", "Ann Cohort", "G-101", 1],
  ["p2", "Betty Cohort", "G-102", 1],
  ["p3", "Clara Cohort", "G-103", 1],
  ["p4", "Dora Cohort", "G-104", 1],
  ["p5", "Edith Cohort", "G-105", 1],
  ["p6", "Fay Cohort", "G-201", 2],
  ["p7", "Gwen Cohort", "G-202", 2],
  ["p8", "Hana Cohort", "G-203", 2],
  ["p9", "Iris Cohort", "G-204", 2],
  ["p10", "Joan Cohort", "G-205", 2],
  ["p11", "Kate Cohort", "G-301", 3],
  ["p12", "Lena Cohort", "G-302", 3],
  ["p13", "Mona Cohort", "G-303", 3],
  ["p14", "Nora Cohort", "G-304", 3],
  ["p15", "Olga Cohort", "G-305", 3],
].map(([id, name, room, floor]) => ({
  id: id as string,
  name: name as string,
  room: room as string,
  floor: floor as number,
  floor_label: `Floor ${floor}`,
}));

function pickerStub() {
  return stubFetch((method, url) => {
    if (method === "GET" && url === "/api/v2/mission-board") return boardReply();
    if (method === "GET" && url === "/api/v2/portfolio") return { body: { ...portfolio, directory: PICKER_DIR } };
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  });
}

async function openPicker() {
  renderApp("/missions");
  await screen.findByTestId("vd-mb-strip");
  fireEvent.click(screen.getByTestId("vd-mb-new"));
  const form = await screen.findByTestId("vd-mb-composer");
  await within(form).findByTestId("vd-mb-picklist");
  await within(form).findAllByTestId("vd-mb-pick-row");
  return form;
}

describe("Mission desk — picker Select all per filter", () => {
  it("All floors + Select all selects all 15 and the control becomes Clear 15", async () => {
    pickerStub();
    const form = await openPicker();
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toHaveTextContent("Select all 15");
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("0 residents selected");
    fireEvent.click(all);
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("15 residents selected");
    expect(within(form).getAllByTestId("vd-mb-selected-chip")).toHaveLength(15);
    expect(within(form).getByTestId("vd-mb-select-all")).toHaveTextContent("Clear 15");
    expect(within(form).getByTestId("vd-mb-select-all")).toHaveAttribute("aria-label", "Clear 15");
    expect(within(form).getByTestId("vd-mb-preview")).toHaveTextContent("and 12 more");
    expect(within(form).getAllByTestId("vd-mb-pick-row").every((r) => (within(r).getByRole("checkbox") as HTMLInputElement).checked)).toBe(true);
  });

  it("Floor 3 + Select all selects exactly Floor 3's residents", async () => {
    pickerStub();
    const form = await openPicker();
    fireEvent.click(within(form).getByTestId("vd-mb-floor-3"));
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toHaveTextContent("Select all 5 on Floor 3");
    expect(all).toHaveAttribute("aria-label", "Select all 5 on Floor 3");
    fireEvent.click(all);
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("5 residents selected");
    const chips = within(form).getAllByTestId("vd-mb-selected-chip").map((c) => c.textContent ?? "");
    expect(chips).toEqual(["Kate Cohort", "Lena Cohort", "Mona Cohort", "Nora Cohort", "Olga Cohort"]);
    expect(within(form).getByTestId("vd-mb-select-all")).toHaveTextContent("Clear 5 on Floor 3");
  });

  it("search narrows the select-all set to the matching residents", async () => {
    pickerStub();
    const form = await openPicker();
    fireEvent.change(within(form).getByTestId("vd-mb-pick-search"), { target: { value: "an" } });
    // Ann, Hana, Joan match "an" (case-insensitive, name only).
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toHaveTextContent("Select all 3 matching");
    fireEvent.click(all);
    const chips = within(form).getAllByTestId("vd-mb-selected-chip").map((c) => c.textContent ?? "");
    expect(chips).toEqual(["Ann Cohort", "Hana Cohort", "Joan Cohort"]);
    expect(within(form).getByTestId("vd-mb-select-all")).toHaveTextContent("Clear 3 matching");
  });

  it("floor + search combine: Floor 2 + 'an' selects only the Floor 2 matches", async () => {
    pickerStub();
    const form = await openPicker();
    fireEvent.click(within(form).getByTestId("vd-mb-floor-2"));
    fireEvent.change(within(form).getByTestId("vd-mb-pick-search"), { target: { value: "an" } });
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toHaveTextContent("Select all 2 on Floor 2 matching “an”");
    fireEvent.click(all);
    const chips = within(form).getAllByTestId("vd-mb-selected-chip").map((c) => c.textContent ?? "");
    expect(chips).toEqual(["Hana Cohort", "Joan Cohort"]);
  });

  it("union: a pick on Floor 1 survives Floor 3 + Select all, then All floors + Select all reaches 15", async () => {
    pickerStub();
    const form = await openPicker();
    const rows = within(form).getAllByTestId("vd-mb-pick-row");
    fireEvent.click(within(rows[0]!).getByRole("checkbox")); // Ann on Floor 1
    fireEvent.click(within(form).getByTestId("vd-mb-floor-3"));
    fireEvent.click(within(form).getByTestId("vd-mb-select-all"));
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("6 residents selected");
    fireEvent.click(within(form).getByTestId("vd-mb-floor-all"));
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toHaveTextContent("Select all 15");
    fireEvent.click(all);
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("15 residents selected");
    expect(within(form).getAllByTestId("vd-mb-selected-chip")).toHaveLength(15);
  });

  it("Clear removes only the residents matching the current filter", async () => {
    pickerStub();
    const form = await openPicker();
    fireEvent.click(within(form).getByTestId("vd-mb-floor-3"));
    fireEvent.click(within(form).getByTestId("vd-mb-select-all")); // Floor 3: 5
    fireEvent.click(within(form).getByTestId("vd-mb-floor-2"));
    fireEvent.click(within(form).getByTestId("vd-mb-select-all")); // Floor 2: +5 = 10
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("10 residents selected");
    fireEvent.click(within(form).getByTestId("vd-mb-floor-3"));
    const clear = within(form).getByTestId("vd-mb-select-all");
    expect(clear).toHaveTextContent("Clear 5 on Floor 3");
    fireEvent.click(clear);
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("5 residents selected");
    const chips = within(form).getAllByTestId("vd-mb-selected-chip").map((c) => c.textContent ?? "");
    expect(chips).toEqual(["Fay Cohort", "Gwen Cohort", "Hana Cohort", "Iris Cohort", "Joan Cohort"]);
    // The Floor 3 rows are now unchecked; the button flips back to Select all.
    expect(within(form).getByTestId("vd-mb-select-all")).toHaveTextContent("Select all 5 on Floor 3");
  });

  it("is disabled when the filter matches no residents", async () => {
    pickerStub();
    const form = await openPicker();
    fireEvent.change(within(form).getByTestId("vd-mb-pick-search"), { target: { value: "zzzz" } });
    expect(within(form).getByTestId("vd-mb-pick-empty")).toHaveTextContent("No residents match.");
    const all = within(form).getByTestId("vd-mb-select-all");
    expect(all).toBeDisabled();
    expect(within(form).getByTestId("vd-mb-picked-count")).toHaveTextContent("0 residents selected");
  });
});
