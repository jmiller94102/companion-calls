import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DEMO_STEPS,
  DEMO_TOTAL,
  NO_LIVE_TARGETS,
  demoIds,
  demoStepView,
  isLiveMode,
  parseDemoStep,
  pickLivePerson,
  resolveLiveTargets,
  transcriptCandidates,
} from "@/lib/demo";
import analytics from "./fixtures/analytics.json";
import evidence from "./fixtures/evidence.json";
import portfolio from "./fixtures/portfolio.json";
import sidney from "./fixtures/portfolio-resident-sidney.json";
import residentAlpha from "./fixtures/resident-alpha.json";
import residents from "./fixtures/residents.json";
import story from "./fixtures/story.json";
import { mockApi, renderApp } from "./helpers";

const ALPHA = "fa4e0001-0000-0000-0000-00000000a001";
const FLAG = "fa4e0001-0000-0000-0000-00000000f101";
const SIDNEY = "fa4e0001-0000-0000-0000-b06000000000";

// The community portfolio with one person on "Needs attention today" (step 3's target).
const WITH_ATTENTION = {
  ...portfolio,
  attention: [
    {
      resident_id: SIDNEY,
      name: "Sidney Cohort",
      room: "M-332",
      floor: 3,
      floor_label: "Maple Hall",
      pill: "memory_slip",
      pill_label: "Memory slip",
      detail: "Companion called her daughter by the wrong name; she corrected it on the call.",
      urgent: false,
      suggested_action: "check_in",
    },
  ],
};

const ROUTES = {
  "/api/v2/portfolio": { body: WITH_ATTENTION },
  "/api/v2/story": { body: story },
  [`/api/v2/portfolio/${SIDNEY}`]: { body: sidney },
  [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha },
  [`/api/v2/flags/${FLAG}/evidence`]: { body: evidence },
  "/api/v2/residents": { body: residents },
  "/api/v2/analytics": { body: analytics },
};

const LIVE_STORY = { data_mode: "live", sources: ["live"], story_card: null, needs_a_person: null };
// Live households: Alpha is the person with the most open alerts and the first with answered calls.
const LIVE_RESIDENTS = {
  ...residents,
  residents: residents.residents.map((r) => ({ ...r, open_alerts: r.resident_id === ALPHA ? 2 : 0 })),
};
// A live pilot where nothing has been called or raised yet.
const EMPTY_LIVE_RESIDENTS = {
  ...residents,
  residents: residents.residents.map((r) => ({ ...r, open_alerts: 0, calls_answered: 0, calls_total: 0 })),
};
const LIVE_PORTFOLIO = {
  ...portfolio,
  data_mode: "live",
  attention: [],
  today: null,
  summary: null,
  cohort: { present: false, version: "x", residents: 0, note: "" },
};

function segments() {
  return screen.getByTestId("guided-demo").querySelectorAll(".vd-demo-seg");
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Guided demo — the seven-step visitor journey", () => {
  it("is seven steps and parses ?demo=1..7 only", () => {
    expect(DEMO_TOTAL).toBe(7);
    expect(DEMO_STEPS.map((s) => s.n)).toEqual([1, 2, 3, 4, 5, 6, 7]);
    for (let n = 1; n <= 7; n += 1) expect(parseDemoStep(String(n))).toBe(n);
    expect(parseDemoStep("0")).toBeNull();
    expect(parseDemoStep("8")).toBeNull();
    expect(parseDemoStep("abc")).toBeNull();
    expect(parseDemoStep(null)).toBeNull();
  });

  it("builds every path from the ids, with a fallback for each when an id is missing", () => {
    const ids = { healthyResidentId: ALPHA, flagId: FLAG, attentionResidentId: SIDNEY };
    expect(DEMO_STEPS.map((s) => s.path(ids))).toEqual([
      "/today?demo=1",
      "/alerts?demo=2",
      `/everyone/${SIDNEY}?demo=3`,
      `/residents/${ALPHA}?demo=4&open=transcript`,
      `/flags/${FLAG}?demo=5`,
      "/value?demo=6",
      "/analytics?demo=7#agreement",
    ]);
    const none = { healthyResidentId: null, flagId: null, attentionResidentId: null };
    expect(DEMO_STEPS.map((s) => s.path(none))).toEqual([
      "/today?demo=1",
      "/alerts?demo=2",
      "/everyone?demo=3",
      "/residents?demo=4",
      "/alerts?demo=5",
      "/value?demo=6",
      "/analytics?demo=7#agreement",
    ]);
  });

  it("resolves ids from story and portfolio, falling back to today's not-reached list, and tolerates nulls", () => {
    expect(demoIds(story as never, WITH_ATTENTION as never)).toEqual({
      healthyResidentId: ALPHA,
      flagId: FLAG,
      attentionResidentId: SIDNEY,
    });
    const onlyNotReached = {
      ...portfolio,
      attention: [],
      today: { not_reached: [{ resident_id: "r-nr-1" }] },
    };
    expect(demoIds(null, onlyNotReached as never).attentionResidentId).toBe("r-nr-1");
    expect(demoIds(null, null)).toEqual({ healthyResidentId: null, flagId: null, attentionResidentId: null });
    expect(demoIds({ data_mode: "live" } as never, { data_mode: "live" } as never)).toEqual({
      healthyResidentId: null,
      flagId: null,
      attentionResidentId: null,
    });
  });

  it("walks all seven steps from Today with Next and can be exited", async () => {
    mockApi(ROUTES);
    renderApp("/today?demo=1");

    expect(await screen.findByText("Guided demo · Step 1 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "The morning picture" })).toBeInTheDocument();
    expect(segments()).toHaveLength(7);
    // The overlay sits on the real product home.
    expect(screen.getByTestId("variant-d")).toBeInTheDocument();

    // 2 — alerts
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 2 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "What the companion raises" })).toBeInTheDocument();

    // 3 — one person, and why (the first resident on Needs attention today)
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 3 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "One person, and why" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Sidney Cohort" })).toBeInTheDocument();

    // 4 — a call, in her words (transcript opens on the healthy resident's page)
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 4 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "A call, in her words" })).toBeInTheDocument();
    expect(await screen.findByText(residentAlpha.transcript.turns[0].text)).toBeInTheDocument();

    // 5 — the decline, caught early (flag evidence)
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 5 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "The decline, caught early" })).toBeInTheDocument();

    // 6 — what it is worth
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 6 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "What it is worth" })).toBeInTheDocument();

    // 7 — the receipts (last step: Finish, no Next)
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 7 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "The receipts" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Next/i })).not.toBeInTheDocument();
    expect(segments()).toHaveLength(7);

    fireEvent.click(screen.getByRole("button", { name: /Exit demo/i }));
    await waitFor(() => expect(screen.queryByTestId("guided-demo")).not.toBeInTheDocument());
  });

  it("starts on Today from the nav button and from /?demo=1", async () => {
    mockApi(ROUTES);
    renderApp("/today");
    fireEvent.click(await screen.findByRole("button", { name: "Start the guided demo" }));
    expect(await screen.findByText("Guided demo · Step 1 of 7")).toBeInTheDocument();
    expect(screen.getByTestId("variant-d")).toBeInTheDocument();
  });

  it("live mode: steps 3 and 4 open the real household and the real saved call", async () => {
    mockApi({
      ...ROUTES,
      "/api/v2/portfolio": { body: LIVE_PORTFOLIO },
      "/api/v2/story": { body: LIVE_STORY },
      "/api/v2/residents": { body: LIVE_RESIDENTS },
      [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha },
    });
    renderApp("/alerts?demo=2");
    expect(await screen.findByText("Guided demo · Step 2 of 7")).toBeInTheDocument();

    // Step 3 — the person the companion raised the most alerts about (not the demo cohort).
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 3 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "One person, and why" })).toBeInTheDocument();
    expect(await screen.findByText(/open the person the companion has raised the most alerts about/i)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Alpha" })).toBeInTheDocument();

    // Step 4 — the real saved call, its transcript open, and copy that says so.
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 4 of 7")).toBeInTheDocument();
    expect(screen.getByText(/In this live pilot this is a real saved call/i)).toBeInTheDocument();
    expect(await screen.findByText(residentAlpha.transcript.turns[0].text)).toBeInTheDocument();

    // Step 5 — no flag yet in live: the alert list, with copy that says so.
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 5 of 7")).toBeInTheDocument();
    expect(screen.getByText(/No clinician flag has been raised in this live pilot yet/i)).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Alerts" })).toBeInTheDocument();
  });

  it("live mode with nothing recorded yet says so plainly and falls back to the pilot household", async () => {
    mockApi({
      ...ROUTES,
      "/api/v2/portfolio": { body: LIVE_PORTFOLIO },
      "/api/v2/story": { body: LIVE_STORY },
      "/api/v2/residents": { body: EMPTY_LIVE_RESIDENTS },
    });
    renderApp("/today?demo=1");
    expect(await screen.findByText("Guided demo · Step 1 of 7")).toBeInTheDocument();
    expect(screen.getByText(/today's calls so far, minutes in conversation this week/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 2 of 7")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 3 of 7")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /The pilot household: four residents, sixty days/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 4 of 7")).toBeInTheDocument();
    expect(screen.getByText(/No saved call transcript yet in this live pilot/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 5 of 7")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Alerts" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 6 of 7")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Next/i }));
    expect(await screen.findByText("Guided demo · Step 7 of 7")).toBeInTheDocument();
    expect((await screen.findAllByRole("heading", { name: /The deep dive/i })).length).toBeGreaterThan(0);
  });

  it("dismisses with Escape and is URL-addressable at a later step", async () => {
    mockApi(ROUTES);
    renderApp(`/flags/${FLAG}?demo=5`);
    expect(await screen.findByText("Guided demo · Step 5 of 7")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "The decline, caught early" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("guided-demo")).not.toBeInTheDocument());
  });

  it("ignores ?demo=8 and shows no overlay without ?demo", async () => {
    mockApi(ROUTES);
    renderApp("/story?demo=8");
    await screen.findByRole("heading", { name: /A daily phone call she actually looks forward to/i });
    expect(screen.queryByTestId("guided-demo")).not.toBeInTheDocument();

    mockApi(ROUTES);
    renderApp("/story");
    await screen.findByRole("heading", { name: /A daily phone call she actually looks forward to/i });
    expect(screen.queryByTestId("guided-demo")).not.toBeInTheDocument();
  });
});

describe("Guided demo — live pilot targets", () => {
  it("reads the step copy and destination for the data mode", () => {
    const ids = { healthyResidentId: ALPHA, flagId: FLAG, attentionResidentId: SIDNEY };
    const fake = demoStepView(4, ids, false);
    expect(fake.path).toBe(`/residents/${ALPHA}?demo=4&open=transcript`);
    expect(fake.body).toMatch(/three of four passed/);
    const live = demoStepView(4, ids, true, { personId: "p1", transcriptResidentId: "r1", transcriptCallId: "c1" });
    expect(live.path).toBe("/residents/r1?demo=4&open=transcript&call_id=c1");
    expect(live.body).toMatch(/real saved call/);
    expect(demoStepView(3, ids, true, { personId: "p1", transcriptResidentId: null, transcriptCallId: null }).path).toBe(
      "/residents/p1?demo=3&open=alerts-heading",
    );
    expect(demoStepView(3, ids, true, NO_LIVE_TARGETS).path).toBe("/residents?demo=3");
    expect(demoStepView(4, ids, true, NO_LIVE_TARGETS).path).toBe("/residents?demo=4");
    expect(demoStepView(4, ids, true, NO_LIVE_TARGETS).body).toMatch(/No saved call transcript yet/);
    expect(demoStepView(1, ids, true).body).not.toMatch(/76 of 100/);
    expect(demoStepView(1, ids, false).body).toMatch(/76 of 100/);
  });

  it("picks the live person with the most open alerts, and orders transcript candidates by answered calls", () => {
    expect(isLiveMode(story as never)).toBe(false);
    expect(isLiveMode(LIVE_STORY as never)).toBe(true);
    expect(pickLivePerson(LIVE_RESIDENTS as never)).toBe(ALPHA);
    expect(pickLivePerson(EMPTY_LIVE_RESIDENTS as never)).toBeNull();
    expect(pickLivePerson(null)).toBeNull();
    expect(transcriptCandidates(LIVE_RESIDENTS as never)[0]).toBe(ALPHA);
    expect(transcriptCandidates(EMPTY_LIVE_RESIDENTS as never)).toEqual([]);
  });

  it("resolves live targets from the residents endpoints and tolerates failures", async () => {
    const fetchMock = mockApi({
      "/api/v2/residents": { body: LIVE_RESIDENTS },
      [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha },
    });
    await expect(resolveLiveTargets()).resolves.toEqual({
      personId: ALPHA,
      transcriptResidentId: ALPHA,
      transcriptCallId: residentAlpha.transcript.call_id,
    });
    expect(fetchMock).toHaveBeenCalled();
    mockApi({});
    await expect(resolveLiveTargets()).resolves.toEqual(NO_LIVE_TARGETS);
  });
});
