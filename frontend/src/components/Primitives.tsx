import type { ReactNode } from "react";

import { statusTone, type StatusTone } from "../theme";

// Small presentational pieces shared by every page.

export function PageHeader({
  eyebrow,
  icon,
  title,
  subtitle,
  actions,
  titleId,
  titleTabIndex,
}: {
  eyebrow: string;
  icon?: ReactNode;
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
  // Lets a page move focus to its title, for example after a menu entry
  // opened the page.
  titleId?: string;
  titleTabIndex?: number;
}) {
  return (
    <header className="page-header">
      <div>
        <div className="page-eyebrow">
          {icon}
          {eyebrow}
        </div>
        <h1 className="page-title" id={titleId} tabIndex={titleTabIndex}>
          {title}
        </h1>
        {subtitle ? <p className="page-subtitle">{subtitle}</p> : null}
      </div>
      {actions ? <div className="page-header__actions">{actions}</div> : null}
    </header>
  );
}

export function EmptyState({
  icon,
  title,
  text,
  action,
}: {
  icon: ReactNode;
  title: string;
  text?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty__icon" aria-hidden="true">
        {icon}
      </div>
      <div className="empty__title">{title}</div>
      {text ? <p className="empty__text">{text}</p> : null}
      {action}
    </div>
  );
}

export function StatusPill({ status, label }: { status?: string; label?: string }) {
  const tone: StatusTone = statusTone(status);
  return (
    <span className={`status status--${tone}`}>
      <span className="status__dot" aria-hidden="true" />
      {label ?? status ?? "unknown"}
    </span>
  );
}

export function Badge({ tone, children }: { tone: string; children: ReactNode }) {
  return <span className={`badge badge--${tone}`}>{children}</span>;
}
