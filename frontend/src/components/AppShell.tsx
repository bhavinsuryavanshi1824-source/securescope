import { useEffect, useState, type ReactNode } from "react";

import { motion, useReducedMotion } from "motion/react";
import {
  Activity,
  Bot,
  FileText,
  FolderKanban,
  LayoutDashboard,
  ListChecks,
  Menu,
  Radar,
  Shield,
  X,
  type LucideIcon,
} from "lucide-react";

import type { User } from "../auth-context";
import type { SettingsSection } from "../settings";
import { initials } from "../theme";
import { ProfileMenu } from "./ProfileMenu";

export type View =
  | "dashboard"
  | "projects"
  | "scans"
  | "scan"
  | "findings"
  | "jobs"
  | "reports"
  | "settings"
  | "leon";

const NAV_ITEMS: { id: View; label: string; icon: LucideIcon }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "projects", label: "Projects", icon: FolderKanban },
  { id: "scans", label: "Scans", icon: Radar },
  { id: "findings", label: "Findings", icon: ListChecks },
  { id: "jobs", label: "Jobs", icon: Activity },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "leon", label: "Leon AI", icon: Bot },
];

type Props = {
  view: View;
  onNavigate: (view: View) => void;
  title: string;
  status: ReactNode;
  user: User | null;
  onOpenSettings: (section?: SettingsSection) => void;
  onLogout: () => void;
  children: ReactNode;
};

// The signed-in frame: a fixed glass sidebar, a sticky top bar and the page
// area. Below 1025 px the sidebar becomes a drawer that the menu button opens.
export function AppShell({
  view,
  onNavigate,
  title,
  status,
  user,
  onOpenSettings,
  onLogout,
  children,
}: Props) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const reduceMotion = useReducedMotion();

  // The scan details page belongs to the Scans section.
  const active = view === "scan" ? "scans" : view;

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    const onResize = () => {
      if (window.innerWidth > 1024) setDrawerOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("resize", onResize);
    };
  }, [drawerOpen]);

  const highlight = reduceMotion
    ? { duration: 0 }
    : { type: "spring" as const, stiffness: 380, damping: 32 };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <aside id="app-sidebar" className="app-sidebar" data-open={drawerOpen}>
        <div className="brand">
          <div className="brand__mark" aria-hidden="true">
            <Shield />
          </div>
          <div>
            <div className="brand__name">SecureScope AI</div>
            <div className="brand__tag">Security workspace</div>
          </div>
        </div>

        <div className="nav-section" id="nav-heading">
          Navigation
        </div>
        <nav className="nav-list" aria-labelledby="nav-heading">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const current = active === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className="nav-item"
                aria-current={current ? "page" : undefined}
                onClick={() => {
                  onNavigate(item.id);
                  setDrawerOpen(false);
                }}
              >
                {current ? (
                  <motion.span
                    className="nav-item__active"
                    layoutId="nav-active"
                    transition={highlight}
                    aria-hidden="true"
                  />
                ) : null}
                <Icon aria-hidden="true" />
                {item.label}
              </button>
            );
          })}
        </nav>

        <p className="sidebar-note">
          Rule-based assessment guidance. Review findings in context before acting.
        </p>

        {user ? (
          <div className="sidebar-user">
            <div className="avatar" aria-hidden="true">
              {initials(user.email || user.id)}
            </div>
            <div className="sidebar-user__body">
              <div className="sidebar-user__email" title={user.email || user.id}>
                {user.email || user.id}
              </div>
              <div className="sidebar-user__role">Signed in</div>
            </div>
          </div>
        ) : null}
      </aside>

      {drawerOpen ? (
        <div className="sidebar-scrim" onClick={() => setDrawerOpen(false)} aria-hidden="true" />
      ) : null}

      <div className="app-main">
        <header className="app-topbar">
          <button
            type="button"
            className="btn btn-ghost btn-icon app-topbar__menu"
            aria-label={drawerOpen ? "Close navigation" : "Open navigation"}
            aria-expanded={drawerOpen}
            aria-controls="app-sidebar"
            onClick={() => setDrawerOpen((open) => !open)}
          >
            {drawerOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
          </button>

          <div className="topbar-title">
            <span className="topbar-title__eyebrow">SecureScope AI</span>
            <span className="topbar-title__name">{title}</span>
          </div>

          <div className="app-topbar__spacer" />

          {status}

          {user ? (
            <ProfileMenu user={user} onOpenSettings={onOpenSettings} onLogout={onLogout} />
          ) : null}
        </header>

        <main id="main-content" className="app-content" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}
