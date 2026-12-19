import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import alertsBoardFixture from "./fixtures/alerts-board.json";
import driftingBoardFixture from "./fixtures/drifting-board.json";
import familyBoardFixture from "./fixtures/family-board.json";
import missionBoardFixture from "./fixtures/mission-board.json";
import pulseBoardFixture from "./fixtures/pulse-board.json";
import portfolio from "./fixtures/portfolio.json";
import { mockApi, renderApp } from "./helpers";

// Minimal "today" so the page renders its ready state (the panels come from the six blocks).
const TODAY = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 4,
  completed: 3,
  pending: 1,
  not_reached_count: 0,
  not_reached: [],
  calls: [
    { resident_id: "r1", name: "Albert Sample Resident", room: "101", floor: 1, floor_label: "Floor 1", scheduled_at: "2026-12-06T08:00:00", status: "completed", duration_min: 7 },
    { resident_id: "r2", name: "Berta Sample Resident", room: "102", floor: 1, floor_label: "Floor 1", scheduled_at: "2026-12-06T08:10:00", status: "completed", duration_min: 6 },
    { resident_id: "r3", name: "Cora Sample Resident", room: "201", floor: 2, floor_label: "Floor 2", scheduled_at: "2026-12-06T09:00:00", status: "completed", duration_min: 8 },
    { resident_id: "r4", name: "Dora Sample Resident", room: "202", floor: 2, floor_label: "Floor 2", scheduled_at: "2026-12-06T10:00:00", status: "pending", duration_min: null },
  ],
};

// ---- The six step-2 blocks, shaped exactly as the backend contract describes ----

const ALERTS = {
  urgent: [
    {
      id: "al-u1",
      resident_id: "r1",
      name: "Albert Sample Resident",
      room: "101",
      floor: 1,
      floor_label: "Floor 1",
      kind: "crisis",
      title: "Said he felt unsafe at home",
      detail: "Mentioned a stranger at the door twice during the call; the fixed script was read.",
      paged_at: "2026-12-06T09:12:00",
      status: "paged",
      owner: "Nurse Dana",
      opener: "Albert, I wanted to check in after our chat this morning — how are you feeling now?",
    },
    {
      id: "al-u2",
      resident_id: "r3",
      name: "Cora Sample Resident",
      room: "201",
      floor: 2,
      floor_label: "Floor 2",
      kind: "abuse",
      title: "Mentioned someone took her money",
      detail: "Described a caller asking for gift cards; the fixed script was read.",
      paged_at: "2026-12-06T09:40:00",
      status: "paged",
      owner: "Nurse Dana",
      opener: "Cora, I'm glad you told us about that phone call. Can we talk about it together?",
    },
  ],
  soft: [
    {
      id: "al-s1",
      resident_id: "r2",
      name: "Berta Sample Resident",
      room: "102",
      floor: 1,
      floor_label: "Floor 1",
      kind: "wellbeing",
      title: "Mentioned a poor night's sleep",
      detail: "Said she was awake most of the night and felt tired on the call.",
      paged_at: null,
      status: "open",
      owner: "Wellness team",
      opener: "Berta, how did you sleep last night? I hope tonight is easier.",
    },
    {
      id: "al-s2",
      resident_id: "r4",
      name: "Dora Sample Resident",
      room: "202",
      floor: 2,
      floor_label: "Floor 2",
      kind: "mood",
      title: "Sounded quieter than usual",
      detail: "Fewer laughs and shorter answers than her usual calls.",
      paged_at: null,
      status: "open",
      owner: "Wellness team",
      opener: "Dora, it's lovely to hear your voice today — what's been happening this week?",
    },
    {
      id: "al-s3",
      resident_id: "r1",
      name: "Albert Sample Resident",
      room: "101",
      floor: 1,
      floor_label: "Floor 1",
      kind: "wellbeing",
      title: "Asked about his knee again",
      detail: "Mentioned his knee was stiff when getting up.",
      paged_at: null,
      status: "open",
      owner: "Wellness team",
      opener: "Albert, how is your knee feeling today?",
    },
  ],
  counts: { urgent: 2, soft: 3 },
};

const DRIFTING = [
  {
    resident_id: "r2",
    name: "Berta Sample Resident",
    room: "102",
    floor: 1,
    floor_label: "Floor 1",
    weeks: [
      { week_start: "2026-11-09", minutes: 7.1 },
      { week_start: "2026-11-16", minutes: 7.0 },
      { week_start: "2026-11-23", minutes: 6.8 },
      { week_start: "2026-11-30", minutes: 4.2 },
    ],
    usual_min: 7.1,
    latest_min: 4.2,
    delta_pct: -41,
    direction: "down",
    reason: "Shorter chats than her usual week — she has been answering later and talking less about her garden.",
  },
  {
    resident_id: "r4",
    name: "Dora Sample Resident",
    room: "202",
    floor: 2,
    floor_label: "Floor 2",
    weeks: [
      { week_start: "2026-11-09", minutes: 4.8 },
      { week_start: "2026-11-16", minutes: 5.1 },
      { week_start: "2026-11-23", minutes: 5.4 },
      { week_start: "2026-11-30", minutes: 6.3 },
    ],
    usual_min: 5.0,
    latest_min: 6.3,
    delta_pct: 26,
    direction: "up",
    reason: "Chatting a little longer than usual — she has been telling stories about her grandchildren.",
  },
  {
    resident_id: "r3",
    name: "Cora Sample Resident",
    room: "201",
    floor: 2,
    floor_label: "Floor 2",
    weeks: [
      { week_start: "2026-11-09", minutes: 6.0 },
      { week_start: "2026-11-16", minutes: 6.1 },
      { week_start: "2026-11-23", minutes: 5.9 },
      { week_start: "2026-11-30", minutes: 6.0 },
    ],
    usual_min: 6.0,
    latest_min: 6.0,
    delta_pct: 0,
    direction: "steady",
    reason: "Right around her usual week.",
  },
];

const MISSIONS = [
  {
    id: "m1",
    resident_id: "r1",
    name: "Albert Sample Resident",
    room: "101",
    floor: 1,
    floor_label: "Floor 1",
    title: "Recovery after a fall — gentle daily check-in",
    kind: "wellbeing",
    given_by: "Physical therapy",
    starts_on: "2026-11-30",
    ends_on: "2026-12-11",
    days_left: 5,
    status: "active",
    progress: [
      { week_start: "2026-11-09", pct: 25 },
      { week_start: "2026-11-16", pct: 50 },
      { week_start: "2026-11-23", pct: 60 },
      { week_start: "2026-11-30", pct: 75 },
    ],
    trend: "improving",
    note: "Asking about the walk to the dining room each morning.",
  },
  {
    id: "m2",
    resident_id: "r2",
    name: "Berta Sample Resident",
    room: "102",
    floor: 1,
    floor_label: "Floor 1",
    title: "Garden club survey — what should we plant in spring?",
    kind: "community_feedback",
    given_by: "Activities team",
    starts_on: "2026-12-01",
    ends_on: "2026-12-08",
    days_left: 2,
    status: "active",
    progress: [
      { week_start: "2026-11-09", pct: 10 },
      { week_start: "2026-11-16", pct: 20 },
      { week_start: "2026-11-23", pct: 30 },
      { week_start: "2026-11-30", pct: 40 },
    ],
    trend: "declining",
    note: null,
  },
  {
    id: "m3",
    resident_id: "r3",
    name: "Cora Sample Resident",
    room: "201",
    floor: 2,
    floor_label: "Floor 2",
    title: "Dining menu feedback",
    kind: "community_feedback",
    given_by: "Dining services",
    starts_on: "2026-11-16",
    ends_on: "2026-11-30",
    days_left: 0,
    status: "done",
    progress: [
      { week_start: "2026-11-09", pct: 40 },
      { week_start: "2026-11-16", pct: 60 },
      { week_start: "2026-11-23", pct: 90 },
      { week_start: "2026-11-30", pct: 100 },
    ],
    trend: "improving",
    note: "Collected 14 comments about the soup.",
  },
];

const PULSE = {
  week: { start: "2026-11-30", end: "2026-12-06" },
  items: [
    {
      id: "p1",
      type: "event",
      title: "Holiday sing-along",
      summary: "Residents who joined talked warmly about the songs and the mince pies; a few wished it had started earlier.",
      responses: 18,
      sentiment: "positive",
      themes: ["music", "timing", "refreshments"],
      quote: "I sang along to every carol — it took me right back.",
    },
    {
      id: "p2",
      type: "meal",
      title: "Tuesday roast dinner",
      summary: "Most liked the roast potatoes; several said the vegetables were cold by the time plates arrived.",
      responses: 24,
      sentiment: "mixed",
      themes: ["temperature", "portions"],
      quote: "The roasties were lovely, but my peas were stone cold.",
    },
    {
      id: "p3",
      type: "meal",
      title: "New breakfast menu",
      summary: "Few residents mentioned breakfast this week; the porridge drew a few grumbles about lumps.",
      responses: 6,
      sentiment: "negative",
      themes: ["porridge"],
      quote: null,
    },
  ],
};

const FAMILY = {
  week: { start: "2026-11-30", end: "2026-12-06" },
  counts: { sent: 1, draft: 1, held: 2 },
  items: [
    {
      resident_id: "r1",
      name: "Albert Sample Resident",
      room: "101",
      floor: 1,
      floor_label: "Floor 1",
      share_mode: "normal",
      status: "sent",
      note: "Albert laughed about the time he taught his grandson to fish.",
    },
    {
      resident_id: "r2",
      name: "Berta Sample Resident",
      room: "102",
      floor: 1,
      floor_label: "Floor 1",
      share_mode: "quiet",
      status: "draft",
      note: "Berta spent a happy hour sorting her seed packets for spring.",
    },
    {
      resident_id: "r3",
      name: "Cora Sample Resident",
      room: "201",
      floor: 2,
      floor_label: "Floor 2",
      share_mode: "hold",
      status: "held",
      note: null,
    },
    {
      // A held row that (wrongly) carries note text must still never show it.
      resident_id: "r4",
      name: "Dora Sample Resident",
      room: "202",
      floor: 2,
      floor_label: "Floor 2",
      share_mode: "hold",
      status: "held",
      note: "SECRET-HELD-NOTE-TEXT must never render",
    },
  ],
};

const NOI = {
  staff_hours_saved_week: 69.6,
  staff_hours_saved_basis: "Estimate: an 8-minute walk-and-check per call avoided; synthetic, not a time study.",
  residents_kept: 11,
  residents_kept_basis: "Estimate: 11 residents whose weekly engagement would otherwise have lapsed.",
  engagement_rate: 0.96,
  checkin_yes_rate: 0.62,
  residents_total: 100,
  minutes_in_conversation: 4174.8,
  calls_completed_week: 522,
};

const FULL = {
  ...portfolio,
  today: TODAY,
  attention: [],
  attention_counts: null,
  value: null,
  alerts: ALERTS,
  drifting: DRIFTING,
  missions: MISSIONS,
  pulse: PULSE,
  family: FAMILY,
  noi: NOI,
};

const NULL_BLOCKS = {
  ...portfolio,
  today: TODAY,
  attention: [],
  attention_counts: null,
  value: null,
  alerts: null,
  drifting: null,
  missions: null,
  pulse: null,
  family: null,
  noi: null,
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Variant D — step 2 panels on their own pages (/alerts, /drifting, /missions, /pulse, /family, /value)", () => {
  it("renders each panel full-page on its own route, inside a Quiet Ledger header with a back link to Today", async () => {
    mockApi({
      "/api/v2/portfolio": { body: FULL },
      "/api/v2/mission-board": { body: missionBoardFixture },
      "/api/v2/pulse-board": { body: pulseBoardFixture },
      "/api/v2/family-board": { body: familyBoardFixture },
      "/api/v2/alerts-board": { body: alertsBoardFixture },
      "/api/v2/drifting-board": { body: driftingBoardFixture },
    });
    const pages: [string, string, string][] = [
      ["/alerts", "quiet-alerts-page", "vd-ab"],
      ["/drifting", "quiet-drifting-page", "vd-db"],
      ["/missions", "quiet-missions-page", "vd-mb"],
      ["/pulse", "quiet-pulse-page", "vd-pb"],
      ["/family", "quiet-family-page", "vd-fb"],
      ["/value", "quiet-value-page", "vd-card-noi"],
    ];
    for (const [route, pageId, cardId] of pages) {
      renderApp(route);
      const page = await screen.findByTestId(pageId);
      const card = await within(page).findByTestId(cardId);
      // The page header carries a heading and a "← Today" back link inside the shell.
      expect(within(page).getByRole("heading", { level: 1 })).toBeInTheDocument();
      expect(within(page).getByTestId("vd-back-today")).toHaveAttribute("href", "/today");
      // Reduced motion (test setup) → no entrance class on the card.
      expect(card.className).not.toContain("vd-rise");
      // The Today overview panels block is not on a deeper page.
      expect(screen.queryByTestId("vd-panel")).toBeNull();
      cleanup();
    }
  });

  it("Alerts desk: urgent first with Already paged, paged time, owner, next step and suggested opener; soft concerns read as Soft", async () => {
    mockApi({ "/api/v2/alerts-board": { body: alertsBoardFixture } });
    renderApp("/alerts");
    const desk = await screen.findByTestId("vd-ab");
    const items = alertsBoardFixture.alerts_board.items;

    // The page header is the only h1: the desk's own title is the selected alert's title.
    expect(within(screen.getByTestId("quiet-alerts-page")).getByRole("heading", { level: 1, name: "Alerts" })).toBeInTheDocument();

    // Summary strip: Needs a person (urgent-tinted, naming the first), Urgent, Acknowledged, Closed.
    const needs = within(desk).getByTestId("vd-ab-tile-needs");
    expect(needs).toHaveTextContent("8");
    expect(needs).toHaveTextContent("Wanda Cohort · Longer pauses and slower speech over 2 weeks");
    expect(needs).toHaveAttribute("data-urgent", "true");
    expect(within(desk).getByTestId("vd-ab-tile-urgent")).toHaveTextContent("2");
    expect(within(desk).getByTestId("vd-ab-tile-urgent")).toHaveTextContent("open now");
    expect(within(desk).getByTestId("vd-ab-tile-ack")).toHaveTextContent("0");
    expect(within(desk).getByTestId("vd-ab-tile-closed")).toHaveTextContent("0");

    // Rail: every alert, urgent first; the selected row is pressed.
    const rows = within(desk).getAllByTestId("vd-ab-rail-row");
    expect(rows).toHaveLength(items.length);
    expect(rows.map((r) => r.getAttribute("data-urgent"))).toEqual(["true", "true", "false", "false", "false", "false", "false", "false"]);
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(within(rows[0]!).getByTestId("vd-ab-row-status")).toHaveTextContent("Open");
    expect(within(rows[0]!).getByTestId("vd-ab-row-when")).toHaveTextContent("Paged 09:22");

    // Workspace opens on the first urgent alert.
    const ws = within(desk).getByTestId("vd-ab-workspace");
    expect(within(ws).getByTestId("vd-ab-urgency")).toHaveTextContent("Urgent");
    expect(within(ws).getByTestId("vd-ab-kind")).toHaveTextContent("Clinician flag");
    expect(within(ws).getByTestId("vd-ab-status")).toHaveTextContent("Open");
    expect(within(ws).getByTestId("vd-ab-when")).toHaveTextContent("Paged 09:22");
    expect(within(ws).getByTestId("vd-ab-title")).toHaveTextContent("Longer pauses and slower speech over 2 weeks");
    expect(within(ws).getByTestId("vd-ab-resident")).toHaveTextContent("Wanda Cohort · G-220 · Floor 2");
    expect(within(ws).getByTestId("vd-ab-resident-link")).toHaveAttribute("href", `/everyone/${items[0]!.resident_id}`);
    expect(within(ws).getByTestId("vd-ab-paged")).toHaveTextContent("Already paged · 09:22");
    expect(within(ws).getByTestId("vd-ab-detail")).toHaveTextContent("Clinician flag: longer pauses and slower speech over 2 weeks.");
    expect(within(ws).getByTestId("vd-ab-tell")).toHaveTextContent("Care team");
    expect(within(ws).getByTestId("vd-ab-owner")).toHaveTextContent("Wellness director");
    expect(within(ws).getByTestId("vd-ab-next")).toHaveTextContent("Open the clinician flag evidence for the care team.");
    expect(within(ws).getByTestId("vd-ab-opener")).toHaveTextContent("Hi Wanda, it's good to see you");
    expect(within(ws).getByTestId("vd-ab-copy")).toHaveTextContent("Copy opener");
    // Open: quiet Acknowledge + Close; no confirm yet, no acknowledged/closed well.
    expect(within(ws).getByTestId("vd-ab-ack-btn")).toHaveTextContent("Acknowledge");
    expect(within(ws).getByTestId("vd-ab-close-btn")).toHaveTextContent("Close");
    expect(within(ws).queryByTestId("vd-ab-confirm")).toBeNull();
    expect(within(ws).queryByTestId("vd-ab-ack")).toBeNull();
    expect(within(ws).queryByTestId("vd-ab-closed")).toBeNull();

    // Selecting a soft concern swaps the workspace: Soft, raised date, no paged line, its own opener.
    fireEvent.click(rows[2]!);
    const soft = within(desk).getByTestId("vd-ab-workspace");
    expect(soft).toHaveAttribute("data-id", items[2]!.id);
    expect(within(soft).getByTestId("vd-ab-urgency")).toHaveTextContent("Soft");
    expect(within(soft).getByTestId("vd-ab-kind")).toHaveTextContent("Wrong-memory correction");
    expect(within(soft).getByTestId("vd-ab-when")).toHaveTextContent("Raised Dec 5");
    expect(within(soft).queryByTestId("vd-ab-paged")).toBeNull();
    expect(within(soft).getByTestId("vd-ab-title")).toHaveTextContent("Wrong name used on a call");
    expect(within(soft).getByTestId("vd-ab-opener")).toHaveTextContent("Hi Sidney, how was your day?");
    expect(within(soft).getByTestId("vd-ab-owner")).toHaveTextContent("Care team");
  });

  it("Drifting desk: the selected resident's weeks against their usual, the dashed usual line, reason and rule", async () => {
    mockApi({ "/api/v2/drifting-board": { body: driftingBoardFixture } });
    renderApp("/drifting");
    const desk = await screen.findByTestId("vd-db");
    const board = driftingBoardFixture.drifting_board;
    const first = board.items[0]!;

    expect(within(screen.getByTestId("quiet-drifting-page")).getByRole("heading", { level: 1, name: "Drifting from their usual" })).toBeInTheDocument();

    // Summary strip from the API summary.
    expect(within(desk).getByTestId("vd-db-tile-drifting")).toHaveTextContent("8");
    expect(within(desk).getByTestId("vd-db-tile-biggest")).toHaveTextContent("−100% · Gerald Cohort");
    expect(within(desk).getByTestId("vd-db-tile-biggest").className).toContain("is-drift");
    expect(within(desk).getByTestId("vd-db-tile-watching")).toHaveTextContent("0");
    expect(within(desk).getByTestId("vd-db-tile-checked")).toHaveTextContent("0");
    expect(within(desk).getByTestId("vd-db-dismissed-sub")).not.toHaveTextContent("dismissed");

    // Rail: one row per drifting resident, most negative first, delta chip, no status chip while open.
    const rows = within(desk).getAllByTestId("vd-db-rail-row");
    expect(rows).toHaveLength(board.items.length);
    expect(rows[0]).toHaveTextContent("Gerald Cohort");
    expect(rows[0]).toHaveTextContent("S-118 · Floor 9");
    expect(within(rows[0]!).getByTestId("vd-db-row-delta")).toHaveTextContent("Down 100%");
    expect(within(rows[0]!).getByTestId("vd-db-row-delta").className).toContain("is-down");
    expect(within(rows[0]!).queryByTestId("vd-db-row-status")).toBeNull();
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");

    // Workspace: chips, name, place, resident link.
    const ws = within(desk).getByTestId("vd-db-workspace");
    expect(within(ws).getByTestId("vd-db-direction")).toHaveTextContent("Down");
    expect(within(ws).getByTestId("vd-db-delta")).toHaveTextContent("−100% vs usual");
    expect(within(ws).getByTestId("vd-db-status")).toHaveTextContent("Needs a look");
    expect(within(ws).getByTestId("vd-db-title")).toHaveTextContent("Gerald Cohort");
    expect(within(ws).getByTestId("vd-db-where")).toHaveTextContent("S-118 · Floor 9");
    expect(within(ws).getByTestId("vd-db-resident-link")).toHaveAttribute("href", `/everyone/${first.resident_id}`);

    // The chart: one bar per week from weeks[], a dashed usual line with its label, week labels.
    const chart = within(ws).getByTestId("vd-db-chart");
    expect(chart.tagName.toLowerCase()).toBe("svg");
    const bars = within(chart).getAllByTestId("vd-db-bar");
    expect(bars).toHaveLength(4);
    expect(bars.map((b) => b.getAttribute("data-minutes"))).toEqual(["21.9", "19.6", "30.6", "0"]);
    const usual = within(chart).getByTestId("vd-db-usual-line");
    expect(usual.getAttribute("stroke-dasharray")).toBe("4 4");
    expect(within(chart).getByTestId("vd-db-usual-label")).toHaveTextContent("Usual 24.0 min");
    const weekLabels = Array.from(chart.querySelectorAll(".vd-db-week-label")).map((n) => n.textContent);
    expect(weekLabels).toEqual(["Nov 9", "16", "23", "30"]);
    expect(chart.getAttribute("aria-label")).toContain("21.9 min");
    expect(chart.getAttribute("aria-label")).toContain("usual week is 24.0 minutes");

    // The plain reason sentence and the rule line.
    expect(within(ws).getByTestId("vd-db-reason")).toHaveTextContent("Talked 0.0 min this week, down from their usual 24.0 min.");
    expect(within(ws).getByTestId("vd-db-rule")).toHaveTextContent(
      "Drifting is talk time against each resident's own usual — not a diagnosis.",
    );

    // What we did about it: three quiet actions while open.
    expect(within(ws).getByTestId("vd-db-watch-btn")).toHaveTextContent("Watching");
    expect(within(ws).getByTestId("vd-db-checkin-btn")).toHaveTextContent("Checked in");
    expect(within(ws).getByTestId("vd-db-dismiss-btn")).toHaveTextContent("Nothing to worry about");
    expect(within(ws).queryByTestId("vd-db-state")).toBeNull();

    // Selecting another resident swaps the workspace and chart.
    fireEvent.click(rows[4]!);
    const ws2 = within(desk).getByTestId("vd-db-workspace");
    expect(ws2).toHaveAttribute("data-resident-id", board.items[4]!.resident_id);
    expect(within(ws2).getByTestId("vd-db-title")).toHaveTextContent(board.items[4]!.name);
    expect(within(ws2).getByTestId("vd-db-delta")).toHaveTextContent("−87.5% vs usual");
    expect(within(ws2).getByTestId("vd-db-reason")).toHaveTextContent(board.items[4]!.reason);
  });

  it("Missions: the Mission desk shows one card per mission in the rail and the selected mission's workspace", async () => {
    mockApi({ "/api/v2/mission-board": { body: missionBoardFixture } });
    renderApp("/missions");
    const page = await screen.findByTestId("quiet-missions-page");
    expect(within(page).getByRole("heading", { level: 1, name: "Missions" })).toBeInTheDocument();
    expect(page).toHaveTextContent(
      "Goals the community gives the companion — who each one is for, what came back, and what to do next.",
    );
    expect(within(page).getByTestId("vd-mb-new")).toHaveTextContent("New mission");

    // Rail: 10 missions, grouped Active (9) / Completed (1).
    const rail = within(page).getByTestId("vd-mb-rail");
    expect(within(rail).getByTestId("vd-mb-rail-count")).toHaveTextContent("10");
    const rows = within(rail).getAllByTestId("vd-mb-rail-row");
    expect(rows).toHaveLength(10);
    const firework = rows[0]!;
    expect(firework).toHaveTextContent("Feedback on the Fireworks Nexus Buildathon");
    expect(firework).toHaveTextContent("1 of 7 answered");
    expect(within(firework).getByTestId("vd-mb-row-chip")).toHaveTextContent("Due in 2 days");
    expect(within(firework).getByTestId("vd-mb-row-chip").className).toContain("vd-status-chip--urgent");
    const done = rows[9]!;
    expect(done).toHaveAttribute("data-status", "done");
    expect(within(done).getByTestId("vd-mb-row-chip")).toHaveTextContent("Done");
    expect(within(done).getByTestId("vd-mb-row-chip").className).toContain("vd-status-chip--good");

    // Workspace: goal → heard back → residents → what came back.
    const ws = within(page).getByTestId("vd-mb-ws");
    expect(within(ws).getByTestId("vd-mb-heard")).toHaveTextContent(/1\s*of 7/);
    const residents = within(ws).getAllByTestId("vd-mb-resident-row");
    expect(residents).toHaveLength(7);
    expect(residents[0]).toHaveTextContent("Clifford Cohort");
    expect(within(residents[0]!).getByTestId("vd-mb-resident-chip")).toHaveTextContent("Due in 2 days");
    expect(residents[6]).toHaveAttribute("data-status", "done");
    expect(within(ws).getByTestId("vd-mb-results-empty")).toHaveTextContent("Nothing back yet.");
  });

  it("Community pulse desk: summary tiles, needs-response first, and the selected topic's quote, themes and sentiment", async () => {
    mockApi({ "/api/v2/pulse-board": { body: pulseBoardFixture } });
    renderApp("/pulse");
    const strip = await screen.findByTestId("vd-pb-strip");

    expect(within(screen.getByTestId("quiet-pulse-page")).getByRole("heading", { level: 1, name: "Community pulse" })).toBeInTheDocument();
    expect(screen.getByTestId("quiet-pulse-page")).toHaveTextContent(
      "What residents told their companion about events and meals — and what the community did about it.",
    );
    expect(screen.getByTestId("quiet-pulse-page")).toHaveTextContent("Resident feedback · week of Nov 30");
    expect(within(strip).getByTestId("vd-pb-tile-topics")).toHaveTextContent("5");
    expect(within(strip).getByTestId("vd-pb-tile-responses")).toHaveTextContent("92");
    expect(within(strip).getByTestId("vd-pb-tile-needs")).toHaveTextContent("Movie matinee · 3 topics waiting");
    expect(within(strip).getByTestId("vd-pb-tile-addressed")).toHaveTextContent("0");

    const rows = within(screen.getByTestId("vd-pb-rail")).getAllByTestId("vd-pb-rail-row");
    expect(rows).toHaveLength(5);
    expect(rows[0]).toHaveTextContent("Movie matinee");
    expect(within(rows[0]!).getByTestId("vd-pb-row-sentiment")).toHaveTextContent("Negative");

    const ws = screen.getByTestId("vd-pb-workspace");
    expect(within(ws).getByTestId("vd-pb-type")).toHaveTextContent("Event");
    expect(within(ws).getByTestId("vd-pb-sentiment")).toHaveTextContent("Negative");
    expect(within(ws).getByTestId("vd-pb-week")).toHaveTextContent("Nov 30 – Dec 6");
    expect(within(ws).getByTestId("vd-pb-summary")).toHaveTextContent(
      "Residents liked the film, but several said the volume was too loud.",
    );
    expect(within(ws).getByTestId("vd-pb-responses")).toHaveTextContent("11 residents gave feedback");
    expect(within(ws).getByTestId("vd-pb-themes")).toHaveTextContent("volume");
    expect(within(ws).getByTestId("vd-pb-quote")).toHaveTextContent("“Good picture, but I could hardly hear the quiet parts.”");
    expect(within(ws).getByTestId("vd-pb-quote-who")).toHaveTextContent("— a resident said");

    fireEvent.click(rows[3]!);
    const positive = screen.getByTestId("vd-pb-workspace");
    expect(within(positive).getByTestId("vd-pb-title")).toHaveTextContent("Sunday hymn sing");
    expect(within(positive).getByTestId("vd-pb-sentiment")).toHaveTextContent("Positive");
    expect(within(positive).getByTestId("vd-pb-sentiment").className).toContain("vd-status-chip--positive");
  });

  it("Family updates desk: counts tiles, quiet drafts first, the note as the family reads it, and held rows say Held — not shared", async () => {
    mockApi({ "/api/v2/family-board": { body: familyBoardFixture } });
    renderApp("/family");
    const strip = await screen.findByTestId("vd-fb-strip");

    expect(within(screen.getByTestId("quiet-family-page")).getByRole("heading", { level: 1, name: "Family updates" })).toBeInTheDocument();
    expect(screen.getByTestId("quiet-family-page")).toHaveTextContent(
      "The one moment each family will read this week — quiet drafts wait for a person, held notes are not sent.",
    );
    expect(screen.getByTestId("quiet-family-page")).toHaveTextContent("Moments, never findings · week of Nov 30");
    expect(within(strip).getByTestId("vd-fb-tile-sent")).toHaveTextContent("68");
    expect(within(strip).getByTestId("vd-fb-tile-draft")).toHaveTextContent("22");
    expect(within(strip).getByTestId("vd-fb-tile-held")).toHaveTextContent("10");
    expect(within(strip).getByTestId("vd-fb-tile-total")).toHaveTextContent("100");

    const rows = within(screen.getByTestId("vd-fb-rail")).getAllByTestId("vd-fb-rail-row");
    expect(rows).toHaveLength(100);
    expect(rows[0]).toHaveAttribute("data-status", "draft");
    expect(rows[0]).toHaveTextContent("Eleanor Cohort");

    // The selected quiet draft: the note as the family will read it, with Send and Hold in place.
    const ws = screen.getByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-status")).toHaveTextContent("Quiet draft");
    expect(within(ws).getByTestId("vd-fb-note")).toHaveTextContent(
      "“Beamed while talking about the radio show that comes on at noon.”",
    );
    expect(within(ws).getByTestId("vd-fb-send-btn")).toBeInTheDocument();
    expect(within(ws).getByTestId("vd-fb-hold-btn")).toBeInTheDocument();

    // A held row says Held — not shared and never shows a note.
    const heldRow = rows.find((r) => r.getAttribute("data-status") === "held")!;
    fireEvent.click(heldRow);
    const held = screen.getByTestId("vd-fb-workspace");
    expect(within(held).getByTestId("vd-fb-status")).toHaveTextContent("Held");
    expect(within(held).getByTestId("vd-fb-held")).toHaveTextContent("Held — not shared");
    expect(within(held).queryByTestId("vd-fb-note")).toBeNull();
    expect(held.className).not.toContain("vd-rise");
  });

  it("NOI: three stat blocks with estimates, basis strings, engagement numbers and the quiet footnote", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/value");
    const card = await screen.findByTestId("vd-card-noi");

    expect(within(card).getByRole("heading", { name: "The case for keeping the companion" })).toBeInTheDocument();

    const hours = within(card).getByTestId("vd-noi-hours");
    expect(hours).toHaveTextContent("≈ 69.6");
    expect(hours).toHaveTextContent("staff hours saved this week");
    expect(hours).toHaveTextContent("estimate");
    expect(within(hours).getByTestId("vd-noi-hours-basis")).toHaveTextContent(NOI.staff_hours_saved_basis);

    const kept = within(card).getByTestId("vd-noi-kept");
    expect(kept).toHaveTextContent("11");
    expect(kept).toHaveTextContent("residents kept this quarter");
    expect(kept).toHaveTextContent("estimate");
    expect(within(kept).getByTestId("vd-noi-kept-basis")).toHaveTextContent(NOI.residents_kept_basis);

    const eng = within(card).getByTestId("vd-noi-engagement");
    expect(eng).toHaveTextContent("96%");
    expect(eng).toHaveTextContent("engagement rate");
    expect(within(eng).getByTestId("vd-noi-engagement-sub")).toHaveTextContent("96 of 100 residents picked up a call");
    expect(within(eng).getByTestId("vd-noi-engagement-sub")).toHaveTextContent("check-in yes 62%");
    expect(within(eng).getByTestId("vd-noi-volume")).toHaveTextContent("4,175 minutes in conversation");
    expect(within(eng).getByTestId("vd-noi-volume")).toHaveTextContent("522 completed calls this week");

    expect(within(card).getByTestId("vd-noi-footnote")).toHaveTextContent(
      "Hours saved and residents kept are estimates; engagement rate is measured from call records.",
    );
  });

  it("shows a quiet honest empty line in every panel when the six blocks are null", async () => {
    mockApi({
      "/api/v2/portfolio": { body: NULL_BLOCKS },
      "/api/v2/mission-board": { body: { mission_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/pulse-board": { body: { pulse_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/family-board": { body: { family_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/alerts-board": { body: { alerts_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/drifting-board": { body: { drifting_board: null, data_mode: "fake", sources: ["fake"] } },
    });
    const checks: [string, string, string][] = [
      ["/alerts", "vd-ab-empty", "No alerts right now."],
      ["/drifting", "vd-db-empty", "Drifting appears with the community dataset."],
      ["/value", "vd-noi-empty", "No NOI summary is available from the API yet."],
    ];
    for (const [route, testId, text] of checks) {
      renderApp(route);
      expect(await screen.findByTestId(testId)).toHaveTextContent(text);
      cleanup();
    }
    // Missions, Pulse and Family read their own board endpoints: a null board is the honest empty state.
    const boards: [string, string, string][] = [
      ["/missions", "vd-mb-empty", "Missions appear with the community dataset."],
      ["/pulse", "vd-pb-empty", "Community feedback appears with the community dataset."],
      ["/family", "vd-fb-empty", "Family updates appear with the community dataset."],
    ];
    for (const [route, testId, text] of boards) {
      renderApp(route);
      expect(await screen.findByTestId(testId)).toHaveTextContent(text);
      cleanup();
    }
    // And no rows / grids render anywhere.
    for (const [route, testId] of [
      ["/alerts", "vd-ab-rail-row"],
      ["/drifting", "vd-db-rail-row"],
      ["/missions", "vd-mb-rail-row"],
      ["/pulse", "vd-pb-rail-row"],
      ["/family", "vd-fb-rail-row"],
      ["/value", "vd-noi-grid"],
    ] as [string, string][]) {
      renderApp(route);
      await screen.findByRole("heading", { level: 1 });
      expect(screen.queryByTestId(testId)).toBeNull();
      cleanup();
    }
  });

  it("shows calm all-clear lines when blocks are present but empty", async () => {
    mockApi({
      "/api/v2/portfolio": {
        body: {
          ...FULL,
          alerts: { urgent: [], soft: [], counts: { urgent: 0, soft: 0 } },
          drifting: [],
          missions: [],
        },
      },
      "/api/v2/alerts-board": {
        body: {
          alerts_board: {
            items: [],
            summary: {
              open: 0,
              urgent: 0,
              urgent_open: 0,
              soft: 0,
              acknowledged: 0,
              closed: 0,
              needs_a_person: 0,
              first_open_title: null,
              first_open_name: null,
              first_open_urgent: false,
            },
          },
          data_mode: "fake",
          sources: ["fake"],
        },
      },
      "/api/v2/drifting-board": {
        body: {
          drifting_board: {
            items: [],
            summary: {
              drifting: 0,
              down: 0,
              up: 0,
              open: 0,
              watching: 0,
              checked_in: 0,
              dismissed: 0,
              biggest_drop_name: null,
              biggest_drop_pct: null,
              biggest_drop_resident_id: null,
            },
          },
          data_mode: "fake",
          sources: ["fake"],
        },
      },
    });
    const checks: [string, string, string][] = [
      ["/alerts", "vd-ab-empty", "No alerts right now."],
      ["/drifting", "vd-db-empty", "Nobody is drifting from their usual this week."],
    ];
    for (const [route, testId, text] of checks) {
      renderApp(route);
      expect(await screen.findByTestId(testId)).toHaveTextContent(text);
      cleanup();
    }
    // Pulse and Family read their own boards: a board with no items shows a calm empty line.
    mockApi({
      "/api/v2/pulse-board": {
        body: {
          pulse_board: {
            week: null,
            synthetic: true,
            quote_note: "Every quote is synthetic (fake data), never a real resident's words.",
            items: [],
            summary: { topics: 0, responses: 0, needs_response: 0, addressed: 0, needs_response_title: null },
          },
          data_mode: "fake",
          sources: ["fake"],
        },
      },
      "/api/v2/family-board": {
        body: {
          family_board: {
            week: null,
            counts: { sent: 0, draft: 0, held: 0 },
            total: 0,
            items: [],
            summary: { drafts_waiting: 0, held: 0, sent: 0 },
          },
          data_mode: "fake",
          sources: ["fake"],
        },
      },
    });
    renderApp("/pulse");
    expect(await screen.findByTestId("vd-pb-empty")).toHaveTextContent("No feedback has been summarized yet.");
    cleanup();
    renderApp("/family");
    expect(await screen.findByTestId("vd-fb-empty")).toHaveTextContent("No family updates this week.");
    cleanup();
    // Missions with no rows invites the first mission.
    mockApi({
      "/api/v2/portfolio": { body: FULL },
      "/api/v2/mission-board": {
        body: {
          mission_board: {
            missions: [],
            summary: {
              active: 0, done: 0, residents_on_mission: 0, residents_total: 100, asked: 0, answered: 0, waiting: 0,
              due_soon: 0, due_soon_mission: null, due_soon_resident: null, due_soon_closes_on: null, due_soon_days_left: null,
            },
          },
          data_mode: "fake",
          sources: ["fake"],
        },
      },
    });
    renderApp("/missions");
    expect(await screen.findByTestId("vd-mb-empty")).toHaveTextContent("No missions yet — set the first one for the companion.");
    cleanup();
    // NOI still renders its numbers when the other blocks are empty.
    renderApp("/value");
    expect(await screen.findByTestId("vd-noi-grid")).toBeInTheDocument();
  });

  it("renders numbers from the API, not constants in the components", async () => {
    mockApi({
      "/api/v2/portfolio": {
        body: {
          ...FULL,
          noi: {
            ...NOI,
            staff_hours_saved_week: 12.3,
            residents_kept: 4,
            engagement_rate: 0.5,
            checkin_yes_rate: 0.25,
            residents_total: 80,
            minutes_in_conversation: 900,
            calls_completed_week: 40,
          },
          drifting: [{ ...DRIFTING[0]!, latest_min: 2.5, delta_pct: -65, name: "Someone Else" }],
          missions: [{ ...MISSIONS[0]!, days_left: 1 }],
        },
      },
    });
    renderApp("/value");
    const noi = await screen.findByTestId("vd-card-noi");

    expect(within(noi).getByTestId("vd-noi-hours")).toHaveTextContent("≈ 12.3");
    expect(within(noi).getByTestId("vd-noi-kept")).toHaveTextContent("4");
    expect(within(noi).getByTestId("vd-noi-engagement")).toHaveTextContent("50%");
    expect(within(noi).getByTestId("vd-noi-engagement-sub")).toHaveTextContent("40 of 80 residents picked up a call");
    expect(within(noi).getByTestId("vd-noi-engagement-sub")).toHaveTextContent("check-in yes 25%");
    expect(within(noi).getByTestId("vd-noi-volume")).toHaveTextContent("900 minutes in conversation");
    expect(within(noi).getByTestId("vd-noi-volume")).toHaveTextContent("40 completed calls this week");
    cleanup();

    const driftBoard = JSON.parse(JSON.stringify(driftingBoardFixture));
    driftBoard.drifting_board.items[0].name = "Someone Else";
    driftBoard.drifting_board.items[0].latest_min = 2.5;
    driftBoard.drifting_board.items[0].delta_pct = -65;
    driftBoard.drifting_board.summary.biggest_drop_name = "Someone Else";
    driftBoard.drifting_board.summary.biggest_drop_pct = -65;
    mockApi({ "/api/v2/drifting-board": { body: driftBoard } });
    renderApp("/drifting");
    const drift = await screen.findByTestId("vd-db-workspace");
    expect(drift).toHaveTextContent("Someone Else");
    expect(within(drift).getByTestId("vd-db-latest")).toHaveTextContent("2.5 min");
    expect(within(drift).getByTestId("vd-db-delta")).toHaveTextContent("−65% vs usual");
    expect(screen.getByTestId("vd-db-tile-biggest")).toHaveTextContent("−65% · Someone Else");
    cleanup();

    // Missions reads its own board: a resident with one day left turns the chip urgent.
    const board = JSON.parse(JSON.stringify(missionBoardFixture));
    board.mission_board.missions[0].residents[0].days_left = 1;
    mockApi({ "/api/v2/mission-board": { body: board } });
    renderApp("/missions");
    const rail = await screen.findByTestId("vd-mb-rail");
    const chip = within(within(rail).getAllByTestId("vd-mb-rail-row")[0]!).getByTestId("vd-mb-row-chip");
    expect(chip).toHaveTextContent("Due in 1 day");
    expect(chip.className).toContain("vd-status-chip--urgent");
  });

});

describe("Today — the Missions tile reads the mission-board summary", () => {
  it("shows the mission board's active and due-soon counts, not the flat portfolio rows", async () => {
    mockApi({
      "/api/v2/portfolio": { body: FULL },
      "/api/v2/mission-board": { body: missionBoardFixture },
    });
    renderApp("/today");
    await screen.findByTestId("vd-elsewhere");
    await waitFor(() =>
      expect(screen.getByTestId("vd-tile-missions-count")).toHaveTextContent("9 active · 1 due soon"),
    );
  });

  it("falls back to the portfolio rows only when the mission board is unavailable", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByTestId("vd-elsewhere");
    const active = MISSIONS.filter((m) => m.status !== "done");
    const due = active.filter((m) => typeof m.days_left === "number" && m.days_left <= 2).length;
    // The board request 404s here, so the tile keeps its row-derived count.
    await waitFor(() =>
      expect(screen.getByTestId("vd-tile-missions-count")).toHaveTextContent(`${active.length} active · ${due} due soon`),
    );
  });
});
