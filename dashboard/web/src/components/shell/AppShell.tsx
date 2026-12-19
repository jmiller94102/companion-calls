import { ArrowUpRight } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { GuidedDemo } from "@/components/GuidedDemo";
import { DataModeBanner } from "@/components/shell/DataModeBanner";
import { NavShell } from "@/components/shell/NavShell";
import { ModeContext } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import type { Envelope } from "@/lib/types";

export function AppShell() {
  const [envelope, setEnvelope] = useState<Envelope | null>(null);
  const location = useLocation();

  const note = useCallback((env: Partial<Envelope>) => {
    setEnvelope((prev) => ({ ...(prev ?? { data_mode: "", sources: [], db: "", as_of: null }), ...env }) as Envelope);
  }, []);

  const mode = useMemo(() => ({ envelope, note }), [envelope, note]);

  // Pages that read no /api/v2 data themselves (Sim & dev, a not-found) still need the
  // data-mode banner and the story-overlay card: fetch one small v2 envelope when none has
  // been seen yet. The lightest envelope-bearing endpoint is the residents list.
  const askedRef = useRef(false);
  useEffect(() => {
    if (envelope || askedRef.current) return;
    askedRef.current = true;
    let alive = true;
    fetch("/api/v2/residents", { headers: { Accept: "application/json" } })
      .then(async (res) => {
        let body: Partial<Envelope> & { data_mode?: string; sources?: string[]; db?: string; as_of?: string | null; as_of_rule?: string } | null = null;
        try {
          body = await res.json();
        } catch {
          body = null;
        }
        if (!alive || !body || typeof body !== "object" || !body.data_mode) return;
        note({
          data_mode: body.data_mode,
          sources: body.sources,
          db: body.db,
          as_of: body.as_of ?? null,
          as_of_rule: body.as_of_rule,
          story_overlay: body.story_overlay,
        });
      })
      .catch(() => {
        askedRef.current = false;
      });
    return () => {
      alive = false;
    };
  }, [envelope, note]);

  // Plain navigation starts at the top of the new screen (guided-demo deep links handle
  // their own anchor).
  useEffect(() => {
    if (!location.hash && !new URLSearchParams(location.search).has("demo")) {
      window.scrollTo({ top: 0 });
    }
  }, [location.pathname, location.hash, location.search]);

  return (
    <ModeContext.Provider value={mode}>
      <div className="flex min-h-screen flex-col bg-paper">
        <a
          href="#main"
          className="fixed left-4 top-4 z-[60] -translate-y-24 rounded-lg bg-ink px-3 py-2 text-[13px] text-paper opacity-0 focus:translate-y-0 focus:opacity-100"
        >
          Skip to content
        </a>
        <header className="sticky top-0 z-40">
          <DataModeBanner />
          <NavShell />
        </header>
        <main id="main" className="flex-1">
          <Outlet />
        </main>
        <footer className="border-t border-line bg-paper">
          <div className="mx-auto flex max-w-[1440px] flex-col gap-3 px-4 py-8 text-[13px] text-muted sm:px-8 md:flex-row md:items-center md:justify-between lg:px-[72px]">
            <div className="max-w-[62ch]">
              <p className="text-ink2">
                Companion calls — a daily phone call she actually looks forward to. Research prototype, not a
                diagnosis.
              </p>
              <p className="mt-1">
                Numbers come from plain code over stored rows; models only summarize them.
                {envelope?.as_of ? <> Data as of {fmtDateTime(envelope.as_of)}.</> : null}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              {location.pathname !== "/analytics" ? (
                <Link to="/analytics" className="hover:text-ink">
                  Analytics deep dive
                </Link>
              ) : null}
              <a href="/" className="inline-flex items-center gap-1 hover:text-ink">
                Existing app (edit actions &amp; sim tools)
                <ArrowUpRight aria-hidden="true" className="size-3.5" />
              </a>
            </div>
          </div>
        </footer>
        <GuidedDemo />
      </div>
    </ModeContext.Provider>
  );
}
