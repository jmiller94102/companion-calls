import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";
import { AppRoutes } from "@/App";
import { AppShell } from "@/components/shell/AppShell";

export interface MockRoute {
  status?: number;
  body: unknown;
}

/** Stub fetch with the fixture for each API path (longest matching key wins). */
export function mockApi(routes: Record<string, MockRoute | (() => MockRoute)>) {
  const keys = Object.keys(routes).sort((a, b) => b.length - a.length);
  const fn = vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input.toString();
    const key = keys.find((k) => url === k || url.startsWith(`${k}?`));
    if (!key) {
      return new Response(JSON.stringify({ error: "not_found", detail: `no mock for ${url}`, data_mode: "fake", sources: ["fake"] }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    }
    const entry = routes[key];
    const r = typeof entry === "function" ? entry() : entry;
    return new Response(JSON.stringify(r.body), {
      status: r.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

export function renderApp(route: string) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AppRoutes />
    </MemoryRouter>,
  );
}

/**
 * Render one page component inside the app shell (banner, nav, footer) at any path. Used for
 * the retired Today design variants (their routes are gone from the app) and other page-level
 * tests that need the shell without going through the route table.
 */
export function renderInShell(element: ReactNode, route = "/") {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="*" element={element} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}
