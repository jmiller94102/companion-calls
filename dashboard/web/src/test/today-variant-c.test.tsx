import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import portfolio from "./fixtures/portfolio.json";
import { TodayVariantCPage } from "@/pages/TodayVariantCPage";
import { mockApi, renderInShell } from "./helpers";

interface DirRow {
  id: string;
  name: string;
  unit: string;
  room: string;
}

const DIRECTORY = (portfolio as { directory: DirRow[] }).directory;

/** 100 calls for 2026-12-06 built from the fixture directory: 76 completed, 14 pending, 10 missed. */
const CALLS = DIRECTORY.map((d, i) => {
  const status = i < 76 ? "completed" : i < 90 ? "pending" : "missed";
  const hh = 8 + Math.floor(i / 20);
  const mm = (i * 3) % 60;
  return {
    resident_id: d.id,
    name: d.name,
    room: d.room,
    scheduled_at: `2026-12-06T${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}:00`,
    status,
    duration_min: status === "completed" ? 6 + (i % 4) : null,
  };
});

const NOT_REACHED = CALLS.filter((c) => c.status === "missed")
  .map((c, i) => ({
    resident_id: c.resident_id,
    name: c.name,
    room: c.room,
    wing: DIRECTORY.find((d) => d.id === c.resident_id)?.unit ?? "Maple Hall",
    attempts: 1 + (i % 3),
    status: "missed",
  }))
  .sort((a, b) => b.attempts - a.attempts || a.name.localeCompare(b.name));

const TODAY = {
  date: "2026-12-06",
  as_of: "2026-12-06T10:30:00",
  scheduled: 100,
  completed: 76,
  pending: 14,
  not_reached_count: 10,
  not_reached: NOT_REACHED,
  calls: CALLS,
};

const WITH_TODAY = { ...portfolio, today: TODAY };
const WITHOUT_TODAY = { ...portfolio, today: null };

// setup.ts installs a reduced-motion matchMedia mock; keep it to restore after the motion test.
const REDUCED_MATCH_MEDIA = window.matchMedia;

afterEach(() => {
  vi.unstubAllGlobals();
  Object.defineProperty(window, "matchMedia", { writable: true, value: REDUCED_MATCH_MEDIA });
});

describe("Variant C — Control Room, Light (/today-c)", () => {
  it("shows the greeting, mono dateline, LIVE pill, ticking ticker, switcher and data-mode banner", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    await screen.findByTestId("vc-pct");

    expect(screen.getByTestId("vc-dateline")).toHaveTextContent("SUN 06 DEC · 10:30 · 76/100 DONE");
    expect(screen.getByTestId("vc-ticker")).toHaveTextContent("76 of 100 calls completed today");

    const chip = screen.getByTestId("vc-live-chip");
    expect(chip).toHaveTextContent("LIVE");
    await waitFor(() => expect(chip).toHaveTextContent(/updated (just now|\d+s ago)/));

    // Segmented variant switcher: A → /today, B → /today-b, C (current) → /today-c.
    const switcher = screen.getByTestId("vc-switcher");
    expect(within(switcher).getByRole("link", { name: /Variant A/ })).toHaveAttribute("href", "/today");
    expect(within(switcher).getByRole("link", { name: /Variant B/ })).toHaveAttribute("href", "/today-b");
    const current = within(switcher).getByRole("link", { name: /Variant C/ });
    expect(current).toHaveAttribute("href", "/today-c");
    expect(current).toHaveAttribute("aria-current", "page");

    // The shared shell keeps the data-mode banner visible.
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("shows 76% with the compact mono stats and legend", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    await screen.findByTestId("vc-pct");
    expect(screen.getByTestId("vc-pct")).toHaveTextContent("76%");
    expect(screen.getByTestId("vc-stats")).toHaveTextContent(
      "76 of 100 calls completed today · 14 still to come · 10 not reached",
    );
    expect(screen.getByTestId("vc-legend-done")).toHaveTextContent("Completed 76");
    expect(screen.getByTestId("vc-legend-pending")).toHaveTextContent("Still to come 14");
    expect(screen.getByTestId("vc-legend-missed")).toHaveTextContent("Not reached 10");

    const bar = screen.getByRole("progressbar", { name: "Morning check-in progress" });
    expect(bar).toHaveAttribute("aria-valuenow", "76");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
  });

  it("renders 100 dots — one per resident — coloured by status, with a hover tooltip", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    await screen.findByTestId("vc-matrix");
    const dots = screen.getAllByTestId("vc-dot");
    expect(dots).toHaveLength(100);
    expect(dots.filter((d) => d.getAttribute("data-status") === "done")).toHaveLength(76);
    expect(dots.filter((d) => d.getAttribute("data-status") === "pending")).toHaveLength(14);
    expect(dots.filter((d) => d.getAttribute("data-status") === "missed")).toHaveLength(10);
    expect(screen.getByTestId("vc-matrix").style.gridTemplateColumns).toContain("repeat(10");

    // Hovering a completed dot shows name, room and the status word.
    fireEvent.mouseEnter(dots[0]);
    const tip = screen.getByTestId("vc-tooltip");
    expect(tip).toHaveTextContent(CALLS[0].name);
    expect(tip).toHaveTextContent(CALLS[0].room);
    expect(tip).toHaveTextContent("Completed");

    // Hovering a not-reached dot switches the tooltip to that resident and status.
    const missedIndex = CALLS.findIndex((c) => c.status === "missed");
    fireEvent.mouseEnter(dots[missedIndex]);
    const tip2 = screen.getByTestId("vc-tooltip");
    expect(tip2).toHaveTextContent(CALLS[missedIndex].name);
    expect(tip2).toHaveTextContent(CALLS[missedIndex].room);
    expect(tip2).toHaveTextContent("Not reached");

    // Leaving the matrix dismisses the tooltip.
    fireEvent.mouseLeave(screen.getByTestId("vc-matrix"));
    expect(screen.queryByTestId("vc-tooltip")).not.toBeInTheDocument();
  });

  it("lists the residents not reached in the rail with mono room chips and links to each resident", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    expect(await screen.findByRole("heading", { level: 3, name: "Not reached" })).toBeInTheDocument();
    expect(screen.getByTestId("vc-not-reached-count")).toHaveTextContent("10 not reached");

    const list = screen.getByRole("list", { name: "Residents not reached today" });
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(10);

    // Rooms from the API appear as mono chips inside each row, and each row links to the resident page.
    NOT_REACHED.forEach((r, i) => {
      const link = links[i];
      expect(link).toHaveAttribute("href", `/everyone/${r.resident_id}`);
      expect(link).toHaveTextContent(r.name);
      expect(link).toHaveTextContent(r.room);
      expect(link).toHaveTextContent(`${r.attempts} ${r.attempts === 1 ? "attempt" : "attempts"}`);
      expect(link).toHaveTextContent("Not reached");
      expect(within(link).getByText(r.room)).toHaveClass("vc-room-chip");
    });
  });

  it("shows the honest empty state when today is null", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITHOUT_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    expect(await screen.findByText("No check-in data for today yet")).toBeInTheDocument();
    expect(screen.queryAllByTestId("vc-dot")).toHaveLength(0);
    expect(screen.queryByTestId("vc-pct")).not.toBeInTheDocument();
    expect(screen.getByTestId("vc-dateline")).toHaveTextContent("NO CHECK-IN YET");
    expect(screen.getByTestId("vc-ticker")).toHaveTextContent("Today's calls have not been recorded yet.");
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("renders final values instantly under reduced motion — no wave, no transition, bar at final width", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderInShell(<TodayVariantCPage />, "/today-c");

    await screen.findByTestId("vc-pct");
    expect(screen.getByTestId("vc-pct")).toHaveTextContent("76%");
    expect(screen.getByTestId("vc-ticker")).toHaveTextContent("76 of 100 calls completed today");

    const fill = screen.getByTestId("vc-bar-fill");
    expect(fill.style.width).toBe("76%");
    expect(fill.className).not.toMatch(/vc-bar-fill--anim/);

    const dots = screen.getAllByTestId("vc-dot");
    expect(dots).toHaveLength(100);
    for (const dot of dots) {
      expect(dot.className).not.toMatch(/vc-dot--wave/);
      expect(dot.style.animationDelay).toBe("");
    }
  });

  it("runs the staggered dot wave and bar fill when motion is allowed", async () => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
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
    renderInShell(<TodayVariantCPage />, "/today-c");

    const dots = await screen.findAllByTestId("vc-dot");
    // Diagonal wave: stagger = (row + col) × 24 ms → 0, 24, …, 48 for dot (1,1).
    expect(dots[0].style.animationDelay).toBe("0ms");
    expect(dots[1].style.animationDelay).toBe("24ms");
    expect(dots[11].style.animationDelay).toBe("48ms");
    expect(dots[0].className).toMatch(/vc-dot--wave/);

    expect(screen.getByTestId("vc-bar-fill").className).toMatch(/vc-bar-fill--anim/);
    await waitFor(() => expect(screen.getByTestId("vc-pct")).toHaveTextContent("76%"), { timeout: 2500 });
    await waitFor(() => expect(screen.getByTestId("vc-bar-fill").style.width).toBe("76%"));
  });

  it("shows an error state that retries and recovers", async () => {
    let calls = 0;
    mockApi({
      "/api/v2/portfolio": () => {
        calls += 1;
        if (calls === 1) {
          return {
            status: 503,
            body: { detail: "Cannot read the database. Try again shortly.", data_mode: "fake", sources: ["fake"] },
          };
        }
        return { body: WITH_TODAY };
      },
    });
    renderInShell(<TodayVariantCPage />, "/today-c");

    expect(await screen.findByText("Could not load today's check-in")).toBeInTheDocument();
    expect(screen.getByText("Cannot read the database. Try again shortly.")).toBeInTheDocument();
    expect(screen.getByTestId("vc-ticker")).toHaveTextContent("Today's calls are unavailable right now.");

    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));
    await waitFor(() => expect(screen.getByTestId("vc-pct")).toHaveTextContent("76%"));
    expect(screen.queryByText("Could not load today's check-in")).not.toBeInTheDocument();
  });
});
