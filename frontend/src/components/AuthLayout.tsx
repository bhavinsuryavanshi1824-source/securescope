import type { ReactNode } from "react";

import { FileText, Gauge, Radar, Shield } from "lucide-react";

import { GlassCard } from "./GlassCard";

type Props = {
  title: string;
  subtitle?: ReactNode;
  children: ReactNode;
  // Single centred card (callback and password-reset pages).
  center?: boolean;
};

// The frame of every authentication page: a brand column with the product
// promise, and the frosted card that holds the form.
export function AuthLayout({ title, subtitle, children, center = false }: Props) {
  return (
    <div className={`auth ${center ? "auth--center" : ""}`.trim()}>
      <div className="auth__layout">
        {center ? null : (
          <section className="auth__brand" aria-label="About SecureScope AI">
            <div className="brand">
              <div className="brand__mark" aria-hidden="true">
                <Shield />
              </div>
              <div>
                <div className="brand__name">SecureScope AI</div>
                <div className="brand__tag">Security workspace</div>
              </div>
            </div>
            <p className="auth__headline">
              See your exposure <em>clearly</em>, and fix it with confidence.
            </p>
            <p className="auth__lead">
              Network assessments with transparent risk explanations and remediation guidance, in
              one workspace.
            </p>
            <ul className="auth__points">
              <li className="auth__point">
                <Radar aria-hidden="true" />
                <span>Demo and local scans, tracked as jobs from queue to result</span>
              </li>
              <li className="auth__point">
                <Gauge aria-hidden="true" />
                <span>Rule-based risk scores with the reason behind every finding</span>
              </li>
              <li className="auth__point">
                <FileText aria-hidden="true" />
                <span>CSV and PDF reports for every saved assessment</span>
              </li>
            </ul>
          </section>
        )}

        <GlassCard className="auth__card">
          <h1 className="auth__title">{title}</h1>
          {subtitle ? <p className="auth__subtitle">{subtitle}</p> : null}
          {children}
        </GlassCard>
      </div>
    </div>
  );
}
