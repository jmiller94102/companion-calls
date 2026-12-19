import { ChevronDown, PhoneCall, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface NavArea {
  to: string;
  label: string;
  end?: boolean;
  match: (p: string) => boolean;
}

// Primary row: the three daily pages, the Community menu and Value. Today covers /today and
// its /today-d alias.
const PRIMARY: NavArea[] = [
  { to: "/today", label: "Today", end: true, match: (p) => p === "/today" || p === "/today-d" },
  { to: "/everyone", label: "Everyone", match: (p) => p === "/everyone" || p.startsWith("/everyone/") },
  { to: "/alerts", label: "Alerts", end: true, match: (p) => p === "/alerts" },
  { to: "/value", label: "Value", end: true, match: (p) => p === "/value" },
];

// Community ▾ — the weekly community reports that sit under the daily pages.
const COMMUNITY: NavArea[] = [
  { to: "/drifting", label: "Drifting", end: true, match: (p) => p === "/drifting" },
  { to: "/missions", label: "Missions", end: true, match: (p) => p === "/missions" },
  { to: "/pulse", label: "Pulse", end: true, match: (p) => p === "/pulse" },
  { to: "/family", label: "Family", end: true, match: (p) => p === "/family" },
];

// More ▾ — the proof, the receipts, the pilot household and the dev tools.
const MORE: NavArea[] = [
  { to: "/story", label: "Proof", end: true, match: (p) => p === "/story" },
  { to: "/analytics", label: "Analytics", match: (p) => p.startsWith("/analytics") },
  { to: "/residents", label: "Pilot household", match: (p) => p.startsWith("/residents") },
  { to: "/sim", label: "Sim & dev", match: (p) => p.startsWith("/sim") },
];

const linkBase =
  "inline-flex h-9 items-center whitespace-nowrap rounded-lg px-3 text-[14px] transition-transform duration-100 active:scale-[0.97]";

/** A nav dropdown: a button with aria-haspopup plus a role="menu" list, closed on route change, Escape and outside click. */
function NavMenu({
  id,
  label,
  items,
  active,
  testId,
  activeDotTestId,
  menuLabel,
}: {
  id: string;
  label: string;
  items: NavArea[];
  active: boolean;
  testId: string;
  activeDotTestId: string;
  menuLabel: string;
}) {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  // The menu is fixed-positioned from the button's rect so the horizontally scrolling nav on
  // small screens (overflow-x-auto) never clips it.
  const [pos, setPos] = useState({ top: 0, left: 0 });
  const ref = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const MENU_W = 200;

  const toggle = () => {
    if (!open && buttonRef.current) {
      const r = buttonRef.current.getBoundingClientRect();
      const left = Math.max(8, Math.min(r.left, window.innerWidth - MENU_W - 8));
      setPos({ top: r.bottom + 6, left });
    }
    setOpen((v) => !v);
  };

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onMove = () => setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        ref={buttonRef}
        type="button"
        data-testid={testId}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={id}
        onClick={toggle}
        className={cn(
          "inline-flex h-9 items-center gap-1 whitespace-nowrap rounded-lg px-3 text-[14px] transition-transform duration-100 active:scale-[0.97]",
          active || open ? "bg-wash text-ink" : "text-ink2 hover:bg-wash hover:text-ink",
        )}
      >
        {label}
        {active ? (
          <span
            aria-hidden="true"
            data-testid={activeDotTestId}
            className="inline-block size-1.5 rounded-full bg-signal"
          />
        ) : null}
        <ChevronDown
          aria-hidden="true"
          className={cn("size-4 transition-transform duration-150", open && "rotate-180")}
        />
      </button>
      {open ? (
        <ul
          id={id}
          role="menu"
          aria-label={menuLabel}
          data-testid={id}
          style={{ top: pos.top, left: pos.left, width: MENU_W }}
          className="fixed z-50 rounded-xl border border-line bg-surface p-1.5 shadow-[var(--shadow-card)]"
        >
          {items.map((area) => {
            const itemActive = area.match(location.pathname);
            return (
              <li key={area.to} role="none">
                <Link
                  to={area.to}
                  role="menuitem"
                  aria-current={itemActive ? "page" : undefined}
                  className={cn(
                    "flex h-9 items-center rounded-lg px-3 text-[14px]",
                    itemActive ? "bg-ink text-paper" : "text-ink2 hover:bg-wash hover:text-ink",
                  )}
                >
                  {area.label}
                </Link>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

export function NavShell() {
  const location = useLocation();
  const navigate = useNavigate();

  const communityActive = COMMUNITY.some((a) => a.match(location.pathname));
  const moreActive = MORE.some((a) => a.match(location.pathname)) || location.pathname.startsWith("/flags");

  return (
    <div className="border-b border-line bg-paper/95 backdrop-blur supports-[backdrop-filter]:bg-paper/85">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-8 lg:px-[72px]">
        <Link to="/today" className="flex items-center gap-2.5 rounded-lg text-ink">
          <span className="flex size-8 items-center justify-center rounded-[10px] bg-ink text-paper">
            <PhoneCall aria-hidden="true" className="size-4" />
          </span>
          <span className="font-display text-[20px] font-semibold tracking-[-0.02em]">Companion calls</span>
        </Link>

        <nav aria-label="Dashboard areas" className="order-3 -mx-1 w-full overflow-x-auto sm:order-none sm:mx-0 sm:w-auto">
          <ul className="flex items-center gap-1">
            {PRIMARY.slice(0, 3).map((area) => {
              const active = area.match(location.pathname);
              return (
                <li key={area.to}>
                  <Link
                    to={area.to}
                    aria-current={active ? "page" : undefined}
                    className={cn(linkBase, active ? "bg-ink text-paper" : "text-ink2 hover:bg-wash hover:text-ink")}
                  >
                    {area.label}
                  </Link>
                </li>
              );
            })}
            <li>
              <NavMenu
                id="nav-community-menu"
                label="Community"
                items={COMMUNITY}
                active={communityActive}
                testId="nav-community-button"
                activeDotTestId="nav-community-active"
                menuLabel="Community areas"
              />
            </li>
            {PRIMARY.slice(3).map((area) => {
              const active = area.match(location.pathname);
              return (
                <li key={area.to}>
                  <Link
                    to={area.to}
                    aria-current={active ? "page" : undefined}
                    className={cn(linkBase, active ? "bg-ink text-paper" : "text-ink2 hover:bg-wash hover:text-ink")}
                  >
                    {area.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <NavMenu
          id="nav-more-menu"
          label="More"
          items={MORE}
          active={moreActive}
          testId="nav-more-button"
          activeDotTestId="nav-more-active"
          menuLabel="More areas"
        />

        <div className="ml-auto flex items-center gap-2">
          <Button size="sm" onClick={() => navigate("/today?demo=1")} aria-label="Start the guided demo">
            <Play aria-hidden="true" />
            Guided demo
          </Button>
        </div>
      </div>
    </div>
  );
}
