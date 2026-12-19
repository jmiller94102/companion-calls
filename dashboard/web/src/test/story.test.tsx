import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import story from "./fixtures/story.json";
import { mockApi, renderApp } from "./helpers";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Story landing", () => {
  it("shows the fake-data banner, the hero number, the proof row and the story card from the API", async () => {
    mockApi({ "/api/v2/story": { body: story } });
    renderApp("/story");

    expect(await screen.findByRole("heading", { name: /A daily phone call she actually looks forward to/i })).toBeInTheDocument();

    // Data-mode banner is always visible and names the mode.
    const banner = screen.getByTestId("data-mode-banner");
    expect(banner).toHaveTextContent("FAKE DATA");
    expect(banner).toHaveTextContent("Research prototype, not a diagnosis.");

    // Hero number is minutes in conversation (count-up resolves to the API value).
    expect(screen.getByTestId("hero-minutes")).toHaveTextContent("179.1");
    expect(screen.getByText(/\+65\.4 min vs last week/)).toBeInTheDocument();

    // Four hero tiles + proof row.
    expect(screen.getByText("Calls answered")).toBeInTheDocument();
    expect(screen.getByText("Needs a person")).toBeInTheDocument();
    expect(screen.getAllByText("Clinician flag").length).toBeGreaterThan(0);
    expect(screen.getByText("Memory recall")).toBeInTheDocument();
    expect(screen.getByText("4.26")).toBeInTheDocument();
    expect(screen.getByText("0.75")).toBeInTheDocument();
    expect(screen.getByText("Meets target")).toBeInTheDocument();

    // Story card with both residents and a link to the flag evidence.
    expect(screen.getByRole("heading", { name: /Sixty days of calls/ })).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: /See how it was caught/i });
    expect(links.some((a) => a.getAttribute("href") === "/flags/fa4e0000-0000-0000-0000-00000000f101")).toBe(true);

    // Collapsed below the fold: content is not rendered until opened.
    expect(screen.getByText("Family updates")).toBeInTheDocument();
    expect(screen.queryByText("Mission coverage")).toBeInTheDocument();
    expect(screen.queryByText(/Family emails carry moments/)).not.toBeInTheDocument();
  });

  it("shows the error state and recovers on retry, keeping the data-mode banner", async () => {
    let calls = 0;
    mockApi({
      "/api/v2/story": () => {
        calls += 1;
        if (calls === 1) {
          return {
            status: 503,
            body: { error: "something_went_wrong", detail: "Cannot read the database. Try again shortly.", data_mode: "fake", sources: ["fake"] },
          };
        }
        return { body: story };
      },
    });
    renderApp("/story");

    expect(await screen.findByText("Could not load the story")).toBeInTheDocument();
    expect(screen.getByText("Cannot read the database. Try again shortly.")).toBeInTheDocument();
    expect(screen.getByTestId("data-mode-banner")).toHaveTextContent("FAKE DATA");

    fireEvent.click(screen.getByRole("button", { name: /Try again/i }));
    expect(await screen.findByRole("heading", { name: /A daily phone call she actually looks forward to/i })).toBeInTheDocument();
  });

  it("shows the empty state when the API reports no calls in this data mode", async () => {
    mockApi({
      "/api/v2/story": {
        body: {
          ...story,
          hero: null,
          calls: null,
          engagement: null,
          story_card: null,
          collapsed: null,
          reason: "no calls in this data mode",
        },
      },
    });
    renderApp("/story");
    expect(await screen.findByText("No calls in this data mode yet")).toBeInTheDocument();
    expect(screen.getByText(/no calls in this data mode/)).toBeInTheDocument();
  });

  it("opens the collapsed family updates on click", async () => {
    mockApi({ "/api/v2/story": { body: story } });
    renderApp("/story");
    const trigger = await screen.findByRole("button", { name: /Family updates/i });
    expect(screen.queryByText(/Family emails carry moments/)).not.toBeInTheDocument();
    fireEvent.click(trigger);
    await waitFor(() => expect(screen.getByText(/Family emails carry moments/)).toBeInTheDocument());
  });

  it("renders in live mode with a null-excerpt alert and no decline story (no crash)", async () => {
    // Live mode sends alerts whose excerpt is null (guardrail_fail rows) and no story card.
    const live = {
      ...story,
      data_mode: "live",
      needs_a_person: {
        ...story.needs_a_person,
        open_clinician_flags: 0,
        flags: [],
        items: [
          {
            alert_id: "a1",
            resident_id: "r1",
            resident: "Howard",
            level: "same_day",
            kind: "guardrail_fail",
            status: "open",
            created_at: "2026-12-18T23:29:32+00:00",
            call_id: "c1",
            turn_no: 2,
            excerpt: null,
            companion_said: null,
          },
        ],
      },
      story_card: { ...story.story_card, declining: null },
    };
    mockApi({ "/api/v2/story": { body: live } });
    renderApp("/story");

    expect(await screen.findByRole("heading", { name: /A daily phone call she actually looks forward to/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Alert lifecycle/i }));
    expect(await screen.findByText("No excerpt was saved for this alert.")).toBeInTheDocument();
    expect(screen.getByText(/No decline story/i)).toBeInTheDocument();
  });
});
