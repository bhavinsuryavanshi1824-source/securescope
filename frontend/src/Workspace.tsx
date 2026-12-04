import { useCallback, useEffect, useState } from "react";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import { useAuth } from "./auth-context";
import { AppShell, type View } from "./components/AppShell";
import { BackendStatusBanner, BackendStatusPill } from "./components/BackendStatus";
import { useBackendHealth } from "./lib/useBackendHealth";
import { Dashboard } from "./pages/Dashboard";
import { FindingsPage } from "./pages/FindingsPage";
import { JobsPage } from "./pages/JobsPage";
import { LeonPage } from "./pages/LeonPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { ScanDetailPage } from "./pages/ScanDetailPage";
import { ScansPage } from "./pages/ScansPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { SettingsSection } from "./settings";

const TITLES: Record<View, string> = {
  dashboard: "Dashboard",
  projects: "Projects",
  scans: "Scans",
  scan: "Scan details",
  findings: "Findings",
  jobs: "Jobs",
  reports: "Reports",
  settings: "Settings",
  leon: "Leon AI",
};

const EASE_OUT: [number, number, number, number] = [0.16, 1, 0.3, 1];

// The signed-in application. It is loaded on demand, so the login page does
// not carry the workspace, its charts or its animation code.
export default function Workspace() {
  const { token, user, logout } = useAuth();
  const [view, setView] = useState<View>("dashboard");
  const [projectFilter, setProjectFilter] = useState("");
  // The assessment chosen on the Findings and Reports pages.
  const [scanId, setScanId] = useState("");
  // The assessment shown on the scan details page.
  const [detailScanId, setDetailScanId] = useState("");
  // The Settings section the profile menu asked for, and a counter that lets
  // the same entry be chosen again while the page is already open.
  const [settingsSection, setSettingsSection] = useState<SettingsSection | null>(null);
  const [settingsJump, setSettingsJump] = useState(0);
  const { state: backend, retry, refresh } = useBackendHealth();
  const reduceMotion = useReducedMotion();

  // Moving to another page checks a status that has not been refreshed for a
  // while, so a backend that went to sleep while the app stayed open is
  // noticed without polling.
  useEffect(() => {
    refresh();
  }, [view, refresh]);

  const openFindings = useCallback((id: number | string) => {
    setScanId(String(id));
    setView("findings");
  }, []);

  const openScan = useCallback((id: number | string) => {
    setDetailScanId(String(id));
    setView("scan");
  }, []);

  const openProjectScans = useCallback((id: number | string) => {
    setProjectFilter(String(id));
    setView("scans");
  }, []);

  const openScans = useCallback(() => setView("scans"), []);

  const openSettings = useCallback((section?: SettingsSection) => {
    setSettingsSection(section ?? null);
    setSettingsJump((count) => count + 1);
    setView("settings");
  }, []);

  const status = <BackendStatusPill state={backend} />;

  // Each page fades in as the previous one fades out.
  const pageKey = view === "scan" ? `scan-${detailScanId}` : view;

  return (
    <AppShell
      view={view}
      onNavigate={setView}
      title={TITLES[view]}
      status={status}
      user={user}
      onOpenSettings={openSettings}
      onLogout={logout}
    >
      <BackendStatusBanner state={backend} onRetry={retry} />
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={pageKey}
          initial={reduceMotion ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={reduceMotion ? undefined : { opacity: 0, y: -6 }}
          transition={{ duration: 0.22, ease: EASE_OUT }}
        >
          {view === "dashboard" && (
            <Dashboard
              token={token}
              backendOnline={backend === "online"}
              onOpenScan={openScan}
              onOpenFindings={openFindings}
              onViewAllScans={openScans}
            />
          )}
          {view === "projects" && <ProjectsPage token={token} onViewScans={openProjectScans} />}
          {view === "scans" && (
            <ScansPage
              token={token}
              projectFilter={projectFilter}
              onProjectFilterChange={setProjectFilter}
              onOpenScan={openScan}
              onOpenFindings={openFindings}
            />
          )}
          {view === "scan" && (
            <ScanDetailPage
              token={token}
              scanId={detailScanId}
              onBack={openScans}
              onOpenFindings={openFindings}
              onDeleted={openScans}
            />
          )}
          {view === "findings" && (
            <FindingsPage
              token={token}
              scanId={scanId}
              onScanChange={setScanId}
              onOpenScan={openScan}
            />
          )}
          {view === "jobs" && <JobsPage token={token} onOpenScan={openScan} />}
          {view === "reports" && (
            <ReportsPage token={token} scanId={scanId} onScanChange={setScanId} />
          )}
          {view === "settings" && <SettingsPage section={settingsSection} jump={settingsJump} />}
          {view === "leon" && <LeonPage />}
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}
