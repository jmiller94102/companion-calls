import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import portfolio from "./fixtures/portfolio.json";
import { TodayVariantBPage } from "@/pages/TodayVariantBPage";
import { mockApi, renderInShell } from "./helpers";

// Variant B ("Morning Paper", /today-b): 76 of 100 completed, 14 pending, 10 not reached.
const NOT_REACHED_ROWS: Array<[string, string, string, number]> = [
  ["Gloria Cohort", "M-311", "Maple Hall", 3],
  ["Harold Cohort", "G-201", "Garden Court", 3],
  ["Helen Cohort", "G-204", "Garden Court", 3],
  ["Howard Cohort", "G-221", "Garden Court", 3],
  ["Irene Cohort", "S-118", "Sunrise Wing", 2],
  ["James Cohort", "S-122", "Sunrise Wing", 2],
  ["Karen Cohort", "M-305", "Maple Hall", 2],
  ["Louis Cohort", "S-130", "Sunrise Wing", 1],
  ["Martha Cohort", "M-312", "Maple Hall", 1],
  ["Norman Cohort", "G-215", "Garden Court", 1],
];

function notReached() {
  return NOT_REACHED_ROWS.map(([name, room, wing, attempts], i) => ({
    resident_id: `c-${String(91 + i).padStart(4, "0")}`,
    name,
    room,
    wing,
    attempts,
    status: "missed",
  }));
}

function calls() {
  return Array.from({ length: 100 }, (_, i) => {
    const minutes = 8 * 60 + i * 2; // 08:00 … 11:18
    const hh = String(Math.floor(minutes / 60)).padStart(2, "0");
    const mm = String(minutes % 60).padStart(2, "0");
    const status = i < 76 ? "completed" : i < 90 ? "pending" : "missed";
    return {
      resident_id: `c-${String(i + 1).padStart(4, "0")}`,
      name: `Resident ${i + 1}`,
      room: `M-${100 + i}`,
      scheduled_at: `2026-12-06T${hh}:${mm}:00`,
      status,
      duration_min: status === "completed" ? 6.5 : null,
    };
  });
}

const TODAY = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 76,
  pending: 14,
  not_reached_count: 10,
  not_reached: notReached(),
  calls: calls(),
};

const WITH_TODAY = { ...portfolio, today: TODAY };

function reducedMotionOnly() {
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
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Today variant B — Morning Paper (/today-b)", () => {
  it("shows 76 of 100 on the day arc and 10 not reached with room badges", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantBPage />, "/today-b");

    // Masthead: neutral serif greeting, dateline with Morning edition and as-of time.
    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    await screen.findByTestId("vb-counter");
    expect(screen.getByTestId("vb-counter")).toHaveTextContent("76 of 100");
    expect(screen.getByTestId("vb-dateline")).toHaveTextContent("Sunday, December 6");
    expect(screen.getByTestId("vb-dateline")).toHaveTextContent("Morning edition");
    expect(screen.getByTestId("vb-dateline")).toHaveTextContent("as of 10:30");
    const chip = screen.getByTestId("vb-live-chip");
    expect(chip).toHaveTextContent("LIVE");
    await waitFor(() => expect(chip).toHaveTextContent(/updated (just now|\d+s ago)/));

    // Data-mode banner stays visible; the A/B/C switcher marks B as current.
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
    const switcher = screen.getByRole("navigation", { name: "Dashboard variant" });
    expect(switcher.querySelector('a[aria-current="page"]')).toHaveAttribute("href", "/today-b");
    expect(screen.getByRole("link", { name: "Variant A" })).toHaveAttribute("href", "/today");
    expect(screen.getByRole("link", { name: "Variant C" })).toHaveAttribute("href", "/today-c");

    // Arc: 76 completed, 14 still to come, 10 not reached — words and counts, never colour alone.
    expect(screen.getByTestId("vb-legend-completed")).toHaveTextContent("Completed 76");
    expect(screen.getByTestId("vb-legend-pending")).toHaveTextContent("Still to come 14");
    expect(screen.getByTestId("vb-legend-not-reached")).toHaveTextContent("Not reached 10");
    expect(screen.getByTestId("vb-pending-note")).toHaveTextContent("14 still to come");
    expect(screen.getAllByTestId("vb-tick").length).toBe(76);
    expect(screen.getByTestId("vb-arc-fill").style.width).toBe("76%");
    expect(screen.getByTestId("vb-arc")).toHaveAccessibleName(/76 of 100 calls completed/);

    // Not reached: count, editorial side note and the first six tiles with rooms.
    expect(screen.getByTestId("vb-not-reached-count")).toHaveTextContent("10 not reached");
    expect(screen.getByTestId("vb-side-note")).toHaveTextContent("10 not reached · 4 with 3 attempts");
    const tiles = screen.getAllByTestId("vb-tile");
    expect(tiles.length).toBe(6);
    const first = screen.getByRole("link", { name: /Gloria Cohort/ });
    expect(first).toHaveAttribute("href", "/everyone/c-0091");
    expect(first).toHaveTextContent("M-311");
    expect(first).toHaveTextContent("3 attempts");
    const expander = screen.getByRole("button", { name: /Show all/ });
    expect(expander).toHaveAttribute("aria-expanded", "false");
    expect(expander).toHaveTextContent("10");
  });

  it("reveals all 10 not-reached tiles with the expander and collapses back", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantBPage />, "/today-b");
    await screen.findAllByTestId("vb-tile");

    expect(screen.getAllByTestId("vb-tile").length).toBe(6);
    expect(screen.queryByRole("link", { name: /Norman Cohort/ })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Show all/ }));
    expect(screen.getAllByTestId("vb-tile").length).toBe(10);
    const last = screen.getByRole("link", { name: /Norman Cohort/ });
    expect(last).toHaveAttribute("href", "/everyone/c-0100");
    expect(last).toHaveTextContent("G-215");
    expect(last).toHaveTextContent("1 attempt");
    expect(screen.getByRole("button", { name: /Show fewer/ })).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(screen.getByRole("button", { name: /Show fewer/ }));
    expect(screen.getAllByTestId("vb-tile").length).toBe(6);
    expect(screen.queryByRole("link", { name: /Norman Cohort/ })).not.toBeInTheDocument();
  });

  it("shows an honest empty state when today is null", async () => {
    mockApi({ "/api/v2/portfolio": { body: { ...portfolio, today: null } } });
    renderInShell(<TodayVariantBPage />, "/today-b");

    expect(await screen.findByText("No check-in data for today yet")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
    expect(screen.queryByTestId("vb-arc")).not.toBeInTheDocument();
    expect(screen.queryByTestId("vb-tile")).not.toBeInTheDocument();
  });

  it("shows the loading state and recovers from an error on retry, keeping the banner", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    const { unmount } = renderInShell(<TodayVariantBPage />, "/today-b");
    expect(screen.getByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    expect(screen.getByText("Loading today's check-in…")).toBeInTheDocument();
    expect(screen.getByTestId("vb-live-chip")).toHaveTextContent("connecting…");
    unmount();

    let tries = 0;
    mockApi({
      "/api/v2/portfolio": () => {
        tries += 1;
        if (tries === 1) {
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
    renderInShell(<TodayVariantBPage />, "/today-b");
    expect(await screen.findByText("Could not load today's check-in")).toBeInTheDocument();
    expect(screen.getByText("Cannot read the database. Try again shortly.")).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");

    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));
    await waitFor(() => expect(screen.getByTestId("vb-counter")).toHaveTextContent("76 of 100"));
    expect(screen.queryByText("Could not load today's check-in")).not.toBeInTheDocument();
  });

  it("renders final values with no arc sweep and no tile rise under reduced motion", async () => {
    reducedMotionOnly();
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantBPage />, "/today-b");

    // Counter is already at its final value; the arc is already at its final width.
    expect(await screen.findByTestId("vb-counter")).toHaveTextContent("76 of 100");
    const fill = screen.getByTestId("vb-arc-fill");
    expect(fill.style.width).toBe("76%");
    expect(fill.getAttribute("class") ?? "").not.toMatch(/vb-sweep/);
    // Tiles render immediately without the rise animation.
    const tiles = screen.getAllByTestId("vb-tile");
    expect(tiles.length).toBe(6);
    for (const tile of tiles) {
      expect(tile.getAttribute("class") ?? "").not.toMatch(/vb-rise/);
      expect(tile.style.animationDelay).toBe("");
    }
    expect(screen.getByTestId("vb-pending-note")).toHaveTextContent("14 still to come");
  });
});
