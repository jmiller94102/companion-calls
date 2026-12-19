import { Link } from "react-router-dom";

const VARIANTS = [
  { id: "A", to: "/today", label: "Quiet Signal" },
  { id: "B", to: "/today-b", label: "Morning Paper" },
  { id: "C", to: "/today-c", label: "Control Room, Light" },
  { id: "D", to: "/today-d", label: "Quiet Ledger" },
] as const;

export type VariantIdD = (typeof VARIANTS)[number]["id"];

/** Segmented pill A / B / C / D for comparing the design variants of the community dashboard. */
export function VariantSwitcherD({ current = "D" }: { current?: VariantIdD }) {
  return (
    <nav aria-label="Design variants" data-testid="vd-switcher" className="vd-switcher">
      {VARIANTS.map((v) => {
        const active = v.id === current;
        return (
          <Link
            key={v.id}
            to={v.to}
            title={`Variant ${v.id} — ${v.label}`}
            aria-label={`Variant ${v.id} — ${v.label}`}
            aria-current={active ? "page" : undefined}
            className="vd-switcher-item"
          >
            {v.id}
          </Link>
        );
      })}
    </nav>
  );
}
