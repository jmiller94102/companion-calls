import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { excerptTexts, firstQuote, relativeTime, truncateQuote } from "@/lib/alerts";
import alertsBoardFixture from "./fixtures/alerts-board.json";
import alertsLogFixture from "./fixtures/alerts.json";
import portfolio from "./fixtures/portfolio.json";
import story from "./fixtures/story.json";
import { mockApi, renderApp } from "./helpers";

// Live-shaped payloads mirroring GET /api/v2/story, /api/v2/alerts and /api/v2/portfolio
// from the live server (one resident, 11 calls this week, two open same_day health_concern
// alerts, no check-in answers yet, no laughs, no self-raised topics).
const NORA = "633f7d73-bac7-42d0-a4a6-8772ef99dc36";
const HOURS_AGO = (h: number) => new Date(Date.now() - h * 3600 * 1000).toISOString();
const T2 = HOURS_AGO(2);
const T1 = HOURS_AGO(3);
const QUOTE_1 = "I'm feeling okay. My knees are a little bit sore. I feel like I don't know. I feel like it's in pain.";
const QUOTE_2 =
  "But my knee's been hurting me and my hips hurting me because I've been standing and I don't know if I need to go to the doctor.";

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
  created_at: T1,
  acknowledged_at: null,
  acknowledged_by: null,
  closed_at: null,
  close_reason: null,
  call_id: "6975734a-8691-4931-8045-68f9f4fa8af1",
  turn_no: 4,
  excerpt: [{ text: QUOTE_1, speaker: "resident", turn_no: 4 }],
  companion_said: null,
  time_to_ack_seconds: null,
};

const LIVE_ALERT_2 = {
  ...LIVE_ALERT_1,
  alert_id: "2c480cec-b7bc-4d0b-8c1d-139e07f8ac2a",
  created_at: T2,
  turn_no: 8,
  excerpt: [{ text: QUOTE_2, speaker: "resident", turn_no: 8 }],
};

const LIVE_ALERTS = { ...ENVELOPE, alerts: [LIVE_ALERT_1, LIVE_ALERT_2], flags: [] };

const LIVE_STORY = {
  ...ENVELOPE,
  hero: {
    minutes_in_conversation: 58.1,
    this_week: { start: "2026-12-14", end: "2026-12-20", minutes: 58.1, calls_completed: 11 },
    last_week: { start: "2026-12-07", end: "2026-12-13", minutes: 0, calls_completed: 0 },
    delta_minutes: 58.1,
    per_resident: [
      {
        resident_id: NORA,
        resident: "Nora Fielding",
        this_week_minutes: 58.1,
        last_week_minutes: null,
        delta_minutes: null,
        this_week_answered: 11,
        this_week_scheduled: 15,
        last_week_answered: 0,
        last_week_scheduled: 0,
      },
    ],
  },
  calls: {
    scheduled: 15,
    answered: 11,
    missed: 0,
    other_failed: 0,
    pickup_rate: 0.733,
    window: { start: "2026-12-14", end: "2026-12-20" },
  },
  engagement: {
    yes: 0,
    no: 0,
    unsure: 0,
    total: 0,
    yes_rate: null,
    avg_felt_heard: null,
    avg_enjoyed: null,
    scale_max: 4,
    per_resident: [],
    avg_call_minutes: 5.3,
    talk_share_avg: 0.16,
    laughs_total: 0,
    self_raised_topics_total: 0,
    window: { start: "2026-12-14", end: "2026-12-20" },
  },
  needs_a_person: {
    total: 2,
    by_level: { urgent: 0, same_day: 2, weekly_trend: 0, system: 0 },
    open_clinician_flags: 0,
    items: [LIVE_ALERT_1, LIVE_ALERT_2].map((a) => ({ ...a, resident: "Nora" })),
    flags: [],
  },
  proof: {
    memory_recall: {
      correct: 1,
      wrong: 0,
      unsupported: 0,
      total: 1,
      accuracy: 1.0,
      basis: "memory_checks on visible calls: correct / all checks",
      wrong_examples: [],
    },
    judge_score: {
      avg: 3.3,
      n_reviews: 6,
      scale_max: 5,
      model: "groq/qwen/qwen3.8-27b",
      trend: { recent_avg: 3.07, prior_avg: 3.53, delta: -0.47, recent_n: 3, prior_n: 3 },
      per_resident: [{ resident_id: NORA, resident: "Nora Fielding", avg: 3.3, n_reviews: 6 }],
    },
    judge_human_agreement: {
      kappa: null,
      n_pairs: 0,
      calls: 0,
      labelers: 0,
      same: 0,
      target: 0.6,
      meets_target: null,
      per_dimension: [],
      disagreement_example: null,
      reason: "no human labels on judged calls",
    },
  },
  story_card: {
    metrics: [
      { key: "long_pause_count", label: "Long pauses (over 2 s)", unit: "count per call", direction: "higher", floor: 2 },
    ],
    declining: null,
    healthy: null,
    window: { start: "2026-12-17", end: "2026-12-18", days: 2 },
  },
  story_card_reason: null,
  collapsed: {
    family_updates: { sent: 0, draft: 0, skipped_hold: 0, read_to_resident: 0, updates: [] },
    mission_goals: { covered: 6, rolled_over: 0, dropped: 0, open: 46, total: 52 },
    cost_quota: {
      status: "deferred",
      reason: "Founder decision: cost-per-call rollup is out of scope for the hackathon.",
      cost_per_call: null,
      quota: null,
    },
  },
};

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
    { resident_id: NORA, name: "Nora Fielding", scheduled_at: "2026-12-18T20:00:00+00:00", status: "pending", duration_min: null, room: "204" },
  ],
  not_reached: [{ resident_id: NORA, name: "Nora Fielding", attempts: 1, room: null }],
  alerts: [LIVE_ALERT_1, LIVE_ALERT_2],
  week: { minutes_in_conversation: 58.1, calls_completed: 11, residents_talked: 1, residents_total: 1 },
  basis: "scheduled calls for the UTC date containing as_of",
};

const LIVE_PORTFOLIO_WITH_TODAY = { ...LIVE_PORTFOLIO, live_today: LIVE_TODAY };

afterEach(() => {
  vi.unstubAllGlobals();
  cleanup();
});

describe("excerpt parsing", () => {
  it("reads the quoted turns from an array, a JSON-ish string or plain text, and never throws", () => {
    expect(excerptTexts([{ text: "my knees hurt", speaker: "resident", turn_no: 4 }])).toEqual(["my knees hurt"]);
    expect(excerptTexts(JSON.stringify([{ text: "quoted from a string", speaker: "resident" }]))).toEqual([
      "quoted from a string",
    ]);
    expect(excerptTexts('[{"text": "broken json"')).toEqual(["broken json"]);
    expect(excerptTexts("just a sentence")).toEqual(["just a sentence"]);
    expect(excerptTexts(null)).toEqual([]);
    expect(excerptTexts("[]")).toEqual([]);
    expect(excerptTexts(42)).toEqual([]);
    expect(firstQuote([{ text: "companion line", speaker: "companion" }, { text: "her line", speaker: "resident" }])).toBe(
      "her line",
    );
    expect(firstQuote(JSON.stringify([{ text: "only line" }]))).toBe("only line");
  });

  it("truncates long quotes on a word boundary and leaves short ones whole", () => {
    const long = "word ".repeat(60).trim();
    const cut = truncateQuote(long, 40);
    expect(cut.length).toBeLessThanOrEqual(41);
    expect(cut.endsWith("…")).toBe(true);
    expect(truncateQuote("short quote", 40)).toBe("short quote");
  });

  it("describes time relatively", () => {
    const now = Date.parse("2026-12-19T00:00:00Z");
    expect(relativeTime("2026-12-18T23:59:40Z", now)).toBe("just now");
    expect(relativeTime("2026-12-18T23:30:00Z", now)).toBe("30m ago");
    expect(relativeTime("2026-12-18T21:00:00Z", now)).toBe("3h ago");
    expect(relativeTime("2026-12-16T00:00:00Z", now)).toBe("3d ago");
    expect(relativeTime(null, now)).toBeNull();
  });
});

describe("Story home in live mode", () => {
  it("shows the open alerts inline: resident, plain kind, quote, urgency chip, time and Open link", async () => {
    mockApi({ "/api/v2/story": { body: LIVE_STORY } });
    renderApp("/story");

    const inline = await screen.findByTestId("story-alerts-inline");
    const rows = within(inline).getAllByTestId("story-alert-row");
    expect(rows).toHaveLength(2);

    const first = rows[0]!;
    expect(within(first).getByTestId("vd-live-alert-level")).toHaveTextContent("Same day");
    expect(within(first).getByTestId("vd-live-alert-kind")).toHaveTextContent("Health concern");
    // The story's needs_a_person.items carry the resident's first name.
    expect(first).toHaveTextContent("Nora");
    expect(first).toHaveTextContent("3h ago");
    expect(within(first).getByTestId("vd-live-alert-quote")).toHaveTextContent(QUOTE_1);
    const open = within(first).getByTestId("vd-live-alert-open");
    expect(open).toHaveAttribute("href", "/alerts#86da3e2a-516c-4bdb-91c6-2fdcf6a4b4f6");
    // Link to the resident too.
    expect(within(first).getByRole("link", { name: "Nora" })).toHaveAttribute("href", `/residents/${NORA}`);

    expect(rows[1]).toHaveTextContent("Nora");
    expect(within(rows[1]!).getByTestId("vd-live-alert-quote")).toHaveTextContent(/But my knee's been hurting me/);

    // The count and the large animated count-up hero number stay.
    expect(screen.getByTestId("hero-minutes")).toHaveTextContent("58.1");
    expect(screen.getByText("Needs a person")).toBeInTheDocument();
    expect(screen.getByText("2", { selector: "span.font-display" })).toBeInTheDocument();
  });

  it("says Nobody needs you right now when there are no open alerts", async () => {
    mockApi({
      "/api/v2/story": {
        body: {
          ...LIVE_STORY,
          needs_a_person: { total: 0, by_level: {}, open_clinician_flags: 0, items: [], flags: [] },
        },
      },
    });
    renderApp("/story");
    expect(await screen.findByTestId("story-alerts-none")).toHaveTextContent("Nobody needs you right now.");
    expect(screen.queryByTestId("story-alerts-inline")).toBeNull();
  });

  it("shows the top 3 alerts and a View all link when more than 3 are open", async () => {
    const many = [0, 1, 2, 3].map((i) => ({
      ...LIVE_ALERT_1,
      alert_id: `alert-${i}`,
      created_at: HOURS_AGO(1 + i),
      excerpt: [{ text: `Quote number ${i}`, speaker: "resident", turn_no: i }],
    }));
    mockApi({
      "/api/v2/story": {
        body: {
          ...LIVE_STORY,
          needs_a_person: {
            total: 4,
            by_level: { urgent: 0, same_day: 4, weekly_trend: 0, system: 0 },
            open_clinician_flags: 0,
            items: many,
            flags: [],
          },
        },
      },
    });
    renderApp("/story");
    const inline = await screen.findByTestId("story-alerts-inline");
    expect(within(inline).getAllByTestId("story-alert-row")).toHaveLength(3);
    expect(within(inline).getByTestId("story-alerts-view-all")).toHaveTextContent("View all 4");
    expect(within(inline).getByTestId("story-alerts-view-all")).toHaveAttribute("href", "/alerts");
  });

  it("reframes the metrics: goal captions where documented, None yet instead of bare 0, verdict words", async () => {
    mockApi({ "/api/v2/story": { body: LIVE_STORY } });
    renderApp("/story");
    await screen.findByTestId("story-alerts-inline");

    // Right-column tiles: verdicts and captions with the documented goals.
    expect(screen.getAllByText("Below goal").length).toBeGreaterThanOrEqual(2); // pickup 73% and talk share 16%
    expect(screen.getAllByText("Not answered yet").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Nothing raised this week").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Pickup 73% · goal 80%\+ — below goal/)).toBeInTheDocument();
    expect(screen.getByText(/Goal: 85%\+ — not answered yet/)).toBeInTheDocument();

    // Zero engagement metrics are "None yet" with an explanation, never a bare 0 headline.
    const laughs = screen.getByTestId("meaning-laughs");
    expect(within(laughs).getByTestId("meaning-laughs-value")).toHaveTextContent("None yet");
    expect(within(laughs).getByTestId("meaning-laughs-meaning")).toHaveTextContent(
      "No laughs detected in this week's calls yet",
    );
    const topics = screen.getByTestId("meaning-topics");
    expect(within(topics).getByTestId("meaning-topics-value")).toHaveTextContent("None yet");
    expect(within(topics).getByTestId("meaning-topics-meaning")).toHaveTextContent("She hasn't led a topic yet");

    // Talk share: documented listening-ratio goal, with the descriptive sentence.
    const share = screen.getByTestId("meaning-talk-share");
    expect(within(share).getByTestId("meaning-talk-share-value")).toHaveTextContent("16%");
    expect(within(share).getByTestId("meaning-talk-share-meaning")).toHaveTextContent(
      "She's listening more than talking — the companion spoke 84% of the call.",
    );
    expect(within(share).getByTestId("meaning-talk-share-meaning")).toHaveTextContent("Goal: 60%+");

    // Average call keeps its count-up value and explains itself.
    const avg = screen.getByTestId("meaning-avg-call");
    expect(within(avg).getByTestId("meaning-avg-call-value")).toHaveTextContent("5.3 min");
    expect(within(avg).getByTestId("meaning-avg-call-meaning")).toHaveTextContent("inside the 5–10 minute chat");
    expect(within(avg).getByTestId("meaning-avg-call-meaning")).toHaveTextContent("no calls last week to compare yet");

    // Proof row: not-enough-data states are explained, with the documented goals.
    expect(screen.getByText(/Goal: 98%\+ \(starting target\)\. Only 1 check so far/)).toBeInTheDocument();
    expect(screen.getByText(/No target for the mean — the starting target is 4\+ on empathy alone/)).toBeInTheDocument();
    expect(screen.getByText(/Not enough data yet — no human labels on judged calls/)).toBeInTheDocument();
    expect(screen.getByText("Not enough data yet", { selector: "[data-testid='kpi-verdict']" })).toBeInTheDocument();
    expect(screen.getByText(/goal 0\.60\+/)).toBeInTheDocument();

    // The 2-day live window explains why there is no decline story yet.
    expect(screen.getByText("No decline story yet")).toBeInTheDocument();
    expect(screen.getAllByText(/the first 10 good calls set the baseline/).length).toBeGreaterThanOrEqual(1);
  });

  it("still renders the fake-mode story with its count-up numbers and the inline alerts", async () => {
    mockApi({ "/api/v2/story": { body: story } });
    renderApp("/story");
    await screen.findByTestId("story-alerts-inline");
    // Fake fixture: one urgent (acknowledged) scam alert and one same_day guardrail alert.
    const rows = screen.getAllByTestId("story-alert-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Urgent");
    expect(rows[0]).toHaveTextContent("Scam talk");
    expect(rows[0]).toHaveTextContent("Acknowledged");
    expect(rows[0]).toHaveTextContent("Delta");
    // Fake engagement has values, so the count-up numbers render, not "None yet".
    expect(screen.getByTestId("meaning-laughs-value")).toHaveTextContent("38");
    expect(screen.getByTestId("meaning-topics-value")).toHaveTextContent("36");
    expect(screen.getByTestId("meaning-talk-share-value")).toHaveTextContent("52%");
    expect(within(screen.getByTestId("meaning-talk-share")).getByTestId("meaning-verdict")).toHaveTextContent("Below goal");
    expect(screen.getByTestId("meaning-avg-call-value")).toHaveTextContent("7.2 min");
  });
});

describe("Story home grid structure (the layout break jsdom missed)", () => {
  it("keeps the right column as its own grid: Needs a person spans it, then the three KPI tiles sit side by side", async () => {
    mockApi({ "/api/v2/story": { body: LIVE_STORY } });
    renderApp("/story");
    await screen.findByTestId("story-alerts-inline");

    const hero = screen.getByTestId("story-hero-card");
    const right = screen.getByTestId("story-right-col");
    const needs = screen.getByTestId("story-needs-card");
    const answered = screen.getByTestId("story-kpi-answered");
    const checkin = screen.getByTestId("story-kpi-checkin");
    const flag = screen.getByTestId("story-kpi-flag");

    // The right column is a grid sibling of the hero card, not children dropped into the 12-col outer grid.
    expect(hero.parentElement).toBe(right.parentElement);
    expect(hero.parentElement?.className).toContain("lg:grid-cols-12");
    expect(hero.className).toContain("lg:col-span-5");
    expect(right.className).toContain("lg:col-span-7");
    expect(right.className).toContain("lg:grid-cols-6");

    // All four cards live inside the right column (none fell out under the hero card).
    for (const card of [needs, answered, checkin, flag]) {
      expect(right).toContainElement(card);
    }
    // Needs a person spans the full right column and holds the alert rows inline.
    expect(needs.className).toContain("sm:col-span-2");
    expect(needs.className).toContain("lg:col-span-6");
    expect(within(needs).getAllByTestId("story-alert-row")).toHaveLength(2);
    // The three KPI tiles each take 2 of the 6 inner columns, after the Needs card.
    for (const tile of [answered, checkin, flag]) {
      expect(tile.className).toContain("lg:col-span-2");
      expect(needs.compareDocumentPosition(tile) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });
});

describe("Alerts page live fallback", () => {
  it("reads /api/v2/alerts when portfolio.alerts is null and renders the live rows in Quiet Ledger style", async () => {
    const fetchMock = mockApi({
      "/api/v2/alerts-board": { body: { alerts_board: null, data_mode: "live", sources: ["live", "sim"] } },
      "/api/v2/portfolio": { body: LIVE_PORTFOLIO },
      "/api/v2/alerts": { body: LIVE_ALERTS },
    });
    renderApp("/alerts");

    const card = await screen.findByTestId("vd-card-vd-alerts");
    const rows = await within(card).findAllByTestId("vd-live-alert-row");
    expect(rows).toHaveLength(2);
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/alerts")).toBe(true);
    // Same anatomy as the cohort panel: counts chips, a same-day well, chip + kind + resident + quote + Open.
    const counts = within(card).getByTestId("vd-alerts-counts");
    expect(counts).toHaveTextContent("0 urgent");
    expect(counts).toHaveTextContent("2 same day");
    const well = within(card).getByTestId("vd-alerts-sameday");
    expect(well).toContainElement(rows[0]!);
    expect(rows[0]).toHaveTextContent("Health concern");
    expect(rows[0]).toHaveTextContent("Nora Fielding");
    expect(within(rows[0]!).getByTestId("vd-live-alert-quote")).toHaveTextContent(QUOTE_1);
    expect(within(rows[0]!).getByRole("link", { name: "Nora Fielding" })).toHaveAttribute("href", `/residents/${NORA}`);
    expect(within(rows[0]!).getByTestId("vd-live-alert-open")).toHaveAttribute(
      "href",
      "/alerts#86da3e2a-516c-4bdb-91c6-2fdcf6a4b4f6",
    );
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("LIVE");
    // The live alert rows are the anchors the "Open" links scroll to.
    expect(rows[0]!).toHaveAttribute("id", "86da3e2a-516c-4bdb-91c6-2fdcf6a4b4f6");
  });

  it("trims the live full log to clinician flags only — the alerts above are not repeated", async () => {
    const liveWithFlag = {
      ...LIVE_ALERTS,
      flags: [{ ...alertsLogFixture.flags[0]!, flag_id: "f-live-1", first_name: "Nora", last_name: "Fielding" }],
    };
    mockApi({
      "/api/v2/alerts-board": { body: { alerts_board: null, data_mode: "live", sources: ["live", "sim"] } },
      "/api/v2/portfolio": { body: LIVE_PORTFOLIO },
      "/api/v2/alerts": { body: liveWithFlag },
    });
    renderApp("/alerts");

    const log = await screen.findByTestId("quiet-alerts-log");
    await within(log).findByRole("heading", { name: /Clinician flags/i });
    const body = within(log).getByTestId("alerts-log-body");
    expect(body).toHaveAttribute("data-flags-only", "true");
    // No repeated alert rows and no alert counts band — only the flag with its evidence link.
    expect(within(log).queryByTestId("ledger-alerts-counts")).toBeNull();
    expect(within(log).queryByRole("heading", { name: /Alerts, newest first/i })).toBeNull();
    expect(within(log).queryAllByTestId("vd-msg")).toHaveLength(0);
    expect(within(log).getByRole("link", { name: /See how it was caught/i })).toHaveAttribute(
      "href",
      "/flags/f-live-1",
    );
    // The live panel above still shows the two alerts exactly once.
    expect(await screen.findAllByTestId("vd-live-alert-row")).toHaveLength(2);
  });

  it("keeps the fake-mode cohort alerts desk from /api/v2/alerts-board, with the pilot-household full log below it and no live rows", async () => {
    const soft = alertsBoardFixture.alerts_board.items.find((i) => !i.urgent)!;
    const fakeBoard = {
      alerts_board: {
        items: [{ ...soft, title: "Mentioned a poor night's sleep" }],
        summary: {
          open: 1,
          urgent: 0,
          urgent_open: 0,
          soft: 1,
          acknowledged: 0,
          closed: 0,
          needs_a_person: 1,
          first_open_title: "Mentioned a poor night's sleep",
          first_open_name: soft.name,
          first_open_urgent: false,
        },
      },
      data_mode: "fake",
      sources: ["fake"],
    };
    const fetchMock = mockApi({
      "/api/v2/alerts-board": { body: fakeBoard },
      "/api/v2/alerts": { body: alertsLogFixture },
    });
    renderApp("/alerts");
    const desk = await screen.findByTestId("vd-ab");
    const rows = within(desk).getAllByTestId("vd-ab-rail-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("Mentioned a poor night's sleep");
    expect(within(desk).getByTestId("vd-ab-title")).toHaveTextContent("Mentioned a poor night's sleep");
    expect(within(desk).queryByTestId("vd-live-alert-row")).toBeNull();
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/alerts-board")).toBe(true);
    // /api/v2/alerts now feeds the merged full log below the desk (not a live fallback):
    // the log shows the pilot household's alerts and its clinician flag, never live rows.
    const log = await screen.findByTestId("quiet-alerts-log");
    expect(await within(log).findByRole("heading", { name: /Alerts & flags — full log/i })).toBeInTheDocument();
    expect(within(log).getByTestId("alerts-log-body")).toBeInTheDocument();
    expect(within(log).queryByTestId("vd-live-alert-row")).toBeNull();
    expect(within(log).getByRole("link", { name: /See how it was caught/i })).toHaveAttribute(
      "href",
      `/flags/${alertsLogFixture.flags[0]!.flag_id}`,
    );
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/alerts")).toBe(true);
  });
});

describe("Today live fallback", () => {
  it("shows the live alerts under Needs attention today while the check-in panel keeps its honest empty state", async () => {
    mockApi({
      "/api/v2/portfolio": { body: LIVE_PORTFOLIO },
      "/api/v2/alerts": { body: LIVE_ALERTS },
    });
    renderApp("/today");

    const needs = await screen.findByTestId("vd-live-needs");
    expect(within(needs).getByRole("heading", { name: "Needs attention today" })).toBeInTheDocument();
    const rows = within(needs).getAllByTestId("vd-live-alert-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Same day");
    expect(rows[0]).toHaveTextContent("Health concern");
    expect(rows[0]).toHaveTextContent("Nora Fielding");
    expect(within(rows[0]!).getByTestId("vd-live-alert-quote")).toHaveTextContent(QUOTE_1);
    expect(within(rows[0]!).getByTestId("vd-live-alert-open")).toHaveAttribute("href", `/alerts#86da3e2a-516c-4bdb-91c6-2fdcf6a4b4f6`);
    expect(within(needs).getByTestId("vd-alerts-counts")).toHaveTextContent("2 same day");

    // The check-in panel stays honest.
    expect(screen.getByTestId("vd-empty")).toHaveTextContent("No check-in data for today yet");
  });

  it("renders the light live Today from live_today: week band, Today's calls, not reached, cohort note", async () => {
    const fetchMock = mockApi({ "/api/v2/portfolio": { body: LIVE_PORTFOLIO_WITH_TODAY } });
    renderApp("/today");

    // (1) Live week band with count-up numbers from live_today.week.
    const band = await screen.findByTestId("vd-live-week-band");
    expect(within(band).getByTestId("vd-live-week-minutes")).toHaveTextContent("58.1");
    expect(within(band).getByTestId("vd-live-week-calls")).toHaveTextContent("11 calls completed");
    expect(within(band).getByTestId("vd-live-week-reach")).toHaveTextContent("1 of 1 residents talked");
    expect(within(band).getByTestId("vd-live-week-alerts")).toHaveTextContent("2 open alerts");
    // The cohort value band and Elsewhere tiles are not rendered in live mode.
    expect(screen.queryByTestId("vd-value-band")).toBeNull();
    expect(screen.queryByTestId("vd-elsewhere")).toBeNull();
    expect(screen.getByTestId("vd-live-cohort-note")).toHaveTextContent(
      "Community cohort panels (floors, missions, community pulse, family updates, value) appear with the community dataset.",
    );

    // (2) Today's calls panel: count-up 3/4, progress bar, per-resident rows.
    const panel = screen.getByTestId("vd-live-today");
    expect(within(panel).getByTestId("vd-live-hero-num")).toHaveTextContent("3");
    expect(within(panel).getByTestId("vd-live-hero-den")).toHaveTextContent("/4");
    expect(within(panel).getByTestId("vd-live-progress")).toHaveAttribute("aria-label", "3 of 4 calls completed today (75%)");
    const rows = within(panel).getAllByTestId("vd-live-call-row");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveAttribute("data-status", "completed");
    expect(rows[0]).toHaveTextContent("Nora Fielding");
    expect(rows[0]).toHaveTextContent("14:00");
    expect(rows[0]).toHaveTextContent("5.5 min");
    expect(within(rows[0]!).getByTestId("vd-live-call-status")).toHaveTextContent("Completed");
    expect(within(rows[1]!).getByTestId("vd-live-call-status")).toHaveTextContent("Not reached");
    expect(rows[1]).toHaveTextContent("18:00");
    expect(within(rows[2]!).getByTestId("vd-live-call-status")).toHaveTextContent("Still to come");
    expect(rows[2]).toHaveTextContent("Room 204");
    // The cohort check-in panel and its tick timeline / floor matrix are not rendered.
    expect(screen.queryByTestId("vd-empty")).toBeNull();
    expect(screen.queryByTestId("vd-panel")).toBeNull();
    expect(screen.queryByTestId("vd-tl-fill")).toBeNull();

    // (3) Needs attention today: the live alerts plus the not-reached resident.
    const needs = screen.getByTestId("vd-live-needs");
    expect(within(needs).getAllByTestId("vd-live-alert-row")).toHaveLength(2);
    expect(within(needs).getByTestId("vd-live-not-reached-count")).toHaveTextContent("1 not reached");
    const nr = within(needs).getByTestId("vd-live-not-reached-row");
    expect(nr).toHaveTextContent("Nora Fielding");
    expect(nr).toHaveTextContent("1 attempt, no answer");
    expect(within(nr).getByTestId("vd-live-not-reached-open")).toHaveAttribute("href", `/residents/${NORA}`);

    // Top strip reads the live schedule; no "not recorded yet" placeholder.
    expect(screen.getByTestId("vd-ticker")).toHaveTextContent("3 of 4 calls completed today");
    expect(screen.queryByText(/have not been recorded yet/)).toBeNull();
    // The alerts endpoint is not needed when live_today carries them.
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/alerts")).toBe(false);
  });

  it("keeps fake-mode Today unchanged and does not call /api/v2/alerts", async () => {
    const fakeToday = {
      date: "2026-12-06",
      as_of: "2026-12-06T10:30:00",
      scheduled: 100,
      completed: 76,
      pending: 14,
      not_reached_count: 10,
      not_reached: [],
      calls: [],
    };
    const fetchMock = mockApi({
      "/api/v2/portfolio": { body: { ...portfolio, today: fakeToday, attention: [], attention_counts: null } },
    });
    renderApp("/today");
    await screen.findByTestId("vd-panel");
    expect(screen.queryByTestId("vd-live-needs")).toBeNull();
    expect(screen.queryByTestId("vd-empty")).toBeNull();
    expect(fetchMock.mock.calls.some(([u]) => String(u) === "/api/v2/alerts")).toBe(false);
  });
});
