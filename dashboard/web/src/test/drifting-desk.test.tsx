import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DriftingBoard, DriftingBoardItem } from "@/lib/types";
import driftingBoardFixture from "./fixtures/drifting-board.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Drifting — the "Drifting desk" (redesign/06-alerts-drifting-desk.md §2).
 * Fixture: the real GET /api/v2/drifting-board payload from the seeded fake cohort
 * (8 residents drifting down, most negative first: Gerald Cohort −100%, usual 24.0 min).
 * ------------------------------------------------------------------------- */

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

const BOARD = (driftingBoardFixture as { drifting_board: DriftingBoard }).drifting_board;
const GERALD = BOARD.items[0]!;
const SYLVIA = BOARD.items[4]!; // −87.5%
const NOW = "2026-12-06T10:30:00+00:00";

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

function boardReply(board: DriftingBoard | null = BOARD): Reply {
  return { body: { drifting_board: board, data_mode: "fake", sources: ["fake"] } };
}

function baseHandler(
  over: (method: string, url: string, body: unknown) => Reply | null,
  board: DriftingBoard | null = BOARD,
) {
  return (method: string, url: string, body: unknown): Reply => {
    const custom = over(method, url, body);
    if (custom) return custom;
    if (method === "GET" && url === "/api/v2/drifting-board") return boardReply(board);
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  };
}

/** Recompute the summary the way the backend does; dismissed residents leave the drifting count. */
function summarise(board: DriftingBoard): DriftingBoard {
  const listed = board.items.filter((i) => i.status !== "dismissed");
  const biggest = listed.reduce<DriftingBoardItem | null>(
    (best, i) => (best == null || (i.delta_pct ?? 0) < (best.delta_pct ?? 0) ? i : best),
    null,
  );
  board.summary = {
    drifting: listed.length,
    down: listed.filter((i) => i.direction === "down").length,
    up: listed.filter((i) => i.direction === "up").length,
    open: board.items.filter((i) => i.status === "open").length,
    watching: board.items.filter((i) => i.status === "watching").length,
    checked_in: board.items.filter((i) => i.status === "checked_in").length,
    dismissed: board.items.filter((i) => i.status === "dismissed").length,
    biggest_drop_name: biggest?.name ?? null,
    biggest_drop_pct: biggest?.delta_pct ?? null,
    biggest_drop_resident_id: biggest?.resident_id ?? null,
  };
  const rank = (i: DriftingBoardItem) =>
    i.status === "open" ? 0 : i.status === "watching" ? 1 : i.status === "checked_in" ? 2 : 3;
  board.items.sort((a, b) => rank(a) - rank(b));
  return board;
}

/** Apply a watch / checked_in / dismiss / reopen op to a cloned board the way the backend does. */
function applyOp(board: DriftingBoard, residentId: string, body: unknown): DriftingBoard {
  const next = clone(board);
  const item = next.items.find((i) => i.resident_id === residentId)!;
  const op = (body as { op?: string }).op;
  const note = (body as { note?: string }).note;
  if (op === "watch") {
    item.status = "watching";
    item.note = null;
    item.updated_at = NOW;
  } else if (op === "checked_in") {
    item.status = "checked_in";
    item.note = note ?? null;
    item.updated_at = NOW;
  } else if (op === "dismiss") {
    item.status = "dismissed";
    item.note = note ?? null;
    item.updated_at = NOW;
  } else if (op === "reopen") {
    item.status = "open";
    item.note = null;
    item.updated_at = null;
  }
  return summarise(next);
}

function patchCalls(fetchFn: ReturnType<typeof stubFetch>) {
  return fetchFn.mock.calls.filter(([, init]) => (init?.method ?? "GET") === "PATCH");
}

function boardWith(ops: { resident_id: string; body: unknown }[]): DriftingBoard {
  let board: DriftingBoard = clone(BOARD);
  for (const o of ops) board = applyOp(board, o.resident_id, o.body);
  return board;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Drifting desk — summary, rail and workspace", () => {
  it("renders the four summary tiles from the board summary", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/drifting");
    const strip = await screen.findByTestId("vd-db-strip");
    expect(within(strip).getByTestId("vd-db-tile-drifting")).toHaveTextContent("Drifting");
    expect(within(strip).getByTestId("vd-db-tile-drifting")).toHaveTextContent("8");
    const biggest = within(strip).getByTestId("vd-db-tile-biggest");
    expect(biggest.className).toContain("is-drift");
    expect(biggest).toHaveTextContent("Biggest drop");
    expect(biggest).toHaveTextContent("−100% · Gerald Cohort");
    expect(within(strip).getByTestId("vd-db-tile-watching")).toHaveTextContent("Watching");
    expect(within(strip).getByTestId("vd-db-tile-watching")).toHaveTextContent("0");
    expect(within(strip).getByTestId("vd-db-tile-checked")).toHaveTextContent("Checked in");
    expect(within(strip).getByTestId("vd-db-tile-checked")).toHaveTextContent("0");
    expect(within(strip).getByTestId("vd-db-dismissed-sub")).not.toHaveTextContent("dismissed");

    const page = screen.getByTestId("quiet-drifting-page");
    expect(within(page).getByRole("heading", { level: 1, name: "Drifting from their usual" })).toBeInTheDocument();
    expect(page).toHaveTextContent("Talk time, gently · this week");
    expect(page).toHaveTextContent("Residents whose talk time moved away from their own usual week — and what the community did about it.");
  });

  it("lists residents with delta chips and opens the first resident's weeks against their usual", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/drifting");
    await screen.findByTestId("vd-db-strip");
    const rail = screen.getByTestId("vd-db-rail");
    const rows = within(rail).getAllByTestId("vd-db-rail-row");
    expect(rows).toHaveLength(8);
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(rows[0]).toHaveTextContent("Gerald Cohort");
    expect(rows[0]).toHaveTextContent("S-118 · Floor 9");
    expect(within(rows[0]!).getByTestId("vd-db-row-delta")).toHaveTextContent("Down 100%");
    expect(within(rows[0]!).getByTestId("vd-db-row-delta").className).toContain("is-down");
    expect(within(rows[0]!).queryByTestId("vd-db-row-status")).toBeNull();
    expect(within(rail).getByTestId("vd-db-rail-count")).toHaveTextContent("8 of 8");

    const ws = screen.getByTestId("vd-db-workspace");
    expect(ws).toHaveAttribute("data-resident-id", GERALD.resident_id);
    expect(ws).toHaveAttribute("data-status", "open");
    expect(within(ws).getByTestId("vd-db-title")).toHaveTextContent("Gerald Cohort");
    expect(within(ws).getByTestId("vd-db-direction")).toHaveTextContent("Down");
    expect(within(ws).getByTestId("vd-db-delta")).toHaveTextContent("−100% vs usual");
    expect(within(ws).getByTestId("vd-db-status")).toHaveTextContent("Needs a look");
    expect(within(ws).getByTestId("vd-db-where")).toHaveTextContent("S-118 · Floor 9");
    expect(within(ws).getByTestId("vd-db-resident-link")).toHaveAttribute("href", `/everyone/${GERALD.resident_id}`);
    expect(within(ws).getByTestId("vd-db-latest")).toHaveTextContent("0.0 min");

    // The chart: 4 bars from weeks[], a dashed usual line at usual_min with its label, week labels.
    const chart = within(ws).getByTestId("vd-db-chart");
    expect(chart.tagName.toLowerCase()).toBe("svg");
    const bars = within(chart).getAllByTestId("vd-db-bar");
    expect(bars.map((b) => b.getAttribute("data-minutes"))).toEqual(["21.9", "19.6", "30.6", "0"]);
    expect(bars[3]!.getAttribute("class")).toContain("vd-db-bar--latest");
    const usual = within(chart).getByTestId("vd-db-usual-line");
    expect(usual.getAttribute("stroke-dasharray")).toBe("4 4");
    expect(within(chart).getByTestId("vd-db-usual-label")).toHaveTextContent("Usual 24.0 min");
    expect(Array.from(chart.querySelectorAll(".vd-db-week-label")).map((n) => n.textContent)).toEqual(["Nov 9", "16", "23", "30"]);
    // Reduced motion (test setup): bars are at full height, not stuck at scaleY(0).
    expect(bars[0]!.style.transform === "" || bars[0]!.style.transform === "scaleY(1)").toBe(true);

    expect(within(ws).getByTestId("vd-db-reason")).toHaveTextContent(GERALD.reason);
    expect(within(ws).getByTestId("vd-db-rule")).toHaveTextContent(
      "Drifting is talk time against each resident's own usual — not a diagnosis.",
    );
    expect(within(ws).getByTestId("vd-db-watch-btn")).toHaveTextContent("Watching");
    expect(within(ws).getByTestId("vd-db-checkin-btn")).toHaveTextContent("Checked in");
    expect(within(ws).getByTestId("vd-db-dismiss-btn")).toHaveTextContent("Nothing to worry about");
    expect(within(ws).queryByTestId("vd-db-state")).toBeNull();
  });

  it("shows an upward move with the good tone and a positive delta", async () => {
    const board: DriftingBoard = clone(BOARD);
    const up = board.items[3]!;
    up.direction = "up";
    up.delta_pct = 25;
    up.latest_min = 30;
    up.reason = "Talked 30.0 min this week, up from their usual 24.0 min.";
    board.items.unshift(up);
    summarise(board);
    stubFetch(baseHandler(() => null, board));
    renderApp("/drifting");
    await screen.findByTestId("vd-db-strip");
    const ws = screen.getByTestId("vd-db-workspace");
    expect(within(ws).getByTestId("vd-db-direction")).toHaveTextContent("Up");
    expect(within(ws).getByTestId("vd-db-direction").className).toContain("vd-status-chip--good");
    expect(within(ws).getByTestId("vd-db-delta")).toHaveTextContent("+25% vs usual");
    expect(within(ws).getByTestId("vd-db-chart")).toHaveAttribute("data-direction", "up");
    expect(within(ws).getByTestId("vd-db-reason")).toHaveTextContent("Talked 30.0 min this week, up from their usual 24.0 min.");
    const rows = within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row");
    expect(rows[0]).toHaveTextContent(up.name);
    expect(within(rows[0]!).getByTestId("vd-db-row-delta")).toHaveTextContent("Up 25%");
    expect(within(rows[0]!).getByTestId("vd-db-row-delta").className).toContain("is-up");
  });

  it("searches names and rooms and filters by status", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/drifting");
    await screen.findByTestId("vd-db-strip");
    const rail = screen.getByTestId("vd-db-rail");
    const rows = () => within(rail).getAllByTestId("vd-db-rail-row");

    fireEvent.click(screen.getByTestId("vd-db-filter-open"));
    expect(screen.getByTestId("vd-db-filter-open")).toHaveAttribute("aria-pressed", "true");
    expect(rows()).toHaveLength(8);

    fireEvent.click(screen.getByTestId("vd-db-filter-watching"));
    expect(within(rail).getByTestId("vd-db-rail-empty")).toHaveTextContent("No residents match.");
    expect(within(rail).getByTestId("vd-db-rail-count")).toHaveTextContent("0 of 8");

    fireEvent.click(screen.getByTestId("vd-db-filter-checked"));
    expect(within(rail).getByTestId("vd-db-rail-empty")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("vd-db-filter-dismissed"));
    expect(within(rail).getByTestId("vd-db-rail-empty")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("vd-db-filter-all"));
    fireEvent.change(screen.getByTestId("vd-db-search"), { target: { value: "gerald" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("Gerald Cohort");

    fireEvent.change(screen.getByTestId("vd-db-search"), { target: { value: SYLVIA.room! } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent(SYLVIA.name);
    await waitFor(() => expect(screen.getByTestId("vd-db-title")).toHaveTextContent(SYLVIA.name));

    fireEvent.change(screen.getByTestId("vd-db-search"), { target: { value: "no such resident" } });
    expect(within(rail).getByTestId("vd-db-rail-empty")).toBeInTheDocument();
  });
});

describe("Drifting desk — what we did about it", () => {
  it("marks a resident as Watching with PATCH {op:'watch'} and updates the strip and well", async () => {
    let board: DriftingBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${GERALD.resident_id}`) {
          board = applyOp(board, GERALD.resident_id, body);
          return {
            body: {
              item: board.items.find((i) => i.resident_id === GERALD.resident_id),
              drifting_board: board,
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return null;
      }, board),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");

    fireEvent.click(screen.getByTestId("vd-db-watch-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-db-state")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(calls).toHaveLength(1);
    expect(calls[0]![0]).toBe(`/api/v2/drifting/${GERALD.resident_id}`);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({ op: "watch" });

    const ws = screen.getByTestId("vd-db-workspace");
    expect(ws).toHaveAttribute("data-status", "watching");
    expect(within(ws).getByTestId("vd-db-status")).toHaveTextContent("Watching");
    const state = within(ws).getByTestId("vd-db-state");
    expect(state).toHaveAttribute("data-status", "watching");
    expect(state.className).toContain("vd-db-well--watching");
    expect(within(state).getByTestId("vd-db-state-note")).toHaveTextContent("Watching · since Dec 6");
    expect(within(state).getByTestId("vd-db-reopen-btn")).toHaveTextContent("Reopen");
    // The open actions are gone while watching.
    expect(within(ws).queryByTestId("vd-db-watch-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-db-checkin-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-db-dismiss-btn")).toBeNull();

    // Strip and rail follow the returned board; the same resident stays selected.
    await waitFor(() => expect(screen.getByTestId("vd-db-tile-watching")).toHaveTextContent("1"));
    expect(screen.getByTestId("vd-db-tile-drifting")).toHaveTextContent("8");
    const rail = screen.getByTestId("vd-db-rail");
    const row = within(rail).getAllByTestId("vd-db-rail-row").find((r) => r.getAttribute("data-resident-id") === GERALD.resident_id)!;
    expect(row).toHaveAttribute("aria-pressed", "true");
    expect(within(row).getByTestId("vd-db-row-status")).toHaveTextContent("Watching");
  });

  it("records a check-in with an optional note via PATCH {op:'checked_in', note}", async () => {
    let board: DriftingBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${GERALD.resident_id}`) {
          board = applyOp(board, GERALD.resident_id, body);
          return {
            body: {
              item: board.items.find((i) => i.resident_id === GERALD.resident_id),
              drifting_board: board,
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return null;
      }, board),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");

    fireEvent.click(screen.getByTestId("vd-db-checkin-btn"));
    const note = await screen.findByTestId("vd-db-checkin-note");
    expect(screen.getByText("How did it go? (optional)")).toBeInTheDocument();
    expect(patchCalls(fetchFn)).toHaveLength(0);

    // Cancel closes the form without a request.
    fireEvent.change(note, { target: { value: "draft" } });
    fireEvent.click(screen.getByTestId("vd-db-cancel"));
    await waitFor(() => expect(screen.queryByTestId("vd-db-checkin-note")).toBeNull());
    expect(patchCalls(fetchFn)).toHaveLength(0);

    fireEvent.click(screen.getByTestId("vd-db-checkin-btn"));
    const note2 = await screen.findByTestId("vd-db-checkin-note");
    expect((note2 as HTMLTextAreaElement).value).toBe("");
    fireEvent.change(note2, { target: { value: "  Sat with her at lunch; tired but in good spirits.  " } });
    fireEvent.click(screen.getByTestId("vd-db-checkin-save"));

    await waitFor(() => expect(screen.getByTestId("vd-db-state")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(calls).toHaveLength(1);
    expect(calls[0]![0]).toBe(`/api/v2/drifting/${GERALD.resident_id}`);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({
      op: "checked_in",
      note: "Sat with her at lunch; tired but in good spirits.",
    });

    const ws = screen.getByTestId("vd-db-workspace");
    expect(ws).toHaveAttribute("data-status", "checked_in");
    expect(within(ws).getByTestId("vd-db-status")).toHaveTextContent("Checked in");
    const state = within(ws).getByTestId("vd-db-state");
    expect(state.className).toContain("vd-db-well--checked");
    expect(within(state).getByTestId("vd-db-state-note")).toHaveTextContent("Checked in · Dec 6");
    expect(within(state).getByTestId("vd-db-state-note-body")).toHaveTextContent("Sat with her at lunch; tired but in good spirits.");
    expect(within(state).getByTestId("vd-db-reopen-btn")).toBeInTheDocument();
    expect(within(ws).queryByTestId("vd-db-checkin-note")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("vd-db-tile-checked")).toHaveTextContent("1"));
    expect(screen.getByTestId("vd-db-tile-drifting")).toHaveTextContent("8");
  });

  it("dismisses with an optional note via PATCH {op:'dismiss', note}, drops out of Drifting, and reopens", async () => {
    let board: DriftingBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${GERALD.resident_id}`) {
          board = applyOp(board, GERALD.resident_id, body);
          return {
            body: {
              item: board.items.find((i) => i.resident_id === GERALD.resident_id),
              drifting_board: board,
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return null;
      }, board),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");

    fireEvent.click(screen.getByTestId("vd-db-dismiss-btn"));
    const note = await screen.findByTestId("vd-db-dismiss-note");
    fireEvent.change(note, { target: { value: "Away visiting family this week." } });
    fireEvent.click(screen.getByTestId("vd-db-dismiss-save"));

    await waitFor(() => expect(screen.getByTestId("vd-db-state")).toBeInTheDocument());
    expect(JSON.parse(String(patchCalls(fetchFn)[0]![1]!.body))).toEqual({
      op: "dismiss",
      note: "Away visiting family this week.",
    });

    const ws = screen.getByTestId("vd-db-workspace");
    expect(ws).toHaveAttribute("data-status", "dismissed");
    expect(within(ws).getByTestId("vd-db-status")).toHaveTextContent("Dismissed");
    const state = within(ws).getByTestId("vd-db-state");
    expect(state).toHaveAttribute("data-status", "dismissed");
    expect(state.className).toContain("vd-db-well--dismissed");
    expect(within(state).getByTestId("vd-db-state-note")).toHaveTextContent("Dismissed — not shown on the board");
    expect(within(state).getByTestId("vd-db-state-note-body")).toHaveTextContent("Away visiting family this week.");
    expect(within(state).getByTestId("vd-db-reopen-btn")).toHaveTextContent("Reopen");

    // Drifting count drops to 7; the dismissed sub-line appears; the biggest drop moves on.
    await waitFor(() => expect(screen.getByTestId("vd-db-tile-drifting")).toHaveTextContent("7"));
    expect(screen.getByTestId("vd-db-dismissed-sub")).toHaveTextContent("1 dismissed");
    expect(screen.getByTestId("vd-db-tile-biggest")).not.toHaveTextContent("Gerald Cohort");

    // The dismissed row stays in the rail under the Dismissed filter so Reopen is reachable.
    fireEvent.click(screen.getByTestId("vd-db-filter-dismissed"));
    const rail = screen.getByTestId("vd-db-rail");
    const rows = within(rail).getAllByTestId("vd-db-rail-row");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toHaveTextContent("Gerald Cohort");
    expect(within(rows[0]!).getByTestId("vd-db-row-status")).toHaveTextContent("Dismissed");

    // Reopen brings them back to open and clears the note.
    fireEvent.click(screen.getByTestId("vd-db-reopen-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-db-watch-btn")).toBeInTheDocument());
    expect(JSON.parse(String(patchCalls(fetchFn)[1]![1]!.body))).toEqual({ op: "reopen" });
    expect(screen.queryByTestId("vd-db-state")).toBeNull();
    expect(screen.getByTestId("vd-db-status")).toHaveTextContent("Needs a look");
    // The current filter (Dismissed) no longer includes them: the desk switches to All and keeps them selected.
    expect(screen.getByTestId("vd-db-filter-all")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("vd-db-workspace")).toHaveAttribute("data-resident-id", GERALD.resident_id);
    expect(within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row")).toHaveLength(8);
    await waitFor(() => expect(screen.getByTestId("vd-db-tile-drifting")).toHaveTextContent("8"));
    expect(screen.getByTestId("vd-db-dismissed-sub")).not.toHaveTextContent("dismissed");
  });

  it("dismisses without a note when left empty and shows no note body", async () => {
    let board: DriftingBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${SYLVIA.resident_id}`) {
          board = applyOp(board, SYLVIA.resident_id, body);
          return {
            body: {
              item: board.items.find((i) => i.resident_id === SYLVIA.resident_id),
              drifting_board: board,
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return null;
      }, board),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");
    fireEvent.click(within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row")[4]!);
    await waitFor(() => expect(screen.getByTestId("vd-db-title")).toHaveTextContent(SYLVIA.name));
    fireEvent.click(screen.getByTestId("vd-db-dismiss-btn"));
    await screen.findByTestId("vd-db-dismiss-note");
    fireEvent.click(screen.getByTestId("vd-db-dismiss-save"));
    await waitFor(() => expect(screen.getByTestId("vd-db-state")).toBeInTheDocument());
    expect(JSON.parse(String(patchCalls(fetchFn)[0]![1]!.body))).toEqual({ op: "dismiss" });
    expect(screen.queryByTestId("vd-db-state-note-body")).toBeNull();
  });

  it("keeps the selected resident on screen when a filter no longer includes them after an action", async () => {
    let board: DriftingBoard = clone(BOARD);
    stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${GERALD.resident_id}`) {
          board = applyOp(board, GERALD.resident_id, body);
          return {
            body: {
              item: board.items.find((i) => i.resident_id === GERALD.resident_id),
              drifting_board: board,
              data_mode: "fake",
              sources: ["fake"],
            },
          };
        }
        return null;
      }, board),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");
    fireEvent.click(screen.getByTestId("vd-db-filter-open"));
    expect(within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row")).toHaveLength(8);

    fireEvent.click(screen.getByTestId("vd-db-watch-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-db-state")).toBeInTheDocument());
    expect(screen.getByTestId("vd-db-filter-all")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("vd-db-filter-open")).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByTestId("vd-db-workspace")).toHaveAttribute("data-resident-id", GERALD.resident_id);
    expect(within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row")).toHaveLength(8);
  });

  it("shows a checked-in board from the API with its note and a watching board without one", async () => {
    const board = boardWith([
      { resident_id: GERALD.resident_id, body: { op: "checked_in", note: "She was out at bingo." } },
      { resident_id: SYLVIA.resident_id, body: { op: "watch" } },
    ]);
    stubFetch(baseHandler(() => null, board));
    renderApp("/drifting");
    await screen.findByTestId("vd-db-strip");
    expect(screen.getByTestId("vd-db-tile-drifting")).toHaveTextContent("8");
    expect(screen.getByTestId("vd-db-tile-watching")).toHaveTextContent("1");
    expect(screen.getByTestId("vd-db-tile-checked")).toHaveTextContent("1");

    // Order: open first, then watching, then checked in.
    const rows = within(screen.getByTestId("vd-db-rail")).getAllByTestId("vd-db-rail-row");
    expect(rows.map((r) => r.getAttribute("data-status"))).toEqual([
      "open", "open", "open", "open", "open", "open", "watching", "checked_in",
    ]);
    const watchRow = rows.find((r) => r.getAttribute("data-resident-id") === SYLVIA.resident_id)!;
    expect(within(watchRow).getByTestId("vd-db-row-status")).toHaveTextContent("Watching");
    fireEvent.click(watchRow);
    await waitFor(() => expect(screen.getByTestId("vd-db-title")).toHaveTextContent(SYLVIA.name));
    expect(screen.getByTestId("vd-db-state-note")).toHaveTextContent("Watching · since Dec 6");

    const checkedRow = rows.find((r) => r.getAttribute("data-resident-id") === GERALD.resident_id)!;
    expect(within(checkedRow).getByTestId("vd-db-row-status")).toHaveTextContent("Checked in");
    fireEvent.click(checkedRow);
    await waitFor(() => expect(screen.getByTestId("vd-db-title")).toHaveTextContent(GERALD.name));
    expect(screen.getByTestId("vd-db-state-note")).toHaveTextContent("Checked in · Dec 6");
    expect(screen.getByTestId("vd-db-state-note-body")).toHaveTextContent("She was out at bingo.");
  });

  it("shows the server error inline when an action fails and keeps the resident unchanged", async () => {
    stubFetch(
      baseHandler((method, url) => {
        if (method === "PATCH" && url === `/api/v2/drifting/${GERALD.resident_id}`) {
          return { status: 404, body: { error: "not_found", detail: "That resident is not on the drifting board." } };
        }
        return null;
      }),
    );
    renderApp("/drifting");
    await screen.findByTestId("vd-db-workspace");
    fireEvent.click(screen.getByTestId("vd-db-watch-btn"));
    expect(await screen.findByTestId("vd-db-action-error")).toHaveTextContent("That resident is not on the drifting board.");
    expect(screen.getByTestId("vd-db-status")).toHaveTextContent("Needs a look");
    expect(screen.queryByTestId("vd-db-state")).toBeNull();
    expect(screen.getByTestId("vd-db-watch-btn")).toBeEnabled();
  });
});

describe("Drifting desk — states", () => {
  it("shows 'Drifting appears with the community dataset.' when the board is null (live)", async () => {
    stubFetch(baseHandler(() => null, null));
    renderApp("/drifting");
    expect(await screen.findByTestId("vd-db-empty")).toHaveTextContent("Drifting appears with the community dataset.");
    expect(screen.queryByTestId("vd-db-rail")).toBeNull();
  });

  it("shows 'Nobody is drifting from their usual this week.' when the board has no items", async () => {
    const empty: DriftingBoard = {
      items: [],
      summary: {
        drifting: 0,
        down: 0,
        up: 0,
        open: 0,
        watching: 0,
        checked_in: 0,
        dismissed: 0,
        biggest_drop_name: null,
        biggest_drop_pct: null,
        biggest_drop_resident_id: null,
      },
    };
    stubFetch(baseHandler(() => null, empty));
    renderApp("/drifting");
    expect(await screen.findByTestId("vd-db-empty")).toHaveTextContent("Nobody is drifting from their usual this week.");
    expect(screen.queryByTestId("vd-db-rail")).toBeNull();
  });

  it("shows an error with retry when the board fails, then renders on retry", async () => {
    let calls = 0;
    stubFetch(
      baseHandler((method, url) => {
        if (method === "GET" && url === "/api/v2/drifting-board") {
          calls += 1;
          return calls === 1
            ? { status: 500, body: { error: "server_error", detail: "Something broke." } }
            : boardReply(BOARD);
        }
        return null;
      }),
    );
    renderApp("/drifting");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load drifting residents");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-db-strip")).toBeInTheDocument();
  });
});
