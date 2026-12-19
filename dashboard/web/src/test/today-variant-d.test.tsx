import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import portfolio from "./fixtures/portfolio.json";
import { mockApi, renderApp } from "./helpers";

interface DirRow {
  id: string;
  name: string;
  unit: string;
  room: string;
}

const DIRECTORY = (portfolio as { directory: DirRow[] }).directory;

// 10-story building, 10 residents per floor. Per-floor outcome plan: 76 completed,
// 14 still to come, 10 not reached across the 100 residents.
const FLOOR_PLAN: Record<number, { done: number; pending: number; missed: number }> = {
  1: { done: 10, pending: 0, missed: 0 },
  2: { done: 10, pending: 0, missed: 0 },
  3: { done: 10, pending: 0, missed: 0 },
  4: { done: 10, pending: 0, missed: 0 },
  5: { done: 10, pending: 0, missed: 0 },
  6: { done: 10, pending: 0, missed: 0 },
  7: { done: 8, pending: 2, missed: 0 },
  8: { done: 6, pending: 2, missed: 2 },
  9: { done: 2, pending: 4, missed: 4 },
  10: { done: 0, pending: 6, missed: 4 },
};

function statusFor(index: number): "completed" | "pending" | "missed" {
  const floor = Math.floor(index / 10) + 1;
  const k = index % 10;
  const plan = FLOOR_PLAN[floor]!;
  if (k < plan.done) return "completed";
  if (k < plan.done + plan.pending) return "pending";
  return "missed";
}

// 25 calls an hour: 8:00–8:48, 9:00–9:48, 10:00–10:48, 11:00–11:48.
const CALLS = DIRECTORY.map((d, i) => {
  const floor = Math.floor(i / 10) + 1;
  const hour = 8 + Math.floor(i / 25);
  const minute = (i % 25) * 2;
  const status = statusFor(i);
  return {
    resident_id: d.id,
    name: d.name,
    room: d.room,
    floor,
    floor_label: `Floor ${floor}`,
    scheduled_at: `2026-12-06T${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}:00`,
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
    floor: c.floor,
    floor_label: c.floor_label,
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

// "Needs attention today": urgent (not reached) first, then the other pills.
const PENDING = CALLS.filter((c) => c.status === "pending");
const CALM_PILLS: { pill: string; label: string; action: string; detail: string }[] = [
  { pill: "not_feeling_well", label: "Not feeling well", action: "check_in", detail: "Said she was not feeling well yesterday." },
  { pill: "not_feeling_well", label: "Not feeling well", action: "check_in", detail: "Mentioned a headache and tiredness." },
  { pill: "not_feeling_well", label: "Not feeling well", action: "check_in", detail: "Said she had a poor night's sleep." },
  { pill: "not_feeling_well", label: "Not feeling well", action: "check_in", detail: "Complained of a sore throat." },
  { pill: "feeling_down", label: "Feeling down", action: "check_in", detail: "Sounded quieter than usual today." },
  { pill: "feeling_down", label: "Feeling down", action: "check_in", detail: "Said she missed her daughter this week." },
  { pill: "feeling_down", label: "Feeling down", action: "check_in", detail: "Little laughter on the last two calls." },
  { pill: "memory_slip", label: "Memory slip", action: "care_team", detail: "Could not recall yesterday's call." },
  { pill: "memory_slip", label: "Memory slip", action: "care_team", detail: "Repeated the same question three times." },
  { pill: "off_routine", label: "Off routine", action: "care_team", detail: "Skipped the usual morning walk." },
  { pill: "off_routine", label: "Off routine", action: "care_team", detail: "Asked to call later than usual." },
  { pill: "off_routine", label: "Off routine", action: "care_team", detail: "Talked less about the garden this week." },
];

const ATTENTION = [
  ...NOT_REACHED.map((r) => ({
    resident_id: r.resident_id,
    name: r.name,
    room: r.room,
    floor: r.floor,
    floor_label: r.floor_label,
    pill: "not_reached",
    pill_label: "Not reached",
    detail: `Tried ${r.attempts} ${r.attempts === 1 ? "time" : "times"} this morning — no answer.`,
    urgent: true,
    suggested_action: "call_again",
  })),
  ...CALM_PILLS.map((p, i) => {
    const c = PENDING[i]!;
    return {
      resident_id: c.resident_id,
      name: c.name,
      room: c.room,
      floor: c.floor,
      floor_label: c.floor_label,
      pill: p.pill,
      pill_label: p.label,
      detail: p.detail,
      urgent: false,
      suggested_action: p.action,
    };
  }),
];

const ATTENTION_COUNTS = {
  not_reached: 10,
  not_feeling_well: 4,
  feeling_down: 3,
  memory_slip: 2,
  off_routine: 3,
  doing_fine: 78,
};

// The API's `value` block (same shape as GET /api/v2/portfolio); numbers are the API's.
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

const WITH_TODAY = { ...portfolio, today: TODAY, attention: ATTENTION, attention_counts: ATTENTION_COUNTS };
const WITH_VALUE = { ...WITH_TODAY, value: VALUE };
const WITHOUT_TODAY = { ...portfolio, today: null, attention: [], attention_counts: null };

/** jsdom has no layout: give a scroll element a fake scroll geometry and fire scroll. */
function scrollTo(el: HTMLElement, top: number, scrollHeight: number, clientHeight: number) {
  Object.defineProperty(el, "scrollHeight", { configurable: true, value: scrollHeight });
  Object.defineProperty(el, "clientHeight", { configurable: true, value: clientHeight });
  Object.defineProperty(el, "scrollTop", { configurable: true, writable: true, value: top });
  fireEvent.scroll(el);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Variant D — Quiet Ledger (/today-d alias and /value page)", () => {
  it("shows the greeting, LIVE chip, ticking ticker and data-mode banner, with no A/B/C/D switcher", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");

    expect(await screen.findByRole("heading", { level: 1, name: "Good morning" })).toBeInTheDocument();
    await screen.findByTestId("vd-hero");

    expect(screen.getByTestId("vd-dateline")).toHaveTextContent("Sunday, December 6, 2026 · as of 10:30");
    expect(screen.getByTestId("vd-ticker")).toHaveTextContent("76 of 100 calls completed today");
    expect(screen.getByTestId("vd-live-chip")).toHaveTextContent("LIVE");
    await waitFor(() =>
      expect(screen.getByTestId("vd-live-chip")).toHaveTextContent(/updated (just now|\d+s ago)/),
    );

    // The A/B/C/D switcher was removed when Quiet Ledger became the home page.
    expect(screen.queryByTestId("vd-switcher")).toBeNull();

    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("shows the hero 76/100 and three filter buttons; default filter is Not reached", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");

    await screen.findByTestId("vd-hero");
    expect(screen.getByTestId("vd-hero")).toHaveTextContent("76/100");

    const completed = screen.getByTestId("vd-filter-completed");
    const pending = screen.getByTestId("vd-filter-pending");
    const missed = screen.getByTestId("vd-filter-not_reached");
    expect(completed).toHaveTextContent("Completed 76");
    expect(pending).toHaveTextContent("Still to come 14");
    expect(missed).toHaveTextContent("Not reached 10");

    expect(completed).toHaveAttribute("aria-pressed", "false");
    expect(pending).toHaveAttribute("aria-pressed", "false");
    expect(missed).toHaveAttribute("aria-pressed", "true");

    // Rail shows the 10 not-reached residents, most attempts first, each linking to the resident.
    const rail = screen.getByTestId("vd-filterlist");
    expect(within(rail).getByTestId("vd-fl-count")).toHaveTextContent("10 residents");
    expect(within(rail).getByRole("heading", { name: "Not reached" })).toBeInTheDocument();
    const rows = within(rail).getAllByTestId("vd-fl-row");
    expect(rows).toHaveLength(10);
    expect(rows[0]).toHaveTextContent(NOT_REACHED[0]!.name);
    expect(rows[0]).toHaveTextContent(NOT_REACHED[0]!.room);
    expect(rows[0]).toHaveTextContent(`Floor ${NOT_REACHED[0]!.floor}`);
    expect(rows[0]).toHaveAttribute("href", `/everyone/${NOT_REACHED[0]!.resident_id}`);
    expect(rows[0]).toHaveTextContent("attempts");
  });

  it("switching the filter button changes the rail list and its count", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");
    await screen.findByTestId("vd-hero");

    const rail = () => screen.getByTestId("vd-filterlist");

    fireEvent.click(screen.getByTestId("vd-filter-completed"));
    expect(screen.getByTestId("vd-filter-completed")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("vd-filter-not_reached")).toHaveAttribute("aria-pressed", "false");
    expect(rail()).toHaveAttribute("data-filter", "completed");
    expect(within(rail()).getByRole("heading", { name: "Completed" })).toBeInTheDocument();
    expect(within(rail()).getByTestId("vd-fl-count")).toHaveTextContent("76 residents");
    expect(within(rail()).getAllByTestId("vd-fl-row")).toHaveLength(76);
    expect(within(rail()).queryByText("attempts")).toBeNull();

    fireEvent.click(screen.getByTestId("vd-filter-pending"));
    expect(rail()).toHaveAttribute("data-filter", "pending");
    expect(within(rail()).getByRole("heading", { name: "Still to come" })).toBeInTheDocument();
    expect(within(rail()).getByTestId("vd-fl-count")).toHaveTextContent("14 residents");
    expect(within(rail()).getAllByTestId("vd-fl-row")).toHaveLength(14);

    fireEvent.click(screen.getByTestId("vd-filter-not_reached"));
    expect(rail()).toHaveAttribute("data-filter", "not_reached");
    expect(within(rail()).getAllByTestId("vd-fl-row")).toHaveLength(10);
  });

  it("renders the timeline: one tick per scheduled call, per-hour buckets, not-reached marks and a readout", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");
    await screen.findByTestId("vd-timeline");

    const ticks = screen.getAllByTestId("vd-tick");
    expect(ticks).toHaveLength(100);
    expect(ticks.filter((t) => t.getAttribute("data-status") === "done")).toHaveLength(76);
    expect(ticks.filter((t) => t.getAttribute("data-status") === "pending")).toHaveLength(14);
    expect(ticks.filter((t) => t.getAttribute("data-status") === "missed")).toHaveLength(10);

    // Four hour buckets for 8:00–12:00, each holding exactly the calls scheduled in that hour.
    const buckets = screen.getAllByTestId("vd-bucket");
    expect(buckets.map((b) => b.getAttribute("data-hour"))).toEqual(["8", "9", "10", "11"]);
    for (const b of buckets) {
      const hour = Number(b.getAttribute("data-hour"));
      const expected = CALLS.filter((c) => Number(c.scheduled_at.slice(11, 13)) === hour);
      expect(within(b).getAllByTestId("vd-tick")).toHaveLength(expected.length);
      expect(within(b).getAllByTestId("vd-tick").filter((t) => t.getAttribute("data-status") === "missed")).toHaveLength(
        expected.filter((c) => c.status === "missed").length,
      );
    }

    // Hour labels 8 AM … 12 PM sit under the bar.
    const timeline = screen.getByTestId("vd-timeline");
    for (const label of ["8 AM", "9 AM", "10 AM", "11 AM", "12 PM"]) {
      expect(within(timeline).getByText(label)).toBeInTheDocument();
    }
    expect(timeline).toHaveTextContent("Each tick is one scheduled call.");
    expect(timeline).toHaveTextContent("Red = not reached.");

    // Hovering an hour shows that hour's outcomes.
    const hour11 = buckets[3]!;
    const hour11Calls = CALLS.filter((c) => Number(c.scheduled_at.slice(11, 13)) === 11);
    const done11 = hour11Calls.filter((c) => c.status === "completed").length;
    const missed11 = hour11Calls.filter((c) => c.status === "missed").length;
    const pending11 = hour11Calls.filter((c) => c.status === "pending").length;
    fireEvent.mouseEnter(hour11);
    expect(screen.getByTestId("vd-tl-readout")).toHaveTextContent(
      `11 AM — ${done11} done · ${missed11} not reached · ${pending11} to come`,
    );
    fireEvent.mouseLeave(hour11);
    expect(screen.getByTestId("vd-tl-readout")).toHaveTextContent("Hover or focus an hour to see its outcomes");

    // The bar fills proportionally to completed / scheduled (76%).
    expect(screen.getByTestId("vd-tl-fill")).toHaveStyle({ width: "76%" });
  });

  it("renders 10 floor rows with 10 dots each and expands / collapses a floor inline", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");
    await screen.findByTestId("vd-floors");

    const floors = screen.getAllByTestId("vd-floor");
    expect(floors).toHaveLength(10);
    expect(floors[0]).toHaveTextContent("Floor 1");
    expect(floors[9]).toHaveTextContent("Floor 10");

    for (const [i, floor] of floors.entries()) {
      const dots = within(floor).getAllByTestId("vd-dot");
      expect(dots).toHaveLength(10);
      const plan = FLOOR_PLAN[i + 1]!;
      expect(dots.filter((d) => d.getAttribute("data-status") === "done")).toHaveLength(plan.done);
      expect(dots.filter((d) => d.getAttribute("data-status") === "pending")).toHaveLength(plan.pending);
      expect(dots.filter((d) => d.getAttribute("data-status") === "missed")).toHaveLength(plan.missed);
      expect(within(floor).getByTestId("vd-floor-toggle")).toHaveAttribute("aria-expanded", "false");
    }
    expect(screen.getAllByTestId("vd-dot")).toHaveLength(100);
    expect(screen.queryAllByTestId("vd-floor-resident")).toHaveLength(0);

    // Floor 10: 0 done · 6 to come · 4 missed.
    expect(floors[9]).toHaveTextContent("0 done");
    expect(floors[9]).toHaveTextContent("6 to come");
    expect(floors[9]).toHaveTextContent("4 missed");

    // Expand Floor 10 → its 10 residents appear inline as chips linking to their pages.
    const toggle10 = within(floors[9]!).getByTestId("vd-floor-toggle");
    fireEvent.click(toggle10);
    expect(toggle10).toHaveAttribute("aria-expanded", "true");
    const residents = screen.getAllByTestId("vd-floor-resident");
    expect(residents).toHaveLength(10);
    const floor10 = CALLS.filter((c) => c.floor === 10).map((c) => c.resident_id);
    for (const r of residents) {
      expect(floor10).toContain(r.getAttribute("href")?.replace("/everyone/", ""));
    }
    expect(residents.filter((r) => r.getAttribute("data-status") === "missed")).toHaveLength(4);

    // Collapse again → inline residents disappear.
    fireEvent.click(toggle10);
    expect(toggle10).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryAllByTestId("vd-floor-resident")).toHaveLength(0);
  });

  it("shows Needs attention today with reason pills; Call again starts the demo call and calm actions confirm inline", async () => {
    const resident = NOT_REACHED[0]!;
    const callBody = {
      call_id: "call-test-1",
      mode: "simulated",
      state: "connecting",
      elapsed_s: 0,
      resident: { id: resident.resident_id, name: resident.name, room: resident.room, floor: resident.floor, floor_label: resident.floor_label },
      noise_filter: { enabled: true, level: "open", label: "Noise gate on" },
      levels: [],
      transcript: [],
      mission: null,
      report: null,
      outcome: null,
    };
    mockApi({
      "/api/v2/portfolio": { body: WITH_TODAY },
      "/api/v2/demo/call/call-test-1": { body: callBody },
      "/api/v2/demo/call": { status: 201, body: callBody },
    });
    renderApp("/today-d");
    await screen.findByTestId("vd-attention");

    const att = screen.getByTestId("vd-attention");
    expect(within(att).getByRole("heading", { name: "Needs attention today" })).toBeInTheDocument();
    // One plain line reconciles the count with the rest of the dashboard.
    expect(within(att).getByTestId("vd-att-note")).toHaveTextContent(/Not reached today, or an open alert or flag/i);
    expect(within(att).getByTestId("vd-att-total")).toHaveTextContent("22 people");

    // Counts by pill come from attention_counts.
    const counts = within(att).getByTestId("vd-att-counts");
    expect(counts).toHaveTextContent("Not reached 10");
    expect(counts).toHaveTextContent("Not feeling well 4");
    expect(counts).toHaveTextContent("Feeling down 3");
    expect(counts).toHaveTextContent("Memory slip 2");
    expect(counts).toHaveTextContent("Off routine 3");
    expect(counts).toHaveTextContent("Doing fine 78");

    // One single-column row per resident; urgent (not reached) rows first.
    const rows = within(att).getAllByTestId("vd-att-row");
    expect(rows).toHaveLength(22);
    expect(rows[0]).toHaveAttribute("data-pill", "not_reached");
    expect(within(rows[0]!).getByTestId("vd-pill")).toHaveTextContent("Not reached");
    expect(rows[0]).toHaveTextContent(NOT_REACHED[0]!.name);
    expect(rows[0]).toHaveTextContent(`Floor ${NOT_REACHED[0]!.floor}`);

    // The reason pills are the 1–3 word MECE set.
    const pills = within(att).getAllByTestId("vd-pill").map((p) => p.textContent?.trim());
    for (const p of pills) {
      expect(["Not reached", "Not feeling well", "Feeling down", "Memory slip", "Off routine"]).toContain(p);
    }
    expect(pills).toContain("Not feeling well");
    expect(pills).toContain("Memory slip");

    // Urgent row: primary "Call again" starts the demo call (POST /api/v2/demo/call) and opens
    // the CallToast; it no longer shows the old local "Callback queued" confirmation.
    const callAgain = within(rows[0]!).getByRole("button", { name: "Call again" });
    fireEvent.click(callAgain);
    const toast = await screen.findByTestId("vd-call-toast");
    expect(toast).toHaveTextContent(resident.name);
    expect(toast).toHaveTextContent("Connecting…");
    expect(within(rows[0]!).queryByTestId("vd-confirm")).toBeNull();
    expect(within(rows[0]!).getByRole("button", { name: "Call again" })).toBeDisabled();
    // Other rows are untouched (their Call again waits while the call is open).
    expect(within(rows[1]!).getByRole("button", { name: "Call again" })).toBeDisabled();

    // A calm row: quiet action button → "Flagged for the care team".
    const calmRow = rows.find((r) => r.getAttribute("data-pill") === "not_feeling_well")!;
    fireEvent.click(within(calmRow).getByRole("button", { name: "Check in" }));
    expect(within(calmRow).getByTestId("vd-confirm")).toHaveTextContent("Flagged for the care team");

    const teamRow = rows.find((r) => r.getAttribute("data-pill") === "memory_slip")!;
    fireEvent.click(within(teamRow).getByRole("button", { name: "Tell care team" }));
    expect(within(teamRow).getByTestId("vd-confirm")).toHaveTextContent("Flagged for the care team");
  });

  it("shows an honest empty state when today is null", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITHOUT_TODAY } });
    renderApp("/today-d");

    const empty = await screen.findByTestId("vd-empty");
    expect(empty).toHaveTextContent("No check-in data for today yet");
    expect(screen.queryByTestId("vd-panel")).toBeNull();
    expect(screen.queryByTestId("vd-hero")).toBeNull();
    expect(screen.getByTestId("vd-ticker")).toHaveTextContent("Today's calls have not been recorded yet.");
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");
  });

  it("renders the final values immediately under reduced motion", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/today-d");
    await screen.findByTestId("vd-hero");

    // setup.ts reports prefers-reduced-motion: reduce → no count-up, no fill transition, no stagger.
    expect(screen.getByTestId("vd-hero-num")).toHaveTextContent("76");
    expect(screen.getByTestId("vd-hero-den")).toHaveTextContent("/100");
    expect(screen.getByTestId("vd-tl-fill")).toHaveStyle({ width: "76%" });
    const ticks = screen.getAllByTestId("vd-tick");
    expect(ticks).toHaveLength(100);
    for (const t of ticks) {
      expect(t.className).not.toContain("vd-tick--in");
    }
  });

  it("gives the By floor grid its own labelled shaded region, separate from the right rail", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_VALUE } });
    renderApp("/today-d");
    await screen.findByTestId("vd-floors");

    const floorPanel = screen.getByTestId("vd-floor-panel");
    expect(floorPanel).toHaveAttribute("role", "region");
    expect(floorPanel).toHaveAccessibleName("Residents by floor");
    expect(floorPanel.className).toContain("vd-floors-wrap");
    expect(within(floorPanel).getByRole("heading", { name: "By floor" })).toBeInTheDocument();
    expect(within(floorPanel).getByTestId("vd-floors")).toBeInTheDocument();
    expect(within(floorPanel).getAllByTestId("vd-floor")).toHaveLength(10);

    // The floor grid is not inside the rail, and the rail's two wells are not inside it.
    const rail = screen.getByRole("complementary", { name: /Who needs attention/ });
    expect(rail).not.toContainElement(floorPanel);
    expect(floorPanel).not.toContainElement(screen.getByTestId("vd-attention"));
    expect(floorPanel).not.toContainElement(screen.getByTestId("vd-filterlist"));
    expect(rail).toContainElement(screen.getByTestId("vd-attention"));
    expect(rail).toContainElement(screen.getByTestId("vd-filterlist"));
  });

  it("gives the rail list its own scroll well with top and bottom fades that follow scroll position", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_VALUE } });
    renderApp("/today-d");
    await screen.findByTestId("vd-filterlist");

    const well = screen.getByTestId("vd-filterlist");
    const scroll = within(well).getByTestId("vd-fl-scroll");
    expect(scroll.className).toContain("vd-scroll");
    expect(scroll.className).toContain("vd-scrollwell-body");

    // At the top of an overflowing list: only the bottom fade (more below).
    scrollTo(scroll, 0, 400, 120);
    expect(within(well).getByTestId("vd-fl-fade-bottom")).toHaveClass("vd-fade-edge", "vd-fade-edge--bottom");
    expect(within(well).queryByTestId("vd-fl-fade-top")).toBeNull();

    // Scrolled into the middle: both fades.
    scrollTo(scroll, 100, 400, 120);
    expect(within(well).getByTestId("vd-fl-fade-top")).toHaveClass("vd-fade-edge", "vd-fade-edge--top");
    expect(within(well).getByTestId("vd-fl-fade-bottom")).toBeInTheDocument();

    // At the bottom: only the top fade (more above).
    scrollTo(scroll, 280, 400, 120);
    expect(within(well).getByTestId("vd-fl-fade-top")).toBeInTheDocument();
    expect(within(well).queryByTestId("vd-fl-fade-bottom")).toBeNull();

    // Content fits: no fades at all.
    scrollTo(scroll, 0, 100, 120);
    expect(within(well).queryByTestId("vd-fl-fade-top")).toBeNull();
    expect(within(well).queryByTestId("vd-fl-fade-bottom")).toBeNull();
  });

  it("renders the value strip: headline minutes, three cards, the basis string and a How this is counted toggle", async () => {
    mockApi({ "/api/v2/portfolio": { body: WITH_VALUE } });
    renderApp("/value");
    await screen.findByTestId("vd-value");

    const value = screen.getByTestId("vd-value");
    expect(within(value).getByTestId("vd-value-headline")).toHaveTextContent("4,175 minutes in conversation this week");
    expect(within(value).getByTestId("vd-value-wow")).toHaveTextContent("+3.3% vs last week");
    expect(within(value).getByTestId("vd-value-reach")).toHaveTextContent("The companion talked with 96 of 100 residents.");
    expect(value).toHaveTextContent("Value this week · Nov 30 – Dec 6");

    // Three cards.
    const wellness = within(value).getByTestId("vd-vcard-wellness");
    expect(within(wellness).getByRole("heading", { name: "Wellness check-ins" })).toBeInTheDocument();
    expect(within(wellness).getByTestId("vd-vcard-wellness-today")).toHaveTextContent("76 check-ins done today");
    expect(within(wellness).getByTestId("vd-vcard-wellness-week")).toHaveTextContent("522 this week");
    expect(within(wellness).getByTestId("vd-vcard-staff-hours")).toHaveTextContent("≈ 69.6 staff hours saved this week");
    expect(within(wellness).getByTestId("vd-vcard-staff-hours")).toHaveTextContent("estimate");
    expect(within(wellness).getByTestId("vd-value-basis")).toHaveTextContent(
      "Estimate: an 8-minute walk-and-check per call avoided; synthetic, not a time study.",
    );

    const missions = within(value).getByTestId("vd-vcard-missions");
    expect(within(missions).getByRole("heading", { name: "Missions & community feedback" })).toBeInTheDocument();
    expect(within(missions).getByTestId("vd-vcard-missions-week")).toHaveTextContent("137 missions completed this week");
    expect(missions).toHaveTextContent("Community feedback on events and meals lands here next.");

    const satisfaction = within(value).getByTestId("vd-vcard-satisfaction");
    expect(within(satisfaction).getByRole("heading", { name: "Satisfaction & staying power" })).toBeInTheDocument();
    expect(within(satisfaction).getByTestId("vd-vcard-yes-rate")).toHaveTextContent(
      "62% said yes to “did you enjoy today's call?”",
    );
    expect(within(satisfaction).getByTestId("vd-vcard-engagement")).toHaveTextContent(
      "96% engagement — 96 of 100 residents picked up at least one call",
    );
    expect(within(satisfaction).getByTestId("vd-vcard-avg-call")).toHaveTextContent("8.0 min average call");

    // "How this is counted" is collapsed until pressed; it explains the estimate and thresholds.
    const toggle = within(value).getByTestId("vd-value-info-toggle");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(value).queryByTestId("vd-value-notes")).toBeNull();
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const notes = within(value).getByTestId("vd-value-notes");
    expect(notes).toHaveTextContent(VALUE.staff_hours_saved_basis);
    expect(notes).toHaveTextContent("4,043 minutes");
    expect(notes).toHaveTextContent("residents who picked up at least one call".replace(/^r/, "R"));
    fireEvent.click(toggle);
    expect(within(value).queryByTestId("vd-value-notes")).toBeNull();
  });

  it("renders value numbers from the API, not from constants in the component", async () => {
    const other = {
      ...VALUE,
      minutes_in_conversation: 1234.4,
      wow_pct: -2.5,
      checkins_completed_today: 12,
      checkins_completed_week: 88,
      staff_hours_saved_week: 11.7,
      missions_completed_week: 9,
      engagement_rate: 0.5,
      checkin_yes_rate: 0.4,
      avg_call_duration_min: 5.25,
      residents_talked: 50,
      residents_total: 100,
    };
    mockApi({ "/api/v2/portfolio": { body: { ...WITH_TODAY, value: other } } });
    renderApp("/value");
    await screen.findByTestId("vd-value");

    expect(screen.getByTestId("vd-value-headline")).toHaveTextContent("1,234 minutes in conversation this week");
    expect(screen.getByTestId("vd-value-wow")).toHaveTextContent("−2.5% vs last week");
    expect(screen.getByTestId("vd-value-wow").className).toContain("is-down");
    expect(screen.getByTestId("vd-value-reach")).toHaveTextContent("50 of 100 residents");
    expect(screen.getByTestId("vd-vcard-wellness-today")).toHaveTextContent("12 check-ins done today");
    expect(screen.getByTestId("vd-vcard-wellness-week")).toHaveTextContent("88 this week");
    expect(screen.getByTestId("vd-vcard-staff-hours")).toHaveTextContent("≈ 11.7 staff hours saved this week");
    expect(screen.getByTestId("vd-vcard-missions-week")).toHaveTextContent("9 missions completed this week");
    expect(screen.getByTestId("vd-vcard-yes-rate")).toHaveTextContent("40% said yes");
    expect(screen.getByTestId("vd-vcard-engagement")).toHaveTextContent("50% engagement");
    expect(screen.getByTestId("vd-vcard-avg-call")).toHaveTextContent("5.3 min average call");
  });

  it("shows an honest empty state for the value strip when value is null or missing", async () => {
    mockApi({ "/api/v2/portfolio": { body: { ...WITH_TODAY, value: null } } });
    const first = renderApp("/value");
    const empty = await screen.findByTestId("vd-value-empty");
    expect(empty).toHaveTextContent("No value summary yet");
    expect(screen.queryByTestId("vd-value-headline")).toBeNull();
    expect(screen.queryByTestId("vd-vcard-wellness")).toBeNull();
    first.unmount();

    // An older API without the key at all is treated the same way.
    mockApi({ "/api/v2/portfolio": { body: WITH_TODAY } });
    renderApp("/value");
    expect(await screen.findByTestId("vd-value-empty")).toHaveTextContent("No value summary yet");
  });
});
