import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import alerts from "./fixtures/alerts.json";
import analytics from "./fixtures/analytics.json";
import evidence from "./fixtures/evidence.json";
import residentAlpha from "./fixtures/resident-alpha.json";
import residentCharlie from "./fixtures/resident-charlie.json";
import residents from "./fixtures/residents.json";
import { mockApi, renderApp } from "./helpers";

const CHARLIE = "fa4e0001-0000-0000-0000-00000000a003";
const ALPHA = "fa4e0001-0000-0000-0000-00000000a001";
const FLAG = "fa4e0001-0000-0000-0000-00000000f101";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Residents", () => {
  it("lists the four residents with links and a 7-day rhythm strip", async () => {
    mockApi({
      "/api/v2/residents": { body: residents },
      [`/api/v2/residents/${CHARLIE}`]: { body: residentCharlie },
      [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha },
    });
    renderApp("/residents");
    expect(await screen.findByRole("heading", { name: /The pilot household: four residents, sixty days/i })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Open Charlie Sample Resident" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Charlie Sample Resident" })).toHaveAttribute("href", `/residents/${CHARLIE}`);
    expect(screen.getByRole("link", { name: "Open Alpha Sample Resident" })).toBeInTheDocument();
    expect(screen.getAllByText("Last 7 days · call rhythm").length).toBe(4);
    await waitFor(() => expect(screen.getAllByRole("img", { name: /Last 7 days:/ }).length).toBeGreaterThanOrEqual(1));
  });

  it("shows deltas first, a 14-day conversation rhythm, and a collapsed transcript that opens on click", async () => {
    mockApi({ [`/api/v2/residents/${CHARLIE}`]: { body: residentCharlie } });
    renderApp(`/residents/${CHARLIE}`);

    expect(await screen.findByRole("heading", { name: "Charlie" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Against her own baseline, first/i })).toBeInTheDocument();
    // Four of the five tracked metrics moved (moved flag from the API, not invented).
    expect(screen.getAllByText("Moved")).toHaveLength(4);
    expect(screen.getAllByText("Within band")).toHaveLength(1);

    // Conversation rhythm — last 14 days replaces a bubble strip.
    expect(screen.getByRole("heading", { name: /A call a day, on a clock/i })).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: /Flagged: raised an alert/ }).length).toBe(1);
    expect(screen.getByText(/Missed — no answered call/)).toBeInTheDocument();

    // Transcript is collapsed until requested.
    const firstLine = residentCharlie.transcript.turns[0].text;
    expect(screen.queryByText(firstLine)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Transcript — replay a call/i }));
    await waitFor(() => expect(screen.getByText(firstLine)).toBeInTheDocument());
  });

  it("opens the transcript automatically when ?open=transcript is in the URL (guided demo step 2)", async () => {
    mockApi({ [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha } });
    renderApp(`/residents/${ALPHA}?open=transcript&demo=2`);
    expect(await screen.findByText(residentAlpha.transcript.turns[0].text)).toBeInTheDocument();
  });

  it("uses the shared resident template: header grammar, a status card first, and a Next row", async () => {
    mockApi({ [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha } });
    renderApp(`/residents/${ALPHA}`);
    await screen.findByRole("heading", { level: 1, name: "Alpha" });
    const page = screen.getByTestId("ledger-resident-page");
    expect(within(page).getByText("Resident · pilot household · 60 days")).toBeInTheDocument();
    expect(within(page).getByTestId("vd-back")).toHaveAttribute("href", "/residents");
    const status = within(page).getByTestId("resident-status-card");
    expect(status).toHaveTextContent(/Every tracked metric stayed inside her band last week/i);
    const next = within(page).getByTestId("resident-next-row");
    expect(within(next).getByRole("link", { name: "Back to Pilot household" })).toHaveAttribute("href", "/residents");
    expect(within(next).getByRole("link", { name: "Today" })).toHaveAttribute("href", "/today");
    expect(within(next).getByRole("link", { name: "Alerts" })).toHaveAttribute("href", "/alerts");
    expect(within(next).getByRole("link", { name: "Analytics deep dive" })).toHaveAttribute("href", "/analytics");
    expect(within(next).getByRole("link", { name: /Edit actions in the existing app/i })).toHaveAttribute("href", `/residents/${ALPHA}`);
  });

  it("opens memory checks when ?open=memory is in the URL", async () => {
    mockApi({ [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha } });
    renderApp(`/residents/${ALPHA}?open=memory`);
    // The memory table is inside a collapsed panel until asked for; the deep link opens it.
    expect(await screen.findByText("What the companion recalled")).toBeInTheDocument();
    expect(screen.getAllByText(new RegExp(residentAlpha.memory_checks[0].claim)).length).toBeGreaterThanOrEqual(1);
  });

  it("asks the API for the ?call_id call and opens its transcript (guided demo step 4)", async () => {
    const call = residentAlpha.judge_scores[1].call_id;
    const fn = mockApi({ [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha } });
    renderApp(`/residents/${ALPHA}?open=transcript&call_id=${call}`);
    expect(await screen.findByText(residentAlpha.transcript.turns[0].text)).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).includes(`call_id=${call}`))).toBe(true);
    expect(screen.getByLabelText("Call")).toBeInTheDocument();
  });

  it("scrolls to the alerts section when ?open=alerts is in the URL", async () => {
    mockApi({ [`/api/v2/residents/${CHARLIE}`]: { body: residentCharlie } });
    const scroll = Element.prototype.scrollIntoView as unknown as ReturnType<typeof vi.fn>;
    scroll.mockClear();
    renderApp(`/residents/${CHARLIE}?open=alerts`);
    await screen.findByRole("heading", { level: 1, name: "Charlie" });
    await waitFor(() => expect(scroll).toHaveBeenCalled());
    expect(document.getElementById("alerts-heading")).not.toBeNull();
    expect(screen.getByRole("heading", { name: /Alerts and flags on this account/i })).toBeInTheDocument();
  });

  it("shows a not-found error state for an unknown resident", async () => {
    mockApi({
      "/api/v2/residents/fa4e0001-0000-0000-0000-00000000ffff": {
        status: 404,
        body: { error: "not_found", detail: "There is no such record in this data mode.", data_mode: "fake", sources: ["fake"] },
      },
    });
    renderApp("/residents/fa4e0001-0000-0000-0000-00000000ffff");
    expect(await screen.findByText("Resident not found")).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });
});

describe("Flag evidence", () => {
  it("recomputes the flag, charts each metric against its band, and shows her words", async () => {
    mockApi({ [`/api/v2/flags/${FLAG}/evidence`]: { body: evidence } });
    renderApp(`/flags/${FLAG}`);
    expect(await screen.findByRole("heading", { name: /How it was caught/i })).toBeInTheDocument();
    expect(screen.getByText("The rule raises this flag again.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Five metrics\. 4 crossed\. 1 did not\./i })).toBeInTheDocument();
    // Long pauses: 7.0 vs baseline 3.0, crossing two weeks in a row.
    expect(screen.getByText("Long pauses (over 2 s)")).toBeInTheDocument();
    expect(screen.getAllByText(/Past the band · 2 weeks in a row/).length).toBe(2);
    expect(screen.getAllByText(/Past the band · 1 weeks in a row/).length).toBe(2);
    expect(screen.getByText("Within band")).toBeInTheDocument();
    expect(screen.getAllByText(/Research prototype, not a diagnosis/).length).toBeGreaterThan(0);
  });

  it("says plainly when the stored flag is not what the rule computes from the stored calls", async () => {
    const inconsistent = {
      ...evidence,
      recomputed: {
        ...evidence.recomputed,
        weeks_sustained: 0,
        first_sustained_week_start: null,
        metrics_moved_last_week: {},
        rule_would_raise: false,
        matches_flag_record: false,
      },
      evidence: evidence.evidence.map((e) => ({
        ...e,
        now: { ...e.now, crosses: false, weeks_past_band_in_a_row: 0 },
      })),
    };
    mockApi({ [`/api/v2/flags/${FLAG}/evidence`]: { body: inconsistent } });
    renderApp(`/flags/${FLAG}`);
    expect(await screen.findByText("The rule does not raise this flag from the stored calls.")).toBeInTheDocument();
    expect(
      screen.getByText(/The flag recorded its own numbers when it was raised; on the calls stored here the rule does not raise it again/),
    ).toBeInTheDocument();
    // It does not claim evidence it does not have.
    expect(screen.queryByText(/This evidence is from the pilot household's 60-day story/)).not.toBeInTheDocument();
    expect(screen.queryByText("The rule raises this flag again.")).not.toBeInTheDocument();
  });
});

describe("Alerts & flags", () => {
  it("the full log sits inside /alerts below the desk, with a link to the flag evidence", async () => {
    mockApi({
      "/api/v2/alerts-board": { body: { alerts_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/alerts": { body: alerts },
    });
    renderApp("/alerts");
    expect(await screen.findByRole("heading", { name: /Alerts & flags — full log/i })).toBeInTheDocument();
    // The log body loads from /api/v2/alerts after the heading renders.
    expect((await screen.findAllByText(/Scam talk/)).length).toBeGreaterThan(0);
    const link = await screen.findByRole("link", { name: /See how it was caught/i });
    expect(link).toHaveAttribute("href", `/flags/${FLAG}`);
  });
});

describe("Analytics", () => {
  it("renders latency, judge distribution, guardrails, agreement and the deferred cost note", async () => {
    mockApi({ "/api/v2/analytics": { body: analytics } });
    renderApp("/analytics");
    expect(await screen.findByRole("heading", { name: /The deep dive/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /An independent judge, checked against people/i })).toBeInTheDocument();
    expect(screen.getByText("Meets target")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Fast enough to feel like a conversation/i })).toBeInTheDocument();
    expect(screen.getByText("Deferred — not built")).toBeInTheDocument();
    expect(screen.getAllByText("— not yet computed").length).toBeGreaterThanOrEqual(2);
  });
});
