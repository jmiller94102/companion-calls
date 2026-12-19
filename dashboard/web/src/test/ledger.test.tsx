import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import alerts from "./fixtures/alerts.json";
import analytics from "./fixtures/analytics.json";
import evidence from "./fixtures/evidence.json";
import portfolio from "./fixtures/portfolio.json";
import portfolioResidentAlbert from "./fixtures/portfolio-resident-albert.json";
import residentAlpha from "./fixtures/resident-alpha.json";
import residents from "./fixtures/residents.json";
import story from "./fixtures/story.json";
import { mockApi, renderApp } from "./helpers";

const FLAG = "fa4e0000-0000-0000-0000-00000000f101";
const ALPHA = "fa4e0000-0000-0000-0000-00000000a001";
const ALBERT = "fa4e0000-0000-0000-0000-00000000b018";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Quiet Ledger restyle of the older pages", () => {
  it("each top-level older page renders the Quiet Ledger header with a back link to Today", async () => {
    mockApi({
      "/api/v2/portfolio": { body: portfolio },
      "/api/v2/residents": { body: residents },
      "/api/v2/analytics": { body: analytics },
      "/api/v2/alerts": { body: alerts },
    });
    const pages: [string, string, RegExp][] = [
      ["/everyone", "ledger-everyone-page", /One hundred residents, one glance/i],
      ["/residents", "ledger-residents-page", /The pilot household: four residents, sixty days/i],
      ["/analytics", "ledger-analytics-page", /The deep dive/i],
      ["/sim", "ledger-sim-page", /Simulation & dev tools/i],
    ];
    for (const [route, testId, title] of pages) {
      renderApp(route);
      const page = await screen.findByTestId(testId);
      expect(within(page).getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
      expect(within(page).getByTestId("vd-back-today")).toHaveAttribute("href", "/today");
      // The data-mode banner is always rendered above the page.
      expect(screen.getByTestId("data-mode-banner")).toBeInTheDocument();
      cleanup();
    }
  });

  it("detail pages carry a Quiet Ledger header and link back to their parent list", async () => {
    mockApi({
      [`/api/v2/flags/${FLAG}/evidence`]: { body: evidence },
      [`/api/v2/residents/${ALPHA}`]: { body: residentAlpha },
      [`/api/v2/portfolio/${ALBERT}`]: { body: portfolioResidentAlbert },
    });
    const pages: [string, string, string, RegExp][] = [
      [`/flags/${FLAG}`, "/alerts", "ledger-flag-page", /How it was caught/i],
      [`/residents/${ALPHA}`, "/residents", "ledger-resident-page", /^Alpha$/],
      [`/everyone/${ALBERT}`, "/everyone", "ledger-cohort-resident-page", /^Albert Cohort$/],
    ];
    for (const [route, back, testId, title] of pages) {
      renderApp(route);
      // Wait for the loaded page (the loading skeleton shares the testId but not the name).
      await waitFor(() => {
        const page = screen.getByTestId(testId);
        expect(within(page).getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
      });
      const page = screen.getByTestId(testId);
      expect(within(page).getByTestId("vd-back")).toHaveAttribute("href", back);
      cleanup();
    }
  });

  it("the old /alerts-legacy address now lands on the Alerts desk (one page, one journey)", async () => {
    mockApi({
      "/api/v2/alerts-board": { body: { alerts_board: null, data_mode: "fake", sources: ["fake"] } },
      "/api/v2/alerts": { body: alerts },
    });
    renderApp("/alerts-legacy");
    const page = await screen.findByTestId("quiet-alerts-page");
    expect(within(page).getByRole("heading", { level: 1, name: "Alerts" })).toBeInTheDocument();
    // the full log lives below the desk on the same page
    expect(await screen.findByRole("heading", { name: /Alerts & flags — full log/i })).toBeInTheDocument();
  });

  it("the Proof page (/story) keeps its hero headline and has no back link", async () => {
    mockApi({ "/api/v2/story": { body: story } });
    renderApp("/story");
    const heading = await screen.findByRole("heading", { level: 1, name: /A daily phone call she actually looks forward to/i });
    const page = heading.closest("[data-testid='ledger-story-page']") as HTMLElement;
    expect(page).not.toBeNull();
    expect(within(page).queryByTestId("vd-back-today")).toBeNull();
    expect(within(page).queryByTestId("vd-back")).toBeNull();
  });
});
