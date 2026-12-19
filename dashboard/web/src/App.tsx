import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "@/components/shell/AppShell";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { CallTranscriptPage } from "@/pages/CallTranscriptPage";
import { CohortResidentPage } from "@/pages/CohortResidentPage";
import { EveryonePage } from "@/pages/EveryonePage";
import { FlagEvidencePage } from "@/pages/FlagEvidencePage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import {
  QuietAlertsPage,
  QuietDriftingPage,
  QuietFamilyPage,
  QuietMissionsPage,
  QuietPulsePage,
  QuietValuePage,
} from "@/pages/QuietPages";
import { ResidentPage } from "@/pages/ResidentPage";
import { ResidentsPage } from "@/pages/ResidentsPage";
import { SimDevPage } from "@/pages/SimDevPage";
import { StoryPage } from "@/pages/StoryPage";
import { TodayVariantDPage } from "@/pages/TodayVariantDPage";

/**
 * "/" goes to Today. The query string is carried over so a link like /?demo=1 (the Guided demo
 * button) still opens the overlay once Today is the landing screen.
 */
function HomeRedirect() {
  const { search } = useLocation();
  return <Navigate to={{ pathname: "/today", search }} replace />;
}

/** Route table without a router so tests can wrap it in a MemoryRouter. */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {/* Quiet Ledger Today is the one home; the old design variants are retired. */}
        <Route path="/" element={<HomeRedirect />} />
        <Route path="/today" element={<TodayVariantDPage />} />
        <Route path="/today-d" element={<TodayVariantDPage />} />
        {/* The proof: the pilot household's 60-day story (was the landing screen). */}
        <Route path="/story" element={<StoryPage />} />
        {/* Quiet Ledger deeper pages (each in the Quiet Ledger style, inside the shell). */}
        <Route path="/alerts" element={<QuietAlertsPage />} />
        <Route path="/drifting" element={<QuietDriftingPage />} />
        <Route path="/missions" element={<QuietMissionsPage />} />
        <Route path="/pulse" element={<QuietPulsePage />} />
        <Route path="/family" element={<QuietFamilyPage />} />
        <Route path="/value" element={<QuietValuePage />} />
        {/* Demo call transcript: messages thread + mission report, read from the demo-call API. */}
        <Route path="/calls/:callId" element={<CallTranscriptPage />} />
        <Route path="/everyone" element={<EveryonePage />} />
        <Route path="/everyone/:residentId" element={<CohortResidentPage />} />
        <Route path="/residents" element={<ResidentsPage />} />
        <Route path="/residents/:residentId" element={<ResidentPage />} />
        <Route path="/flags/:flagId" element={<FlagEvidencePage />} />
        {/* The old Alerts & flags page is merged into /alerts; old links land on the log there. */}
        <Route path="/alerts-legacy" element={<Navigate to="/alerts" replace />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/sim" element={<SimDevPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter basename="/app">
      <AppRoutes />
    </BrowserRouter>
  );
}
