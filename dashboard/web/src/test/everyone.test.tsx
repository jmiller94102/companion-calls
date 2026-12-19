import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import portfolio from "./fixtures/portfolio.json";
import albert from "./fixtures/portfolio-resident-albert.json";
import sidney from "./fixtures/portfolio-resident-sidney.json";
import { mockApi, renderApp } from "./helpers";

const SIDNEY = "fa4e0001-0000-0000-0000-b06000000000";
const ALBERT = "fa4e0001-0000-0000-0000-b01800000000";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Everyone — the 100-resident All Residents view", () => {
  it("shows the value panel, the split donut, ranked exceptions and celebrations without listing 100 rows", async () => {
    mockApi({ "/api/v2/portfolio": { body: portfolio } });
    renderApp("/everyone");

    expect(await screen.findByRole("heading", { name: /One hundred residents, one glance/i })).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");

    // Value panel: minutes this week, picked-up count, the value story sentence.
    expect(screen.getByText("4,175")).toBeInTheDocument();
    expect(screen.getByText("96 of 100")).toBeInTheDocument();
    expect(screen.getByText(/96 of 100 residents talked with their companion this week/)).toBeInTheDocument();

    // Split donut legend with counts and plain-language rules.
    expect(screen.getAllByText("Thriving").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("40").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Needs a look").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("17").length).toBeGreaterThanOrEqual(1);

    // Ranked exceptions capped at 8, with severity chips and action banners.
    const look = document.getElementById("look-here")!;
    expect(look.querySelectorAll("ol > li").length).toBe(8);
    expect(screen.getAllByRole("link", { name: /Sidney Cohort/ })[0]).toHaveAttribute("href", `/everyone/${SIDNEY}`);
    expect(screen.getByRole("link", { name: /Acknowledge the alert and fix the memory note/ })).toHaveAttribute("href", `/everyone/${SIDNEY}`);
    expect(screen.getAllByText(/High/).length).toBe(4);

    // Celebrations carry a quote.
    expect(screen.getByText(/I told my granddaughter I've started a memoir/)).toBeInTheDocument();

    // Default view never lists the directory rows.
    expect(screen.queryByText("Alma Cohort")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Show all 100 residents/i })).toBeInTheDocument();
  });

  it("switches the donut to the Wellbeing check-in split", async () => {
    mockApi({ "/api/v2/portfolio": { body: portfolio } });
    renderApp("/everyone");
    fireEvent.click(await screen.findByRole("button", { name: "Wellbeing" }));
    expect(screen.getByText("No check-in this week")).toBeInTheDocument();
    expect(screen.getByText("59")).toBeInTheDocument();
  });

  it("opens the directory, filters by band and searches by name", async () => {
    mockApi({ "/api/v2/portfolio": { body: portfolio } });
    renderApp("/everyone");
    await screen.findByRole("heading", { name: /One hundred residents, one glance/i });

    fireEvent.click(screen.getByRole("button", { name: /Needs a look 17/ }));
    await waitFor(() => expect(screen.getByText(/Showing 17 of 100 residents/)).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: /^All 100$/ }));
    const search = screen.getByRole("searchbox", { name: /Search residents/i });
    fireEvent.change(search, { target: { value: "Albert" } });
    await waitFor(() => expect(screen.getByText(/Showing 1 of 100 residents/)).toBeInTheDocument());
    expect(screen.getAllByRole("link", { name: "Albert Cohort" }).length).toBeGreaterThanOrEqual(1);
  });

  it("shows the cohort-not-loaded empty state", async () => {
    mockApi({
      "/api/v2/portfolio": {
        body: {
          ...portfolio,
          cohort: { present: false, note: "100-resident cohort overlay not loaded; run scripts/seed_cohort.py" },
          reason: "no cohort data in this data mode",
          week: null,
          last_week: null,
          summary: null,
          exceptions: [],
          exceptions_total: 0,
          exceptions_hidden: 0,
          celebrate: [],
          directory: [],
        },
      },
    });
    renderApp("/everyone");
    expect(await screen.findByText("The 100-resident cohort is not loaded")).toBeInTheDocument();
    expect(screen.getByText(/run scripts\/seed_cohort.py/)).toBeInTheDocument();
  });

  it("in live mode says plainly that the hundred-resident view is the demo cohort, with working links", async () => {
    mockApi({
      "/api/v2/portfolio": {
        body: {
          ...portfolio,
          data_mode: "live",
          cohort: { present: false, version: "seed-cohort100-v1", residents: 0, note: "100-resident cohort overlay not loaded; run scripts/seed_cohort.py" },
          reason: "no cohort data in this data mode",
          week: null,
          last_week: null,
          summary: null,
          exceptions: [],
          exceptions_total: 0,
          exceptions_hidden: 0,
          celebrate: [],
          directory: [],
        },
      },
    });
    renderApp("/everyone");
    expect(await screen.findByTestId("everyone-live-state")).toBeInTheDocument();
    expect(screen.getByText("The 100-resident community view is shown in the demo cohort")).toBeInTheDocument();
    expect(screen.getByText(/live pilot with real households/i)).toBeInTheDocument();
    // no developer wording on the director's page
    expect(screen.queryByText(/seed_cohort|API reason|not loaded/i)).not.toBeInTheDocument();
    const links = screen.getByTestId("everyone-live-links");
    expect(within(links).getByRole("link", { name: "Pilot household" })).toHaveAttribute("href", "/residents");
    expect(within(links).getByRole("link", { name: "The proof" })).toHaveAttribute("href", "/story");
    expect(within(links).getByRole("link", { name: "Alerts" })).toHaveAttribute("href", "/alerts");
    expect(screen.queryByRole("button", { name: /Needs a look/ })).not.toBeInTheDocument();
  });

  it("renders a cohort resident's week against last week, with the exception and its next step", async () => {
    mockApi({ [`/api/v2/portfolio/${SIDNEY}`]: { body: sidney } });
    renderApp(`/everyone/${SIDNEY}`);
    expect(await screen.findByRole("heading", { name: "Sidney Cohort" })).toBeInTheDocument();
    expect(screen.getByText(/Why this band/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Companion called her daughter by the wrong name/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("45.5").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("link", { name: /Acknowledge the alert and fix the memory note/ })).toHaveAttribute("href", "/needs-a-person");
  });

  it("uses the shared resident template: header grammar, a status card first, and a Next row", async () => {
    mockApi({ [`/api/v2/portfolio/${SIDNEY}`]: { body: sidney } });
    renderApp(`/everyone/${SIDNEY}`);
    await screen.findByRole("heading", { level: 1, name: "Sidney Cohort" });
    const page = screen.getByTestId("ledger-cohort-resident-page");
    expect(within(page).getByText("Resident · Maple Hall · Room M-332")).toBeInTheDocument();
    expect(within(page).getByTestId("vd-back")).toHaveAttribute("href", "/everyone");
    const status = within(page).getByTestId("resident-status-card");
    expect(status).toHaveTextContent(/Companion called her daughter by the wrong name/);
    expect(status.className).toContain("bg-urgent-soft");
    const next = within(page).getByTestId("resident-next-row");
    expect(within(next).getByRole("link", { name: "Back to Everyone" })).toHaveAttribute("href", "/everyone");
    expect(within(next).getByTestId("cohort-resident-today-link")).toHaveAttribute("href", "/today");
    expect(within(next).getByRole("link", { name: "Alerts" })).toHaveAttribute("href", "/alerts");
    expect(within(next).getByRole("link", { name: "The pilot household" })).toHaveAttribute("href", "/residents");
    expect(
      within(next).getByRole("link", { name: /Edit actions \(acknowledge, close, fix a memory note\) live in the existing app/i }),
    ).toHaveAttribute("href", "/needs-a-person");
  });

  it("renders a thriving cohort resident's celebration moment", async () => {
    mockApi({ [`/api/v2/portfolio/${ALBERT}`]: { body: albert } });
    renderApp(`/everyone/${ALBERT}`);
    expect(await screen.findByRole("heading", { name: "Albert Cohort" })).toBeInTheDocument();
    expect(screen.getByText(/A moment worth sharing/i)).toBeInTheDocument();
    expect(screen.getByText(/I told my granddaughter I've started a memoir/)).toBeInTheDocument();
    expect(screen.getAllByText("Thriving").length).toBeGreaterThanOrEqual(1);
  });
});
