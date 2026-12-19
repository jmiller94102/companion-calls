import { MorningCheckin } from "@/components/panels/MorningCheckin";
import { TopStrip } from "@/components/panels/TopStrip";
import { useApi } from "@/lib/api";
import type { PortfolioResponse } from "@/lib/types";

/**
 * Community dashboard home (/today): "who needs us today?" in five seconds.
 * Step 1 = the top strip + the morning check-in panel; later panels are added in later steps.
 */
export function TodayPage() {
  const { state, reload } = useApi<PortfolioResponse>("/api/v2/portfolio");
  const today = state.status === "ready" ? (state.data.today ?? null) : null;

  return (
    <div className="pb-16">
      <TopStrip today={today} status={state.status} />
      <div className="mx-auto max-w-[1440px] px-4 sm:px-8 lg:px-[72px]">
        <MorningCheckin state={state} reload={reload} />
      </div>
    </div>
  );
}
