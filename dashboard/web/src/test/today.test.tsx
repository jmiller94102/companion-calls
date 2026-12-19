import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import portfolio from "./fixtures/portfolio.json";
import { TodayPage } from "@/pages/TodayPage";
import { mockApi, renderInShell } from "./helpers";

const RING_CIRCUMFERENCE = 2 * Math.PI * 84;

const NOT_REACHED_NAMES = [
  "Sidney Cohort",
  "Alma Cohort",
  "Albert Cohort",
  "Bernard Cohort",
  "Clara Cohort",
  "Doris Cohort",
  "Edwin Cohort",
  "Faye Cohort",
  "George Cohort",
  "Hattie Cohort",
  "Irving Cohort",
  "June Cohort",
  "Kenneth Cohort",
  "Lillian Cohort",
];

function notReached() {
  return NOT_REACHED_NAMES.map((name, i) => ({
    resident_id: `c-${String(i + 1).padStart(4, "0")}`,
    name,
    room: i === 0 ? "M-308" : `M-${310 + i}`,
    wing: i === 0 ? "Maple Hall" : "Maple Hall",
    attempts: i === 0 ? 2 : 1 + (i % 3),
    status: "missed",
  }));
}

const TODAY = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 62,
  pending: 24,
  not_reached_count: 14,
  not_reached: notReached(),
  calls: [
    {
      resident_id: "c-0001",
      name: "Sidney Cohort",
      room: "M-308",
      scheduled_at: "2026-12-06T08:15:00",
      status: "missed",
      duration_min: null,
    },
    {
      resident_id: "c-0015",
      name: "Mabel Cohort",
      room: "M-201",
      scheduled_at: "2026-12-06T08:30:00",
      status: "completed",
      duration_min: 7.4,
    },
  ],
};

const WITH_TODAY = { ...portfolio, today: TODAY };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Today — top strip and morning check-in", () => {
  it("shows the neutral greeting, date, live chip and ticking count from the API", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayPage />, "/today-a");

    // Neutral greeting (no persona name), date line and live chip.
    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    await screen.findByTestId("ring-count");
    expect(screen.getByTestId("today-date")).toHaveTextContent("Sunday, December 6, 2026");
    expect(screen.getByTestId("today-date")).toHaveTextContent("as of 10:30 UTC");
    const chip = screen.getByTestId("live-chip");
    expect(chip).toHaveTextContent("LIVE");
    await waitFor(() => expect(chip).toHaveTextContent(/updated (just now|\d+s ago)/));

    // Ticker: completed of scheduled, from the API (count-up resolves to the final value).
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("62 of 100 calls completed today");

    // Data-mode banner stays visible and names the mode.
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("fills the ring to completed/scheduled with the percentage and legend counts", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayPage />, "/today-a");

    const ring = await screen.findByTestId("checkin-ring");
    expect(ring).toHaveAccessibleName("62 of 100 calls completed today — 62%");
    expect(screen.getByTestId("ring-count")).toHaveTextContent("62/100");
    expect(screen.getByTestId("ring-pct")).toHaveTextContent("62%");
    expect(screen.getByText("calls completed today")).toBeInTheDocument();

    // Legend chips carry the word and the count (never colour alone).
    expect(screen.getByTestId("legend-completed")).toHaveTextContent("Completed 62");
    expect(screen.getByTestId("legend-pending")).toHaveTextContent("Still to come 24");
    expect(screen.getByTestId("legend-not-reached")).toHaveTextContent("Not reached 14");
  });

  it("lists the residents not reached with name, room, wing, attempts and a link to their page", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayPage />, "/today-a");

    expect(await screen.findByRole("heading", { level: 3, name: "Not reached" })).toBeInTheDocument();
    expect(screen.getByTestId("not-reached-count")).toHaveTextContent("14 not reached");

    const link = screen.getByRole("link", { name: /Sidney Cohort/ });
    expect(link).toHaveAttribute("href", "/everyone/c-0001");
    expect(link).toHaveTextContent("M-308 · Maple Hall");
    expect(link).toHaveTextContent("2 attempts");
    expect(link).toHaveTextContent("Not reached");

    // Every row is a link to the resident page.
    const list = screen.getByRole("list", { name: "Residents not reached today" });
    expect(list.querySelectorAll("li > a").length).toBe(14);
    expect(screen.getByRole("link", { name: /Lillian Cohort/ })).toHaveAttribute("href", "/everyone/c-0014");
  });

  it("shows the Quiet Ledger primary nav on the retired variant A page, with Today reserved for /today and /today-d", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayPage />, "/today-a");
    await screen.findByRole("heading", { level: 1, name: "Good morning" });

    const nav = screen.getByRole("navigation", { name: "Dashboard areas" });
    const links = Array.from(nav.querySelectorAll("a"));
    expect(links.map((a) => a.textContent)).toEqual(["Today", "Everyone", "Alerts", "Value"]);
    expect(links[0]).toHaveAttribute("href", "/today");
    // Variant A is retired (no route); Today highlights only on /today and /today-d.
    expect(nav.querySelectorAll('a[aria-current="page"]')).toHaveLength(0);
  });

  it("says everyone was reached when nobody is missing", async () => {
    mockApi({
      "/api/v2/portfolio": {
        body: {
          ...portfolio,
          today: { ...TODAY, completed: 100, pending: 0, not_reached_count: 0, not_reached: [] },
        },
      },
    });
    renderInShell(<TodayPage />, "/today-a");

    expect(await screen.findByTestId("not-reached-empty")).toHaveTextContent("Everyone was reached today.");
    expect(screen.getByTestId("not-reached-count")).toHaveTextContent("0 not reached");
    expect(screen.getByTestId("ring-count")).toHaveTextContent("100/100");
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("100 of 100 calls completed today");
    expect(screen.queryByRole("list", { name: "Residents not reached today" })).not.toBeInTheDocument();
  });

  it("shows an honest empty state when today is null", async () => {
    mockApi({ "/api/v2/portfolio": { body: { ...portfolio, today: null } } });
    renderInShell(<TodayPage />, "/today-a");

    expect(await screen.findByText("No check-in data for today yet")).toBeInTheDocument();
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("Today's calls have not been recorded yet.");
    expect(screen.getByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
    expect(screen.queryByTestId("checkin-ring")).not.toBeInTheDocument();
  });

  it("shows the loading state while the portfolio request is pending", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    renderInShell(<TodayPage />, "/today-a");

    expect(screen.getByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(screen.getByText("Loading today's check-in…")).toBeInTheDocument();
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("Loading today's calls…");
    expect(screen.getByTestId("live-chip")).toHaveTextContent("connecting…");
  });

  it("shows the error state and recovers on retry, keeping the data-mode banner", async () => {
    let calls = 0;
    mockApi({
      "/api/v2/portfolio": () => {
        calls += 1;
        if (calls === 1) {
          return {
            status: 503,
            body: {
              error: "something_went_wrong",
              detail: "Cannot read the database. Try again shortly.",
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return { body: WITH_TODAY };
      },
    });
    renderInShell(<TodayPage />, "/today-a");

    expect(await screen.findByText("Could not load today's check-in")).toBeInTheDocument();
    expect(screen.getByText("Cannot read the database. Try again shortly.")).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("Today's calls are unavailable right now.");

    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));
    await waitFor(() => expect(screen.getByTestId("ring-count")).toHaveTextContent("62/100"));
    expect(screen.queryByText("Could not load today's check-in")).not.toBeInTheDocument();
  });

  it("renders final values with no ring transition when the visitor prefers reduced motion", async () => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: query.includes("prefers-reduced-motion"),
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayPage />, "/today-a");

    expect(await screen.findByTestId("ring-count")).toHaveTextContent("62/100");
    expect(screen.getByTestId("ring-pct")).toHaveTextContent("62%");
    expect(screen.getByTestId("today-ticker")).toHaveTextContent("62 of 100 calls completed today");

    // The ring is already at its final fill and carries no transition.
    const fill = screen.getByTestId("checkin-ring-fill");
    const expectedOffset = RING_CIRCUMFERENCE * (1 - 0.62);
    expect(Number(fill.style.strokeDashoffset)).toBeCloseTo(expectedOffset, 3);
    expect(fill.getAttribute("class") ?? "").not.toMatch(/transition-/);
  });
});
