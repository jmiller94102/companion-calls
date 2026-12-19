import { MorningCheckinC } from "@/components/variants/c/MorningCheckinC";
import { TopStripC } from "@/components/variants/c/TopStripC";
import { useApi } from "@/lib/api";
import type { PortfolioResponse } from "@/lib/types";
import "@/theme.variantC.css";

/**
 * Variant C — "Control Room, Light" (/today-c): the same morning check-in data as /today,
 * rendered crisp and data-forward: a 10 × 10 dot matrix (one dot per resident), a slim
 * cobalt progress bar with mono numerals, and a condensed "Not reached" rail.
 * Design exploration only; the approved direction stays at /today.
 */
export function TodayVariantCPage() {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  const today = state.status === "ready" ? (state.data.today ?? null) : null;

  return (
    <div className="variant-c vc-page" data-testid="variant-c">
      <TopStripC today={today} status={state.status} />
      <div className="vc-wrap" style={{ paddingTop: 28 }}>
        <MorningCheckinC state={state} reload={reload} />
      </div>
    </div>
  );
}
