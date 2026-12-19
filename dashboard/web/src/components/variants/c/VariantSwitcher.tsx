import { Link } from "react-router-dom";

const VARIANTS = [
  { id: "A", to: "/today", label: "Quiet Signal" },
  { id: "B", to: "/today-b", label: "Variant B" },
  { id: "C", to: "/today-c", label: "Control Room, Light" },
] as const;

export type VariantId = (typeof VARIANTS)[number]["id"];

/**
 * Segmented pill A / B / C for comparing the three design variants of the community
 * dashboard home. Variant C's own copy lives under components/variants/c/ so it never
 * collides with the other variant's switcher.
 */
export function VariantSwitcher({ current }: { current: VariantId }) {
  return (
    <nav aria-label="Design variants" data-testid="vc-switcher" className="vc-switcher">
      {VARIANTS.map((v) => {
        const active = v.id === current;
        return (
          <Link
            key={v.id}
            to={v.to}
            title={`Variant ${v.id} — ${v.label}`}
            aria-label={`Variant ${v.id} — ${v.label}`}
            aria-current={active ? "page" : undefined}
            className="vc-switcher-item"
          >
            {v.id}
          </Link>
        );
      })}
    </nav>
  );
}
