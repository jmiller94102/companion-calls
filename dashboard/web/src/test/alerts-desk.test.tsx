import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { AlertsBoard, AlertsBoardItem } from "@/lib/types";
import alertsBoardFixture from "./fixtures/alerts-board.json";
import alertsLogFixture from "./fixtures/alerts.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Alerts — the "Alerts desk" (redesign/06-alerts-drifting-desk.md §1).
 * Fixture: the real GET /api/v2/alerts-board payload from the seeded fake cohort
 * (8 open alerts: 2 urgent clinician flags, 6 soft concerns; 0 acknowledged, 0 closed).
 * ------------------------------------------------------------------------- */

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

const BOARD = (alertsBoardFixture as { alerts_board: AlertsBoard }).alerts_board;
const WANDA = BOARD.items[0]!; // urgent clinician flag, owner Wellness director
const SIDNEY = BOARD.items[2]!; // soft wrong-memory correction, owner Care team
const BERNICE = BOARD.items[6]!; // soft falling sentiment, owner Activity coordinator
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

function boardReply(board: AlertsBoard | null = BOARD): Reply {
  return { body: { alerts_board: board, data_mode: "fake", sources: ["fake"] } };
}

function baseHandler(over: (method: string, url: string, body: unknown) => Reply | null, board: AlertsBoard | null = BOARD) {
  return (method: string, url: string, body: unknown): Reply => {
    const custom = over(method, url, body);
    if (custom) return custom;
    if (method === "GET" && url === "/api/v2/alerts-board") return boardReply(board);
    // The merged full log below the desk reads /api/v2/alerts (pilot household + flags).
    if (method === "GET" && url === "/api/v2/alerts") return { body: alertsLogFixture };
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  };
}

/** Recompute the summary the way the backend does: open urgent, open soft, acknowledged, closed. */
function summarise(board: AlertsBoard): AlertsBoard {
  const open = board.items.filter((i) => i.status === "open");
  const first = open[0];
  board.summary = {
    open: open.length,
    urgent: board.items.filter((i) => i.urgent && i.status !== "closed").length,
    urgent_open: open.filter((i) => i.urgent).length,
    soft: board.items.filter((i) => !i.urgent && i.status !== "closed").length,
    acknowledged: board.items.filter((i) => i.status === "acknowledged").length,
    closed: board.items.filter((i) => i.status === "closed").length,
    needs_a_person: open.length,
    first_open_title: first?.title ?? null,
    first_open_name: first?.name ?? null,
    first_open_urgent: first?.urgent ?? false,
  };
  const rank = (i: AlertsBoardItem) =>
    i.status === "open" ? (i.urgent ? 0 : 1) : i.status === "acknowledged" ? 2 : 3;
  board.items.sort((a, b) => rank(a) - rank(b));
  return board;
}

/** Apply an acknowledge / close / reopen op to a cloned board the way the backend does. */
function applyOp(board: AlertsBoard, id: string, body: unknown): AlertsBoard {
  const next = clone(board);
  const item = next.items.find((i) => i.id === id)!;
  const op = (body as { op?: string }).op;
  if (op === "acknowledge") {
    const b = body as { by?: string };
    item.status = "acknowledged";
    item.handled_by = b.by ?? "Care team";
    item.acknowledged_at = NOW;
  } else if (op === "close") {
    const b = body as { note?: string; by?: string };
    item.status = "closed";
    item.handled_by = b.by ?? "Care team";
    item.closed_at = NOW;
    item.outcome_note = b.note ?? null;
  } else if (op === "reopen") {
    item.status = "open";
    item.handled_by = null;
    item.acknowledged_at = null;
    item.closed_at = null;
    item.outcome_note = null;
  }
  return summarise(next);
}

function patchCalls(fetchFn: ReturnType<typeof stubFetch>) {
  return fetchFn.mock.calls.filter(([, init]) => (init?.method ?? "GET") === "PATCH");
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Alerts desk — summary, rail and workspace", () => {
  it("renders the four summary tiles from the board summary", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/alerts");
    const strip = await screen.findByTestId("vd-ab-strip");
    const needs = within(strip).getByTestId("vd-ab-tile-needs");
    expect(needs).toHaveAttribute("data-urgent", "true");
    expect(needs).toHaveTextContent("Needs a person");
    expect(needs).toHaveTextContent("8");
    expect(needs).toHaveTextContent("Wanda Cohort · Longer pauses and slower speech over 2 weeks");
    const urgent = within(strip).getByTestId("vd-ab-tile-urgent");
    expect(urgent).toHaveTextContent("Urgent");
    expect(urgent).toHaveTextContent("2");
    expect(urgent).toHaveTextContent("open now");
    expect(within(strip).getByTestId("vd-ab-tile-ack")).toHaveTextContent("Acknowledged");
    expect(within(strip).getByTestId("vd-ab-tile-ack")).toHaveTextContent("0");
    expect(within(strip).getByTestId("vd-ab-tile-closed")).toHaveTextContent("Closed");
    expect(within(strip).getByTestId("vd-ab-tile-closed")).toHaveTextContent("0");
    // The page header carries the hero title and the desk subtitle.
    const page = screen.getByTestId("quiet-alerts-page");
    expect(within(page).getByRole("heading", { level: 1, name: "Alerts" })).toBeInTheDocument();
    expect(page).toHaveTextContent("Raised by the companion · today");
    expect(page).toHaveTextContent("Record what happened next, here.");
  });

  it("lists open urgent before open soft and opens the first alert in the workspace", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    const rail = screen.getByTestId("vd-ab-rail");
    const rows = within(rail).getAllByTestId("vd-ab-rail-row");
    expect(rows).toHaveLength(8);
    expect(rows.map((r) => r.getAttribute("data-urgent"))).toEqual(["true", "true", "false", "false", "false", "false", "false", "false"]);
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(rows[0]).toHaveTextContent("Longer pauses and slower speech over 2 weeks");
    expect(rows[0]).toHaveTextContent("Wanda Cohort · G-220 · Floor 2");
    expect(within(rows[0]!).getByTestId("vd-ab-row-status")).toHaveTextContent("Open");
    expect(within(rows[0]!).getByTestId("vd-ab-row-when")).toHaveTextContent("Paged 09:22");
    expect(within(rail).getByTestId("vd-ab-rail-count")).toHaveTextContent("8 of 8");

    const ws = screen.getByTestId("vd-ab-workspace");
    expect(ws).toHaveAttribute("data-id", WANDA.id);
    expect(ws).toHaveAttribute("data-urgent", "true");
    expect(within(ws).getByTestId("vd-ab-title")).toHaveTextContent(WANDA.title);
    expect(within(ws).getByTestId("vd-ab-paged")).toHaveTextContent("Already paged · 09:22");
    expect(within(ws).getByTestId("vd-ab-detail")).toHaveTextContent(WANDA.detail);
    expect(within(ws).getByTestId("vd-ab-tell")).toHaveTextContent("Care team");
    expect(within(ws).getByTestId("vd-ab-owner")).toHaveTextContent("Wellness director");
    expect(within(ws).getByTestId("vd-ab-next")).toHaveTextContent("Open the clinician flag evidence for the care team.");
    expect(within(ws).getByTestId("vd-ab-opener")).toHaveTextContent(`“${WANDA.opener}”`);
    expect(within(ws).getByTestId("vd-ab-resident-link")).toHaveAttribute("href", `/everyone/${WANDA.resident_id}`);
  });

  it("filters by status and urgency and searches residents and titles", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    const rail = screen.getByTestId("vd-ab-rail");
    const rows = () => within(rail).getAllByTestId("vd-ab-rail-row");

    fireEvent.click(screen.getByTestId("vd-ab-filter-needs"));
    expect(screen.getByTestId("vd-ab-filter-needs")).toHaveAttribute("aria-pressed", "true");
    expect(rows()).toHaveLength(8);

    fireEvent.click(screen.getByTestId("vd-ab-filter-urgent"));
    expect(rows()).toHaveLength(2);
    expect(rows().every((r) => r.getAttribute("data-urgent") === "true")).toBe(true);

    fireEvent.click(screen.getByTestId("vd-ab-filter-soft"));
    expect(rows()).toHaveLength(6);

    fireEvent.click(screen.getByTestId("vd-ab-filter-ack"));
    expect(within(rail).getByTestId("vd-ab-rail-empty")).toHaveTextContent("No alerts match.");
    expect(within(rail).getByTestId("vd-ab-rail-count")).toHaveTextContent("0 of 8");

    fireEvent.click(screen.getByTestId("vd-ab-filter-closed"));
    expect(within(rail).getByTestId("vd-ab-rail-empty")).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("vd-ab-filter-all"));
    fireEvent.change(screen.getByTestId("vd-ab-search"), { target: { value: "sidney" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("Wrong name used on a call");
    await waitFor(() => expect(screen.getByTestId("vd-ab-title")).toHaveTextContent("Wrong name used on a call"));

    fireEvent.change(screen.getByTestId("vd-ab-search"), { target: { value: "missed-call" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("Harold Cohort");

    fireEvent.change(screen.getByTestId("vd-ab-search"), { target: { value: "nobody by this name" } });
    expect(within(rail).getByTestId("vd-ab-rail-empty")).toBeInTheDocument();
  });

  it("copies the suggested opener and shows the Copied state", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    try {
      stubFetch(baseHandler(() => null));
      renderApp("/alerts");
      await screen.findByTestId("vd-ab-workspace");
      const btn = screen.getByTestId("vd-ab-copy");
      expect(btn).toHaveTextContent("Copy opener");
      fireEvent.click(btn);
      await waitFor(() => expect(screen.getByTestId("vd-ab-copy")).toHaveTextContent("Copied"));
      expect(writeText).toHaveBeenCalledWith(WANDA.opener);
      expect(screen.getByTestId("vd-ab-copy").className).toContain("is-copied");
    } finally {
      delete (navigator as unknown as { clipboard?: unknown }).clipboard;
    }
  });
});

describe("Alerts desk — what happened next", () => {
  it("acknowledges an open alert with PATCH {op:'acknowledge', by} and updates the strip, rail and well", async () => {
    let board: AlertsBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          board = applyOp(board, WANDA.id, body);
          return { body: { item: board.items.find((i) => i.id === WANDA.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-workspace");

    // The default "by" is the alert's owner when it is one of the three teams (Wellness director).
    fireEvent.click(screen.getByTestId("vd-ab-ack-btn"));

    await waitFor(() => expect(screen.getByTestId("vd-ab-ack")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(calls).toHaveLength(1);
    expect(calls[0]![0]).toBe(`/api/v2/alerts/${WANDA.id}`);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({ op: "acknowledge", by: "Wellness director" });

    const ws = screen.getByTestId("vd-ab-workspace");
    expect(ws).toHaveAttribute("data-status", "acknowledged");
    expect(within(ws).getByTestId("vd-ab-status")).toHaveTextContent("Acknowledged");
    expect(within(ws).getByTestId("vd-ab-ack-meta")).toHaveTextContent("Acknowledged by Wellness director · Dec 6");
    // Acknowledged: quiet Close… and Reopen; no Acknowledge button, no confirm yet.
    expect(within(ws).queryByTestId("vd-ab-ack-btn")).toBeNull();
    expect(within(ws).getByTestId("vd-ab-close-btn")).toHaveTextContent("Close");
    expect(within(ws).getByTestId("vd-ab-reopen-btn")).toHaveTextContent("Reopen");
    expect(within(ws).queryByTestId("vd-ab-confirm")).toBeNull();

    // Strip and rail follow the returned board; the same alert stays selected.
    await waitFor(() => expect(screen.getByTestId("vd-ab-tile-ack")).toHaveTextContent("1"));
    expect(screen.getByTestId("vd-ab-tile-needs")).toHaveTextContent("7");
    // The Urgent tile counts urgent alerts still open: one was acknowledged, so it drops to 1.
    expect(screen.getByTestId("vd-ab-tile-urgent")).toHaveTextContent("1");
    // Acknowledged rows sort after the open ones, but the same alert stays selected.
    const rows = within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row");
    const wandaRow = rows.find((r) => r.getAttribute("data-id") === WANDA.id)!;
    expect(wandaRow).toHaveAttribute("aria-pressed", "true");
    expect(within(wandaRow).getByTestId("vd-ab-row-status")).toHaveTextContent("Acknowledged");
    expect(rows.filter((r) => r.getAttribute("aria-pressed") === "true")).toHaveLength(1);
    expect(screen.getByTestId("vd-ab-workspace")).toHaveAttribute("data-id", WANDA.id);
  });

  it("closes an open alert with an optional note and a chosen Handled by team", async () => {
    let board: AlertsBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          board = applyOp(board, WANDA.id, body);
          return { body: { item: board.items.find((i) => i.id === WANDA.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-workspace");

    // Close opens the inline confirm; nothing is sent yet.
    expect(screen.queryByTestId("vd-ab-confirm")).toBeNull();
    fireEvent.click(screen.getByTestId("vd-ab-close-btn"));
    const form = await screen.findByTestId("vd-ab-confirm");
    expect(within(form).getByText("What was done? (optional)")).toBeInTheDocument();
    expect(within(form).getByTestId("vd-ab-close-note")).toHaveAttribute(
      "placeholder",
      "e.g. Called the care team; they will visit this morning.",
    );
    // Default Handled by = the alert's owner (Wellness director) with the three teams offered.
    const by = within(form).getByTestId("vd-ab-by") as HTMLSelectElement;
    expect(by.value).toBe("Wellness director");
    expect(Array.from(by.options).map((o) => o.value)).toEqual(["Care team", "Wellness director", "Activity coordinator"]);
    expect(patchCalls(fetchFn)).toHaveLength(0);

    fireEvent.change(within(form).getByTestId("vd-ab-close-note"), {
      target: { value: "  Called the care team; they will visit this morning.  " },
    });
    fireEvent.change(by, { target: { value: "Activity coordinator" } });
    fireEvent.click(within(form).getByTestId("vd-ab-close-submit"));

    await waitFor(() => expect(screen.getByTestId("vd-ab-closed")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(calls).toHaveLength(1);
    expect(calls[0]![0]).toBe(`/api/v2/alerts/${WANDA.id}`);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({
      op: "close",
      note: "Called the care team; they will visit this morning.",
      by: "Activity coordinator",
    });

    const ws = screen.getByTestId("vd-ab-workspace");
    expect(ws).toHaveAttribute("data-status", "closed");
    expect(within(ws).getByTestId("vd-ab-status")).toHaveTextContent("Closed");
    const closed = within(ws).getByTestId("vd-ab-closed");
    expect(within(closed).getByTestId("vd-ab-closed-note")).toHaveTextContent("Called the care team; they will visit this morning.");
    expect(within(closed).getByTestId("vd-ab-closed-meta")).toHaveTextContent("Closed by Activity coordinator · Dec 6");
    expect(within(closed).getByTestId("vd-ab-reopen-btn")).toHaveTextContent("Reopen");
    expect(within(ws).queryByTestId("vd-ab-confirm")).toBeNull();
    expect(within(ws).queryByTestId("vd-ab-ack-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-ab-close-btn")).toBeNull();

    // Strip follows: closed 1, needs 7, urgent open 1.
    await waitFor(() => expect(screen.getByTestId("vd-ab-tile-closed")).toHaveTextContent("1"));
    expect(screen.getByTestId("vd-ab-tile-needs")).toHaveTextContent("7");
    expect(screen.getByTestId("vd-ab-tile-urgent")).toHaveTextContent("1");
  });

  it("closes without a note when the note is left empty and shows 'No note was left.'", async () => {
    let board: AlertsBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${SIDNEY.id}`) {
          board = applyOp(board, SIDNEY.id, body);
          return { body: { item: board.items.find((i) => i.id === SIDNEY.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-workspace");
    fireEvent.click(within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row")[2]!);
    await waitFor(() => expect(screen.getByTestId("vd-ab-title")).toHaveTextContent(SIDNEY.title));

    fireEvent.click(screen.getByTestId("vd-ab-close-btn"));
    const form = await screen.findByTestId("vd-ab-confirm");
    // Sidney's owner is Care team: the default Handled by follows it.
    expect((within(form).getByTestId("vd-ab-by") as HTMLSelectElement).value).toBe("Care team");
    fireEvent.change(within(form).getByTestId("vd-ab-close-note"), { target: { value: "   " } });
    fireEvent.click(within(form).getByTestId("vd-ab-close-submit"));

    await waitFor(() => expect(screen.getByTestId("vd-ab-closed")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({ op: "close", by: "Care team" });
    expect(screen.getByTestId("vd-ab-closed-note")).toHaveTextContent("No note was left.");
    expect(screen.getByTestId("vd-ab-closed-meta")).toHaveTextContent("Closed by Care team · Dec 6");
  });

  it("cancelling the close confirm sends nothing and keeps the alert open", async () => {
    const fetchFn = stubFetch(baseHandler(() => null));
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-workspace");
    fireEvent.click(screen.getByTestId("vd-ab-close-btn"));
    await screen.findByTestId("vd-ab-confirm");
    fireEvent.change(screen.getByTestId("vd-ab-close-note"), { target: { value: "typed but cancelled" } });
    fireEvent.click(screen.getByTestId("vd-ab-close-cancel"));
    await waitFor(() => expect(screen.queryByTestId("vd-ab-confirm")).toBeNull());
    expect(patchCalls(fetchFn)).toHaveLength(0);
    expect(screen.getByTestId("vd-ab-status")).toHaveTextContent("Open");
    // Reopening the confirm starts with an empty note again.
    fireEvent.click(screen.getByTestId("vd-ab-close-btn"));
    expect((await screen.findByTestId("vd-ab-close-note") as HTMLTextAreaElement).value).toBe("");
  });

  it("reopens a closed alert with PATCH {op:'reopen'} and brings back the open actions", async () => {
    const closedBoard = applyOp(clone(BOARD), WANDA.id, { op: "close", note: "Care team visited.", by: "Care team" });
    let board: AlertsBoard = closedBoard;
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          board = applyOp(board, WANDA.id, body);
          return { body: { item: board.items.find((i) => i.id === WANDA.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    // Closed rows sort last: pick Wanda from the rail.
    fireEvent.click(within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row").find((r) => r.getAttribute("data-id") === WANDA.id)!);
    await screen.findByTestId("vd-ab-closed");
    expect(screen.getByTestId("vd-ab-closed-note")).toHaveTextContent("Care team visited.");
    expect(screen.getByTestId("vd-ab-tile-closed")).toHaveTextContent("1");

    fireEvent.click(screen.getByTestId("vd-ab-reopen-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-ab-ack-btn")).toBeInTheDocument());
    const calls = patchCalls(fetchFn);
    expect(calls).toHaveLength(1);
    expect(calls[0]![0]).toBe(`/api/v2/alerts/${WANDA.id}`);
    expect(JSON.parse(String(calls[0]![1]!.body))).toEqual({ op: "reopen" });
    expect(screen.queryByTestId("vd-ab-closed")).toBeNull();
    expect(screen.getByTestId("vd-ab-status")).toHaveTextContent("Open");
    expect(screen.getByTestId("vd-ab-close-btn")).toHaveTextContent("Close");
    await waitFor(() => expect(screen.getByTestId("vd-ab-tile-closed")).toHaveTextContent("0"));
    expect(screen.getByTestId("vd-ab-tile-needs")).toHaveTextContent("8");
  });

  it("reopens an acknowledged alert back to open", async () => {
    const ackBoard = applyOp(clone(BOARD), WANDA.id, { op: "acknowledge", by: "Wellness director" });
    let board: AlertsBoard = ackBoard;
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          board = applyOp(board, WANDA.id, body);
          return { body: { item: board.items.find((i) => i.id === WANDA.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    fireEvent.click(within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row").find((r) => r.getAttribute("data-id") === WANDA.id)!);
    await screen.findByTestId("vd-ab-ack");
    expect(screen.getByTestId("vd-ab-ack-meta")).toHaveTextContent("Acknowledged by Wellness director · Dec 6");
    expect(screen.getByTestId("vd-ab-tile-ack")).toHaveTextContent("1");

    fireEvent.click(screen.getByTestId("vd-ab-reopen-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-ab-ack-btn")).toBeInTheDocument());
    expect(JSON.parse(String(patchCalls(fetchFn)[0]![1]!.body))).toEqual({ op: "reopen" });
    expect(screen.queryByTestId("vd-ab-ack")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("vd-ab-tile-ack")).toHaveTextContent("0"));
    expect(screen.getByTestId("vd-ab-tile-needs")).toHaveTextContent("8");
  });

  it("can close an acknowledged alert through the same confirm", async () => {
    const ackBoard = applyOp(clone(BOARD), WANDA.id, { op: "acknowledge", by: "Wellness director" });
    let board: AlertsBoard = ackBoard;
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          board = applyOp(board, WANDA.id, body);
          return { body: { item: board.items.find((i) => i.id === WANDA.id), alerts_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    fireEvent.click(within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row").find((r) => r.getAttribute("data-id") === WANDA.id)!);
    await screen.findByTestId("vd-ab-ack");
    fireEvent.click(screen.getByTestId("vd-ab-close-btn"));
    const form = await screen.findByTestId("vd-ab-confirm");
    fireEvent.change(within(form).getByTestId("vd-ab-close-note"), { target: { value: "Nurse checked in." } });
    fireEvent.click(within(form).getByTestId("vd-ab-close-submit"));
    await waitFor(() => expect(screen.getByTestId("vd-ab-closed")).toBeInTheDocument());
    expect(JSON.parse(String(patchCalls(fetchFn)[0]![1]!.body))).toEqual({
      op: "close",
      note: "Nurse checked in.",
      by: "Wellness director",
    });
    expect(screen.getByTestId("vd-ab-closed-meta")).toHaveTextContent("Closed by Wellness director · Dec 6");
  });

  it("keeps the same alert selected when a derived alert's id changes after the first action", async () => {
    // A falling-sentiment alert starts with a synthetic "<resident_id>:falling_sentiment" id and
    // becomes a real uuid row once a person acts on it. The desk must follow item.id.
    const derivedId = `${BERNICE.resident_id}:falling_sentiment`;
    const uuidId = "fa4e0001-0000-0000-0000-fa11bacc0001";
    const board: AlertsBoard = clone(BOARD);
    const derived = board.items.find((i) => i.kind === "falling_sentiment")!;
    derived.id = derivedId;

    let current: AlertsBoard = board;
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${encodeURIComponent(derivedId)}`) {
          current = applyOp(current, derivedId, body);
          const item = current.items.find((i) => i.id === derivedId)!;
          item.id = uuidId;
          return { body: { item, alerts_board: current, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-strip");
    const rail = screen.getByTestId("vd-ab-rail");
    const row = within(rail).getAllByTestId("vd-ab-rail-row").find((r) => r.getAttribute("data-id") === derivedId)!;
    fireEvent.click(row);
    await waitFor(() => expect(screen.getByTestId("vd-ab-workspace")).toHaveAttribute("data-id", derivedId));

    fireEvent.click(screen.getByTestId("vd-ab-ack-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-ab-workspace")).toHaveAttribute("data-id", uuidId));
    expect(patchCalls(fetchFn)[0]![0]).toBe(`/api/v2/alerts/${encodeURIComponent(derivedId)}`);
    expect(screen.getByTestId("vd-ab-title")).toHaveTextContent(BERNICE.title);
    expect(screen.getByTestId("vd-ab-ack-meta")).toHaveTextContent("Acknowledged by Activity coordinator · Dec 6");
    expect(within(screen.getByTestId("vd-ab-rail")).getAllByTestId("vd-ab-rail-row").some((r) => r.getAttribute("data-id") === uuidId)).toBe(true);
  });

  it("shows the server error inline when an action fails and keeps the alert unchanged", async () => {
    stubFetch(
      baseHandler((method, url) => {
        if (method === "PATCH" && url === `/api/v2/alerts/${WANDA.id}`) {
          return { status: 400, body: { error: "bad_request", detail: "That alert is already closed." } };
        }
        return null;
      }),
    );
    renderApp("/alerts");
    await screen.findByTestId("vd-ab-workspace");
    fireEvent.click(screen.getByTestId("vd-ab-ack-btn"));
    expect(await screen.findByTestId("vd-ab-action-error")).toHaveTextContent("That alert is already closed.");
    expect(screen.getByTestId("vd-ab-status")).toHaveTextContent("Open");
    expect(screen.getByTestId("vd-ab-ack-btn")).toBeEnabled();
    expect(screen.queryByTestId("vd-ab-ack")).toBeNull();
  });
});

describe("Alerts desk — states", () => {
  it("shows 'No alerts right now.' in fake mode with a null board", async () => {
    stubFetch(baseHandler(() => null, null));
    renderApp("/alerts");
    expect(await screen.findByTestId("vd-ab-empty")).toHaveTextContent("No alerts right now.");
    expect(screen.queryByTestId("vd-ab-rail")).toBeNull();
  });

  it("shows the calm all-clear when the board has no alerts", async () => {
    const empty: AlertsBoard = {
      items: [],
      summary: {
        open: 0,
        urgent: 0,
        urgent_open: 0,
        soft: 0,
        acknowledged: 0,
        closed: 0,
        needs_a_person: 0,
        first_open_title: null,
        first_open_name: null,
        first_open_urgent: false,
      },
    };
    stubFetch(baseHandler(() => null, empty));
    renderApp("/alerts");
    expect(await screen.findByTestId("vd-ab-empty")).toHaveTextContent("No alerts right now.");
    expect(screen.queryByTestId("vd-ab-rail")).toBeNull();
  });

  it("shows an error with retry when the board fails, then renders on retry", async () => {
    let calls = 0;
    stubFetch(
      baseHandler((method, url) => {
        if (method === "GET" && url === "/api/v2/alerts-board") {
          calls += 1;
          return calls === 1
            ? { status: 500, body: { error: "server_error", detail: "Something broke." } }
            : boardReply(BOARD);
        }
        return null;
      }),
    );
    renderApp("/alerts");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load alerts");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-ab-strip")).toBeInTheDocument();
  });
});
