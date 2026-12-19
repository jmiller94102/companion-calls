import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { FamilyBoard, FamilyBoardItem } from "@/lib/types";
import familyBoardFixture from "./fixtures/family-board.json";
import portfolio from "./fixtures/portfolio.json";
import { renderApp } from "./helpers";

/* ---------------------------------------------------------------------------
 * Family — the "Family desk" (redesign/05-pulse-family-desk.md §2).
 * Fixture: the real GET /api/v2/family-board payload from the seeded fake cohort
 * (100 residents: 68 sent, 22 quiet drafts, 10 held; drafts first).
 * ------------------------------------------------------------------------- */

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

const BOARD = (familyBoardFixture as { family_board: FamilyBoard }).family_board;
const FIRST_DRAFT = BOARD.items.find((i) => i.status === "draft")!;
const FIRST_HELD = BOARD.items.find((i) => i.status === "held")!;
const FIRST_SENT = BOARD.items.find((i) => i.status === "sent")!;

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

function boardReply(board: FamilyBoard | null = BOARD): Reply {
  return { body: { family_board: board, data_mode: "fake", sources: ["fake"] } };
}

function baseHandler(over: (method: string, url: string, body: unknown) => Reply | null, board: FamilyBoard | null = BOARD) {
  return (method: string, url: string, body: unknown): Reply => {
    const custom = over(method, url, body);
    if (custom) return custom;
    if (method === "GET" && url === "/api/v2/family-board") return boardReply(board);
    if (method === "GET" && url === "/api/v2/portfolio") return { body: portfolio };
    return { status: 404, body: { error: "not_found", detail: `unmocked ${method} ${url}` } };
  };
}

/** Recompute the counts the way the backend does. */
function recount(board: FamilyBoard): FamilyBoard {
  const c = { sent: 0, draft: 0, held: 0 };
  for (const i of board.items) {
    if (i.held || i.status === "held") c.held += 1;
    else if (i.status === "sent") c.sent += 1;
    else c.draft += 1;
  }
  board.counts = c;
  board.summary = { drafts_waiting: c.draft, held: c.held, sent: c.sent };
  return board;
}

/** Apply a send / hold / restore op to a cloned board the way the backend does. */
function applyOp(board: FamilyBoard, residentId: string, body: unknown): FamilyBoard {
  const next = clone(board);
  const item = next.items.find((i) => i.resident_id === residentId)!;
  const op = (body as { op?: string }).op;
  if (op === "send") {
    item.share_mode = "normal";
    item.status = "sent";
    item.held = false;
  } else if (op === "hold") {
    (item as FamilyBoardItem & { held_note?: string | null }).held_note = item.note;
    item.note = null;
    item.share_mode = "hold";
    item.status = "held";
    item.held = true;
    item.can_restore = true;
  } else if (op === "restore") {
    const kept = (item as FamilyBoardItem & { held_note?: string | null }).held_note ?? null;
    item.note = kept;
    delete (item as FamilyBoardItem & { held_note?: string | null }).held_note;
    item.share_mode = "quiet";
    item.status = "draft";
    item.held = false;
    item.can_restore = false;
  }
  return recount(next);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("Family desk — summary and rail", () => {
  it("renders the four summary tiles from the board counts", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    const strip = await screen.findByTestId("vd-fb-strip");
    expect(within(strip).getByTestId("vd-fb-tile-sent")).toHaveTextContent("Sent");
    expect(within(strip).getByTestId("vd-fb-tile-sent")).toHaveTextContent("68");
    expect(within(strip).getByTestId("vd-fb-tile-draft")).toHaveTextContent("Quiet drafts");
    expect(within(strip).getByTestId("vd-fb-tile-draft")).toHaveTextContent("22");
    expect(within(strip).getByTestId("vd-fb-tile-draft")).toHaveTextContent("waiting for a person");
    expect(within(strip).getByTestId("vd-fb-tile-held")).toHaveTextContent("Held");
    expect(within(strip).getByTestId("vd-fb-tile-held")).toHaveTextContent("10");
    expect(within(strip).getByTestId("vd-fb-tile-held")).toHaveTextContent("not shared");
    expect(within(strip).getByTestId("vd-fb-tile-total")).toHaveTextContent("Residents");
    expect(within(strip).getByTestId("vd-fb-tile-total")).toHaveTextContent("100");
  });

  it("lists all 100 residents with the 22 quiet drafts first, then held, then sent", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const rail = screen.getByTestId("vd-fb-rail");
    const rows = within(rail).getAllByTestId("vd-fb-rail-row");
    expect(rows).toHaveLength(100);
    expect(rows.filter((r) => r.getAttribute("data-status") === "draft")).toHaveLength(22);
    expect(rows.filter((r) => r.getAttribute("data-status") === "held")).toHaveLength(10);
    expect(rows.filter((r) => r.getAttribute("data-status") === "sent")).toHaveLength(68);
    expect(rows.slice(0, 22).every((r) => r.getAttribute("data-status") === "draft")).toBe(true);
    expect(rows[0]).toHaveTextContent("Eleanor Cohort");
    expect(rows[0]).toHaveAttribute("aria-pressed", "true");
    expect(within(rows[0]!).getByTestId("vd-fb-row-chip")).toHaveTextContent("Quiet draft");
    expect(rows[22]).toHaveAttribute("data-status", "held");
    expect(within(rows[22]!).getByTestId("vd-fb-row-chip")).toHaveTextContent("Held");
    expect(within(rows[99]!).getByTestId("vd-fb-row-chip")).toHaveTextContent("Sent");
    expect(within(rail).getByTestId("vd-fb-group-toggle-draft")).toHaveAttribute("aria-expanded", "true");
    expect(within(rail).getByTestId("vd-fb-group-toggle-draft")).toHaveTextContent("Quiet drafts 22");
    expect(within(rail).getByTestId("vd-fb-group-toggle-held")).toHaveTextContent("Held 10");
    expect(within(rail).getByTestId("vd-fb-group-toggle-sent")).toHaveTextContent("Sent 68");

    // Collapsing a group hides its rows.
    fireEvent.click(within(rail).getByTestId("vd-fb-group-toggle-sent"));
    expect(within(rail).getAllByTestId("vd-fb-rail-row")).toHaveLength(32);
  });

  it("never renders a note for a held row — even if the payload wrongly carried one", async () => {
    const leaky = clone(BOARD);
    const held = leaky.items.find((i) => i.status === "held")!;
    held.note = "SECRET-HELD-NOTE-TEXT";
    stubFetch(baseHandler(() => null, leaky));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const rail = screen.getByTestId("vd-fb-rail");
    for (const row of within(rail).getAllByTestId("vd-fb-rail-row")) {
      expect(row.textContent).not.toContain("SECRET-HELD-NOTE-TEXT");
    }
    const heldRow = within(rail)
      .getAllByTestId("vd-fb-rail-row")
      .find((r) => r.getAttribute("data-id") === held.resident_id)!;
    fireEvent.click(heldRow);
    const ws = await screen.findByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-status")).toHaveTextContent("Held");
    expect(within(ws).getByTestId("vd-fb-held")).toHaveTextContent("Held — not shared.");
    expect(within(ws).getByTestId("vd-fb-held")).toHaveTextContent("Nothing goes to the family for this resident this week.");
    expect(within(ws).queryByTestId("vd-fb-note")).toBeNull();
    expect(document.body.textContent).not.toContain("SECRET-HELD-NOTE-TEXT");
  });
});

describe("Family desk — workspace actions", () => {
  it("shows a quiet draft as the family will read it with Send and Hold", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const ws = screen.getByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-name")).toHaveTextContent(FIRST_DRAFT.name);
    expect(within(ws).getByTestId("vd-fb-status")).toHaveTextContent("Quiet draft");
    expect(within(ws).getByTestId("vd-fb-mode")).toHaveTextContent("Quiet mode");
    expect(within(ws).getByTestId("vd-fb-week")).toHaveTextContent("Week of Nov 30 – Dec 6");
    expect(within(ws).getByTestId("vd-fb-note")).toHaveTextContent(`“${FIRST_DRAFT.note}”`);
    expect(within(ws).getByTestId("vd-fb-rule")).toHaveTextContent(
      "Family notes carry moments, never findings. A quiet draft is only sent when a person releases it; a held note is not sent.",
    );
    expect(within(ws).getByTestId("vd-fb-send-btn")).toHaveTextContent("Send to family");
    expect(within(ws).getByTestId("vd-fb-hold-btn")).toHaveTextContent("Hold");
    expect(within(ws).queryByTestId("vd-fb-confirm-send")).toBeNull();
  });

  it("sends a quiet draft after the inline confirm with PATCH {op:'send'} and updates the counts", async () => {
    let board: FamilyBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/family/${FIRST_DRAFT.resident_id}`) {
          board = applyOp(board, FIRST_DRAFT.resident_id, body);
          const item = board.items.find((i) => i.resident_id === FIRST_DRAFT.resident_id);
          return { body: { item, family_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");

    fireEvent.click(screen.getByTestId("vd-fb-send-btn"));
    const confirm = screen.getByTestId("vd-fb-confirm-send");
    expect(confirm).toHaveTextContent("Send this moment to Eleanor's family?");
    expect(confirm).toHaveTextContent(`“${FIRST_DRAFT.note}”`);
    // Cancelling sends nothing.
    fireEvent.click(screen.getByTestId("vd-fb-confirm-send-cancel"));
    expect(screen.queryByTestId("vd-fb-confirm-send")).toBeNull();
    expect(fetchFn.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(false);

    fireEvent.click(screen.getByTestId("vd-fb-send-btn"));
    fireEvent.click(screen.getByTestId("vd-fb-confirm-send-ok"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-status")).toHaveTextContent("Sent"));

    const patchCall = fetchFn.mock.calls.find(([, init]) => init?.method === "PATCH");
    expect(patchCall![0]).toBe(`/api/v2/family/${FIRST_DRAFT.resident_id}`);
    expect(JSON.parse(String(patchCall![1]!.body))).toEqual({ op: "send" });

    const ws = screen.getByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-sent-note")).toHaveTextContent("Sent to the family. A sent note cannot be unsent.");
    expect(within(ws).getByTestId("vd-fb-note")).toHaveTextContent(`“${FIRST_DRAFT.note}”`);
    expect(within(ws).queryByTestId("vd-fb-send-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-fb-hold-btn")).toBeNull();
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-sent")).toHaveTextContent("69"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-draft")).toHaveTextContent("21"));
  });

  it("holds a draft after confirm, keeps it reversible with Restore draft, and restores the note", async () => {
    let board: FamilyBoard = clone(BOARD);
    const fetchFn = stubFetch(
      baseHandler((method, url, body) => {
        if (method === "PATCH" && url === `/api/v2/family/${FIRST_DRAFT.resident_id}`) {
          board = applyOp(board, FIRST_DRAFT.resident_id, body);
          const item = board.items.find((i) => i.resident_id === FIRST_DRAFT.resident_id);
          return { body: { item, family_board: board, data_mode: "fake", sources: ["fake"] } };
        }
        return null;
      }, board),
    );
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");

    fireEvent.click(screen.getByTestId("vd-fb-hold-btn"));
    const confirm = screen.getByTestId("vd-fb-confirm-hold");
    expect(confirm).toHaveTextContent("Hold this note? It will not be sent this week.");
    fireEvent.click(screen.getByTestId("vd-fb-confirm-hold-cancel"));
    expect(screen.queryByTestId("vd-fb-confirm-hold")).toBeNull();

    fireEvent.click(screen.getByTestId("vd-fb-hold-btn"));
    fireEvent.click(screen.getByTestId("vd-fb-confirm-hold-ok"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-status")).toHaveTextContent("Held"));

    const holdCall = fetchFn.mock.calls.find(([, init]) => init?.method === "PATCH");
    expect(JSON.parse(String(holdCall![1]!.body))).toEqual({ op: "hold" });
    const ws = screen.getByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-held")).toHaveTextContent("Held — not shared.");
    expect(within(ws).queryByTestId("vd-fb-note")).toBeNull();
    expect(within(ws).getByTestId("vd-fb-restore-btn")).toHaveTextContent("Restore draft");
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-draft")).toHaveTextContent("21"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-held")).toHaveTextContent("11"));
    expect(screen.getByTestId("vd-fb-tile-sent")).toHaveTextContent("68");

    fireEvent.click(screen.getByTestId("vd-fb-restore-btn"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-status")).toHaveTextContent("Quiet draft"));
    const restoreCall = fetchFn.mock.calls.filter(([, init]) => init?.method === "PATCH")[1]!;
    expect(JSON.parse(String(restoreCall[1]!.body))).toEqual({ op: "restore" });
    expect(screen.getByTestId("vd-fb-note")).toHaveTextContent(`“${FIRST_DRAFT.note}”`);
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-draft")).toHaveTextContent("22"));
    await waitFor(() => expect(screen.getByTestId("vd-fb-tile-held")).toHaveTextContent("10"));
  });

  it("offers Restore draft only when the held note can be restored; a seeded held row is read-only", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const rail = screen.getByTestId("vd-fb-rail");
    const heldRow = within(rail)
      .getAllByTestId("vd-fb-rail-row")
      .find((r) => r.getAttribute("data-id") === FIRST_HELD.resident_id)!;
    fireEvent.click(heldRow);
    const ws = await screen.findByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-name")).toHaveTextContent(FIRST_HELD.name);
    expect(within(ws).getByTestId("vd-fb-held")).toHaveTextContent("Held — not shared.");
    expect(within(ws).getByTestId("vd-fb-held-note")).toHaveTextContent(
      "Held — not shared. Nothing goes to the family for this resident this week.",
    );
    expect(within(ws).queryByTestId("vd-fb-restore-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-fb-send-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-fb-hold-btn")).toBeNull();
  });

  it("shows a sent note read-only with no unsend", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const rail = screen.getByTestId("vd-fb-rail");
    const sentRow = within(rail)
      .getAllByTestId("vd-fb-rail-row")
      .find((r) => r.getAttribute("data-id") === FIRST_SENT.resident_id)!;
    fireEvent.click(sentRow);
    const ws = await screen.findByTestId("vd-fb-workspace");
    expect(within(ws).getByTestId("vd-fb-status")).toHaveTextContent("Sent");
    expect(within(ws).getByTestId("vd-fb-mode")).toHaveTextContent("Normal mode");
    expect(within(ws).getByTestId("vd-fb-note")).toHaveTextContent(`“${FIRST_SENT.note}”`);
    expect(within(ws).getByTestId("vd-fb-sent-note")).toHaveTextContent("Sent to the family.");
    expect(within(ws).queryByTestId("vd-fb-send-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-fb-hold-btn")).toBeNull();
    expect(within(ws).queryByTestId("vd-fb-restore-btn")).toBeNull();
    expect(within(ws).getByTestId("vd-fb-open-resident")).toHaveAttribute("href", `/everyone/${FIRST_SENT.resident_id}`);
  });

  it("shows the server error inline when an action fails", async () => {
    stubFetch(
      baseHandler((method, url) => {
        if (method === "PATCH" && url === `/api/v2/family/${FIRST_DRAFT.resident_id}`) {
          return { status: 400, body: { error: "bad_request", detail: "Only a quiet draft can be sent." } };
        }
        return null;
      }),
    );
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    fireEvent.click(screen.getByTestId("vd-fb-send-btn"));
    fireEvent.click(screen.getByTestId("vd-fb-confirm-send-ok"));
    expect(await screen.findByTestId("vd-fb-action-error")).toHaveTextContent("Only a quiet draft can be sent.");
    expect(screen.getByTestId("vd-fb-status")).toHaveTextContent("Quiet draft");
  });
});

describe("Family desk — tiles, filters, search and states", () => {
  it("filters by status tiles, status pills, search and floor", async () => {
    stubFetch(baseHandler(() => null));
    renderApp("/family");
    await screen.findByTestId("vd-fb-strip");
    const rail = () => screen.getByTestId("vd-fb-rail");
    const rows = () => within(rail()).getAllByTestId("vd-fb-rail-row");

    // A summary tile filters the rail and shows as selected; clicking it again clears.
    fireEvent.click(screen.getByTestId("vd-fb-tile-draft"));
    expect(screen.getByTestId("vd-fb-tile-draft")).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("vd-fb-filter-draft")).toHaveAttribute("aria-pressed", "true");
    expect(rows()).toHaveLength(22);
    fireEvent.click(screen.getByTestId("vd-fb-tile-draft"));
    expect(rows()).toHaveLength(100);

    fireEvent.click(screen.getByTestId("vd-fb-filter-held"));
    expect(rows()).toHaveLength(10);
    fireEvent.click(screen.getByTestId("vd-fb-filter-sent"));
    expect(rows()).toHaveLength(68);
    fireEvent.click(screen.getByTestId("vd-fb-filter-all"));

    fireEvent.change(screen.getByTestId("vd-fb-search"), { target: { value: "Eleanor" } });
    expect(rows()).toHaveLength(1);
    expect(rows()[0]).toHaveTextContent("Eleanor Cohort");
    expect(screen.getByTestId("vd-fb-name")).toHaveTextContent("Eleanor Cohort");
    fireEvent.change(screen.getByTestId("vd-fb-search"), { target: { value: "" } });

    fireEvent.click(screen.getByTestId("vd-fb-floor-2"));
    expect(screen.getByTestId("vd-fb-floor-2")).toHaveAttribute("aria-pressed", "true");
    const floor2 = rows();
    expect(floor2.length).toBeGreaterThan(0);
    expect(floor2.length).toBeLessThan(100);
    for (const r of floor2) expect(r.textContent).toContain("Floor 2");

    // Combined filters can match nobody: the honest empty line shows.
    fireEvent.change(screen.getByTestId("vd-fb-search"), { target: { value: "zzzz" } });
    expect(within(rail()).getByTestId("vd-fb-rail-empty")).toHaveTextContent("No residents match.");
  });

  it("shows the honest empty state in live mode (null board)", async () => {
    stubFetch(baseHandler(() => null, null));
    renderApp("/family");
    expect(await screen.findByTestId("vd-fb-empty")).toHaveTextContent("Family updates appear with the community dataset.");
    expect(screen.getByTestId("quiet-family-page")).toHaveTextContent("Moments, never findings · this week");
    expect(screen.queryByTestId("vd-fb-rail")).toBeNull();
  });

  it("shows an error with retry when the board fails, then renders on retry", async () => {
    let calls = 0;
    stubFetch(
      baseHandler((method, url) => {
        if (method === "GET" && url === "/api/v2/family-board") {
          calls += 1;
          return calls === 1
            ? { status: 500, body: { error: "server_error", detail: "Something broke." } }
            : boardReply(BOARD);
        }
        return null;
      }),
    );
    renderApp("/family");
    expect(await screen.findByTestId("vd-page-error")).toHaveTextContent("Could not load family updates");
    fireEvent.click(screen.getByRole("button", { name: /Try again/ }));
    expect(await screen.findByTestId("vd-fb-strip")).toBeInTheDocument();
  });
});
