import "../theme.variantB.css";
import { DayArcB } from "@/components/variants/b/DayArcB";
import { MastheadB } from "@/components/variants/b/MastheadB";
import { NotReachedTilesB } from "@/components/variants/b/NotReachedTilesB";
import { VbEmpty, VbError, VbLoading } from "@/components/variants/b/StatesB";
import { useApi } from "@/lib/api";
import type { PortfolioResponse } from "@/lib/types";

/**
 * Variant B — "Morning Paper" (/today-b): a warm editorial take on the community dashboard's
 * morning check-in. Same API, same numbers as /today; different palette, type, layout and motion.
 * Everything is scoped under .vb-scope (src/theme.variantB.css); shared files are untouched.
 */
export function TodayVariantBPage() {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  const today = state.status === "ready" ? (state.data.today ?? null) : null;

  return (
    <div className="vb-scope vb-page" data-variant="b">
      <MastheadB today={today} status={state.status} />
      <div className="vb-container">
        {state.status === "loading" ? (
          <VbLoading />
        ) : state.status === "error" ? (
          <VbError message={state.error} onRetry={reload} />
        ) : today ? (
          <>
            <DayArcB today={today} />
            <NotReachedTilesB
              residents={today.not_reached ?? []}
              count={today.not_reached_count ?? (today.not_reached ?? []).length}
            />
          </>
        ) : (
          <VbEmpty />
        )}
      </div>
    </div>
  );
}
