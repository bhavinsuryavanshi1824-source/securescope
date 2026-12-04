import { useCallback, useState } from "react";

import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import { useAuth } from "./auth-context";
import { AppShell, type View } from "./components/AppShell";
import { Dashboard, type BackendStatus } from "./pages/Dashboard";
import { FindingsPage } from "./pages/FindingsPage";
import { JobsPage } from "./pages/JobsPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { ScanDetailPage } from "./pages/ScanDetailPage";
import { ScansPage } from "./pages/ScansPage";

const TITLES: Record<View, string> = {
  dashboard: "Dashboard",
  projects: "Projects",
  scans: "Scans",
  scan: "Scan details",
  findings: "Findings",
  jobs: "Jobs",
  reports: "Reports",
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
  const [backend, setBackend] = useState<BackendStatus>("checking");
  const reduceMotion = useReducedMotion();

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

  const status = (
    <span
      className={`status status--${
        backend === "online" ? "completed" : backend === "offline" ? "failed" : "neutral"
      }`}
      role="status"
    >
      <span className="status__dot" aria-hidden="true" />
      <span className="status__text">
        {backend === "offline"
          ? "Backend unreachable"
          : backend === "online"
            ? "Backend connected"
            : "Checking backend"}
      </span>
    </span>
  );

  // Each page fades in as the previous one fades out.
  const pageKey = view === "scan" ? `scan-${detailScanId}` : view;

  return (
    <AppShell
      view={view}
      onNavigate={setView}
      title={TITLES[view]}
      status={status}
      user={user}
      onLogout={logout}
    >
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
              onBackendStatus={setBackend}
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
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}
