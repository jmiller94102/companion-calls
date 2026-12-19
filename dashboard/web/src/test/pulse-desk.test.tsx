import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PulseBoard, PulseBoardItem } from "@/lib/types";
import pulseBoardFixture from "./fixtures/pulse-board.json";
import portfolio from "./fixtures/portfolio.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Pulse — the "Pulse desk" (redesign/05-pulse-family-desk.md §1).
 * Fixture: the real GET /api/v2/pulse-board payload from the seeded fake cohort
 * (5 topics; needs-response first: Movie matinee, Chair yoga, soup; 0 addressed).
 * ------------------------------------------------------------------------- */

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

const BOARD = (pulseBoardFixture as { pulse_board: PulseBoard }).pulse_board;
const MATINEE = BOARD.items[0]!;
const REPORT_RESIDENT = "res-report-1";
const REPORT_ITEM: PulseBoardItem = {
  id: "p-report-1",
  type: "report",
  title: "Feedback on the Fireworks Nexus Buildathon",
  summary: "Residents liked the hands-on demos and asked for a second session on the community projects.",
  responses: 1,
  sentiment: "positive",
  themes: ["hands-on demos", "community projects"],
  quote: "The robot demo was the highlight of my week.",
  quote_is_synthetic: true,
  week_start: "2026-11-30",
  week_end: "2026-12-06",
  addressed: false,
  addressed_at: null,
  action_note: null,
  addressed_by: null,
  mission_id: "m-fireworks",
  resident_id: REPORT_RESIDENT,
  call_date: "2026-12-05",
};
const DIR = [{ id: REPORT_RESIDENT, name: "Howard Cohort", room: "G-221", floor: 3, floor_label: "Floor 3" }];
const PORTFOLIO_WITH_DIR = { ...portfolio, directory: DIR };

interface Reply {
  status?: number;
  body: unknown;
}

function stubFetch(handler: (method: string, url: string, body: unknown) => Reply) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    let body: unknown = null;
    if (typeof init?.body === "string") {
      try {
        body = JSON.parse(init.body);
      } catch {
        body = init.body;
      }
    }
    const r = handler(method, url, body);
    return new Response(JSON.stringify(r.body), {
      status: r.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

function boardReply(board: PulseBoard | null = BOARD): Reply {
  return { body: { pulse_board: board, data_mode: "fake", sources: ["fake"] } };
}

function baseHandler(over: (method: string, url: string, body: unknown) => Reply | null, board: PulseBoard | null = BOARD) {
  return (method: string, url: string, body: unknown): Reply => {
    const custom = over(method, url, body);
    if (custom) return custom;
    if (method === "GET" && url === "/api/v2/pulse-board") return boardReply(board);
    if (method === "GET" && url === "/api/v2/portfolio") return { body: PORTFOLIO_WITH_DIR };
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  };
}

function summarise(board: PulseBoard): PulseBoard {
  const needs = board.items.filter((i) => !i.addressed && (i.sentiment === "mixed" || i.sentiment === "negative"));
  board.summary = {
    topics: board.items.length,
    responses: board.items.reduce((n, i) => n + i.responses, 0),
    needs_response: needs.length,
    addressed: board.items.filter((i) => i.addressed).length,
    needs_response_title: needs[0]?.title ?? null,
  };
  return board;
}

/** Apply an address / reopen op to a cloned board the way the backend does. */
function applyOp(board: PulseBoard, id: string, body: unknown): PulseBoard {
  const next = clone(board);
  const item = next.items.find((i) => i.id === id)!;
  const op = (body as { op?: string }).op;
  if (op === "address") {
    const b = body as { note: string; by?: string };
    item.addressed = true;
    item.action_note = b.note;
    item.addressed_by = b.by ?? "Activity coordinator";
    item.addressed_at = "2026-12-06T10:30:00+00:00";
  } else if (op === "reopen") {
    item.addressed = false;
    item.action_note = null;
    item.addressed_by = null;
    item.addressed_at = null;
  }
  return summarise(next);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Pulse desk — summary, rail and workspace", () => {
  it("renders the four summary tiles from the board summary", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/pulse");
    const strip = await screen.findByTestId("vd-pb-strip");
    expect(within(strip).getByTestId("vd-pb-tile-topics")).toHaveTextContent("Topics this week");
    expect(within(strip).getByTestId("vd-pb-tile-topics")).toHaveTextContent("5");
    expect(within(strip).getByTestId("vd-pb-tile-responses")).toHaveTextContent("Residents gave feedback");
    expect(within(strip).getByTestId("vd-pb-tile-responses")).toHaveTextContent("92");
    const needs = within(strip).getByTestId("vd-pb-tile-needs");
    expect(needs).toHaveAttribute("data-urgent", "true");
    expect(needs).toHaveTextContent("Needs a response");
    expect(needs).toHaveTextContent("3");
    expect(needs).toHaveTextContent("Movie matinee · 3 topics waiting");
    expect(within(strip).getByTestId("vd-pb-tile-addressed")).toHaveTextContent("Addressed");
    expect(within(strip).getByTestId("vd-pb-tile-addressed")).toHaveTextContent("0");
  });

  it("lists the topics needs-response first and selects Movie matinee by default", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-strip");
    const rail = screen.getByTestId("vd-pb-rail");
    const rows = within(rail).getAllByTestId("vd-pb-rail-row");
    expect(rows).toHaveLength(5);
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(rows[0]).toHaveAttribute("data-sentiment", "negative");
    expect(rows[0]).toHaveTextContent("Movie matinee");
    expect(rows[0]).toHaveTextContent("11 residents");
    expect(within(rows[0]!).getByTestId("vd-pb-row-sentiment")).toHaveTextContent("Negative");
    expect(within(rows[0]!).getByTestId("vd-pb-row-type")).toHaveTextContent("Event");
    expect(rows[1]).toHaveTextContent("Chair yoga");
    expect(rows[4]).toHaveTextContent("Sunday roast lunch");
    expect(within(rail).getByTestId("vd-pb-rail-count")).toHaveTextContent("5 of 5");

    const ws = screen.getByTestId("vd-pb-workspace");
    expect(within(ws).getByTestId("vd-pb-title")).toHaveTextContent("Movie matinee");
    expect(within(ws).getByTestId("vd-pb-type")).toHaveTextContent("Event");
    expect(within(ws).getByTestId("vd-pb-sentiment")).toHaveTextContent("Negative");
    expect(within(ws).getByTestId("vd-pb-week")).toHaveTextContent("Nov 30 – Dec 6");
    expect(within(ws).getByTestId("vd-pb-responses")).toHaveTextContent("11 residents gave feedback");
    expect(within(ws).getByTestId("vd-pb-summary")).toHaveTextContent(
      "Residents liked the film, but several said the volume was too loud.",
    );
    expect(within(ws).getByTestId("vd-pb-quote")).toHaveTextContent("“Good picture, but I could hardly hear the quiet parts.”");
    expect(within(ws).getByTestId("vd-pb-quote-who")).toHaveTextContent("— a resident said");
    expect(within(ws).getByTestId("vd-pb-quote-note")).toHaveTextContent(BOARD.quote_note);
    const themes = within(ws).getByTestId("vd-pb-themes");
    expect(themes).toHaveTextContent("film choice");
    expect(themes).toHaveTextContent("volume");
    expect(themes).toHaveTextContent("seating");
  });
});

describe("Pulse desk — what we did about it", () => {
  it("keeps Mark addressed disabled until the note has text and shows inline validation on blur", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-workspace");
    const btn = screen.getByTestId("vd-pb-address-btn");
    expect(btn).toBeDisabled();
    const note = screen.getByTestId("vd-pb-note");
    fireEvent.blur(note);
    expect(screen.getByTestId("vd-pb-note-error")).toHaveTextContent("Write a line about what was done first.");
    fireEvent.change(note, { target: { value: "   " } });
    expect(btn).toBeDisabled();
    fireEvent.change(note, { target: { value: "Asked the team to lower the volume." } });
    expect(btn).toBeEnabled();
    expect(screen.queryByTestId("vd-pb-note-error")).toBeNull();
  });

  it("addresses the topic with PATCH {op:'address', note, by} and updates the workspace and summary", async () => {
    let board: PulseBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/pulse/${MATINEE.id}`) {
          board = applyOp(board, MATINEE.id, body);
          return { body: { item: board.items[0], pulse_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-workspace");

    fireEvent.change(screen.getByTestId("vd-pb-note"), {
      target: { value: "  Asked the activities team to lower the volume for the next matinee.  " },
    });
    fireEvent.change(screen.getByTestId("vd-pb-by"), { target: { value: "Wellness director" } });
    fireEvent.click(screen.getByTestId("vd-pb-address-btn"));

    await waitFor(() => expect(screen.getByTestId("vd-pb-addressed")).toBeInTheDocument());
    const patchCall = fetchFn.mock.calls.find(([, init]) => (init?.method ?? "GET") === "PATCH");
    expect(patchCall).toBeTruthy();
    expect(patchCall![0]).toBe(`/api/v2/pulse/${MATINEE.id}`);
    expect(JSON.parse(String(patchCall![1]!.body))).toEqual({
      op: "address",
      note: "Asked the activities team to lower the volume for the next matinee.",
      by: "Wellness director",
    });

    const addressed = screen.getByTestId("vd-pb-addressed");
    expect(within(addressed).getByTestId("vd-pb-action-note")).toHaveTextContent(
      "Asked the activities team to lower the volume for the next matinee.",
    );
    expect(within(addressed).getByTestId("vd-pb-action-meta")).toHaveTextContent("Addressed by Wellness director · Dec 6");
    expect(screen.getByTestId("vd-pb-addressed-chip")).toHaveTextContent("Addressed");
    expect(screen.queryByTestId("vd-pb-note")).toBeNull();

    // Summary strip and rail follow the board.
    await waitFor(() => expect(screen.getByTestId("vd-pb-tile-addressed")).toHaveTextContent("1"));
    const needs = screen.getByTestId("vd-pb-tile-needs");
    await waitFor(() => expect(needs).toHaveTextContent("2"));
    expect(needs).toHaveTextContent("Chair yoga · 2 topics waiting");
    expect(within(screen.getByTestId("vd-pb-rail")).getByTestId("vd-pb-row-addressed")).toHaveTextContent("Addressed");
  });

  it("reopens an addressed topic with PATCH {op:'reopen'} and brings the form back", async () => {
    const addressedBoard = applyOp(clone(BOARD), MATINEE.id, { op: "address", note: "Team told.", by: "Care team" });
    let board: PulseBoard = addressedBoard;
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/pulse/${MATINEE.id}`) {
          board = applyOp(board, MATINEE.id, body);
          return { body: { item: board.items[0], pulse_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-addressed");
    expect(screen.getByTestId("vd-pb-action-meta")).toHaveTextContent("Addressed by Care team · Dec 6");
    fireEvent.click(screen.getByTestId("vd-pb-reopen-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-pb-note")).toBeInTheDocument());
    const patchCall = fetchFn.mock.calls.find(([, init]) => (init?.method ?? "GET") === "PATCH");
    expect(JSON.parse(String(patchCall![1]!.body))).toEqual({ op: "reopen" });
    expect(screen.queryByTestId("vd-pb-addressed")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("vd-pb-tile-addressed")).toHaveTextContent("0"));
  });

  it("shows the server error inline when an action fails", async () => {
    stubFetch(
      baseHandler((method, url) => {
        if (method === "PATCH" && url === `/api/v2/pulse/${MATINEE.id}`) {
          return { status: 400, body: { error: "bad_request", detail: "Write a line about what was done first." } };
        }
        return null;
      }),
    );
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-workspace");
    fireEvent.change(screen.getByTestId("vd-pb-note"), { target: { value: "Lowered the volume." } });
    fireEvent.click(screen.getByTestId("vd-pb-address-btn"));
    expect(await screen.findByTestId("vd-pb-action-error")).toHaveTextContent("Write a line about what was done first.");
    expect(screen.queryByTestId("vd-pb-addressed")).toBeNull();
  });
});

describe("Pulse desk — filters, report rows and states", () => {
  it("filters by status and type and searches titles", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-strip");
    const rail = screen.getByTestId("vd-pb-rail");
    const rows = () => within(rail).getAllByTestId("vd-pb-rail-row");

    fireEvent.click(screen.getByTestId("vd-pb-filter-needs"));
    expect(screen.getByTestId("vd-pb-filter-needs")).toHaveAttribute("aria-pressed", "true");
    expect(rows()).toHaveLength(3);

    fireEvent.click(screen.getByTestId("vd-pb-filter-meals"));
    expect(rows()).toHaveLength(2);
    expect(rows()[0]).toHaveTextContent("New dining menu — soup of the day");

    fireEvent.click(screen.getByTestId("vd-pb-filter-events"));
    expect(rows()).toHaveLength(3);

    fireEvent.click(screen.getByTestId("vd-pb-filter-addressed"));
    expect(within(rail).getByTestId("vd-pb-rail-empty")).toHaveTextContent("No topics match.");

    fireEvent.click(screen.getByTestId("vd-pb-filter-all"));
    fireEvent.change(screen.getByTestId("vd-pb-search"), { target: { value: "yoga" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("Chair yoga");
    expect(screen.getByTestId("vd-pb-title")).toHaveTextContent("Chair yoga");
  });

  it("renders a mission report row with its resident attribution, mission link and resident link", async () => {
    const withReport = clone(BOARD);
    withReport.items.push(REPORT_ITEM);
    summarise(withReport);
    stubFetch(baseHandler(() => null, withReport));
    renderApp("/pulse");
    await screen.findByTestId("vd-pb-strip");
    const rows = within(screen.getByTestId("vd-pb-rail")).getAllByTestId("vd-pb-rail-row");
    expect(rows).toHaveLength(6);
    const reportRow = rows.find((r) => r.textContent?.includes("Feedback on the Fireworks Nexus Buildathon"))!;
    expect(within(reportRow).getByTestId("vd-pb-row-type")).toHaveTextContent("Mission report");
    fireEvent.click(reportRow);

    const ws = await screen.findByTestId("vd-pb-workspace");
    expect(within(ws).getByTestId("vd-pb-type")).toHaveTextContent("Mission report");
    expect(within(ws).getByTestId("vd-pb-summary")).toHaveTextContent(REPORT_ITEM.summary!);
    expect(within(ws).getByTestId("vd-pb-quote")).toHaveTextContent("“The robot demo was the highlight of my week.”");
    expect(within(ws).getByTestId("vd-pb-themes")).toHaveTextContent("hands-on demos");
    expect(within(ws).getByTestId("vd-pb-responses")).toHaveTextContent("1 resident gave feedback");
    expect(within(ws).getByTestId("vd-pb-sentiment")).toHaveTextContent("Positive");
    await waitFor(() =>
      expect(within(ws).getByTestId("vd-pb-quote-who")).toHaveTextContent(
        "— Howard Cohort · G-221 · Floor 3 · from their call on Dec 5",
      ),
    );
    expect(within(ws).getByTestId("vd-pb-mission-link")).toHaveAttribute("href", "/missions");
    expect(within(ws).getByTestId("vd-pb-mission-link")).toHaveTextContent("Mission · Feedback on the Fireworks Nexus Buildathon");
    expect(within(ws).getByTestId("vd-pb-resident-link")).toHaveAttribute("href", `/everyone/${REPORT_RESIDENT}`);
  });

  it("shows the honest empty state in live mode (null board)", async () => {
    stubFetch(baseHandler(() => null, null));
    renderApp("/pulse");
    expect(await screen.findByTestId("vd-pb-empty")).toHaveTextContent("Community feedback appears with the community dataset.");
    expect(screen.getByTestId("quiet-pulse-page")).toHaveTextContent("Resident feedback · this week");
    expect(screen.queryByTestId("vd-pb-rail")).toBeNull();
  });

  it("shows an error with retry when the board fails, then renders on retry", async () => {
    let calls = 0;
    stubFetch(
      baseHandler((method, url) => {
        if (method === "GET" && url === "/api/v2/pulse-board") {
          calls += 1;
          return calls === 1
            ? { status: 500, body: { error: "server_error", detail: "Something broke." } }
            : boardReply(BOARD);
        }
        return null;
      }),
    );
    renderApp("/pulse");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load community pulse");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-pb-strip")).toBeInTheDocument();
  });
});
