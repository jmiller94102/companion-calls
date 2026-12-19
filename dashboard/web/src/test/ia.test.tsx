import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import alertsBoard from "./fixtures/alerts-board.json";
import alertsLog from "./fixtures/alerts.json";
import driftingBoard from "./fixtures/drifting-board.json";
import familyBoard from "./fixtures/family-board.json";
import missionBoard from "./fixtures/mission-board.json";
import pulseBoard from "./fixtures/pulse-board.json";
import portfolio from "./fixtures/portfolio.json";
import story from "./fixtures/story.json";
import { mockApi, renderApp } from "./helpers";

// A small "today" so the Quiet Ledger renders its ready state.
const TODAY = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 76,
  pending: 14,
  not_reached_count: 10,
  not_reached: [],
  calls: [
    { resident_id: "r1", name: "Albert Sample Resident", room: "101", floor: 1, floor_label: "Floor 1", scheduled_at: "2026-12-06T08:00:00", status: "completed", duration_min: 7 },
    { resident_id: "r2", name: "Berta Sample Resident", room: "102", floor: 1, floor_label: "Floor 1", scheduled_at: "2026-12-06T08:10:00", status: "completed", duration_min: 6 },
    { resident_id: "r3", name: "Cora Sample Resident", room: "201", floor: 2, floor_label: "Floor 2", scheduled_at: "2026-12-06T09:00:00", status: "pending", duration_min: null },
  ],
};

const VALUE = {
  week: { start: "2026-11-30", end: "2026-12-06" },
  minutes_in_conversation: 4174.8,
  minutes_prev_week: 4043.2,
  wow_pct: 3.3,
  calls_completed_week: 522,
  avg_call_duration_min: 8.0,
  checkins_completed_today: 76,
  checkins_completed_week: 522,
  staff_hours_saved_week: 69.6,
  staff_hours_saved_basis: "Estimate: an 8-minute walk-and-check per call avoided; synthetic, not a time study.",
  missions_completed_week: 137,
  engagement_rate: 0.96,
  checkin_yes_rate: 0.615,
  residents_talked: 96,
  residents_total: 100,
};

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
      detail: "Mentioned a stranger at the door.",
      paged_at: "2026-12-06T09:12:00",
      status: "paged",
      owner: "Nurse Dana",
      opener: "Albert, how are you feeling now?",
    },
    {
      id: "al-u2",
      resident_id: "r3",
      name: "Cora Sample Resident",
      room: "201",
      floor: 2,
      floor_label: "Floor 2",
      kind: "clinician_flag",
      title: "Clinician flag: longer pauses",
      detail: "Flag raised for a clinician to review.",
      paged_at: "2026-12-06T09:40:00",
      status: "paged",
      owner: "Wellness director",
      opener: "Cora, it's good to see you.",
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
      detail: "Awake most of the night.",
      paged_at: null,
      status: "open",
      owner: "Wellness team",
      opener: "Berta, how did you sleep last night?",
    },
  ],
  counts: { urgent: 2, soft: 1 },
};

const DRIFTING = [
  {
    resident_id: "r2",
    name: "Berta Sample Resident",
    room: "102",
    floor: 1,
    floor_label: "Floor 1",
    weeks: [
      { week_start: "2026-11-23", minutes: 6.8 },
      { week_start: "2026-11-30", minutes: 4.2 },
    ],
    usual_min: 6.8,
    latest_min: 4.2,
    delta_pct: -38,
    direction: "down",
    reason: "Shorter chats than her usual week.",
  },
  {
    resident_id: "r4",
    name: "Dora Sample Resident",
    room: "202",
    floor: 2,
    floor_label: "Floor 2",
    weeks: [
      { week_start: "2026-11-23", minutes: 5.4 },
      { week_start: "2026-11-30", minutes: 6.3 },
    ],
    usual_min: 5.4,
    latest_min: 6.3,
    delta_pct: 17,
    direction: "up",
    reason: "Chatting a little longer than usual.",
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
    progress: [{ week_start: "2026-11-30", pct: 75 }],
    trend: "improving",
    note: null,
  },
  {
    id: "m2",
    resident_id: "r2",
    name: "Berta Sample Resident",
    room: "102",
    floor: 1,
    floor_label: "Floor 1",
    title: "Garden club survey",
    kind: "community_feedback",
    given_by: "Activities team",
    starts_on: "2026-12-01",
    ends_on: "2026-12-08",
    days_left: 2,
    status: "active",
    progress: [{ week_start: "2026-11-30", pct: 40 }],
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
    progress: [{ week_start: "2026-11-30", pct: 100 }],
    trend: "improving",
    note: null,
  },
];

const PULSE = {
  week: { start: "2026-11-30", end: "2026-12-06" },
  items: [
    { id: "p1", type: "event", title: "Holiday sing-along", summary: "Warmly received.", responses: 18, sentiment: "positive", themes: ["music"], quote: null },
    { id: "p2", type: "meal", title: "Tuesday roast dinner", summary: "Mixed on vegetables.", responses: 24, sentiment: "mixed", themes: ["temperature"], quote: null },
  ],
};

const FAMILY = {
  week: { start: "2026-11-30", end: "2026-12-06" },
  counts: { sent: 68, draft: 22, held: 10 },
  items: [
    { resident_id: "r1", name: "Albert Sample Resident", room: "101", floor: 1, floor_label: "Floor 1", share_mode: "normal", status: "sent", note: "Albert laughed about teaching his grandson to fish." },
    { resident_id: "r2", name: "Berta Sample Resident", room: "102", floor: 1, floor_label: "Floor 1", share_mode: "hold", status: "held", note: "SECRET-HELD-NOTE-TEXT" },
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
  value: VALUE,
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

describe("Information architecture — Today overview", () => {
  it("/today renders the Quiet Ledger: top strip, slim value band, morning check-in and Elsewhere strip", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");

    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(await screen.findByTestId("vd-panel")).toBeInTheDocument();
    expect(screen.getByTestId("vd-hero")).toHaveTextContent("76");
    expect(screen.getByTestId("variant-d")).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");

    // The slim one-line value band carries the real API numbers and links to /value.
    const band = screen.getByTestId("vd-value-band");
    expect(band).toHaveTextContent("4,175 min in conversation");
    expect(within(band).getByTestId("vd-value-band-wow")).toHaveTextContent("(+3.3%)");
    expect(within(band).getByTestId("vd-value-band-reach")).toHaveTextContent("96 of 100 talked");
    expect(within(band).getByTestId("vd-value-band-checkins")).toHaveTextContent("76 check-ins today");
    expect(within(band).getByTestId("vd-value-band-hours")).toHaveTextContent("≈ 69.6 staff hours saved");
    expect(within(band).getByTestId("vd-value-band-link")).toHaveAttribute("href", "/value");

    // The five Elsewhere tiles.
    const strip = screen.getByTestId("vd-elsewhere");
    expect(within(strip).getByRole("heading", { name: "Elsewhere this week" })).toBeInTheDocument();
    expect(within(strip).getAllByRole("link")).toHaveLength(5);
    expect(within(strip).getByTestId("vd-tile-alerts")).toHaveAttribute("href", "/alerts");
    expect(within(strip).getByTestId("vd-tile-drifting")).toHaveAttribute("href", "/drifting");
    expect(within(strip).getByTestId("vd-tile-missions")).toHaveAttribute("href", "/missions");
    expect(within(strip).getByTestId("vd-tile-family")).toHaveAttribute("href", "/family");
    expect(within(strip).getByTestId("vd-tile-pulse")).toHaveAttribute("href", "/pulse");

    // The full panels are NOT on Today anymore.
    expect(screen.queryByTestId("vd-panels")).toBeNull();
    expect(screen.queryByTestId("vd-card-vd-alerts")).toBeNull();
    expect(screen.queryByTestId("vd-card-vd-drifting")).toBeNull();
    expect(screen.queryByTestId("vd-card-vd-missions")).toBeNull();
    expect(screen.queryByTestId("vd-card-vd-pulse")).toBeNull();
    expect(screen.queryByTestId("vd-card-vd-family")).toBeNull();
    expect(screen.queryByTestId("vd-card-noi")).toBeNull();
    expect(screen.queryByTestId("vd-value-headline")).toBeNull();
    expect(screen.queryByTestId("vd-vcard-wellness")).toBeNull();
    expect(screen.queryByTestId("vd-switcher")).toBeNull();
  });

  it("Elsewhere tiles carry counts from the API blocks", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByTestId("vd-elsewhere");

    expect(screen.getByTestId("vd-tile-alerts-count")).toHaveTextContent("2 urgent · 1 soft");
    expect(screen.getByTestId("vd-tile-drifting-count")).toHaveTextContent("2 residents");
    // Two active missions, one of them due in ≤ 2 days; the done mission is not counted.
    expect(screen.getByTestId("vd-tile-missions-count")).toHaveTextContent("2 active · 1 due soon");
    expect(screen.getByTestId("vd-tile-family-count")).toHaveTextContent("68 sent · 22 drafts · 10 held");
    expect(screen.getByTestId("vd-tile-pulse-count")).toHaveTextContent("2 topics");
  });

  it("Elsewhere tiles say Not available yet when the blocks are null, and the value band stays honest", async () => {
    mockApi({ "/api/v2/portfolio": { body: NULL_BLOCKS } });
    renderApp("/today");
    await screen.findByTestId("vd-elsewhere");

    for (const key of ["alerts", "drifting", "missions", "family", "pulse"]) {
      expect(screen.getByTestId(`vd-tile-${key}-count`)).toHaveTextContent("Not available yet");
    }
    expect(screen.getByTestId("vd-value-band-empty")).toHaveTextContent("No value summary yet");
    expect(screen.getByTestId("vd-value-band-link")).toHaveAttribute("href", "/value");
    expect(screen.queryByTestId("vd-value-band-minutes")).toBeNull();
  });

  it("/today-d is an alias of the new Today", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today-d");
    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(await screen.findByTestId("vd-elsewhere")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Dashboard areas" });
    const today = within(nav).getByRole("link", { name: "Today" });
    expect(today).toHaveAttribute("aria-current", "page");
  });
});

describe("Information architecture — deeper pages", () => {
  it("each deeper page renders its panel from the mocked API with a Quiet Ledger header and back link", async () => {
    mockApi({
      "/api/v2/portfolio": { body: FULL },
      "/api/v2/mission-board": { body: missionBoard },
      "/api/v2/pulse-board": { body: pulseBoard },
      "/api/v2/family-board": { body: familyBoard },
      "/api/v2/alerts-board": { body: alertsBoard },
      "/api/v2/drifting-board": { body: driftingBoard },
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
      expect(await within(page).findByTestId(cardId)).toBeInTheDocument();
      expect(within(page).getByRole("heading", { level: 1 })).toBeInTheDocument();
      expect(within(page).getByTestId("vd-back-today")).toHaveAttribute("href", "/today");
      // The data-mode banner stays visible inside the shell.
      expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
      cleanup();
    }
  });

  it("/alerts shows the alert desk: rail rows select the alert, the workspace opens its resident, and the full log with clinician flags sits below", async () => {
    mockApi({
      "/api/v2/alerts-board": { body: alertsBoard },
      "/api/v2/alerts": { body: alertsLog },
    });
    renderApp("/alerts");
    const desk = await screen.findByTestId("vd-ab");
    const items = alertsBoard.alerts_board.items;
    const rows = within(desk).getAllByTestId("vd-ab-rail-row");
    expect(rows).toHaveLength(items.length);
    expect(rows[0]).toHaveTextContent(items[0]!.title);
    expect(within(desk).getByTestId("vd-ab-title")).toHaveTextContent(items[0]!.title);
    expect(within(desk).getByTestId("vd-ab-resident-link")).toHaveAttribute("href", `/everyone/${items[0]!.resident_id}`);

    // Selecting another alert swaps the workspace to that resident.
    fireEvent.click(rows[1]!);
    expect(within(desk).getByTestId("vd-ab-title")).toHaveTextContent(items[1]!.title);
    expect(within(desk).getByTestId("vd-ab-resident-link")).toHaveAttribute("href", `/everyone/${items[1]!.resident_id}`);

    // The full log is merged below the desk (no link to a separate legacy page any more):
    // pilot-household alerts with their anchors, and the clinician flag with its evidence link.
    const log = await screen.findByTestId("quiet-alerts-log");
    expect(await within(log).findByRole("heading", { name: /Alerts & flags — full log/i })).toBeInTheDocument();
    expect(within(log).getByTestId("alerts-log-body")).toBeInTheDocument();
    expect(within(log).getByText(/Pilot household · 4 residents · 60 days/)).toBeInTheDocument();
    const alertIds = alertsLog.alerts.map((a) => a.alert_id);
    for (const id of alertIds) expect(document.getElementById(id)).not.toBeNull();
    expect(within(log).getByTestId("ledger-alerts-counts")).toHaveTextContent("1 clinician flag");
    const flagLink = within(log).getByRole("link", { name: /See how it was caught/i });
    expect(flagLink).toHaveAttribute("href", `/flags/${alertsLog.flags[0]!.flag_id}`);
    expect(within(log).getAllByRole("link", { name: "Charlie Sample Resident" })[0]).toHaveAttribute(
      "href",
      `/residents/${alertsLog.flags[0]!.resident_id}`,
    );
    // The desk comes first, the log second — one page, one journey.
    expect(desk.compareDocumentPosition(log) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByTestId("quiet-alerts-flags-link")).toBeNull();
  });

  it("/value shows the full value strip and the NOI case together", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/value");
    const page = await screen.findByTestId("quiet-value-page");
    expect(within(page).getByTestId("vd-value-headline")).toHaveTextContent("4,175 minutes in conversation this week");
    expect(within(page).getByTestId("vd-vcard-wellness")).toBeInTheDocument();
    expect(within(page).getByTestId("vd-card-noi")).toBeInTheDocument();
    expect(within(page).getByTestId("vd-noi-hours")).toHaveTextContent("≈ 69.6");
  });

  it("/family never renders a held note", async () => {
    // The family desk reads /api/v2/family-board; even a held row that wrongly carried note
    // text must never show it anywhere on the page.
    const leaky = JSON.parse(JSON.stringify(familyBoard));
    const held = leaky.family_board.items.find((i: { status: string }) => i.status === "held");
    held.note = "SECRET-HELD-NOTE-TEXT";
    mockApi({ "/api/v2/family-board": { body: leaky } });
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    expect(document.body.textContent).not.toContain("SECRET-HELD-NOTE-TEXT");
  });

  it("a deeper page keeps the banner and shows an honest error with retry when the API fails", async () => {
    let calls = 0;
    mockApi({
      "/api/v2/mission-board": () => {
        calls += 1;
        return calls === 1
          ? { status: 500, body: { error: "server_error", detail: "Something broke.", data_mode: "fake", sources: ["fake"] } }
          : { body: missionBoard };
      },
    });
    renderApp("/missions");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load missions");
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-mb")).toBeInTheDocument();
  });
});

describe("Information architecture — one home and one navigation", () => {
  it("/ redirects to Today: the product has one home", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/");
    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Dashboard areas" });
    expect(within(nav).getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  });

  it("/story renders the Proof page (the old landing screen)", async () => {
    mockApi({ "/api/v2/story": { body: story } });
    renderApp("/story");
    expect(await screen.findByRole("heading", { level: 1, name: /A daily phone call she actually looks forward to/i })).toBeInTheDocument();
    expect(screen.getByTestId("ledger-story-page")).toBeInTheDocument();
    expect(screen.getByText("The proof · pilot household · 60 days")).toBeInTheDocument();
  });

  it("the retired design variants are no longer routes", async () => {
    for (const route of ["/today-a", "/today-b", "/today-c"]) {
      renderApp(route);
      expect(await screen.findByTestId("ledger-not-found-page")).toBeInTheDocument();
      cleanup();
    }
  });

  it("the primary row is Today, Everyone, Alerts, Community ▾ and Value", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByRole("heading", { level: 1, name: "Good morning" });

    const nav = screen.getByRole("navigation", { name: "Dashboard areas" });
    const links = Array.from(nav.querySelectorAll("a"));
    expect(links.map((a) => a.textContent)).toEqual(["Today", "Everyone", "Alerts", "Value"]);
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["/today", "/everyone", "/alerts", "/value"]);
    expect(links[0]).toHaveAttribute("aria-current", "page");

    const community = within(nav).getByTestId("nav-community-button");
    expect(community).toHaveTextContent("Community");
    expect(community).toHaveAttribute("aria-haspopup", "menu");
    expect(community).toHaveAttribute("aria-expanded", "false");
  });

  it("highlights the matching primary tab on each route", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    const routes: [string, string][] = [
      ["/today", "Today"],
      ["/alerts", "Alerts"],
      ["/value", "Value"],
    ];
    for (const [route, label] of routes) {
      renderApp(route);
      const nav = await screen.findByRole("navigation", { name: "Dashboard areas" });
      const current = nav.querySelectorAll('a[aria-current="page"]');
      expect(Array.from(current).map((a) => a.textContent)).toEqual([label]);
      cleanup();
    }
  });

  it("the Community menu holds Drifting, Missions, Pulse and Family, and marks itself active on those routes", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByRole("heading", { level: 1, name: "Good morning" });

    const community = screen.getByTestId("nav-community-button");
    expect(screen.queryByTestId("nav-community-menu")).toBeNull();
    fireEvent.click(community);
    expect(community).toHaveAttribute("aria-expanded", "true");
    const menu = screen.getByTestId("nav-community-menu");
    expect(menu).toHaveAttribute("role", "menu");
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((a) => a.textContent)).toEqual(["Drifting", "Missions", "Pulse", "Family"]);
    expect(items.map((a) => a.getAttribute("href"))).toEqual(["/drifting", "/missions", "/pulse", "/family"]);
    expect(screen.queryByTestId("nav-community-active")).toBeNull();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByTestId("nav-community-menu")).toBeNull();
    cleanup();

    for (const route of ["/drifting", "/missions", "/pulse", "/family"]) {
      renderApp(route);
      const nav = await screen.findByRole("navigation", { name: "Dashboard areas" });
      expect(nav.querySelectorAll('a[aria-current="page"]')).toHaveLength(0);
      expect(within(nav).getByTestId("nav-community-active")).toBeInTheDocument();
      cleanup();
    }
  });

  it("the More menu holds Proof, Analytics, Pilot household and Sim & dev", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByRole("heading", { level: 1, name: "Good morning" });

    // Secondary tabs are not in the primary nav.
    const nav = screen.getByRole("navigation", { name: "Dashboard areas" });
    expect(within(nav).queryByRole("link", { name: "Analytics" })).toBeNull();
    expect(screen.queryByTestId("nav-more-menu")).toBeNull();

    const more = screen.getByTestId("nav-more-button");
    expect(more).toHaveTextContent("More");
    expect(more).toHaveAttribute("aria-haspopup", "menu");
    expect(more).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");

    const menu = screen.getByTestId("nav-more-menu");
    expect(menu).toHaveAttribute("role", "menu");
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((a) => a.textContent)).toEqual(["Proof", "Analytics", "Pilot household", "Sim & dev"]);
    expect(items.map((a) => a.getAttribute("href"))).toEqual(["/story", "/analytics", "/residents", "/sim"]);

    // Escape closes the menu.
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByTestId("nav-more-menu")).toBeNull();

    // Opening and choosing an item navigates and closes the menu.
    fireEvent.click(more);
    mockApi({ "/api/v2/portfolio": { body: FULL }, "/api/v2/residents": { body: { data_mode: "fake", sources: ["fake"], residents: [] } } });
    fireEvent.click(within(screen.getByTestId("nav-more-menu")).getByRole("menuitem", { name: "Analytics" }));
    await waitFor(() => expect(screen.queryByTestId("nav-more-menu")).toBeNull());
  });

  it("marks More active on the Proof, receipts, pilot household and dev routes", async () => {
    mockApi({
      "/api/v2/portfolio": { body: FULL },
      "/api/v2/residents": { body: { data_mode: "fake", sources: ["fake"], residents: [] } },
    });
    for (const route of ["/story", "/analytics", "/residents", "/sim"]) {
      renderApp(route);
      expect(await screen.findByTestId("nav-more-active")).toBeInTheDocument();
      cleanup();
    }
  });

  it("the header no longer carries an Existing app link; the footer keeps it", async () => {
    mockApi({ "/api/v2/portfolio": { body: FULL } });
    renderApp("/today");
    await screen.findByRole("heading", { level: 1, name: "Good morning" });
    const header = screen.getByTestId("data-mode-banner").closest("header") as HTMLElement;
    expect(header).not.toBeNull();
    expect(within(header).queryByRole("link", { name: /Existing app/i })).toBeNull();
    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: /Existing app/i })).toHaveAttribute("href", "/");
  });

  it("old /alerts-legacy links land on /alerts, whose full log carries the clinician flags", async () => {
    mockApi({
      "/api/v2/alerts-board": { body: alertsBoard },
      "/api/v2/alerts": { body: alertsLog },
    });
    renderApp("/alerts-legacy");
    const page = await screen.findByTestId("quiet-alerts-page");
    expect(within(page).getByRole("heading", { level: 1, name: "Alerts" })).toBeInTheDocument();
    expect(await within(page).findByRole("heading", { name: /Alerts & flags — full log/i })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: /See how it was caught/i })).toHaveAttribute(
      "href",
      `/flags/${alertsLog.flags[0]!.flag_id}`,
    );
    expect(screen.queryByTestId("ledger-alerts-page")).toBeNull();
  });

  it("no link to /alerts-legacy remains in the source; the old route only redirects to /alerts", () => {
    // Read every source file (outside test/) through Vite so no node APIs are needed.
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
