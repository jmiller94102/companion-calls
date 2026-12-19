import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

const VARIANTS = [
  { key: "A", to: "/today" },
  { key: "B", to: "/today-b" },
  { key: "C", to: "/today-c" },
] as const;

/**
 * Variant B's own segmented pill (A / B / C) so the exploration routes can be compared.
 * Lives under variants/b/ so it cannot collide with the other variant agents' switchers.
 */
export function VariantSwitcherB({ current = "B" }: { current?: "A" | "B" | "C" }) {
  return (
    <nav aria-label="Dashboard variant" className="vb-seg">
      {VARIANTS.map((v) => {
        const active = v.key === current;
        return (
          <Link
            key={v.key}
            to={v.to}
            aria-label={`Variant ${v.key}`}
            aria-current={active ? "page" : undefined}
            className={cn("vb-seg-item", active && "is-active")}
          >
            {v.key}
          </Link>
        );
      })}
    </nav>
  );
}
